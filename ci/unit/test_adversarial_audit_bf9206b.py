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
        vpn_state_src = (REPO_ROOT / "qml/services/VpnState.qml").read_text(encoding="utf-8")
        self.assertIn('"import-file"', vpn_state_src)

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
            hist.db.close()
        cb_qml = (REPO_ROOT / "qml/services/ClipboardState.qml").read_text(encoding="utf-8")
        self.assertIn("Component.onDestruction", cb_qml)
        self.assertIn("pendingUndoBatches", cb_qml)

    def test_sec05_local_ops_launch_rejects_leading_dash(self):
        local_ops = _load("lo_sec05", "scripts/local_ops.py")
        for bad in ("-v", "--help", "  --exec=foo"):
            with self.assertRaises(ValueError):
                local_ops.dispatch("launch", {"id": bad})


class TestStateMachinesPerfVisualsAndCI(unittest.TestCase):
    def test_stm01_vpn_state_queues_trailing_refresh(self):
        src = (REPO_ROOT / "qml/services/VpnState.qml").read_text(encoding="utf-8")
        self.assertIn("property bool refreshQueued: false", src)
        self.assertIn("property var queuedRefreshCallbacks: []", src)
        self.assertIn("if (refreshing) {\n            refreshQueued = true;", src)
        self.assertIn("if (refreshQueued) {", src)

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
                this.out = {
                    stillPendingAfterOld: !!afterOld.pending.toggle,
                    clearedAfterNew: !afterNew.pending.toggle,
                    clearedCompat: !afterCompat.pending.compat
                };
            `, ctx);
            console.log(JSON.stringify(ctx.out));
        """)
        self.assertTrue(res["stillPendingAfterOld"], "Settling older serial must not clear newer in-flight action")
        self.assertTrue(res["clearedAfterNew"])
        self.assertTrue(res["clearedCompat"])
        shell_state = (REPO_ROOT / "qml/services/ShellState.qml").read_text(encoding="utf-8")
        self.assertIn("Pending.settled(pendingState, action, serial)", shell_state)

    def test_stm03_04_05_06_07_state_machine_guards(self):
        cb = (REPO_ROOT / "qml/services/ClipboardState.qml").read_text(encoding="utf-8")
        self.assertIn("stoppingWatcher = false;", cb)
        self.assertIn('activeWatcherKind = "";', cb)
        self.assertIn("Qt.callLater(root.syncWatchers)", cb)

        plat = (REPO_ROOT / "qml/services/PlatformState.qml").read_text(encoding="utf-8")
        self.assertIn("if (recordProcess.stopRequested)", plat)

        media = (REPO_ROOT / "qml/services/MediaOpsState.qml").read_text(encoding="utf-8")
        self.assertNotIn("StorageState.publishValues(", media)
        self.assertIn("StorageState.refresh()", media)

        bt = (REPO_ROOT / "qml/services/BluetoothState.qml").read_text(encoding="utf-8")
        self.assertIn("property bool toggleInFlight: false", bt)
        self.assertIn("if (toggleInFlight) return done(false,", bt)

        notif = (REPO_ROOT / "qml/services/Notifications.qml").read_text(encoding="utf-8")
        self.assertIn('if (!ShellState.run("notificationSave"', notif)
        self.assertIn("function trimHistory(list)", notif)
        # PRF-05: schedulePersist must NOT serialize full projection synchronously
        sched_start = notif.index("function schedulePersist()")
        sched_end = notif.index("onEnabledChanged:", sched_start)
        self.assertNotIn("persistedProjection()", notif[sched_start:sched_end])

    def test_prf01_02_04_perf_fixes(self):
        page_host = (REPO_ROOT / "qml/components/PageHost.qml").read_text(encoding="utf-8")
        self.assertNotIn("prewarmQueue.shift(", page_host)
        self.assertNotIn("prewarmQueue.unshift(", page_host)
        self.assertIn("root.prewarmQueue = root.prewarmQueue.slice(1)", page_host)
        self.assertIn("root.prewarmQueue = [page.pageKey].concat(root.prewarmQueue)", page_host)

        island = (REPO_ROOT / "qml/panels/ActivityIsland.qml").read_text(encoding="utf-8")
        self.assertIn("else if (root.shown && root.status === Loader.Ready)", island)

        analyze = _load("an_prf04", "scripts/perf/analyze.py")
        with tempfile.TemporaryDirectory() as tmp:
            log = pathlib.Path(tmp) / "sampler.jsonl"
            # Put QQmlThread BEFORE tid==pid to prove tid==pid wins regardless of dict order,
            # and verify proc_ms captures exited worker CPU missing from live threads.
            records = [
                {"t": 1000, "kind": "threads", "procs": {"shell": {
                    "pid": 500,
                    "threads": {"501": ["QQmlThread", "S", 10, 5, "poll"], "500": ["main", "S", 100, 20, "poll"]},
                    "proc": {"proc_ms": 200, "child_ms": 0, "voluntary": 10},
                }}},
                {"t": 2000, "kind": "threads", "procs": {"shell": {
                    "pid": 500,
                    "threads": {"501": ["QQmlThread", "S", 90, 5, "poll"], "500": ["main", "S", 130, 25, "poll"]},
                    "proc": {"proc_ms": 450, "child_ms": 0, "voluntary": 25},
                }}},
            ]
            log.write_text("\n".join(json.dumps(r) for r in records) + "\n", encoding="utf-8")
            summary = analyze.cpu_summary(log, since_ms=0)
            shell_cpu = summary["processes"]["shell"]
            self.assertEqual(shell_cpu["gui_thread_ms"], 35, "GUI thread must match tid==pid (35ms), not QQmlThread (80ms)")
            self.assertEqual(shell_cpu["cpu_core_ms"], 250, "Total CPU must use proc_ms delta (250ms) including exited workers")

    def test_gui01_to_08_visual_contracts(self):
        for rel in (
            "qml/panels/Overview.qml",
            "qml/settings/TopBarPage.qml",
            "qml/panels/NetworkConnectionsPopup.qml",
            "qml/panels/WifiWidget.qml",
        ):
            src = (REPO_ROOT / rel).read_text(encoding="utf-8")
            self.assertIn("Theme.alpha(Theme.solid(Theme.panel), 0.94)", src, rel)
        self.assertIn("opaqueGlass: true", (REPO_ROOT / "qml/components/ColorPicker.qml").read_text(encoding="utf-8"))
        self.assertIn("opaqueGlass: true", (REPO_ROOT / "qml/settings/SettingsApplication.qml").read_text(encoding="utf-8"))

        for rel in (
            "qml/panels/NotificationToasts.qml",
            "qml/panels/UndoToast.qml",
            "qml/components/OSDWindow.qml",
            "qml/components/StatusWindow.qml",
            "qml/settings/SettingsApplication.qml",
            "qml/panels/DesktopCanvas.qml",
        ):
            src = (REPO_ROOT / rel).read_text(encoding="utf-8")
            self.assertIn("(ShellState.liquidBlurEnabled || ShellState.popupBlurEnabled)", src, rel)
        for rel in ("config/niri/lme-shell.kdl", "scripts/liquid_glass.py"):
            src = (REPO_ROOT / rel).read_text(encoding="utf-8")
            self.assertIn("desktop-edit", src, rel)
            self.assertIn("undo", src, rel)

        for rel in (
            "qml/panels/NotificationCenter.qml",
            "qml/panels/Launcher.qml",
            "qml/panels/PowerMenu.qml",
            "qml/settings/SettingsView.qml",
        ):
            src = (REPO_ROOT / rel).read_text(encoding="utf-8")
            self.assertIn("property bool suppressVisual: false", src, rel)
            self.assertIn("suppressVisual: root.suppressVisual", src, rel)

        shell_state = (REPO_ROOT / "qml/services/ShellState.qml").read_text(encoding="utf-8")
        self.assertIn("readonly property var activePanelScreen:", shell_state)
        self.assertNotIn("Quickshell.screens.includes(", shell_state)
        for rel in (
            "shell.qml",
            "qml/auth/AuthenticationAgent.qml",
            "qml/panels/NotificationToasts.qml",
            "qml/panels/UndoToast.qml",
            "qml/components/StatusWindow.qml",
            "qml/bar/ActivityButton.qml",
        ):
            self.assertIn("ShellState.activePanelScreen", (REPO_ROOT / rel).read_text(encoding="utf-8"), rel)

        dc = (REPO_ROOT / "qml/panels/DesktopCanvas.qml").read_text(encoding="utf-8")
        self.assertIn("Theme.barBottom ? Theme.panelTopMargin", dc)

        for rel in ("qml/panels/UndoToast.qml", "qml/components/StatusWindow.qml", "qml/panels/NotificationToasts.qml"):
            src = (REPO_ROOT / rel).read_text(encoding="utf-8")
            self.assertNotIn("flightPad * 2 : 0", src, rel)
            self.assertNotIn("bottomPad : 0", src, rel)

        theme = (REPO_ROOT / "qml/theme/Theme.qml").read_text(encoding="utf-8")
        self.assertIn('colorFor("onPrimary", readableOn(accent))', theme)
        self.assertIn("fieldText:glassInk", theme)
        el = (REPO_ROOT / "qml/settings/ElementsPage.qml").read_text(encoding="utf-8")
        self.assertNotIn("#ffd166", el)
        self.assertNotIn("#f5c249", el)

        self.assertIn("tile.visualFocus ? 2 : 1", (REPO_ROOT / "qml/panels/ControlDashboard.qml").read_text(encoding="utf-8"))
        self.assertIn("rowBtn.visualFocus ? 2", (REPO_ROOT / "qml/panels/ClipboardPanel.qml").read_text(encoding="utf-8"))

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
