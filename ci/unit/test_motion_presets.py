"""Unit tests for the single-registry motion preset catalog and validation."""
import json
import pathlib
import sys
import unittest

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import desktop_features  # noqa: E402
import prefs_store  # noqa: E402

REQUIRED_FIELDS = {
    "id",
    "label",
    "description",
    "supportsBounce",
    "slideMs",
    "exitMs",
    "spatialCurve",
    "spatialOvershoot",
    "fastSpatialCurve",
    "fastSpatialOvershoot",
    "springStiffnessScale",
    "springDampingBase",
    "springDampingBounce",
    "exitStiffnessScale",
    "deformation",
    "elasticity",
    "travelMode",
    "localTravelPx",
    "entryAxisScale",
    "entryCrossScale",
    "centeredScale",
    "fadeWindow",
    "panelSwapMode",
    "liquidBlend",
}


class MotionPresetsTests(unittest.TestCase):
    def test_catalog_schema_and_invariants(self):
        doc = json.loads((REPO_ROOT / "config/motion-presets.json").read_text(encoding="utf-8"))
        self.assertEqual(doc["version"], 1)
        presets = doc["presets"]
        self.assertIsInstance(presets, list)
        self.assertGreaterEqual(len(presets), 5)

        ids = [preset["id"] for preset in presets]
        self.assertEqual(len(ids), len(set(ids)), "Preset IDs must be unique")
        self.assertIn(doc["default"], ids)
        self.assertEqual(desktop_features.MOTION_PRESET_IDS, tuple(ids))
        self.assertEqual(desktop_features.MOTION_DEFAULTS["motionPreset"], doc["default"])

        for preset in presets:
            self.assertEqual(set(preset.keys()), REQUIRED_FIELDS, f"Schema mismatch on {preset.get('id')}")
            self.assertIsInstance(preset["id"], str)
            self.assertTrue(preset["id"])
            self.assertIsInstance(preset["label"], str)
            self.assertTrue(preset["label"])
            self.assertIsInstance(preset["description"], str)
            self.assertTrue(preset["description"])
            self.assertIsInstance(preset["supportsBounce"], bool)
            self.assertGreater(preset["slideMs"], 0)
            self.assertGreater(preset["exitMs"], 0)
            for curve_key in ("spatialCurve", "fastSpatialCurve"):
                curve = preset[curve_key]
                self.assertIsInstance(curve, list)
                self.assertEqual(len(curve), 6)
                self.assertTrue(all(isinstance(v, (int, float)) for v in curve))
            self.assertGreater(preset["springStiffnessScale"], 0)
            self.assertGreater(preset["springDampingBase"], 0)
            self.assertGreaterEqual(preset["springDampingBounce"], 0)
            self.assertGreater(preset["exitStiffnessScale"], 0)
            self.assertGreaterEqual(preset["deformation"], 0)
            self.assertIn(preset["elasticity"], ("none", "jelly-mesh"))
            self.assertIn(preset["travelMode"], ("edge", "local"))
            self.assertGreater(preset["localTravelPx"], 0)
            self.assertGreater(preset["entryAxisScale"], 0)
            self.assertGreater(preset["entryCrossScale"], 0)
            self.assertGreater(preset["centeredScale"], 0)
            self.assertGreater(preset["fadeWindow"], 0)
            self.assertLessEqual(preset["fadeWindow"], 1.0)
            self.assertIn(preset["panelSwapMode"], ("reenter", "morph"))
            self.assertIsInstance(preset["liquidBlend"], bool)
            if not preset["supportsBounce"]:
                self.assertEqual(preset["spatialOvershoot"], 0)
                self.assertEqual(preset["fastSpatialOvershoot"], 0)
                self.assertEqual(preset["springDampingBounce"], 0)

    def test_aperture_profile_present_and_local(self):
        by_id = {preset["id"]: preset for preset in desktop_features.MOTION_PRESETS}
        self.assertIn("aperture", by_id)
        aperture = by_id["aperture"]
        self.assertEqual(aperture["travelMode"], "local")
        self.assertEqual(aperture["elasticity"], "none")
        self.assertTrue(aperture["supportsBounce"])
        self.assertLess(aperture["entryAxisScale"], 1.0)
        self.assertLess(aperture["centeredScale"], 1.0)
        self.assertEqual(by_id["jelly-v2"]["elasticity"], "jelly-mesh")
        self.assertFalse(by_id["smooth"]["supportsBounce"])

    def test_backend_validates_registry_ids_and_rejects_unknown(self):
        for preset_id in desktop_features.MOTION_PRESET_IDS:
            self.assertEqual(prefs_store._validate_legacy_preference("motionPreset", preset_id), preset_id)
        self.assertEqual(prefs_store.validate_preference("motionPreset", "aperture"), "aperture")
        for bad in ("unknown-preset", "", None, 123, "Aperture"):
            with self.assertRaises(ValueError):
                prefs_store.validate_preference("motionPreset", bad)

    def test_fluid_profile_and_legacy_non_regression(self):
        by_id = {preset["id"]: preset for preset in desktop_features.MOTION_PRESETS}
        self.assertIn("fluid", by_id)
        fluid = by_id["fluid"]
        self.assertEqual(fluid["panelSwapMode"], "morph")
        self.assertTrue(fluid["liquidBlend"])
        self.assertTrue(fluid["supportsBounce"])
        self.assertEqual(fluid["elasticity"], "jelly-mesh")
        self.assertEqual(prefs_store.validate_preference("motionPreset", "fluid"), "fluid")

        legacy_expected = {
            "smooth": ("reenter", False, "none", "edge", False, 360, 200, 0.0),
            "expressive": ("reenter", False, "none", "edge", True, 460, 200, 0.0),
            "jelly": ("reenter", False, "none", "edge", True, 600, 200, 0.09),
            "jelly-v2": ("reenter", False, "jelly-mesh", "edge", True, 600, 200, 0.09),
            "aperture": ("reenter", False, "none", "local", True, 380, 170, 0.0),
        }
        for preset_id, expected in legacy_expected.items():
            self.assertIn(preset_id, by_id)
            p = by_id[preset_id]
            actual = (
                p["panelSwapMode"],
                p["liquidBlend"],
                p["elasticity"],
                p["travelMode"],
                p["supportsBounce"],
                p["slideMs"],
                p["exitMs"],
                p["deformation"],
            )
            self.assertEqual(actual, expected, f"Legacy preset {preset_id} drifted")

    def test_morph_and_fallback_wiring_in_qml(self):
        theme_src = (REPO_ROOT / "qml/theme/Theme.qml").read_text(encoding="utf-8")
        slide_src = (REPO_ROOT / "qml/components/SlideLoader.qml").read_text(encoding="utf-8")
        host_src = (REPO_ROOT / "qml/components/PageHost.qml").read_text(encoding="utf-8")
        stage_src = (REPO_ROOT / "qml/panels/PanelStage.qml").read_text(encoding="utf-8")
        shell_src = (REPO_ROOT / "shell.qml").read_text(encoding="utf-8")

        self.assertIn("panelSwapMode", theme_src)
        self.assertIn("liquidBlend", theme_src)
        self.assertIn("animations && !batterySaver", theme_src)
        self.assertIn("morphSwapEnabled", slide_src)
        self.assertIn("resizeWidthSpring", slide_src)
        self.assertIn("resizeHeightSpring", slide_src)
        self.assertIn("property bool crossfade:", host_src)
        self.assertIn("crossfadeMotion", host_src)
        self.assertIn("crossfade:", stage_src)
        self.assertIn("anchorClassFor", shell_src)
        self.assertIn("morphEnvelopeWidth", shell_src)

    def test_liquid_blob_shader_and_surface_fallbacks(self):
        frag_path = REPO_ROOT / "qml/components/shaders/liquid-blob.frag"
        qsb_path = REPO_ROOT / "qml/components/shaders/liquid-blob.frag.qsb"
        surface_path = REPO_ROOT / "qml/components/LiquidBlobSurface.qml"
        island_path = REPO_ROOT / "qml/panels/ActivityIsland.qml"
        bar_path = REPO_ROOT / "qml/panels/Bar.qml"
        shell_path = REPO_ROOT / "shell.qml"

        self.assertTrue(frag_path.is_file(), "liquid-blob.frag must exist")
        self.assertTrue(qsb_path.is_file(), "compiled liquid-blob.frag.qsb must exist")
        self.assertGreater(qsb_path.stat().st_size, 256, "compiled .qsb must be non-empty")
        self.assertTrue(surface_path.is_file(), "LiquidBlobSurface.qml must exist")

        frag_src = frag_path.read_text(encoding="utf-8")
        self.assertIn("#version 440", frag_src)
        self.assertIn("float smin(", frag_src)
        self.assertIn("float sdRoundBox(", frag_src)
        self.assertIn("float mergedSdf(", frag_src)
        self.assertIn("smoothFactor", frag_src)
        self.assertIn("panelOpacity", frag_src)
        self.assertIn("grain", frag_src)

        surface_src = surface_path.read_text(encoding="utf-8")
        self.assertIn("Theme.liquidBlend", surface_src)
        self.assertIn("Theme.animations", surface_src)
        self.assertIn("!Theme.batterySaver", surface_src)
        self.assertIn("GraphicsInfo.Software", surface_src)
        self.assertIn("shaders/liquid-blob.frag.qsb", surface_src)

        island_src = island_path.read_text(encoding="utf-8")
        self.assertIn("LiquidBlobSurface", island_src)
        self.assertIn("liquidSmoothFactor", island_src)
        self.assertIn("liquidNeckActive", island_src)

        bar_src = bar_path.read_text(encoding="utf-8")
        self.assertIn("LiquidBlobSurface", bar_src)
        self.assertIn("liquidBridgeActive", bar_src)

        shell_src = shell_path.read_text(encoding="utf-8")
        self.assertIn("Math.ceil(activityIsland.liquidSmoothFactor)", shell_src)

    def test_resize_elasticity_and_timing_hygiene(self):
        elasticity_src = (REPO_ROOT / "qml/components/PopupElasticity.qml").read_text(encoding="utf-8")
        slide_src = (REPO_ROOT / "qml/components/SlideLoader.qml").read_text(encoding="utf-8")
        island_src = (REPO_ROOT / "qml/panels/ActivityIsland.qml").read_text(encoding="utf-8")
        act_btn_src = (REPO_ROOT / "qml/bar/ActivityButton.qml").read_text(encoding="utf-8")
        eq_bal_src = (REPO_ROOT / "qml/components/EqualizerBalance.qml").read_text(encoding="utf-8")
        wave_src = (REPO_ROOT / "qml/components/WaveProgress.qml").read_text(encoding="utf-8")
        third_party = (REPO_ROOT / "THIRD_PARTY.md").read_text(encoding="utf-8")

        self.assertIn("property bool allowed:", elasticity_src)
        self.assertIn("property real resizeVelocityX:", elasticity_src)
        self.assertIn("property real resizeVelocityY:", elasticity_src)
        self.assertIn("resizeShape", elasticity_src)
        self.assertIn("maxResizeStrain", elasticity_src)
        self.assertIn("!Theme.batterySaver", elasticity_src)

        self.assertIn("allowElasticity", slide_src)
        self.assertIn("resizeVelocityX: root.resizeVelocityX", slide_src)
        self.assertIn("resizeVelocityY: root.resizeVelocityY", slide_src)
        self.assertIn("allowElasticity: !Theme.liquidBlend", island_src)

        self.assertIn("MotionAnimation", act_btn_src)
        self.assertNotIn("NumberAnimation { duration: Math.round(160", act_btn_src)
        self.assertIn("MotionAnimation", eq_bal_src)
        self.assertIn("ColorMotion", eq_bal_src)
        self.assertNotIn("NumberAnimation { duration: 150", eq_bal_src)
        self.assertIn("MotionAnimation", wave_src)
        self.assertNotIn("NumberAnimation { duration: Math.round(300", wave_src)

        self.assertIn("liquid-blob.frag", third_party)
        self.assertIn("blob.frag", third_party)

    def test_circular_smin_and_resize_strain_bounds(self):
        import math
        import re

        def smin(a, b, k):
            if k <= 0.001:
                return min(a, b)
            ux = max(k - a, 0.0)
            uy = max(k - b, 0.0)
            return max(k, min(a, b)) - math.hypot(ux, uy)

        # Symmetry, lower-bound property, zero-k identity, outside-support exactness, and exact depth.
        for k in (0.0, 8.0, 20.0, 22.0):
            for a in (-30.0, -5.0, 0.0, 5.0, 18.0, 40.0):
                for b in (-30.0, -5.0, 0.0, 5.0, 18.0, 40.0):
                    v1 = smin(a, b, k)
                    v2 = smin(b, a, k)
                    self.assertAlmostEqual(v1, v2, places=9)
                    self.assertLessEqual(v1, min(a, b) + 1e-9)
                    if k == 0.0 or a >= k or b >= k:
                        self.assertAlmostEqual(v1, min(a, b), places=9)
            if k > 0.0:
                self.assertAlmostEqual(smin(0.0, 0.0, k), -(math.sqrt(2.0) - 1.0) * k, places=9)

        # Verify PopupElasticity caps resize strain within the documented [0.03, 0.06] envelope.
        elasticity_src = (REPO_ROOT / "qml/components/PopupElasticity.qml").read_text(encoding="utf-8")
        m = re.search(r"readonly property real maxResizeStrain:\s*([0-9.]+)", elasticity_src)
        self.assertIsNotNone(m, "maxResizeStrain constant must be declared in PopupElasticity.qml")
        cap = float(m.group(1))
        self.assertGreaterEqual(cap, 0.03)
        self.assertLessEqual(cap, 0.06)

    def test_activity_pill_calm_motion_and_blur_tracking(self):
        import re

        act_btn_src = (REPO_ROOT / "qml/bar/ActivityButton.qml").read_text(encoding="utf-8")
        bar_group_src = (REPO_ROOT / "qml/bar/BarGroup.qml").read_text(encoding="utf-8")

        # Must not use the old 160ms fast-spatial snap on top-bar lyric width changes.
        self.assertNotIn('role: "spatialFast"; ms: 160', act_btn_src)
        self.assertIn("MotionValue {", act_btn_src)
        self.assertIn("id: widthMotion", act_btn_src)
        self.assertIn("enabled: Theme.animations && root.visible", act_btn_src)
        self.assertIn("morphMs: Theme.springMotion ? 0 : Motion.morph", act_btn_src)
        self.assertIn("implicitWidth: widthMotion.value", act_btn_src)

        # Verify spring response stays calm (<= 0.6) and damping ratio floor prevents violent bar overshoot (>= 0.80).
        resp_match = re.search(r"response:\s*([0-9.]+)", act_btn_src)
        self.assertIsNotNone(resp_match, "widthMotion must declare a calm response scalar")
        self.assertLessEqual(float(resp_match.group(1)), 0.6)
        self.assertGreaterEqual(float(resp_match.group(1)), 0.35)
        damp_match = re.search(r"2\s*\*\s*Math\.sqrt\([^\n]+\)\s*\*\s*([0-9.]+)", act_btn_src)
        self.assertIsNotNone(damp_match, "widthMotion must enforce a smooth damping ratio floor")
        self.assertGreaterEqual(float(damp_match.group(1)), 0.80)

        # Dual-slot lyric crossfade must bypass 1-second counter ticks and use tabular numerals for counters.
        self.assertIn("isCounterKind", act_btn_src)
        self.assertIn('"tnum": 1', act_btn_src)
        self.assertIn('MotionAnimation { role: "effects"', act_btn_src)
        # Slot text must not keep a live binding to ActivityState.title (which would break outgoing crossfade).
        self.assertNotIn("property string slot0Text: ActivityState.title", act_btn_src)
        self.assertIn("Component.onCompleted:", act_btn_src)

        # BarGroup must refresh Niri blur region on width resize (e.g. left-zone pill growth where x stays 0).
        self.assertIn("onWidthChanged: blurRegion.changed()", bar_group_src)


if __name__ == "__main__":
    unittest.main()
