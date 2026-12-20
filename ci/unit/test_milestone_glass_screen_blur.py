"""Red-before-Green unit tests for GlassMaterial init guard, Niri active output targeting, and zero-alloc Jelly blur."""
import json
import pathlib
import re
import subprocess
import unittest

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]


def _read(rel_path: str) -> str:
    return (REPO_ROOT / rel_path).read_text(encoding="utf-8")


def _run_node(js_rel_path: str, expr: str):
    js_path = REPO_ROOT / js_rel_path
    script = (
        "const fs = require('fs');\n"
        "const vm = require('vm');\n"
        f"const src = fs.readFileSync({json.dumps(str(js_path))}, 'utf8')"
        ".replace(/^\\.pragma\\s+library\\s*$/m, '');\n"
        "const ctx = { Math, Number, String, Boolean, Array, Object, Float64Array, Int32Array };\n"
        f"const res = vm.runInNewContext(src + '\\n;(' + {json.dumps(expr)} + ')()', ctx);\n"
        "process.stdout.write(JSON.stringify(res));\n"
    )
    proc = subprocess.run(
        ["node", "-e", script],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise AssertionError(f"node failed ({proc.returncode}):\n{proc.stderr}\n{proc.stdout}")
    return json.loads(proc.stdout)


class TestGlassMaterialInitGuard(unittest.TestCase):
    def test_glass_material_defers_nest_handlers_until_completed(self):
        src = _read("qml/components/GlassMaterial.qml")
        self.assertIn("property bool ready: false", src)
        self.assertIn("onActiveChanged: if (ready) scheduleNestUpdate()", src)
        self.assertIn("onParentChanged: if (ready)", src)
        self.assertIn("onHostWindowChanged: if (ready)", src)
        self.assertRegex(
            src,
            r"Component\.onCompleted:\s*\{\s*ready\s*=\s*true;\s*syncHostContainers\(\);\s*if\s*\(root\.active\)\s*updateNest\(\);\s*\}",
        )
        # Unused import removed alongside the fix.
        self.assertNotIn('import "../services"', src)


class TestNiriActiveScreenTargeting(unittest.TestCase):
    def test_niri_model_resolve_screen_behavior(self):
        res = _run_node(
            "qml/services/NiriModel.js",
            """() => {
                const s0 = { name: "eDP-1" };
                const s1 = { name: "DP-2" };
                const dead = { name: "HDMI-A-1" };
                const screens = [s0, s1];
                const wsDp2 = [
                    { id: 1, output: "eDP-1", is_active: true, is_focused: false },
                    { id: 2, output: "DP-2", is_active: true, is_focused: true }
                ];
                const wsNone = [
                    { id: 1, output: "eDP-1", is_active: true, is_focused: false }
                ];
                const wsUnknown = [
                    { id: 3, output: "DP-9", is_active: true, is_focused: true }
                ];
                return {
                    focusedDp2: focusedOutput(wsDp2),
                    focusedNone: focusedOutput(wsNone),
                    focusedInvalid: focusedOutput(null),
                    preferLive: resolveScreen(screens, s0, wsDp2) === s0,
                    preferNullFollowsFocused: resolveScreen(screens, null, wsDp2) === s1,
                    preferDeadFollowsFocused: resolveScreen(screens, dead, wsDp2) === s1,
                    noFocusedFallsBackZero: resolveScreen(screens, null, wsNone) === s0,
                    unknownOutputFallsBackZero: resolveScreen(screens, null, wsUnknown) === s0,
                    emptyScreensNull: resolveScreen([], s0, wsDp2) === null,
                    nullScreensNull: resolveScreen(null, s0, wsDp2) === null,
                };
            }""",
        )
        self.assertEqual(res["focusedDp2"], "DP-2")
        self.assertEqual(res["focusedNone"], "")
        self.assertEqual(res["focusedInvalid"], "")
        self.assertTrue(res["preferLive"])
        self.assertTrue(res["preferNullFollowsFocused"])
        self.assertTrue(res["preferDeadFollowsFocused"])
        self.assertTrue(res["noFocusedFallsBackZero"])
        self.assertTrue(res["unknownOutputFallsBackZero"])
        self.assertTrue(res["emptyScreensNull"])
        self.assertTrue(res["nullScreensNull"])

    def test_shell_state_active_panel_screen_uses_niri_focused_output(self):
        src = _read("qml/services/ShellState.qml")
        self.assertIn('import "NiriModel.js" as NiriModel', src)
        self.assertIn("NiriModel.resolveScreen(Quickshell.screens, panelScreen", src)
        self.assertNotIn("Quickshell.screens.includes(", src)
        # Fresh opens without an explicit screen clear stale panelScreen; swaps keep it.
        self.assertGreaterEqual(src.count("else if (!replacing) panelScreen = null;"), 2)
        # Settled overlay close releases panelScreen so future toasts follow focused output.
        self.assertRegex(
            src,
            r"onOverlayVisibleChanged:\s*if\s*\(!overlayVisible\s*&&\s*!panelOpen\s*&&\s*panelScreen\)\s*panelScreen\s*=\s*null",
        )


class TestZeroAllocQuantizedBlurPipeline(unittest.TestCase):
    def test_flat_warp_and_strips_match_legacy_exact_output(self):
        res = _run_node(
            "qml/components/JellyGeometry.js",
            """() => {
                function mapped(pt, m) {
                    return { x: m[0] + pt.x * m[2] + pt.y * m[4], y: m[1] + pt.x * m[3] + pt.y * m[5] };
                }
                const cases = [
                    { w: 420, h: 560, radii: [24, 24, 24, 24], strain: 0.35, horiz: true, bounded: false, m0: [0, 0, 1, 0, 0, 1], fm: [40, 28, 0.98, 0, 0, 0.98] },
                    { w: 380, h: 640, radii: [20, 12, 24, 16], strain: -0.42, horiz: false, bounded: true, m0: [12, -8, 1, 0, 0, 1], fm: [120, 60, 1, 0, 0, 1] },
                    { w: 300, h: 200, radii: [28, 28, 28, 28], strain: 0.0, horiz: true, bounded: false, m0: [0, 0, 1, 0, 0, 1], fm: [-20, 15, 1, 0, 0, 1] },
                    { w: 500, h: 400, radii: [0, 24, 0, 24], strain: 0.25, horiz: false, bounded: false, m0: [5, 5, 1, 0, 0, 1], fm: [1600, 700, 1, 0, 0, 1] }
                ];
                let allMatch = true;
                let maxCoordDiff = 0;
                const details = [];
                const scratch = new Float64Array(512);
                for (const c of cases) {
                    const legacyOutline = outline(c.w, c.h, c.radii);
                    const flatOutline = outlineFlat(c.w, c.h, c.radii);
                    if (flatOutline.length !== legacyOutline.length * 2) {
                        allMatch = false;
                        details.push("outline length mismatch");
                    }
                    for (let i = 0; i < legacyOutline.length; ++i) {
                        maxCoordDiff = Math.max(
                            maxCoordDiff,
                            Math.abs(flatOutline[i * 2] - legacyOutline[i].x),
                            Math.abs(flatOutline[i * 2 + 1] - legacyOutline[i].y)
                        );
                    }
                    const legacyWarped = legacyOutline.map(pt => {
                        const p1 = warp(mapped(pt, c.m0), c.w, c.h, c.strain, c.horiz, c.bounded);
                        return mapped(p1, c.fm);
                    });
                    const legacyBands = strips(legacyWarped, 1920, 1080);

                    const deformations = [[c.strain, c.horiz, c.bounded, c.w, c.h]];
                    const count = warpContourFlat(flatOutline, [c.m0], deformations, c.fm, scratch);
                    const flatBands = stripsFlat(scratch, count, 1920, 1080);
                    if (JSON.stringify(legacyBands) !== JSON.stringify(flatBands)) {
                        allMatch = false;
                        details.push({ legacyCount: legacyBands.length, flatCount: flatBands.length });
                    }
                }
                const k1 = maskKey([[0, 0, 1, 0, 0, 1]], [[0.2000, true, false, 400, 500]], [100.1, 50.1, 1.0, 0, 0, 1.0], 1920, 1080);
                const k2 = maskKey([[0, 0, 1, 0, 0, 1]], [[0.2004, true, false, 400, 500]], [100.2, 50.2, 1.0001, 0, 0, 1.0], 1920, 1080);
                const k3 = maskKey([[0, 0, 1, 0, 0, 1]], [[0.2150, true, false, 400, 500]], [100.1, 50.1, 1.0, 0, 0, 1.0], 1920, 1080);
                const k4 = maskKey([[0, 0, 1, 0, 0, 1]], [[0.2000, true, false, 400, 500]], [102.0, 50.1, 1.0, 0, 0, 1.0], 1920, 1080);
                return {
                    allMatch,
                    maxCoordDiff,
                    details,
                    subpixelSameKey: k1 === k2,
                    strainChangesKey: k1 !== k3,
                    translateChangesKey: k1 !== k4
                };
            }""",
        )
        self.assertTrue(res["allMatch"], f"Strip mismatch: {res['details']}")
        self.assertLess(res["maxCoordDiff"], 1e-12)
        self.assertTrue(res["subpixelSameKey"])
        self.assertTrue(res["strainChangesKey"])
        self.assertTrue(res["translateChangesKey"])

    def test_surface_blur_region_uses_flat_quantized_pipeline(self):
        src = _read("qml/components/SurfaceBlurRegion.qml")
        self.assertIn("Jelly.outlineFlat(", src)
        self.assertIn("Jelly.maskKey(", src)
        self.assertIn("Jelly.warpContourFlat(", src)
        self.assertIn("Jelly.stripsFlat(", src)
        self.assertIn("property string lastMaskKey:", src)
        self.assertIn("if (key === lastMaskKey) return;", src)
        self.assertIn('onContourChanged: { lastMaskKey = ""; invalidate(); }', src)


if __name__ == "__main__":
    unittest.main()
