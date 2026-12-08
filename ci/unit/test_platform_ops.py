"""Unit tests for scripts/platform_ops.py."""
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
SCRIPTS_DIR = REPO_ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

import platform_ops  # noqa: E402


class PlatformOpsTests(unittest.TestCase):
    def _run_cli(self, op: str, payload: dict | None = None, env: dict | None = None) -> subprocess.CompletedProcess[str]:
        args = [sys.executable, "-u", str(SCRIPTS_DIR / "platform_ops.py"), "--op", op]
        if payload is not None:
            args.extend(["--payload", json.dumps(payload)])
        merged_env = dict(os.environ)
        if env:
            merged_env.update(env)
        return subprocess.run(args, cwd=str(REPO_ROOT), env=merged_env, capture_output=True, text=True, check=False)

    def test_no_desktop_backend_import_in_subprocess(self):
        proc = subprocess.run(
            [sys.executable, "-c", "import sys, platform_ops; assert 'desktop_backend' not in sys.modules"],
            cwd=str(SCRIPTS_DIR),
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stderr or proc.stdout)

    def test_platform_refresh_returns_version_and_battery_saver(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            env = {
                "XDG_CONFIG_HOME": str(pathlib.Path(tmpdir) / "cfg"),
                "XDG_STATE_HOME": str(pathlib.Path(tmpdir) / "state"),
            }
            res = self._run_cli("platformRefresh", {}, env=env)
            self.assertEqual(res.returncode, 0, msg=res.stderr)
            data = json.loads(res.stdout.strip())
            self.assertTrue(data["ok"])
            self.assertEqual(data["message"], "Compositor version checked")
            self.assertIn("niriVersion", data["platform"])
            self.assertIsInstance(data["platform"]["popupBlurSupported"], bool)
            self.assertIn("active", data["batterySaver"])

    def test_battery_saver_validation_and_toggle(self):
        bad = self._run_cli("batterySaver", {"enabled": "yes"})
        self.assertEqual(bad.returncode, 1)
        data = json.loads(bad.stdout.strip())
        self.assertFalse(data["ok"])
        self.assertIn("Battery saver must be enabled or disabled", data["message"])

        with tempfile.TemporaryDirectory() as tmpdir:
            env_patch = {
                "XDG_CONFIG_HOME": str(pathlib.Path(tmpdir) / "cfg"),
                "XDG_STATE_HOME": str(pathlib.Path(tmpdir) / "state"),
                "XDG_RUNTIME_DIR": str(pathlib.Path(tmpdir) / "run"),
            }
            with mock.patch.dict(os.environ, env_patch):
                with mock.patch.object(
                    platform_ops.BatterySaver,
                    "toggle",
                    return_value={"active": True, "busy": False, "error": "", "warnings": []},
                ):
                    res = platform_ops.dispatch("batterySaver", {"enabled": True})
                    self.assertTrue(res["ok"])
                    self.assertEqual(res["message"], "Battery saver enabled")
                    self.assertTrue(res["batterySaver"]["active"])

    def test_display_confirm_and_revert_validation(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            env = {
                "XDG_CONFIG_HOME": str(pathlib.Path(tmpdir) / "cfg"),
                "XDG_RUNTIME_DIR": str(pathlib.Path(tmpdir) / "run"),
            }
            res = self._run_cli("displayConfirm", {"token": "missing"}, env=env)
            self.assertEqual(res.returncode, 1)
            data = json.loads(res.stdout.strip())
            self.assertFalse(data["ok"])
            self.assertIn("expired", data["message"])

    def test_display_confirm_saves_layout_when_kept(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            env_patch = {
                "XDG_CONFIG_HOME": str(pathlib.Path(tmpdir) / "cfg"),
                "XDG_RUNTIME_DIR": str(pathlib.Path(tmpdir) / "run"),
            }
            sample_layout = [{"name": "eDP-1", "width": 1920, "height": 1080, "refresh": 60000, "scale": 1.0, "x": 0, "y": 0}]
            with mock.patch.dict(os.environ, env_patch):
                with mock.patch.object(platform_ops.DisplayControl, "decide", return_value=sample_layout), \
                     mock.patch.object(platform_ops.DisplayControl, "snapshot", return_value={"outputs": [], "preview": {}}):
                    res = platform_ops.dispatch("displayConfirm", {"token": "tok"})
                    self.assertTrue(res["ok"])
                    self.assertEqual(res["message"], "Display layout saved")
                    self.assertEqual(platform_ops.Preferences().values["displayLayout"], sample_layout)


if __name__ == "__main__":
    unittest.main()
