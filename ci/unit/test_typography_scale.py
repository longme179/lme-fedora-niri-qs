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


EXPECTED_WEIGHT_KEYS = (
    "bodyFontWeight",
    "headingFontWeight",
    "barFontWeight",
    "buttonFontWeight",
    "emphasisFontWeight",
)

EXPECTED_WEIGHT_CHOICES = (0, 300, 400, 500, 600, 700, 800)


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

    def test_theme_tokens_font_weight_registry_complete_and_portable(self):
        doc = json.loads((REPO_ROOT / "config/theme-tokens.json").read_text(encoding="utf-8"))
        self.assertIn("fontWeightChoices", doc, "config/theme-tokens.json must define fontWeightChoices")
        self.assertIn("fontWeights", doc, "config/theme-tokens.json must define fontWeights")

        choices = doc["fontWeightChoices"]
        self.assertEqual(tuple(item["value"] for item in choices), EXPECTED_WEIGHT_CHOICES)
        for item in choices:
            self.assertIsInstance(item["label"], str)
            self.assertTrue(item["label"].strip())

        specs = doc["fontWeights"]
        self.assertEqual(tuple(item["key"] for item in specs), EXPECTED_WEIGHT_KEYS)
        for spec in specs:
            key = spec["key"]
            for field in ("key", "role", "title", "default", "autoLabel"):
                self.assertIn(field, spec, f"{key} missing {field}")
            self.assertEqual(spec["default"], 0, f"{key} default must be 0 (Auto)")
            self.assertEqual(prefs_store.DEFAULT_PREFERENCES[key], 0, f"{key} default mismatch")
            self.assertIn(key, settings_schema.portable_keys(), f"{key} must be portable")
            self.assertIn(key, settings_schema.appearance_keys(), f"{key} must be in appearance profiles")

    def test_prefs_store_validates_font_weight_allowlist_and_profiles(self):
        specs = desktop_features.FONT_WEIGHT_SPECS
        self.assertEqual(set(specs.keys()), set(EXPECTED_WEIGHT_KEYS))
        self.assertEqual(desktop_features.ALLOWED_FONT_WEIGHTS, frozenset(EXPECTED_WEIGHT_CHOICES))

        for key in EXPECTED_WEIGHT_KEYS:
            for ok in EXPECTED_WEIGHT_CHOICES:
                self.assertEqual(prefs_store.validate_preference(key, ok), ok)
            for bad in (-1, 100, 200, 250, 450, 900, 999, "500", "bold", True, False, None, 500.0):
                with self.assertRaises(ValueError, msg=f"{key} should reject {bad!r}"):
                    prefs_store.validate_preference(key, bad)

        base_profile = {
            "name": "Crisp Serif",
            "accent": "#cc785c",
            "opacity": 1.0,
            "density": "comfortable",
            "animations": True,
        }
        migrated = desktop_features.appearance_profile(base_profile, prefs_store.validate_preference)
        for key in EXPECTED_WEIGHT_KEYS:
            self.assertEqual(migrated[key], 0)

        custom = desktop_features.appearance_profile(
            {
                **base_profile,
                "bodyFontWeight": 500,
                "headingFontWeight": 600,
                "barFontWeight": 600,
                "buttonFontWeight": 600,
                "emphasisFontWeight": 500,
            },
            prefs_store.validate_preference,
        )
        self.assertEqual(custom["bodyFontWeight"], 500)
        self.assertEqual(custom["headingFontWeight"], 600)
        self.assertEqual(custom["barFontWeight"], 600)
        self.assertEqual(custom["buttonFontWeight"], 600)
        self.assertEqual(custom["emphasisFontWeight"], 500)


if __name__ == "__main__":
    unittest.main()
