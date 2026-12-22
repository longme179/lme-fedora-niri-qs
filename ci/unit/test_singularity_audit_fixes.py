"""Red-before-Green regression tests for the 18 verified bugs on 3436911 (B01-B18)."""
import importlib.util
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
for _p in (REPO_ROOT / "scripts", REPO_ROOT / "ci"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))


def _read(rel: str) -> str:
    return (REPO_ROOT / rel).read_text(encoding="utf-8")


def _load(name: str, rel: str):
    spec = importlib.util.spec_from_file_location(name, REPO_ROOT / rel)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    return mod


def _extract_block(src: str, pattern: str) -> str:
    m = re.search(pattern, src)
    assert m, f"Pattern not found: {pattern}"
    depth = 1
    pos = m.end()
    while pos < len(src) and depth > 0:
        if src[pos] == "{":
            depth += 1
        elif src[pos] == "}":
            depth -= 1
        pos += 1
    return src[m.end():pos - 1]


class TestB01ToB05AndPythonBugs(unittest.TestCase):
    def test_b01_no_hardcoded_home_path_in_audit_test(self):
        src = _read("ci/unit/test_adversarial_audit_fixes.py")
        self.assertNotRegex(src, r"/home/[a-zA-Z0-9._-]+")

    def test_b02_wg_show_all_dump_never_leaks_preshared_key(self):
        vpn_control = _load("vpn_control_b02", "scripts/vpn_control.py")
        secret_psk = "SUPERSECRET_PSK_BASE64_VALUE_1234567890="
        secret_priv = "SUPERSECRET_PRIV_BASE64_VALUE_0987654321="
        # 5-column interface row + 9-column peer row (exact `wg show all dump` format)
        all_dump = (
            f"wg0\t{secret_priv}\tPUBKEY_IFACE_123456\t51820\toff\n"
            f"wg0\tPUBKEY_PEER_ABCDEF123456\t{secret_psk}\t198.51.100.10:51820\t0.0.0.0/0\t1700000000\t1234\t5678\t25\n"
        )
        parsed = vpn_control.parse_wg_dump(all_dump, iface="")
        serialized = json.dumps(parsed)
        self.assertNotIn(secret_psk, serialized, "WireGuard preshared-key leaked in wg-stats JSON!")
        self.assertNotIn(secret_priv, serialized, "WireGuard private-key leaked in wg-stats JSON!")
        self.assertEqual(parsed["listenPort"], 51820)
        self.assertEqual(len(parsed["peers"]), 1)
        self.assertEqual(parsed["peers"][0]["endpoint"], "198.51.100.10:51820")
        self.assertEqual(parsed["peers"][0]["rxBytes"], 1234)
        self.assertEqual(parsed["peers"][0]["txBytes"], 5678)

    def test_b03_ovpn_sanitizer_blocks_double_dash_prefixed_directives(self):
        vpn_presets = _load("vpn_presets_b03", "scripts/vpn_presets.py")
        malicious = (
            "client\n"
            "dev tun\n"
            "remote 203.0.113.5 1194\n"
            "--script-security 2\n"
            "--up /bin/sh\n"
            "--plugin /tmp/evil.so\n"
            "--redirect-gateway def1\n"
            "--http-proxy 198.51.100.1 8080\n"
            "<ca>\n-----BEGIN CERTIFICATE-----\nAAAA\n-----END CERTIFICATE-----\n</ca>\n"
        )
        cleaned = vpn_presets.sanitize_ovpn_text(malicious)
        for bad in ("script-security", "/bin/sh", "evil.so", "redirect-gateway", "http-proxy"):
            self.assertNotIn(bad, cleaned)

    def test_b04_b05_multi_tunnel_fail_closed_preserves_downed_slot_and_state_key(self):
        vpn_control = _load("vpn_control_b04", "scripts/vpn_control.py")
        # B05: _default_state() must retain appSplitDownSlots across _write_state/_read_state
        with tempfile.TemporaryDirectory() as tmp:
            state_path = pathlib.Path(tmp) / "state.json"
            settings_path = pathlib.Path(tmp) / "settings.json"
            initial_state = {
                "appSplitMode": "inclusive",
                "appSplitIface": "wg_us",
                "appSplitUid": 1000,
                "appSplitFailClosed": True,
                "appSplitBlockIpv6": True,
                "appSplitSlots": [
                    {"key": "us", "iface": "wg_us", "dns": "1.1.1.1", "fwmark": 0x51830, "prio": 5210, "table": 51830},
                    {"key": "jp", "iface": "wg_jp", "dns": "9.9.9.9", "fwmark": 0x51831, "prio": 5211, "table": 51831},
                ],
                "appSplitDownSlots": [],
            }
            state_path.write_text(json.dumps(initial_state), encoding="utf-8")
            settings_path.write_text(json.dumps({
                "vpnSplitMode": "inclusive",
                "vpnSplitFailClosed": True,
                "vpnCountryPresets": [
                    {"id": "us", "countryCode": "us", "profileUuid": "uuid-us", "dns": "1.1.1.1"},
                    {"id": "jp", "countryCode": "jp", "profileUuid": "uuid-jp", "dns": "9.9.9.9"},
                ],
                "vpnAppRoutes": {
                    "app1.desktop": {"enabled": True, "country": "us"},
                    "app2.desktop": {"enabled": True, "country": "jp"},
                },
            }), encoding="utf-8")

            with mock.patch.object(vpn_control, "STATE_PATH", state_path), \
                 mock.patch.object(vpn_control, "_require_root"), \
                 mock.patch.object(vpn_control.shutil, "which", side_effect=lambda cmd: f"/usr/sbin/{cmd}"), \
                 mock.patch.object(vpn_control, "_run", return_value=subprocess.CompletedProcess([], 0, stdout="", stderr="")), \
                 mock.patch.object(vpn_control, "_ensure_slice_cgroups"), \
                 mock.patch.object(vpn_control, "_apply_nft") as nft_mock, \
                 mock.patch.object(vpn_control, "_table_exists", return_value=True), \
                 mock.patch.object(vpn_control, "_query_live_nm_vpns_and_devs",
                                   return_value=([{"uuid": "uuid-jp", "name": "JP", "kind": "wireguard", "interface": "wg_jp", "activeIp4": ["10.0.1.2/32"], "activeDns": ["9.9.9.9"]}], {"wg_jp": ["10.0.1.2/32"]})):
                # Step 1: wg_us drops; B05 requires appSplitDownSlots to survive _read_state()
                vpn_control._iface_down("wg_us", dry_run=False)
                st = vpn_control._read_state(state_path)
                self.assertIn("us", st.get("appSplitDownSlots", []), "_read_state() dropped appSplitDownSlots!")

                # Step 2: NM dispatcher runs reconcile while jp is still up and us is down
                rec = vpn_control._reconcile(1000, settings_path=str(settings_path), dry_run=False)
                self.assertEqual(rec["action"], "applied")
                # B04: nft ruleset must STILL include the downed `us` slice so `us` apps cannot leak to clearnet
                nft_text = nft_mock.call_args[0][0]
                self.assertIn("app-lme_vpn_c_us.slice", nft_text, "Downed fail-closed slot 'us' was dropped from nftables!")
                self.assertIn("app-lme_vpn_c_jp.slice", nft_text)
                st_after = vpn_control._read_state(state_path)
                self.assertIn("us", st_after.get("appSplitDownSlots", []))

    def test_b16_deploy_niri_handles_symlinked_niri_config_dir(self):
        deploy_niri = _load("deploy_niri_b16", "scripts/deploy_niri.py")
        deploy_tree = _load("deploy_tree_b16", "scripts/deploy_niri_tree.py")
        with tempfile.TemporaryDirectory() as tmp:
            real_dir = pathlib.Path(tmp) / "dotfiles/niri"
            real_dir.mkdir(parents=True)
            (real_dir / "config.kdl").write_text("binds { Mod+T { spawn \"kitty\"; } }\n", encoding="utf-8")
            link_dir = pathlib.Path(tmp) / "config/niri"
            link_dir.parent.mkdir(parents=True)
            os.symlink(real_dir, link_dir)

            root_cfg = link_dir / "config.kdl"
            changes, _notes = deploy_niri.plan(root_cfg, REPO_ROOT, pathlib.Path(tmp) / "lme-shell", "/usr/local/bin/lme-shell", (26, 4))
            # Every key in `changes` must be resolved so validate() finds managed fragment by path.resolve()
            managed_resolved = (root_cfg.parent / "lme-shell-deploy.kdl").resolve()
            self.assertIn(managed_resolved, changes, "Managed fragment key in changes is not resolved for symlinked ~/.config/niri")
            self.assertEqual(len(changes), 2)
            # Invoke deploy_tree.validate() to prove staged validation resolves managed fragment without FileNotFoundError
            with mock.patch.object(deploy_tree.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, stdout="", stderr="")) as run_mock:
                deploy_tree.validate(root_cfg, changes, binary="niri")
                run_mock.assert_called_once()


if __name__ == "__main__":
    unittest.main()
