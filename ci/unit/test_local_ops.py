"""Unit tests for scripts/local_ops.py."""
import json
import os
import pathlib
import stat
import subprocess
import sys
import tempfile
import unittest

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
SCRIPTS_DIR = REPO_ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

import local_ops  # noqa: E402


class LocalOpsTests(unittest.TestCase):
    def _run_cli(self, op: str, payload: dict | None = None, env: dict | None = None) -> subprocess.CompletedProcess[str]:
        args = [sys.executable, "-u", str(SCRIPTS_DIR / "local_ops.py"), "--op", op]
        if payload is not None:
            args.extend(["--payload", json.dumps(payload)])
        merged_env = dict(os.environ)
        if env:
            merged_env.update(env)
        return subprocess.run(args, cwd=str(REPO_ROOT), env=merged_env, capture_output=True, text=True, check=False)

    def test_no_desktop_backend_import_in_subprocess(self):
        proc = subprocess.run(
            [sys.executable, "-c", "import sys, local_ops; assert 'desktop_backend' not in sys.modules"],
            cwd=str(SCRIPTS_DIR),
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stderr or proc.stdout)

    def test_calculate_happy_and_invalid(self):
        ok = self._run_cli("calculate", {"query": "2 + 3 * 4"})
        self.assertEqual(ok.returncode, 0, msg=ok.stderr)
        data = json.loads(ok.stdout.strip())
        self.assertTrue(data["ok"])
        self.assertEqual(data["message"], "14")
        self.assertEqual(data["query"], "2 + 3 * 4")

        bad = self._run_cli("calculate", {"query": "import os"})
        self.assertEqual(bad.returncode, 1)
        self.assertFalse(json.loads(bad.stdout.strip())["ok"])

    def test_copy_text_validation(self):
        bad = self._run_cli("copyText", {"text": 123})
        self.assertEqual(bad.returncode, 1)
        self.assertEqual(json.loads(bad.stdout.strip())["message"], "Invalid copy text")

    def test_notes_init_creates_0600_and_rejects_symlink(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            state = pathlib.Path(tmpdir) / "state"
            env = {"XDG_STATE_HOME": str(state)}
            ok = self._run_cli("notesInit", {}, env=env)
            self.assertEqual(ok.returncode, 0, msg=ok.stderr)
            self.assertEqual(json.loads(ok.stdout.strip())["message"], "Notes storage ready")
            notes = state / "lme-shell" / "notes.txt"
            self.assertTrue(notes.is_file())
            self.assertEqual(stat.S_IMODE(notes.stat().st_mode), 0o600)

            notes.unlink()
            notes.symlink_to(pathlib.Path(tmpdir) / "target.txt")
            bad = self._run_cli("notesInit", {}, env=env)
            self.assertEqual(bad.returncode, 1)
            self.assertIn("regular file", json.loads(bad.stdout.strip())["message"])

    def test_notification_save_and_load_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            env = {
                "XDG_CONFIG_HOME": str(pathlib.Path(tmpdir) / "cfg"),
                "XDG_STATE_HOME": str(pathlib.Path(tmpdir) / "state"),
            }
            entries = [
                {
                    "id": "n1",
                    "appName": "App",
                    "summary": "Hello",
                    "body": "World",
                    "timestamp": 1700000000.0,
                    "urgency": 5,
                    "imagePath": "/tmp/icon.png",
                    "transient": False,
                },
                {
                    "id": "n2",
                    "appName": "App",
                    "summary": "Skip",
                    "body": "Transient",
                    "timestamp": 1700000001.0,
                    "urgency": 1,
                    "transient": True,
                },
            ]
            save_res = self._run_cli("notificationSave", {"entries": entries}, env=env)
            self.assertEqual(save_res.returncode, 0, msg=save_res.stderr)
            self.assertEqual(json.loads(save_res.stdout.strip()), {"ok": True, "message": ""})

            load_res = self._run_cli("notificationLoad", {}, env=env)
            self.assertEqual(load_res.returncode, 0, msg=load_res.stderr)
            loaded = json.loads(load_res.stdout.strip())
            self.assertTrue(loaded["ok"])
            self.assertEqual(len(loaded["notificationHistory"]), 1)
            self.assertEqual(loaded["notificationHistory"][0]["id"], "n1")
            self.assertEqual(loaded["notificationHistory"][0]["urgency"], 2)

            bad = self._run_cli("notificationSave", {"entries": "not-a-list"}, env=env)
            self.assertEqual(bad.returncode, 1)

    def test_launcher_history_clear_and_launchpad_disabled(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            env = {
                "XDG_CONFIG_HOME": str(pathlib.Path(tmpdir) / "cfg"),
                "XDG_STATE_HOME": str(pathlib.Path(tmpdir) / "state"),
            }
            res = self._run_cli("launcherHistoryClear", {}, env=env)
            self.assertEqual(res.returncode, 0, msg=res.stderr)
            data = json.loads(res.stdout.strip())
            self.assertTrue(data["ok"])
            self.assertEqual(data["message"], "Launcher usage history cleared")

            lp_missing = self._run_cli("launchpadRun", {"id": "foo"}, env=env)
            self.assertEqual(lp_missing.returncode, 1)
            self.assertIn("no longer exists", json.loads(lp_missing.stdout.strip())["message"])

            cfg_dir = pathlib.Path(tmpdir) / "cfg" / "lme-shell"
            cfg_dir.mkdir(parents=True, exist_ok=True)
            (cfg_dir / "settings.json").write_text(json.dumps({"launchpadEnabled": False}), encoding="utf-8")
            lp_disabled = self._run_cli("launchpadRun", {"id": "foo"}, env=env)
            self.assertEqual(lp_disabled.returncode, 1)
            self.assertIn("disabled", json.loads(lp_disabled.stdout.strip())["message"])


if __name__ == "__main__":
    unittest.main()
