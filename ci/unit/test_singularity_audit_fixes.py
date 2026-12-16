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
for _p in (REPO_ROOT / "scripts", REPO_ROOT / "ci", REPO_ROOT / "scripts/perf"):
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

    def test_b09_sampler_uses_untriggered_stop_event_not_busy_spin(self):
        sampler_mod = _load("sampler_b09", "scripts/perf/sampler.py")
        with tempfile.TemporaryDirectory() as tmp:
            args = type("Args", (), {
                "pid": os.getpid(), "out": pathlib.Path(tmp), "settings": None,
                "interval": 200, "niri_every": 100, "ping_ms": 200, "stall_ms": 150,
                "no_gpu": True, "no_niri": True,
            })()
            s = sampler_mod.Sampler(args)
            t0 = time.monotonic()
            # Calling wait(0.15) on the sampler's wait primitive while running must actually sleep ~0.15s
            self.assertTrue(hasattr(s, "stop_event"), "Sampler should use an unset stop_event for Event.wait()")
            self.assertFalse(s.stop_event.is_set())
            woke = s.stop_event.wait(0.12)
            elapsed = time.monotonic() - t0
            self.assertFalse(woke)
            self.assertGreaterEqual(elapsed, 0.09)
            s.stop()
            self.assertTrue(s.stop_event.is_set())
            s.write.handle.close()

    def test_b10_perf_run_wraps_focused_workspace_inside_try_in_finally(self):
        src = _read("scripts/perf/run.py")
        # Ensure focused_workspace() in finally is guarded so ProbeError cannot skip put_back()
        m = re.search(r"finally:[\s\S]{0,1200}put_back\(", src)
        self.assertIsNotNone(m)
        block = m.group(0)
        fw_idx = block.index("focused_workspace()")
        # There must be a try: before focused_workspace() inside finally:
        before_fw = block[:fw_idx]
        self.assertRegex(before_fw, r"try:\s*\n\s*workspace_after\s*=", "focused_workspace() in finally must be guarded by try/except")

    def test_b11_b17_perf_analyze_and_scenarios_s3_and_amdgpu_fixes(self):
        analyze = _load("analyze_b11", "scripts/perf/analyze.py")
        # B11a: skipped workspace check in S3 should not fail the rep
        s3_records = [{
            "scenario": "s3", "rep": 1, "load": 0,
            "steps": [{"panel": "control", "open_ms": 20, "close_ms": 20, "closed": True}],
            "stalls": [], "final_open": [],
            "workspace": {"skipped": "the focused workspace holds no window: leaving it would remove it"},
        }]
        res = analyze.summarize_s3(s3_records)
        self.assertEqual(res["failures"], 0, f"Skipped workspace check must not fail S3 rep: {res}")

        # B11b: scenarios.py updates rec["restored"] when retry succeeds
        scen_src = _read("scripts/perf/scenarios.py")
        retry_block = _extract_block(scen_src.replace("if not rec[\"restored\"]:", "if not rec[\"restored\"]: {"), r"if not rec\[\"restored\"\]: \{")
        self.assertIn('rec["restored"] =', retry_block[:400])

        # B17a: close_frame_ms in S3 markdown table must be formatted via fmt(...)
        analyze_src = _read("scripts/perf/analyze.py")
        self.assertIn('fmt(panel["close_frame_ms"])', analyze_src)

        # B17b: amdgpu_busy_max must be populated even when nvidia is None (AMD-only host)
        with tempfile.TemporaryDirectory() as tmp:
            sp = pathlib.Path(tmp) / "sampler.jsonl"
            sp.write_text(json.dumps({"t": 1000, "kind": "gpu", "nvidia": None, "amdgpu": [["card0", 42, 15]]}) + "\n")
            sm = analyze.sampler_summary(sp, since_ms=0)
            self.assertEqual(sm["gpu"].get("amdgpu_busy_max"), 42)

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

    def test_b18_perf_probe_timeout_cap_is_seconds_not_milliseconds(self):
        probe_mod = _load("probe_b18", "scripts/perf/probe.py")
        src = _read("scripts/perf/probe.py")
        # Timeout passed to _ask/sh/subprocess.run must be <= 100s, not 100,000s
        if hasattr(probe_mod, "PROBE_TIMEOUT_S"):
            self.assertLessEqual(probe_mod.PROBE_TIMEOUT_S, 120.0)
        else:
            self.assertLessEqual(probe_mod.PROBE_MS, 120.0, "PROBE_MS (100000.0) passed directly as seconds to subprocess timeout!")
        self.assertNotIn("min(timeout, PROBE_MS)", src)


class TestB06ToB15QmlBugs(unittest.TestCase):
    def test_b06_equalizer_state_preserves_saved_bands_during_audio_control_updates(self):
        src = _read("qml/services/EqualizerState.qml")
        for fn in ("setBalance", "setFlag", "setDynamics", "resetAudio"):
            body = _extract_block(src, rf"function\s+{fn}\s*\([^)]*\)\s*\{{")
            self.assertNotIn("savedEqData = Object.assign({}, next)", body, f"{fn} overwrote savedEqData with staged pending bands")

    def test_b07_equalizer_state_cancels_in_flight_start_tone_on_stop(self):
        src = _read("qml/services/EqualizerState.qml")
        stop_body = _extract_block(src, r"function\s+toneStop\s*\([^)]*\)\s*\{")
        start_body = _extract_block(src, r"function\s+startTone\s*\([^)]*\)\s*\{")
        self.assertRegex(stop_body, r"toneSeq\+\+|\+\+toneSeq", "toneStop must bump cancellation sequence")
        self.assertIn("toneSeq", start_body, "startTone must check cancellation sequence before starting tone")

    def test_b08_lock_art_quantizer_fixes_url_check_binding_and_race(self):
        src = _read("qml/features/lock/LockArtQuantizer.qml")
        self.assertNotIn('root.artUrl !== ""', src, "QUrl !== '' is always true in QML; convert with String(root.artUrl)")
        self.assertIn("loadingUrl", src, "LockArtQuantizer must track loadingUrl to avoid drawing/unloading wrong image on rapid switch")
        self.assertIn("fallbackColor", src, "LockArtQuantizer should separate fallbackColor/sampledColor so dominant binding never breaks")

    def test_b12_icon_button_animates_morph_fill_on_unhover(self):
        src = _read("qml/components/IconButton.qml")
        # Behavior on stateFill must not be disabled when Theme.shapeMorph is true, so MorphShape fades smoothly instead of snapping alpha=0
        self.assertNotIn("Behavior on stateFill { enabled: !Theme.shapeMorph;", src)

    def test_b13_six_liquid_comboboxes_restore_current_index_binding_on_activated(self):
        vpn_panel = _read("qml/features/vpn/VpnPanel.qml")
        exit_combo = _extract_block(vpn_panel, r"id:\s*exitCombo[\s\S]{0,900}onActivated:\s*idx\s*=>\s*\{")
        self.assertIn("Qt.binding(", exit_combo)

        vpn_settings = _read("qml/features/vpn/VpnSettingsPage.qml")
        for marker in (r"root\.selectedProfileUuid", r"root\.ts\.exitNodeId"):
            m = re.search(marker + r"[\s\S]{0,500}onActivated:\s*idx\s*=>\s*\{", vpn_settings)
            self.assertIsNotNone(m)
            body = _extract_block(vpn_settings[m.start():], r"onActivated:\s*idx\s*=>\s*\{")
            self.assertIn("Qt.binding(", body, f"ComboBox for {marker} missing Qt.binding restoration")

        cc = _read("qml/panels/ControlCenter.qml")
        for marker in (r"Quick appearance profile", r"controlGridColumns", r"controlGridRows"):
            m = re.search(marker + r"[\s\S]{0,600}onActivated:", cc)
            self.assertIsNotNone(m, f"ComboBox {marker} not found")
            body = _extract_block(cc[m.start():], r"onActivated:\s*idx\s*=>\s*\{")
            self.assertIn("Qt.binding(", body, f"ControlCenter ComboBox ({marker}) missing Qt.binding")

    def test_b14_clipboard_panel_clears_preview_and_pending_activate_when_hidden(self):
        src = _read("qml/panels/ClipboardPanel.qml")
        m = re.search(r"onPresentedChanged:[\s\S]{0,300}", src)
        self.assertIsNotNone(m)
        chunk = m.group(0)
        self.assertIn("previewImage", chunk)
        self.assertIn("activateAfterSearch", chunk)

    def test_b15_audio_device_state_checks_deadline_before_dispatch(self):
        src = _read("qml/services/AudioDeviceState.qml")
        for fn in ("pactlArgv", "metadata"):
            body = _extract_block(src, rf"function\s+{fn}\s*\([^)]*\)\s*\{{")
            self.assertIn("deadline - Date.now() <= 0", body, f"{fn} missing expired-deadline guard before runner.dispatch")


if __name__ == "__main__":
    unittest.main()
