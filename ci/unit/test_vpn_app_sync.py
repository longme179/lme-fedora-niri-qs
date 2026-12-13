"""Offline real-boundary unit tests for scripts/vpn_app_sync.py."""
import pathlib
import sys
import tempfile
import unittest

_SCRIPTS_DIR = str(pathlib.Path(__file__).resolve().parents[2] / "scripts")
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

import vpn_app_sync  # noqa: E402


SAMPLE_STEAM_DESKTOP = """[Desktop Entry]
Name=Steam
Comment=Application for managing and playing games on Steam
Exec=/usr/bin/steam %U
Icon=steam
Terminal=false
Type=Application
Categories=Network;FileTransfer;Game;
Actions=Store;Library;

[Desktop Action Store]
Name=Store
Exec=/usr/bin/steam steam://store
"""


class TestDesktopWrapperSync(unittest.TestCase):
    def test_wraps_enabled_app_and_cleans_up_when_disabled(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            sys_apps = root / "sys_apps"
            user_apps = root / "user_apps"
            sys_apps.mkdir()
            user_apps.mkdir()
            (sys_apps / "steam.desktop").write_text(SAMPLE_STEAM_DESKTOP, encoding="utf-8")

            res = vpn_app_sync.sync_desktop_wrappers(
                mode="inclusive",
                app_routes={"steam.desktop": {"enabled": True, "country": "nl"}},
                lme_vpn_run="/opt/lme-shell/scripts/lme-vpn-run",
                user_apps_dir=user_apps,
                system_apps_dirs=[sys_apps],
            )
            self.assertEqual(res["wrapped"], ["steam.desktop"])
            self.assertEqual(res["removed"], [])
            wrapped = (user_apps / "steam.desktop").read_text(encoding="utf-8")
            self.assertIn("# X-LME-VPN-Managed=true", wrapped)
            self.assertIn("Exec=/opt/lme-shell/scripts/lme-vpn-run nl /usr/bin/steam %U", wrapped)
            self.assertIn("Exec=/opt/lme-shell/scripts/lme-vpn-run nl /usr/bin/steam steam://store", wrapped)

            # Disabling removes the managed wrapper cleanly.
            res_off = vpn_app_sync.sync_desktop_wrappers(
                mode="inclusive",
                app_routes={"steam.desktop": {"enabled": False, "country": "nl"}},
                lme_vpn_run="/opt/lme-shell/scripts/lme-vpn-run",
                user_apps_dir=user_apps,
                system_apps_dirs=[sys_apps],
            )
            self.assertEqual(res_off["removed"], ["steam.desktop"])
            self.assertFalse((user_apps / "steam.desktop").exists())

    def test_never_overwrites_unmanaged_user_desktop_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            sys_apps = root / "sys_apps"
            user_apps = root / "user_apps"
            sys_apps.mkdir()
            user_apps.mkdir()
            (sys_apps / "steam.desktop").write_text(SAMPLE_STEAM_DESKTOP, encoding="utf-8")
            custom = "[Desktop Entry]\nName=My Custom Steam\nExec=/usr/bin/steam -vgui\n"
            (user_apps / "steam.desktop").write_text(custom, encoding="utf-8")

            res = vpn_app_sync.sync_desktop_wrappers(
                mode="inclusive",
                app_routes={"steam.desktop": {"enabled": True, "country": "nl"}},
                lme_vpn_run="/opt/lme-shell/scripts/lme-vpn-run",
                user_apps_dir=user_apps,
                system_apps_dirs=[sys_apps],
            )
            self.assertEqual(res["wrapped"], [])
            self.assertEqual(res["skipped"], ["steam.desktop"])
            self.assertEqual((user_apps / "steam.desktop").read_text(encoding="utf-8"), custom)


class TestProcessTreeAndExecExtraction(unittest.TestCase):
    def test_extracts_binary_name_and_collects_descendants(self):
        self.assertEqual(vpn_app_sync.extract_exec_binary("Exec=/usr/bin/steam %U"), "steam")
        self.assertEqual(vpn_app_sync.extract_exec_binary("Exec=env FOO=1 /usr/bin/firefox --new-window"), "firefox")
        self.assertEqual(
            vpn_app_sync.extract_exec_binary("Exec=/opt/lme-shell/scripts/lme-vpn-run fr /usr/bin/steam %U"),
            "steam",
        )

        # Fake process table: 100(steam) -> 101(steamwebhelper) -> 102(network); 200(bash) unrelated
        procs = {
            100: {"ppid": 1, "comm": "steam", "cmdline": ["/usr/bin/steam"]},
            101: {"ppid": 100, "comm": "steamwebhelper", "cmdline": ["/home/u/.local/share/Steam/steamwebhelper"]},
            102: {"ppid": 101, "comm": "steamwebhelper", "cmdline": ["/proc/self/exe", "--type=utility"]},
            200: {"ppid": 1, "comm": "bash", "cmdline": ["bash"]},
        }
        matched = vpn_app_sync.find_matching_pids("steam", procs)
        self.assertEqual(matched, [100, 101, 102])

    def test_sync_desktop_wrappers_refuses_dangling_symlink_dest(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            sys_apps = root / "sys_apps"
            user_apps = root / "user_apps"
            sys_apps.mkdir()
            user_apps.mkdir()
            (sys_apps / "steam.desktop").write_text(SAMPLE_STEAM_DESKTOP, encoding="utf-8")
            victim = root / "victim.txt"
            (user_apps / "steam.desktop").symlink_to(victim)
            res = vpn_app_sync.sync_desktop_wrappers(
                mode="inclusive",
                app_routes={"steam.desktop": {"enabled": True, "country": "fr"}},
                user_apps_dir=user_apps,
                system_apps_dirs=[sys_apps],
                lme_vpn_run="/opt/lme-shell/scripts/lme-vpn-run",
            )
            self.assertIn("steam.desktop", res["skipped"])
            self.assertFalse(victim.exists())

    def test_recycles_only_moved_chromium_network_service_pids(self):
        procs = {
            100: {"comm": "steam", "cmdline": ["/usr/bin/steam"], "cgroup": "0::/.../app-lme_vpn_direct.scope"},
            101: {
                "comm": "steamwebhelper",
                "cmdline": ["/proc/self/exe", "--utility-sub-type=network.mojom.NetworkService"],
                "cgroup": "0::/.../app-lme_vpn_direct.scope",
            },
            102: {
                "comm": "steamwebhelper",
                "cmdline": ["/proc/self/exe", "--utility-sub-type=network.mojom.NetworkService"],
                "cgroup": "0::/.../app-lme_vpn_c_fr.slice/adopted.scope",
            },
        }
        stale = vpn_app_sync.find_stale_network_service_pids([100, 101, 102], procs, "app-lme_vpn_c_fr.slice")
        self.assertEqual(stale, [101])


if __name__ == "__main__":
    unittest.main()
