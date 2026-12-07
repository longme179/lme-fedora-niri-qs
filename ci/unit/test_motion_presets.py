"""Unit tests for the single-registry motion preset catalog and validation."""
import json
import pathlib
import sys
import unittest

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import desktop_backend  # noqa: E402
import desktop_features  # noqa: E402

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
            self.assertEqual(desktop_backend._validate_legacy_preference("motionPreset", preset_id), preset_id)
        self.assertEqual(desktop_backend.validate_preference("motionPreset", "aperture"), "aperture")
        for bad in ("unknown-preset", "", None, 123, "Aperture"):
            with self.assertRaises(ValueError):
                desktop_backend.validate_preference("motionPreset", bad)


if __name__ == "__main__":
    unittest.main()
