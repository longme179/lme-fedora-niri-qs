"""Red-before-Green regression tests for the adversarial audit on 733ef51 (1 P0, 11 P1, 15 P2)."""
import ast
import importlib.util
import json
import pathlib
import re
import subprocess
import sys
import tempfile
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


def _node_json(script: str):
    proc = subprocess.run(["node", "-e", script], capture_output=True, text=True, timeout=15, check=True)
    return json.loads(proc.stdout.strip())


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


class TestP0AndPythonFixes(unittest.TestCase):
    def test_p0_1_session_restore_passes_config_dir_path_not_preferences(self):
        session_restore = _load("session_restore_audit", "scripts/session_restore.py")
        prefs_store = _load("prefs_store_audit", "scripts/prefs_store.py")
        with tempfile.TemporaryDirectory() as tmp:
            cfg_dir = pathlib.Path(tmp) / "lme-shell"
            cfg_dir.mkdir()
            prefs = prefs_store.Preferences(cfg_dir / "settings.json")
            prefs.values["displayLayout"] = []

            class FakeRunner:
                def run(self, *args, **kwargs):
                    return ""

            rc = session_restore.restore_displays(FakeRunner(), prefs)
            self.assertEqual(rc, 0)

    def test_p1_3_vpn_fail_closed_reconnect_reapplies_route_instead_of_noop(self):
        vpn_control = _load("vpn_control_audit", "scripts/vpn_control.py")
        with tempfile.TemporaryDirectory() as tmp:
            state_path = pathlib.Path(tmp) / "state.json"
            settings_path = pathlib.Path(tmp) / "settings.json"
            state_path.write_text(json.dumps({
                "appSplitMode": "inclusive",
                "appSplitIface": "wg0",
                "appSplitUid": 1000,
                "appSplitFailClosed": True,
                "appSplitBlockIpv6": True,
                "appSplitSlots": [
                    {"key": "fr", "iface": "wg0", "dns": "1.1.1.1", "table": 51830, "mark": "0x51830"}
                ],
            }), encoding="utf-8")
            settings_path.write_text(json.dumps({
                "vpnSplitMode": "inclusive",
                "vpnSplitFailClosed": True,
                "vpnCountryPresets": [{"id": "fr", "profileUuid": "uuid-fr", "dns": "1.1.1.1"}],
                "vpnAppRoutes": {"steam.desktop": {"enabled": True, "country": "fr"}},
            }), encoding="utf-8")

            applied_calls = []
            with mock.patch.object(vpn_control, "STATE_PATH", state_path), \
                 mock.patch.object(vpn_control, "_require_root"), \
                 mock.patch.object(vpn_control, "_run", return_value=subprocess.CompletedProcess([], 0, stdout="", stderr="")), \
                 mock.patch.object(vpn_control, "_table_exists", return_value=True), \
                 mock.patch.object(vpn_control, "_query_live_nm_vpns_and_devs",
                                   return_value=([{"uuid": "uuid-fr", "name": "FR", "kind": "wireguard", "interface": "wg0", "activeIp4": ["10.0.0.2/32"], "activeDns": ["1.1.1.1"]}], {"wg0": ["10.0.0.2/32"]})), \
                 mock.patch.object(vpn_control, "_apply_multi_split",
                                   side_effect=lambda *a, **kw: (applied_calls.append(a), {"ok": True, "appSplitActive": True})[1]):
                down_res = vpn_control._iface_down("wg0", dry_run=False)
                self.assertTrue(down_res["ok"])
                rec_res = vpn_control._reconcile(1000, settings_path=str(settings_path), dry_run=False)
                self.assertEqual(rec_res["action"], "applied", f"Expected reapply after fail-closed drop, got {rec_res}")
                self.assertEqual(len(applied_calls), 1)

    def test_p1_11_probe_patch_skips_files_without_services_import_and_fixes_variants(self):
        probe_patch = _load("probe_patch_audit", "scripts/perf/probe_patch.py")
        # 1. shell.qml edit_any puts PR #203 warmup variant before shorter prefix variant
        shell_edits = [e for e in probe_patch.EDITS if e.path == "shell.qml" and isinstance(e, probe_patch.EditAny)]
        focus_edit = [e for e in shell_edits if "onPanelOpenChanged" in e.variants[0][0]][0]
        idx_prefix = next(i for i, v in enumerate(focus_edit.variants) if "branch (post-fix)" in v[2])
        idx_warmup = next(i for i, v in enumerate(focus_edit.variants) if "warmup" in v[2])
        self.assertLess(idx_warmup, idx_prefix, "More specific warmup variant must precede shorter prefix variant")

        # 2. wrap_deferred injects a relative services import before wrapping QML files lacking Probe in scope
        with tempfile.TemporaryDirectory() as tmp:
            tree = pathlib.Path(tmp)
            (tree / "qml/components").mkdir(parents=True)
            (tree / "qml/services").mkdir(parents=True)
            (tree / "qml/panels").mkdir(parents=True)
            (tree / "shell.qml").write_text('import "qml/services"\nQtObject { function f() { Qt.callLater(() => {}); } }\n')
            (tree / "qml/components/SlideLoader.qml").write_text('pragma ComponentBehavior: Bound\nimport QtQuick\nItem { function f() { Qt.callLater(() => {}); } }\n')
            (tree / "qml/panels/WithServices.qml").write_text('import QtQuick\nimport "../services"\nItem { function f() { Qt.callLater(() => {}); } }\n')
            (tree / "qml/services/SiblingSvc.qml").write_text('import QtQuick\nQtObject { function f() { Qt.callLater(() => {}); } }\n')
            (tree / probe_patch.MARKER).write_text("{}\n")

            probe_patch.wrap_deferred(tree, check=False)
            sl_text = (tree / "qml/components/SlideLoader.qml").read_text()
            self.assertIn('import "../services"', sl_text)
            self.assertLess(sl_text.index("pragma ComponentBehavior: Bound"), sl_text.index('import "../services"'))
            self.assertIn("Probe.defer(", sl_text)
            self.assertIn("Probe.defer(", (tree / "qml/panels/WithServices.qml").read_text())
            self.assertIn("Probe.defer(", (tree / "qml/services/SiblingSvc.qml").read_text())
            self.assertIn("Probe.defer(", (tree / "shell.qml").read_text())

        # 3. SettingsView frameSwapped patch also enables the Connections target regardless of LME_PERF_PROBE_LOG
        sv_edits = [e for e in probe_patch.EDITS if e.path == "qml/settings/SettingsView.qml"]
        self.assertTrue(any("frameCounterActive" in (e.old or "") and "target: hostWindow" in (e.new or "") for e in sv_edits))

    def test_p1_12_ci_lib_flags_syntax_error_and_audit_test_is_py311_safe(self):
        ci_lib = _load("ci_lib_audit", "ci/ci_lib.py")
        hits = ci_lib._scan_python_ast("def broken(:\n    pass\n", "ci/unit/broken.py")
        self.assertTrue(hits, "SyntaxError in test file must produce a tampering/error hit, not silent []")
        self.assertIn("syntax-error", hits[0][1])

        # Verify no backslash inside f-string expressions in test_audit_p0_p1_p2_fixes.py (Python 3.11 compat)
        src = _read("ci/unit/test_audit_p0_p1_p2_fixes.py")
        tree = ast.parse(src)
        for node in ast.walk(tree):
            if isinstance(node, ast.FormattedValue):
                seg = ast.get_source_segment(src, node.value) or ""
                self.assertNotIn("\\", seg, f"Backslash inside f-string expression (breaks Python 3.11): {seg}")

    def test_p2_deploy_niri_preserves_flameshot_rule_when_blur_trimmed(self):
        deploy_niri = _load("deploy_niri_audit", "scripts/deploy_niri.py")
        with tempfile.TemporaryDirectory() as tmp:
            cfg = pathlib.Path(tmp)
            no_blur = deploy_niri.fragment(REPO_ROOT, "/usr/local/bin/lme-shell", cfg, blur=False, existing_blur=False)
            self.assertIn('match app-id="^flameshot$"', no_blur)
            self.assertNotIn("blur {", no_blur)

            existing = deploy_niri.fragment(REPO_ROOT, "/usr/local/bin/lme-shell", cfg, blur=True, existing_blur=True)
            self.assertIn('match app-id="^flameshot$"', existing)
            self.assertNotIn("\nblur {", existing)

    def test_p2_prefs_store_marks_non_dict_json_corrupt(self):
        prefs_store = _load("prefs_store_corrupt_audit", "scripts/prefs_store.py")
        for payload in ("[]", "null", "42"):
            with tempfile.TemporaryDirectory() as tmp:
                p = pathlib.Path(tmp) / "settings.json"
                p.write_text(payload, encoding="utf-8")
                store = prefs_store.Preferences(p)
                self.assertTrue(store._corrupt, f"Non-object JSON {payload!r} must mark store._corrupt = True")

    def test_p2_clipboard_watch_uses_process_group_teardown(self):
        src = _read("scripts/clipboard_watch.py")
        self.assertIn("start_new_session=True", src)
        self.assertIn("killpg", src)

    def test_p2_vpn_app_sync_does_not_kill_netsvc_when_move_fails(self):
        vpn_app_sync = _load("vpn_app_sync_audit", "scripts/vpn_app_sync.py")
        with tempfile.TemporaryDirectory() as tmp:
            cgroup_root = pathlib.Path(tmp) / "cgroup"
            app_slice = cgroup_root / "user.slice/user-1000.slice/user@1000.service/app.slice"
            (app_slice / "app-lme_vpn_c_fr.slice/adopted.scope").mkdir(parents=True)
            fake_procs = {
                500: {"pid": 500, "ppid": 1, "exe": "/usr/bin/chromium", "comm": "chromium", "cmdline": ["/usr/bin/chromium"], "cgroup": "0::/user.slice/app.slice/app.scope"},
                501: {"pid": 501, "ppid": 500, "exe": "/usr/bin/chromium", "comm": "chromium", "cmdline": ["/usr/bin/chromium", "--utility-sub-type=network.mojom.NetworkService"], "cgroup": "0::/user.slice/app.slice/app.scope"},
            }
            with mock.patch.object(vpn_app_sync, "_scan_user_procs", return_value=fake_procs), \
                 mock.patch.object(vpn_app_sync, "_move_pids_to_cgroup", return_value=0), \
                 mock.patch.object(vpn_app_sync.os, "kill") as kill_mock:
                vpn_app_sync.adopt_running_apps(
                    mode="inclusive",
                    app_routes={"chromium.desktop": {"enabled": True, "country": "fr"}},
                    uid=1000,
                    cgroup_root=cgroup_root,
                    system_apps_dirs=(),
                )
                kill_mock.assert_not_called()

    def test_p2_check_mutations_overlay_symlinks_non_python_files(self):
        check_mutations = _load("check_mutations_symlink_audit", "ci/check_mutations.py")
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp).resolve()
            check_mutations._build_overlay(root, ("scripts/vpn_control.py", "ci/unit/test_vpn_control.py"))
            self.assertTrue((root / "qml/services/ShellState.qml").is_symlink())
            self.assertTrue((root / "qml/services/VpnModel.js").is_symlink())
            self.assertFalse((root / "scripts/prefs_store.py").is_symlink())
            self.assertFalse((root / "scripts/vpn_control.py").is_symlink())


class TestJsLogicAndQmlAuditFixes(unittest.TestCase):
    def test_p1_8_keybinds_model_expands_tilde_before_joining_dirname(self):
        kdl_js = _read("qml/services/KeybindsKdl.js").replace(".pragma library", "")
        model_js = re.sub(r"^\.(pragma|import)\b.*$", "", _read("qml/services/KeybindsModel.js"), flags=re.M)
        bundle = kdl_js + "\nconst KeybindsKdl = { nodes };\n" + model_js + """
const st = start("/var/tmp/testuser/.config/niri/config.kdl", "/var/tmp/testuser");
nextRead(st);
ingest(st, 'include "~/extra/binds.kdl"\\n');
console.log(JSON.stringify({ next: nextRead(st) }));
"""
        res = _node_json(bundle)
        self.assertEqual(res["next"], "/var/tmp/testuser/extra/binds.kdl")

    def test_p1_10_native_state_merge_peripherals_does_not_mutate_cached_bluetooth_object(self):
        native_src = _read("qml/services/NativeState.qml")
        body = _extract_block(native_src, r"function\s+mergePeripherals\s*\(bluetooth\)\s*\{")
        script = f"""
const Peripheral = {{ percentage: v => v }};
const PowerState = {{ upowerPeripherals: [{{ id: "dev1", name: "Mouse", percentage: 77, charging: true }}] }};
function mergePeripherals(bluetooth) {{{body}}}
const original = {{ id: "dev1", name: "Mouse", connected: true, percentage: null, charging: null }};
const merged = mergePeripherals([original]);
console.log(JSON.stringify({{ originalPct: original.percentage, originalCharging: original.charging, mergedPct: merged[0].percentage }}));
"""
        res = _node_json(script)
        self.assertIsNone(res["originalPct"], "mergePeripherals mutated cached Bluetooth device percentage in place")
        self.assertIsNone(res["originalCharging"], "mergePeripherals mutated cached Bluetooth device charging in place")
        self.assertEqual(res["mergedPct"], 77)

    def test_p2_lyrics_model_cache_slug_stays_within_linux_name_max(self):
        lyrics_js = _read("qml/services/LyricsModel.js").replace(".pragma library", "")
        script = lyrics_js + """
const longSong = {
  title: "Chuyện Tình Buồn Của Những Người Ở Lại Giữa Mùa Đông Hà Nội Năm Ấy ".repeat(3),
  artist: "Nghệ Sĩ Độc Lập Việt Nam Hợp Tác Quốc Tế",
  album: "Tuyển Tập Những Bản Nhạc Trữ Tình Bất Hủ",
  duration: 245
};
const slugA = cacheSlug(longSong);
const slugB = cacheSlug(Object.assign({}, longSong, { title: longSong.title + "!" }));
console.log(JSON.stringify({ bytesA: Buffer.byteLength(slugA + ".json", "utf8"), bytesB: Buffer.byteLength(slugB + ".json", "utf8"), distinct: slugA !== slugB }));
"""
        res = _node_json(script)
        self.assertLessEqual(res["bytesA"], 255)
        self.assertLessEqual(res["bytesB"], 255)
        self.assertTrue(res["distinct"])

    def test_p1_2_media_progress_and_ambient_power_fixes(self):
        mp = _read("qml/components/MediaProgress.qml")
        self.assertIn("!wave.animating", mp)
        ap = _read("qml/services/AmbientPower.qml")
        ws_idx = ap.index("win.workspace_id !== activeWsId")
        fs_idx = ap.index("size.width >= w * 0.98")
        self.assertLess(ws_idx, fs_idx, "Workspace filter must run before fullscreen coverage check")

    def test_p1_4_vpn_bar_button_uses_readable_on_selected_foreground(self):
        src = _read("qml/features/vpn/VpnBarButton.qml")
        self.assertIn("Theme.readableOn(", src)

    def test_p1_5_clipboard_state_syncs_watchers_on_preferences_changed(self):
        src = _read("qml/services/ClipboardState.qml")
        self.assertRegex(src, r"onPreferencesChanged[\s\S]{0,120}syncWatchers\(\)")

    def test_p1_6_lock_context_try_unlock_guards_and_stops_clear_timer(self):
        src = _read("qml/services/LockContext.qml")
        body = _extract_block(src, r"function\s+tryUnlock\s*\([^)]*\)\s*(?::\s*void\s*)?\{")
        self.assertIn("unlockInProgress", body)
        self.assertIn("pam.active", body)
        self.assertIn("passwordClearTimer.stop()", body)
        self.assertIn("!pam.start()", body)

    def test_p1_7_system_monitor_tracks_backend_subscription_separately(self):
        src = _read("qml/panels/SystemMonitor.qml")
        self.assertIn("backendSubscribed", src)

    def test_p1_9_file_search_passes_raw_path_to_gio_open(self):
        src = _read("qml/services/FileSearchState.qml")
        self.assertNotIn('"file://" + path', src)
        self.assertIn('["gio", "open", path]', src)

    def test_p2_shader_ui_and_service_guards(self):
        frag = _read("qml/components/shaders/morph-shape.frag")
        self.assertRegex(frag, r"len\s*[<>]=?\s*1e-5|len\s*>\s*0\.000")

        icon_btn = _read("qml/components/IconButton.qml")
        self.assertIn("initialShape", icon_btn)

        backdrop = _read("qml/components/PopupBackdrop.qml")
        self.assertNotIn("OpacityAnimator", backdrop)
        self.assertIn("NumberAnimation", backdrop)

        mirror = _read("qml/components/MirrorControls.qml")
        self.assertRegex(mirror, r"Component\.onCompleted:[^\n]*selectAvailable\(\)")

        lyrics = _read("qml/services/LyricsState.qml")
        self.assertIn("request.status < 200 || request.status >= 300", lyrics)
        self.assertIn('lastIndexOf("/")', lyrics)

        weather = _read("qml/services/WeatherState.qml")
        self.assertIn("request.status < 200 || request.status >= 300", weather)

        lock_state = _read("qml/services/LockState.qml")
        uk_body = _extract_block(lock_state, r"function\s+unlockKeyring\s*\(\)\s*(?::\s*void\s*)?\{")
        self.assertRegex(uk_body, r"if\s*\(\s*!secret\b")

        lock_mech = _read("qml/features/lock/LockMechanism.qml")
        self.assertRegex(lock_mech, r"Qt\.callLater\(\(\)\s*=>\s*\{[^\n]*if\s*\(LockState\.screenLocked\s*&&\s*surfaceLoader\.item\)\s*surfaceLoader\.item\.forceActiveFocus\(\)")

        keybinds_state = _read("qml/services/KeybindsState.qml")
        self.assertIn("pendingCallbacks", keybinds_state)

        vis = _read("qml/services/VisualizerState.qml")
        self.assertIn("onRunningChanged", vis)

        plat = _read("qml/services/PlatformState.qml")
        rec_block = _extract_block(plat, r"property\s+Process\s+recordProcess\s*:\s*Process\s*\{")
        self.assertIn("onRunningChanged", rec_block)

        nl = _read("qml/services/NightLightState.qml")
        self.assertIn("Number.isFinite(", nl)


if __name__ == "__main__":
    unittest.main()
