"""Behavioral regression tests for PR #250 Singularity Closure (C01, S01-S03, Q01-Q03, P01-P03, P2)."""
import importlib.util
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest import mock

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
for _p in (REPO_ROOT / "scripts", REPO_ROOT / "ci"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import deploy_niri  # noqa: E402
import deploy_niri_tree  # noqa: E402
import vpn_app_sync  # noqa: E402
import vpn_control  # noqa: E402
import vpn_presets  # noqa: E402


def _read(rel: str) -> str:
    return (REPO_ROOT / rel).read_text(encoding="utf-8")


SAMPLE_CA = "-----BEGIN CERTIFICATE-----\nMIIFakeCaCert==\n-----END CERTIFICATE-----"


class TestLaneASecurity(unittest.TestCase):
    def test_s01_ovpn_sanitizer_blocks_quoted_and_dangerous_directives(self):
        bypasses = [
            '"script-security" 2',
            "'up' /bin/sh -c id",
            '"--plugin" /tmp/evil.so',
            "config /etc/passwd",
            "cd /tmp",
            "writepid /tmp/vpn.pid",
            "redirect-private def1",
            'pull-filter ignore "route"',
            "dns server 1 address 9.9.9.9",
            "ifconfig 10.0.0.2 10.0.0.1",
            "auth-user-pass /etc/shadow",
            "ca /etc/ssl/private.pem",
        ]
        raw = "\n".join([
            "client",
            "dev tun",
            "proto udp",
            "remote 203.0.113.20 1194",
            "auth-user-pass",
            *bypasses,
            f"<ca>\n{SAMPLE_CA}\n</ca>",
        ])
        clean = vpn_presets.sanitize_ovpn_text(raw)
        for bad in (
            "script-security",
            "/bin/sh",
            "evil.so",
            "/etc/passwd",
            "cd ",
            "writepid",
            "redirect-private",
            "pull-filter",
            "9.9.9.9",
            "ifconfig",
            "/etc/shadow",
            "/etc/ssl/private.pem",
        ):
            self.assertNotIn(bad, clean, f"Bypass leaked through sanitize_ovpn_text: {bad}")
        self.assertIn("remote 203.0.113.20 1194", clean)
        self.assertIn("auth-user-pass\n", clean)
        self.assertIn("route-nopull", clean)

    def test_s01_ovpn_sanitizer_rejects_malformed_quotes(self):
        bad = f'client\nremote 203.0.113.20 1194\n"unclosed\n<ca>\n{SAMPLE_CA}\n</ca>\n'
        with self.assertRaises(ValueError):
            vpn_presets.sanitize_ovpn_text(bad)

    def test_s02_fail_closed_rejects_no_block_ipv6(self):
        with mock.patch.object(vpn_control, "_require_root"):
            with self.assertRaises(ValueError):
                vpn_control._apply_multi_split(
                    ["us:wg0@1.1.1.1"], 1000, fail_closed=True, block_ipv6=False, dry_run=True
                )

    def test_s02_multi_split_populates_routes_before_rule_cleanup_and_preserves_blackhole_on_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            state_path = pathlib.Path(tmp) / "state.json"
            calls = []

            def fake_run(cmd, **kwargs):
                calls.append((list(cmd), kwargs.get("stdin_text", "")))
                return subprocess.CompletedProcess(cmd, 0, "", "")

            with mock.patch.object(vpn_control, "STATE_PATH", state_path), \
                 mock.patch.object(vpn_control, "_require_root"), \
                 mock.patch.object(vpn_control.shutil, "which", side_effect=lambda c: f"/usr/sbin/{c}"), \
                 mock.patch.object(vpn_control, "_run", side_effect=fake_run), \
                 mock.patch.object(vpn_control, "_ensure_slice_cgroups"), \
                 mock.patch.object(vpn_control, "_apply_nft") as nft_mock:
                vpn_control._apply_multi_split(["us:wg_us@1.1.1.1"], 1000, fail_closed=True, block_ipv6=True)
                self.assertTrue(nft_mock.called)
                route_idx = next(i for i, (c, _st) in enumerate(calls) if c[1:3] == ["route", "replace"])
                del_indices = [i for i, (c, st) in enumerate(calls) if "-batch" in c and "rule del prio" in st]
                self.assertTrue(del_indices, "Expected ip -batch rule cleanup after new routes were populated")
                self.assertLess(route_idx, min(del_indices), "Stale ip rules deleted before new routes were populated!")

            # Exception rollback under fail_closed=True must preserve blackhole and NOT delete nft table/rules
            calls.clear()
            with mock.patch.object(vpn_control, "STATE_PATH", state_path), \
                 mock.patch.object(vpn_control, "_require_root"), \
                 mock.patch.object(vpn_control.shutil, "which", side_effect=lambda c: f"/usr/sbin/{c}"), \
                 mock.patch.object(vpn_control, "_run", side_effect=fake_run), \
                 mock.patch.object(vpn_control, "_ensure_slice_cgroups"), \
                 mock.patch.object(vpn_control, "_apply_nft", side_effect=RuntimeError("nft failed")), \
                 mock.patch.object(vpn_control, "_delete_table") as del_tbl_mock, \
                 mock.patch.object(vpn_control, "_clear_ip_rule") as clear_rule_mock:
                with self.assertRaises(RuntimeError):
                    vpn_control._apply_multi_split(["us:wg_us@1.1.1.1"], 1000, fail_closed=True, block_ipv6=True)
                del_tbl_mock.assert_not_called()
                clear_rule_mock.assert_not_called()
                self.assertTrue(any("blackhole" in c for c, _st in calls), "Expected blackhole fallback on fail-closed error")

    def test_s02_p2_resolve_uid_enforces_pkexec_uid_match(self):
        with mock.patch.dict(os.environ, {"PKEXEC_UID": "1000"}, clear=False):
            self.assertEqual(vpn_control.resolve_uid(1000), 1000)
            with self.assertRaises(ValueError):
                vpn_control.resolve_uid(1001)

    def test_s02_p2_vpn_app_sync_checks_symlink_before_unlinking(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = pathlib.Path(tmp) / "victim_dir"
            target.mkdir()
            victim = target / "app-lme_vpn_c_us-foo.desktop"
            victim.write_text(f"{vpn_app_sync.MANAGED_MARKER}\n[Desktop Entry]\n", encoding="utf-8")
            link = pathlib.Path(tmp) / "apps_link"
            os.symlink(target, link)
            res = vpn_app_sync.sync_desktop_wrappers(
                mode="off", app_routes={}, lme_vpn_run="/usr/local/bin/lme-vpn-run", user_apps_dir=link
            )
            self.assertTrue(victim.exists(), "vpn_app_sync unlinked files through symlinked user_dir!")
            self.assertEqual(res.get("removed"), [])

    def test_s03_deploy_niri_rejects_dangling_symlinks_and_handles_symlink_loops(self):
        with tempfile.TemporaryDirectory() as tmp:
            niri_dir = pathlib.Path(tmp) / "niri"
            niri_dir.mkdir()
            cfg = niri_dir / "config.kdl"
            cfg.write_text('binds { Mod+T { spawn "kitty"; } }\n', encoding="utf-8")

            # Dangling symlink for managed deploy file
            managed = niri_dir / "lme-shell-deploy.kdl"
            os.symlink(pathlib.Path(tmp) / "outside-target.kdl", managed)
            with self.assertRaises((ValueError, RuntimeError)):
                deploy_niri.plan(cfg, REPO_ROOT, pathlib.Path(tmp) / "lme-shell", "/usr/local/bin/lme-shell", (26, 4))
            managed.unlink()

            # Dangling symlink for liquid-blur.kdl inside shell config dir
            shell_cfg = pathlib.Path(tmp) / "lme-shell"
            shell_cfg.mkdir()
            liquid = shell_cfg / "liquid-blur.kdl"
            os.symlink(pathlib.Path(tmp) / "outside-blur.kdl", liquid)
            with self.assertRaises((ValueError, RuntimeError)):
                deploy_niri.plan(cfg, REPO_ROOT, shell_cfg, "/usr/local/bin/lme-shell", (26, 4))
            liquid.unlink()

            # Symlink loop on optional=true include must not crash graph()
            loop_a = niri_dir / "loop_a.kdl"
            loop_b = niri_dir / "loop_b.kdl"
            os.symlink(loop_b, loop_a)
            os.symlink(loop_a, loop_b)
            cfg.write_text('include optional=true "loop_a.kdl"\n', encoding="utf-8")
            docs = deploy_niri_tree.graph(cfg)
            self.assertIn(cfg.resolve(), docs)


class TestLaneBQmlFixes(unittest.TestCase):
    def test_q01_liquid_combobox_root_fix_and_call_sites_migrated(self):
        combo_src = _read("qml/components/LiquidComboBox.qml")
        self.assertIn("property int boundIndex:", combo_src)
        self.assertIn('property: "currentIndex"', combo_src)
        self.assertIn("Binding.RestoreNone", combo_src)
        self.assertIn("onModelChanged:", combo_src)
        self.assertIn("onActivated:", combo_src)

        font_src = _read("qml/components/FontPicker.qml")
        self.assertIn("Qt.binding(() => root.showAllVariants)", font_src)

        # No non-Qt.binding LiquidComboBox outside AudioChoice.qml may retain a raw declarative currentIndex:
        leftover = []
        for p in sorted((REPO_ROOT / "qml").rglob("*.qml")):
            rel = str(p.relative_to(REPO_ROOT))
            if rel == "qml/panels/AudioChoice.qml":
                continue
            text = p.read_text(encoding="utf-8")
            for m in re.finditer(r"\bLiquidComboBox\s*\{", text):
                depth = 1
                pos = m.end()
                while pos < len(text) and depth > 0:
                    if text[pos] == "{":
                        depth += 1
                    elif text[pos] == "}":
                        depth -= 1
                    pos += 1
                block = text[m.start():pos]
                if "Qt.binding(" in block:
                    continue
                # Check top-level (depth 1) currentIndex:
                d = 0
                for idx, ch in enumerate(block):
                    if ch == "{":
                        d += 1
                    elif ch == "}":
                        d -= 1
                    elif d == 1 and block.startswith("currentIndex:", idx):
                        leftover.append(rel)
                        break
        self.assertEqual(leftover, [], f"Unmigrated LiquidComboBox currentIndex bindings: {leftover}")

    def test_q02_notifications_closed_guards_against_stale_watcher(self):
        src = _read("qml/services/Notifications.qml")
        self.assertIn("root.closed(watcher, reason)", src)
        self.assertIn("live[id] !== target", src)

    def test_q03_lock_art_quantizer_handles_image_error(self):
        src = _read("qml/features/lock/LockArtQuantizer.qml")
        self.assertIn("isImageError(loadingUrl)", src)
        self.assertIn("root.hasSample = false", src)

    def test_p2_lock_context_and_equalizer_state(self):
        lock_src = _read("qml/services/LockContext.qml")
        self.assertIn("passwordClearTimer.stop()", lock_src)
        eq_src = _read("qml/services/EqualizerState.qml")
        self.assertIn("committed = Object.assign({}, savedEqData, {pending: false})", eq_src)


if __name__ == "__main__":
    unittest.main()
