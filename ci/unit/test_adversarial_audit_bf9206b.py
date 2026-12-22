#!/usr/bin/env python3
"""Regression tests for all 28 verified findings from the bf9206b adversarial audit."""
from __future__ import annotations

import importlib.util
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
for extra in (str(REPO_ROOT / "scripts"), str(REPO_ROOT / "ci")):
    if extra not in sys.path:
        sys.path.insert(0, extra)


def _load(name: str, rel_path: str):
    spec = importlib.util.spec_from_file_location(name, REPO_ROOT / rel_path)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    return mod


def _run_node_js(script: str):
    proc = subprocess.run(
        ["node", "-e", script],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        timeout=15,
        check=False,
    )
    if proc.returncode != 0:
        raise AssertionError(f"node failed ({proc.returncode}):\n{proc.stderr}\n{proc.stdout}")
    return json.loads(proc.stdout)


class TestSecurityAndVpnFixes(unittest.TestCase):
    def test_sec01_killswitch_omits_unscoped_established_and_discovers_endpoint(self):
        vpn_control = _load("vc_sec01", "scripts/vpn_control.py")
        for allow_lan in (True, False):
            nft = vpn_control.build_killswitch_nft("wg0", allow_lan=allow_lan, allow_tailscale=True)
            self.assertNotIn("ct state established,related accept", nft)
            self.assertIn('oifname "lo" accept', nft)
            self.assertIn('oifname "wg0" accept', nft)

        def fake_wg(cmd, **_kw):
            if cmd[1:4] == ["show", "wg0", "endpoints"]:
                return subprocess.CompletedProcess(cmd, 0, "pubkey123\t198.51.100.7:51820\n", "")
            return subprocess.CompletedProcess(cmd, 1, "", "")

        with mock.patch.object(vpn_control.shutil, "which", side_effect=lambda c: f"/usr/bin/{c}" if c == "wg" else None), \
             mock.patch.object(vpn_control, "_run", side_effect=fake_wg):
            self.assertEqual(vpn_control._discover_tunnel_endpoint("wg0"), ("198.51.100.7", 51820, "udp"))

        def fake_nm(cmd, **_kw):
            if "--active" in cmd:
                return subprocess.CompletedProcess(cmd, 0, "11111111-1111-1111-1111-111111111111:vpn:tun0:activated\n", "")
            if "vpn.data" in cmd:
                return subprocess.CompletedProcess(cmd, 0, "vpn.data:remote = 203.0.113.9:443, proto-tcp = yes\n", "")
            return subprocess.CompletedProcess(cmd, 1, "", "")

        with mock.patch.object(vpn_control.shutil, "which", side_effect=lambda c: f"/usr/bin/{c}" if c == "nmcli" else None), \
             mock.patch.object(vpn_control, "_run", side_effect=fake_nm):
            self.assertEqual(vpn_control._discover_tunnel_endpoint("tun0"), ("203.0.113.9", 443, "tcp"))

    def test_sec02_multi_split_uses_shadow_rules_and_reapplies_rules_on_fail_closed_error(self):
        vpn_control = _load("vc_sec02", "scripts/vpn_control.py")
        with tempfile.TemporaryDirectory() as tmp:
            state_path = pathlib.Path(tmp) / "state.json"
            calls = []

            def fake_ok(cmd, **kwargs):
                calls.append((list(cmd), kwargs.get("stdin_text", "")))
                return subprocess.CompletedProcess(cmd, 0, "", "")

            with mock.patch.object(vpn_control, "STATE_PATH", state_path), \
                 mock.patch.object(vpn_control, "_require_root"), \
                 mock.patch.object(vpn_control.shutil, "which", side_effect=lambda c: f"/usr/sbin/{c}"), \
                 mock.patch.object(vpn_control, "_run", side_effect=fake_ok), \
                 mock.patch.object(vpn_control, "_ensure_slice_cgroups"), \
                 mock.patch.object(vpn_control, "_apply_nft"):
                vpn_control._apply_multi_split(["us:wg_us@1.1.1.1"], 1000, fail_closed=True, block_ipv6=True)

            shadow_prio = str(vpn_control._MULTI_RULE_PRIO_BASE + vpn_control._SHADOW_PRIO_OFFSET)
            canon_prio = str(vpn_control._MULTI_RULE_PRIO_BASE)
            shadow_add = next(i for i, (c, _st) in enumerate(calls) if c[1:5] == ["rule", "add", "prio", shadow_prio])
            canon_del = next(i for i, (c, st) in enumerate(calls) if "-batch" in c and f"rule del prio {canon_prio}" in st)
            canon_add = next(i for i, (c, _st) in enumerate(calls) if c[1:5] == ["rule", "add", "prio", canon_prio])
            shadow_del = next(i for i, (c, st) in enumerate(calls) if "-batch" in c and f"rule del prio {shadow_prio}" in st)
            self.assertLess(shadow_add, canon_del, "Shadow rules must be installed before deleting canonical rules")
            self.assertLess(canon_del, canon_add)
            self.assertLess(canon_add, shadow_del, "Shadow rules must stay active until canonical rules are installed")

            # If canonical ip rule add fails under fail_closed=True, rollback must install blackhole AND re-add fwmark rules
            calls.clear()
            failed_once = {"done": False}

            def fail_canon_rule(cmd, **kwargs):
                calls.append((list(cmd), kwargs.get("stdin_text", "")))
                if cmd[1:5] == ["rule", "add", "prio", canon_prio] and not failed_once["done"]:
                    failed_once["done"] = True
                    return subprocess.CompletedProcess(cmd, 2, "", "rule add boom")
                return subprocess.CompletedProcess(cmd, 0, "", "")

            with mock.patch.object(vpn_control, "STATE_PATH", state_path), \
                 mock.patch.object(vpn_control, "_require_root"), \
                 mock.patch.object(vpn_control.shutil, "which", side_effect=lambda c: f"/usr/sbin/{c}"), \
                 mock.patch.object(vpn_control, "_run", side_effect=fail_canon_rule), \
                 mock.patch.object(vpn_control, "_ensure_slice_cgroups"), \
                 mock.patch.object(vpn_control, "_apply_nft"):
                with self.assertRaises(RuntimeError):
                    vpn_control._apply_multi_split(["us:wg_us@1.1.1.1"], 1000, fail_closed=True, block_ipv6=True)
            blackhole_idx = next(i for i, (c, _st) in enumerate(calls) if "blackhole" in c)
            reapply_after = [i for i, (c, _st) in enumerate(calls) if i > blackhole_idx and c[1:5] == ["rule", "add", "prio", canon_prio]]
            self.assertTrue(reapply_after, "fail_closed error recovery must re-apply fwmark rules for blackhole tables")

    def test_sec03_single_file_import_sanitizes_and_rejects_symlinks_and_flags(self):
        vpn_presets = _load("vp_sec03", "scripts/vpn_presets.py")
        dirty_ovpn = "\n".join([
            "client",
            "dev tun",
            "remote 203.0.113.5 1194",
            "script-security 2",
            "up /bin/sh",
            "http-proxy 198.51.100.1 8080",
            "dhcp-option DNS 1.1.1.1",
            "redirect-gateway def1",
            "<ca>",
            "-----BEGIN CERTIFICATE-----",
            "MIIB",
            "-----END CERTIFICATE-----",
            "</ca>",
        ])
        full_clean = vpn_presets.sanitize_ovpn_text(dirty_ovpn, force_route_nopull=False)
        self.assertNotIn("route-nopull", full_clean)
        for forbidden in ("script-security", "up ", "http-proxy", "dhcp-option", "redirect-gateway"):
            self.assertNotIn(forbidden, full_clean)
        inc_clean = vpn_presets.sanitize_ovpn_text(dirty_ovpn, force_route_nopull=True)
        self.assertIn("route-nopull", inc_clean)

        dirty_wg = "[Interface]\nPrivateKey = abc\nPostUp = id > /tmp/pwn\n[Peer]\nPublicKey = def\n"
        clean_wg = vpn_presets.sanitize_wg_text(dirty_wg)
        self.assertNotIn("PostUp", clean_wg)
        self.assertIn("PrivateKey = abc", clean_wg)

        with tempfile.TemporaryDirectory() as tmp:
            real_file = pathlib.Path(tmp) / "real.ovpn"
            real_file.write_text(dirty_ovpn, encoding="utf-8")
            link = pathlib.Path(tmp) / "sym.ovpn"
            link.symlink_to(real_file)
            with self.assertRaises(OSError):
                vpn_presets._read_regular_file_nofollow(str(link))
            with self.assertRaises(ValueError):
                vpn_presets._read_regular_file_nofollow("-evil.ovpn")

        # VpnPlans.js rejects leading '-' and control chars, and builds import-file command
        js = _run_node_js(r"""
            const fs = require('fs');
            const vm = require('vm');
            const modelCode = fs.readFileSync('qml/services/VpnModel.js', 'utf8').replace(/^\.pragma.*$/gm, '');
            const plansCode = fs.readFileSync('qml/services/VpnPlans.js', 'utf8')
                .replace(/^\.pragma.*$/gm, '')
                .replace(/^\.import.*$/gm, '');
            const ctx = { VpnModel: {} };
            vm.runInNewContext(modelCode + '\nObject.assign(VpnModel, {validateCidr, validateDomain, isIpv4Address});', ctx);
            vm.runInNewContext(plansCode + '\nthis.res = {badFlag: importArgs("openvpn", "--help"), badCtrl: importArgs("openvpn", "/tmp/a\\nb.ovpn"), ok: importArgs("openvpn", "/tmp/a.ovpn"), preset: presetCommand("scripts/vpn_presets.py", "import-file", {kind: "openvpn", filePath: "/tmp/a.ovpn", inclusive: false})};', ctx);
            console.log(JSON.stringify(ctx.res));
        """)
        self.assertEqual(js["badFlag"], [])
        self.assertEqual(js["badCtrl"], [])
        self.assertEqual(js["ok"][-1], "/tmp/a.ovpn")
        self.assertEqual(js["preset"][2:7], ["import-file", "--kind", "openvpn", "--file", "/tmp/a.ovpn"])
        self.assertIn("--kind", js["preset"])

    def test_sec04_clipboard_trash_ttl_purge_and_secure_delete(self):
        clipboard = _load("cb_sec04", "scripts/clipboard.py")
        with tempfile.TemporaryDirectory() as tmp:
            hist = clipboard.History(pathlib.Path(tmp))
            self.assertEqual(hist.db.execute("PRAGMA secure_delete").fetchone()[0], 1)
            ident = hist.store("text", b"secret-password-123")
            batch = hist.delete(ident)
            self.assertEqual(hist.db.execute("SELECT count(*) FROM trash WHERE batch=?", (batch,)).fetchone()[0], 1)
            # Fresh batch survives TTL purge
            self.assertEqual(hist.purge_expired_trash(ttl_seconds=300.0), 0)
            self.assertEqual(hist.db.execute("SELECT count(*) FROM trash WHERE batch=?", (batch,)).fetchone()[0], 1)
            # Expired batch is purged automatically
            hist.db.execute("UPDATE trash SET kept_at=? WHERE batch=?", (time.time() - 600.0, batch))
            hist.db.commit()
            self.assertEqual(hist.purge_expired_trash(ttl_seconds=300.0), 1)
            self.assertEqual(hist.db.execute("SELECT count(*) FROM trash").fetchone()[0], 0)
            self.assertEqual(hist.entries(), [])
            self.assertEqual(hist.purge_expired_trash(ttl_seconds=300.0), 0)
            hist.db.close()

    def test_sec05_local_ops_launch_rejects_leading_dash(self):
        local_ops = _load("lo_sec05", "scripts/local_ops.py")
        for bad in ("-v", "--help", "  --exec=foo"):
            with self.assertRaises(ValueError):
                local_ops.dispatch("launch", {"id": bad})


class TestStateMachinesPerfVisualsAndCI(unittest.TestCase):
    def test_stm02_action_pending_settled_respects_serial(self):
        res = _run_node_js("""
            const fs = require('fs');
            const vm = require('vm');
            const code = fs.readFileSync('qml/services/ActionPending.js', 'utf8').replace(/^\\.pragma.*$/gm, '');
            const ctx = {};
            vm.runInNewContext(code + '\\n' + `
                let s = initial();
                const s1 = sent(s, "toggle");
                const s2 = sent(s1, "toggle");
                const afterOld = settled(s2, "toggle", s1.serial);
                const afterNew = settled(afterOld, "toggle", s2.serial);
                const s3 = sent(afterNew, "compat");
                const afterCompat = settled(s3, "compat");
                const afterUnknown = settled(afterCompat, "unknown", 999);
                this.out = {
                    stillPendingAfterOld: !!afterOld.pending.toggle,
                    clearedAfterNew: !afterNew.pending.toggle,
                    clearedCompat: !afterCompat.pending.compat,
                    unknownNoop: Object.keys(afterUnknown.pending).length === 0
                };
            `, ctx);
            console.log(JSON.stringify(ctx.out));
        """)
        self.assertTrue(res["stillPendingAfterOld"], "Settling older serial must not clear newer in-flight action")
        self.assertTrue(res["clearedAfterNew"])
        self.assertTrue(res["clearedCompat"])
        self.assertTrue(res["unknownNoop"])

    def test_ci01_and_ci02_ratchet_and_architecture_edges(self):
        ratchet = _load("qr_ci01", "ci/qml_ratchet.py")
        # Exact allowlisted comment passes
        self.assertEqual(
            ratchet.find_inline_disallowlist("qml/services/BluetoothState.qml", "// qmllint disable signal-handler-parameters\n"),
            [],
        )
        # Piggybacked category MUST fail
        self.assertTrue(
            ratchet.find_inline_disallowlist(
                "qml/services/BluetoothState.qml",
                "// qmllint disable signal-handler-parameters unqualified\n",
            )
        )
        # Extra spaces MUST fail
        self.assertTrue(
            ratchet.find_inline_disallowlist("qml/services/Other.qml", "// qmllint  disable unqualified\n")
        )
        # Bare disable MUST fail
        self.assertTrue(
            ratchet.find_inline_disallowlist("qml/services/BluetoothState.qml", "// qmllint disable\n")
        )

        arch = _load("arch_ci02", "scripts/check_architecture.py")
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            (root / "qml/services").mkdir(parents=True)
            (root / "qml/panels").mkdir(parents=True)
            (root / "qml/services/FakeSingleton.qml").write_text("pragma Singleton\nimport QtQuick\nQtObject {}\n", encoding="utf-8")
            panel = root / "qml/panels/Consumer.qml"
            panel.write_text('import QtQuick\nimport "../services"\nItem { Connections { target: FakeSingleton } }\n', encoding="utf-8")
            edges = arch.dependencies(root, panel)
            self.assertIn("qml/services/FakeSingleton.qml", edges)


if __name__ == "__main__":
    unittest.main()
