"""Unit tests for the unified typography scale registry and bounds validation."""
import json
import pathlib
import sys
import unittest

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import desktop_features  # noqa: E402
import prefs_store  # noqa: E402
import settings_schema  # noqa: E402

EXPECTED_KEYS = (
    "fontSize",
    "headingFontSize",
    "labelFontSize",
    "buttonFontSize",
    "barFontSize",
    "monoFontSize",
    "clockFontScale",
    "notificationTitleSize",
    "notificationBodySize",
)


class TypographyScaleTests(unittest.TestCase):
    def test_theme_tokens_font_size_registry_complete_and_generous_caps(self):
        doc = json.loads((REPO_ROOT / "config/theme-tokens.json").read_text(encoding="utf-8"))
        self.assertIn("fontSizes", doc, "config/theme-tokens.json must define a fontSizes registry")
        specs = doc["fontSizes"]
        self.assertIsInstance(specs, list)
        keys = tuple(item["key"] for item in specs)
        self.assertEqual(keys, EXPECTED_KEYS)
        by_key = {item["key"]: item for item in specs}

        self.assertGreaterEqual(by_key["barFontSize"]["max"], 24)
        self.assertGreaterEqual(by_key["fontSize"]["max"], 26)
        self.assertGreaterEqual(by_key["headingFontSize"]["max"], 34)
        self.assertGreaterEqual(by_key["clockFontScale"]["max"], 150)

        for key, spec in by_key.items():
            for field in ("key", "title", "default", "min", "max", "step", "unit"):
                self.assertIn(field, spec, f"{key} missing {field}")
            self.assertLessEqual(spec["min"], spec["default"], f"{key} min <= default")
            self.assertLessEqual(spec["default"], spec["max"], f"{key} default <= max")
            self.assertGreater(spec["step"], 0)
            self.assertEqual(prefs_store.DEFAULT_PREFERENCES[key], spec["default"], f"{key} default mismatch")
            self.assertIn(key, settings_schema.portable_keys(), f"{key} must be portable")
            self.assertIn(key, settings_schema.appearance_keys(), f"{key} must be in appearance profiles")

    def test_prefs_store_validates_all_font_size_bounds_from_registry(self):
        specs = desktop_features.FONT_SIZE_SPECS
        self.assertEqual(set(specs.keys()), set(EXPECTED_KEYS))
        for key, spec in specs.items():
            self.assertEqual(prefs_store.validate_preference(key, spec["min"]), spec["min"])
            self.assertEqual(prefs_store.validate_preference(key, spec["default"]), spec["default"])
            self.assertEqual(prefs_store.validate_preference(key, spec["max"]), spec["max"])
            for bad in (spec["min"] - 1, spec["max"] + 1, str(spec["default"]), True, None, float(spec["default"])):
                with self.assertRaises(ValueError, msg=f"{key} should reject {bad!r}"):
                    prefs_store.validate_preference(key, bad)

    def test_bar_height_allows_large_bar_font_sizes(self):
        self.assertEqual(prefs_store.validate_preference("barHeight", 72), 72)
        with self.assertRaises(ValueError):
            prefs_store.validate_preference("barHeight", 73)


if __name__ == "__main__":
    unittest.main()
