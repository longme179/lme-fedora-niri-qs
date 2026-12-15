"""Unit tests for PR-1 core reactivity, 0-cost parked pages, and timer/file-watch hygiene."""
import json
import pathlib
import re
import subprocess
import unittest

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]


def _read(rel_path: str) -> str:
    return (REPO_ROOT / rel_path).read_text(encoding="utf-8")


def _run_node(script: str):
    proc = subprocess.run(
        ["node", "-e", script],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise AssertionError(f"node exited {proc.returncode}:\n{proc.stderr}\n{proc.stdout}")
    return json.loads(proc.stdout.strip())


class TestPr1ReactivityAndParked(unittest.TestCase):
    def test_glass_nesting_find_parking_hosts_js_behavior(self):
        js_path = REPO_ROOT / "qml/components/GlassNesting.js"
        script = f"""
const fs = require("fs");
const vm = require("vm");
const src = fs.readFileSync({json.dumps(str(js_path))}, "utf8").replace(/^\\.pragma\\s+library\\s*$/m, "");
const ctx = {{}};
vm.runInNewContext(src + "\\nthis.findParkingHosts = typeof findParkingHosts === 'function' ? findParkingHosts : null;", ctx);
if (!ctx.findParkingHosts) throw new Error("findParkingHosts not exported");

const win = {{ children: [] }};
const slide = {{ parent: win, isSlideLoader: true, dormant: false }};
const pageSlot = {{ parent: slide, isPageHostSlot: true, pageParked: true }};
const innerSlide = {{ parent: pageSlot, isSlideLoader: true, dormant: false }};
const leaf = {{ parent: innerSlide }};
const res1 = ctx.findParkingHosts(leaf, win);

const plainLeaf = {{ parent: win }};
const res2 = ctx.findParkingHosts(plainLeaf, win);

console.log(JSON.stringify({{
    foundPage: res1.page === pageSlot,
    foundSlide: res1.slide === innerSlide,
    plainPageNull: res2.page === null,
    plainSlideNull: res2.slide === null
}}));
"""
        out = _run_node(script)
        self.assertEqual(
            out,
            {"foundPage": True, "foundSlide": True, "plainPageNull": True, "plainSlideNull": True},
        )

    def test_monitor_state_push_history_assigns_once(self):
        src = _read("qml/services/MonitorState.qml")
        match = re.search(r"function pushHistory\(elapsed\)\s*\{(.*?)\n    \}", src, re.S)
        self.assertIsNotNone(match, "pushHistory not found")
        body = match.group(1)
        self.assertEqual(
            len(re.findall(r"(?<![.\w])history\s*=", body)),
            1,
            "pushHistory must assign history only once per sample",
        )

    def test_monitor_state_decoupled_from_native_base_sections_and_shell_system(self):
        native_src = _read("qml/services/NativeState.qml")
        base_match = re.search(
            r"readonly property var baseSections:\s*\{(.*?)\n    \}", native_src, re.S
        )
        self.assertIsNotNone(base_match)
        base_body = "\n".join(line.split("//", 1)[0] for line in base_match.group(1).splitlines())
        self.assertNotIn("MonitorState.systemFields", base_body)
        self.assertIn('stable("recording", PlatformState.recording)', base_body)

        shell_src = _read("qml/services/ShellState.qml")
        sys_match = re.search(r"readonly property var system:([^\n]+(?:\n    [^\n]+)*?)\n    readonly property var recorder:", shell_src)
        self.assertIsNotNone(sys_match)
        self.assertNotIn("Object.assign", sys_match.group(1))

        for rel in ("qml/bar/BarModule.qml", "qml/panels/ControlDashboard.qml", "qml/panels/SystemMonitor.qml"):
            text = _read(rel)
            self.assertIn("MonitorState.systemFields", text, f"{rel} should bind MonitorState.systemFields")

    def test_parked_pages_unload_glass_material_and_preserve_max_pages_zero(self):
        page_host = _read("qml/components/PageHost.qml")
        slide_loader = _read("qml/components/SlideLoader.qml")
        glass_mat = _read("qml/components/GlassMaterial.qml")
        settings_view = _read("qml/settings/SettingsView.qml")
        control_center = _read("qml/panels/ControlCenter.qml")

        self.assertIn("readonly property bool isPageHostSlot: true", page_host)
        self.assertIn("readonly property bool pageParked:", page_host)
        self.assertIn("readonly property bool isSlideLoader: true", slide_loader)
        self.assertIn("findParkingHosts", glass_mat)
        self.assertIn("!parked", glass_mat)
        # Retain maxPages: 0 per AGENTS.md memory policy.
        self.assertIn("property int maxPages: 0", page_host)
        self.assertIn("maxPages: 0", settings_view)
        # Remove eager background prewarm loops in SettingsView and ControlCenter.
        self.assertNotIn("pagesWarmupArmed", settings_view)
        self.assertNotIn("warmQueue", control_center)

    def test_settings_view_frame_counter_disabled_in_production_with_anchors_intact(self):
        src = _read("qml/settings/SettingsView.qml")
        # Exact probe_patch.py anchors must remain verbatim.
        self.assertIn("    property int framesRendered: 0\n", src)
        self.assertIn("        function onFrameSwapped() { root.framesRendered++ }\n", src)
        self.assertNotIn("        target: hostWindow\n", src)
        self.assertIn("LME_PERF_PROBE_LOG", src)

    def test_settings_pages_gate_on_presented_and_avoid_pixmap_pinning(self):
        appearance = _read("qml/settings/AppearancePage.qml")
        liquid = _read("qml/settings/LiquidGlassSettings.qml")
        wallpaper = _read("qml/settings/WallpaperPage.qml")
        dashboard = _read("qml/panels/ControlDashboard.qml")

        self.assertIn("property bool presented: false", appearance)
        self.assertIn("LiquidGlassSettings { presented: root.presented }", appearance)
        self.assertIn("property bool presented: false", liquid)
        self.assertIn("root.presented && Theme.liquidGlass", liquid)

        self.assertIn("property bool presented: false", wallpaper)
        self.assertNotIn("property bool presented: true", wallpaper)
        preview_line = next(line for line in wallpaper.splitlines() if "liquid-dracula.png" in line)
        self.assertIn("cache: false", preview_line)
        self.assertIn("sourceSize.height:", preview_line)
        self.assertIn("cache: false", dashboard.split("mediaDisplay.artUrl")[0].splitlines()[-1] + dashboard.split("mediaDisplay.artUrl")[1][:120])

        for rel in ("qml/settings/DisplayPage.qml", "qml/settings/IdlePage.qml", "qml/settings/NightLightPage.qml"):
            text = _read(rel)
            comp_line = next(line for line in text.splitlines() if "Component.onCompleted:" in line)
            self.assertIn("presented", comp_line, f"{rel} Component.onCompleted must gate on presented")
            ready_line = next(line for line in text.splitlines() if "onBackendReadyChanged" in line)
            self.assertIn("presented", ready_line, f"{rel} onBackendReadyChanged must gate on presented")

    def test_notifications_uses_one_shot_expiry_timer(self):
        src = _read("qml/services/Notifications.qml")
        self.assertNotIn("interval: 1000; repeat: true", src)
        self.assertIn("id: localExpiryTimer", src)
        self.assertIn("armLocalExpiryTimer", src)

    def test_self_write_guards_and_launcher_emoji_cache(self):
        for rel in ("qml/services/StorageState.qml", "qml/services/NotesState.qml", "qml/services/LauncherState.qml"):
            src = _read(rel)
            self.assertIn("lastSelfWriteMs", src, f"{rel} must suppress self-write FileView echoes")
        launcher = _read("qml/panels/Launcher.qml")
        self.assertIn("property bool emojiLoaded: false", launcher)
        self.assertIn("!root.emojiLoaded && root.mode === \"emoji\"", launcher)


if __name__ == "__main__":
    unittest.main()
