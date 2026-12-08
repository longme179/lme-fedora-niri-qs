"""Unit tests for the standalone session_restore host."""
import contextlib
import io
import json
import pathlib
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
SCRIPTS_DIR = REPO_ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

import prefs_store  # noqa: E402
import session_restore  # noqa: E402


class SessionRestoreTests(unittest.TestCase):
    def test_standalone_no_desktop_backend_import(self):
        proc = subprocess.run(
            [
                sys.executable,
                "-c",
                "import sys; import session_restore; assert 'desktop_backend' not in sys.modules",
            ],
            cwd=str(SCRIPTS_DIR),
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stderr or proc.stdout)

    def test_no_wallpaper_skips_wallpaper_restore(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmpdir_path = pathlib.Path(tmpdir)
            wp = tmpdir_path / "wall.png"
            wp.write_bytes(b"png")
            settings_path = tmpdir_path / "settings.json"
            settings_path.write_text(json.dumps({"wallpaper": str(wp)}), encoding="utf-8")

            runner = mock.MagicMock()
            prefs = prefs_store.Preferences(settings_path)
            wallpapers = mock.MagicMock()
            displays = mock.MagicMock()
            battery_saver = mock.MagicMock()
            battery_saver.snapshot.return_value = {"active": False}
            battery_saver.guard.return_value = contextlib.nullcontext()

            with mock.patch.object(
                session_restore,
                "_build_services",
                return_value=(runner, prefs, wallpapers, displays, battery_saver),
            ):
                rc = session_restore.main(["--restore-session", "--no-wallpaper", "--path", str(settings_path)])

            self.assertEqual(rc, 0)
            wallpapers.apply.assert_not_called()

    def test_battery_saver_active_skips_display_restore(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            settings_path = pathlib.Path(tmpdir) / "settings.json"
            runner = mock.MagicMock()
            prefs = prefs_store.Preferences(settings_path)
            wallpapers = mock.MagicMock()
            displays = mock.MagicMock()
            battery_saver = mock.MagicMock()
            battery_saver.snapshot.return_value = {"active": True}

            stderr = io.StringIO()
            with mock.patch.object(
                session_restore,
                "_build_services",
                return_value=(runner, prefs, wallpapers, displays, battery_saver),
            ), mock.patch("sys.stderr", stderr):
                rc = session_restore.main(["--restore-displays", "--path", str(settings_path)])

            self.assertEqual(rc, 0)
            self.assertIn("Battery saver is active", stderr.getvalue())
            displays.outputs.assert_not_called()

    def test_missing_wallpaper_warns_and_exits_zero(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmpdir_path = pathlib.Path(tmpdir)
            missing_wp = tmpdir_path / "does-not-exist.png"
            settings_path = tmpdir_path / "settings.json"
            settings_path.write_text(json.dumps({"wallpaper": str(missing_wp)}), encoding="utf-8")

            runner = mock.MagicMock()
            prefs = prefs_store.Preferences(settings_path)
            # Force-inject missing wallpaper path as if file was removed after saving
            prefs.values["wallpaper"] = str(missing_wp)
            wallpapers = mock.MagicMock()
            displays = mock.MagicMock()
            battery_saver = mock.MagicMock()
            battery_saver.snapshot.return_value = {"active": False}
            battery_saver.guard.return_value = contextlib.nullcontext()

            stderr = io.StringIO()
            with mock.patch.object(
                session_restore,
                "_build_services",
                return_value=(runner, prefs, wallpapers, displays, battery_saver),
            ), mock.patch("sys.stderr", stderr):
                rc = session_restore.main(["--restore-session", "--path", str(settings_path)])

            self.assertEqual(rc, 0)
            self.assertIn("saved wallpaper is unavailable", stderr.getvalue())
            wallpapers.apply.assert_not_called()


if __name__ == "__main__":
    unittest.main()
