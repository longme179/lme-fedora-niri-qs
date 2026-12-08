"""Unit tests for Phase 2 efficiency optimizations."""
import json
import os
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "scripts"))

import battery_saver  # noqa: E402
import clipboard  # noqa: E402


class FakeRunner:
    def __init__(self):
        self.calls = []

    def available(self, _name):
        return False

    def run(self, name, *args, **_kwargs):
        self.calls.append((name, args))
        return ""


class ClipboardPrefsTests(unittest.TestCase):
    def test_preferences_validates_without_settings_schema(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = pathlib.Path(tmp) / "lme-shell"
            cfg.mkdir()
            (cfg / "settings.json").write_text(json.dumps({
                "clipboardEnabled": False, "clipboardImages": "bad", "clipboardLimit": 250
            }), encoding="utf-8")
            with mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": tmp}):
                result = clipboard.preferences()
        self.assertEqual(result, {"clipboardEnabled": False, "clipboardImages": True, "clipboardLimit": 250})


class BatterySaverCacheTests(unittest.TestCase):
    def test_load_uses_mtime_cache_when_file_unchanged(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / "battery-saver.json"
            saver = battery_saver.BatterySaver(
                FakeRunner(), path, outputs=lambda: [], read_brightness=lambda: None,
                set_brightness=lambda _v: None, read_profile=lambda: None,
                profiles=lambda: [], set_profile=lambda _v: None,
            )
            self.assertIsNone(saver._load())
            doc = {"version": 1, "active": False, "socket": "", "error": "", "warnings": [],
                   "original": {"displays": [], "brightness": None, "profile": None},
                   "pending": {"displays": [], "brightness": False, "profile": False}}
            path.write_text(json.dumps(doc), encoding="utf-8")
            first = saver._load()
            with mock.patch.object(pathlib.Path, "read_text", side_effect=AssertionError("re-read unchanged file")):
                second = saver._load()
            self.assertIs(first, second)


if __name__ == "__main__":
    unittest.main()
