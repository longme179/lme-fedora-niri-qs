"""Unit tests for Phase 2 backend/watcher efficiency optimizations."""
import io
import json
import os
import pathlib
import sys
import tempfile
import types
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "scripts"))

import action_pending  # noqa: E402
import battery_saver  # noqa: E402
import clipboard  # noqa: E402
import desktop_backend  # noqa: E402
import prefs_watcher  # noqa: E402
from test_no_system_probes import FakePrefs, FakeRunner, make_backend  # noqa: E402


class NativeOverlapTests(unittest.TestCase):
    def test_no_native_overlap_skips_redundant_probes_and_notification_history(self):
        backend, _runner = make_backend(no_system_probes=True, no_native_overlap=True)
        backend.notification_history = [{"id": "n1", "appName": "App", "summary": "Hi", "body": "Body", "timestamp": 1, "urgency": 1}]
        with mock.patch.object(backend, "battery", side_effect=AssertionError("battery probed")), \
             mock.patch.object(backend, "cpu_memory", side_effect=AssertionError("cpu_memory probed")), \
             mock.patch.object(backend, "bluetooth", side_effect=AssertionError("bluetooth probed")), \
             mock.patch.object(backend, "privacy", side_effect=AssertionError("privacy probed")), \
             mock.patch.object(backend, "niri_state", side_effect=AssertionError("niri_state probed")), \
             mock.patch.object(backend, "bluetooth_rfkill", return_value={"available": False, "enabled": False, "adapters": [], "devices": [], "batteries": [], "adapter": "", "softBlocked": False, "hardBlocked": False}):
            first = backend.snapshot()
            second = backend.snapshot()
        self.assertIn("notificationHistory", first)
        self.assertNotIn("notificationHistory", second)
        self.assertIsNone(first["system"]["battery"])
        self.assertIsNone(first["system"]["cpu"])
        self.assertEqual(first["apps"], [])
        self.assertEqual(first["launcherUsage"], {})

    def test_emit_deduplicates_unchanged_idle_snapshots(self):
        backend, _runner = make_backend(no_system_probes=True, no_native_overlap=True)
        fixed = {"apps": [], "niri": {"available": False, "workspaces": [], "windows": []}, "system": {"tempC": 42}}
        buf = io.StringIO()
        with mock.patch.object(backend, "snapshot", return_value=fixed), mock.patch("sys.stdout", buf):
            self.assertTrue(action_pending.emit(backend, "", force=True))
            self.assertFalse(action_pending.emit(backend, "", force=False))
            self.assertTrue(action_pending.emit(backend, "", force=True))
        lines = [line for line in buf.getvalue().splitlines() if line]
        self.assertEqual(len(lines), 2)


class InotifyPrefsWatcherTests(unittest.TestCase):
    def test_inotify_detects_atomic_replace_without_polling(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / "settings.json"
            path.write_text('{"opacity": 0.9}\n', encoding="utf-8")
            prefs = desktop_backend.Preferences(path)
            watcher = prefs_watcher.PrefsWatcher(path, prefs, lambda: None)
            try:
                self.assertTrue(watcher.setup_inotify())
                self.assertGreaterEqual(watcher.inotify_fd, 0)
                tmp_file = pathlib.Path(tmp) / ".tmp-settings"
                tmp_file.write_text('{"opacity": 0.8}\n', encoding="utf-8")
                os.replace(tmp_file, path)
                self.assertTrue(watcher.process_inotify())
                self.assertAlmostEqual(prefs.values["opacity"], 0.8)
                # No second event when nothing changed.
                self.assertFalse(watcher.process_inotify())
            finally:
                watcher.stop()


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
