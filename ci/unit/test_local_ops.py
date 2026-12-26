"""Unit tests for scripts/local_ops.py."""
import json
import os
import pathlib
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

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
            [
                sys.executable,
                "-c",
                "import sys, local_ops; "
                "leaked = [m for m in ('prefs_store', 'settings_schema', 'command_runner', 'subprocess', 'shutil') if m in sys.modules]; "
                "assert not leaked, f'eager imports leaked: {leaked}'",
            ],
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

    def test_launchpad_run_returns_non_blocking_job(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = pathlib.Path(tmpdir)
            cfg = tmp / "cfg"
            state = tmp / "state"
            (cfg / "lme-shell").mkdir(parents=True, exist_ok=True)
            (cfg / "lme-shell" / "settings.json").write_text(
                json.dumps({
                    "launchpadEnabled": True,
                    "launchpadEntries": {
                        "echo1": {"name": "Echo", "command": "true", "kind": "command", "terminal": False, "cwd": ""}
                    },
                }),
                encoding="utf-8",
            )
            with mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": str(cfg), "XDG_STATE_HOME": str(state)}):
                res = local_ops.dispatch("launchpadRun", {"id": "echo1"})
                self.assertTrue(res["ok"])
                self.assertFalse(res["job"]["running"])
                self.assertIsNotNone(res["job"]["pid"])
                self.assertIsNotNone(res["job"]["startedAt"])

    def test_launch_and_notify_test(self):
        with self.assertRaises(ValueError):
            local_ops.dispatch("launch", {"id": "../bad"})

        with mock.patch("local_ops.shutil.which", side_effect=lambda cmd: "/usr/bin/gtk-launch" if cmd == "gtk-launch" else None), \
             mock.patch("local_ops.subprocess.Popen") as popen_mock:
            res = local_ops.dispatch("launch", {"id": "org.gnome.Calculator.desktop"})
            self.assertEqual(res, {"ok": True, "message": "Launched org.gnome.Calculator.desktop"})
            popen_mock.assert_called_once_with(
                ["/usr/bin/gtk-launch", "org.gnome.Calculator.desktop"],
                start_new_session=True,
                stdin=local_ops.subprocess.DEVNULL,
                stdout=local_ops.subprocess.DEVNULL,
                stderr=local_ops.subprocess.DEVNULL,
                close_fds=True,
            )

        with mock.patch("local_ops.shutil.which", return_value="/usr/bin/notify-send"), \
             mock.patch("local_ops.subprocess.Popen") as popen_mock:
            res = local_ops.dispatch("notifyTest", {})
            self.assertEqual(res, {"ok": True, "message": "Test notification sent"})
            popen_mock.assert_called_once_with(
                ["/usr/bin/notify-send", "-a", "LME Shell", "LME Shell", "Test notification"],
                start_new_session=True,
                stdin=local_ops.subprocess.DEVNULL,
                stdout=local_ops.subprocess.DEVNULL,
                stderr=local_ops.subprocess.DEVNULL,
                close_fds=True,
            )

    def test_lyrics_store_and_json_store_refuse_escape_and_symlinks(self):
        repo = pathlib.Path(__file__).resolve().parents[2]
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            cache = root / "cache"
            outside = root / "outside"
            outside.mkdir()
            (outside / "keep.json").write_text("{}", encoding="utf-8")
            env = {**os.environ, "XDG_CACHE_HOME": str(cache)}
            payload = json.dumps({"directory": str(outside), "filename": "x", "raw": "", "status": "none"})
            subprocess.run(
                [sys.executable, str(repo / "scripts" / "lyrics.py"), "--store"],
                input=payload + "\n", text=True, env=env, capture_output=True, check=False,
            )
            self.assertFalse((outside / "x.json").exists())
            self.assertTrue((outside / "keep.json").exists())

            victim = root / "victim.json"
            link = root / "link.json"
            link.symlink_to(victim)
            proc = subprocess.run(
                [sys.executable, str(repo / "scripts" / "json_store.py"), "--path", str(link)],
                input='{"a":1}', text=True, capture_output=True, check=False,
            )
            self.assertNotEqual(proc.returncode, 0)
            self.assertFalse(victim.exists())

    def test_managed_command_exits_promptly_on_sigterm_without_polling(self):
        import signal
        import time
        repo = pathlib.Path(__file__).resolve().parents[2]
        proc = subprocess.Popen(
            [sys.executable, str(repo / "scripts" / "managed_command.py"),
             "--parent", str(os.getpid()), "--", sys.executable, "-c", "import time; time.sleep(30)"],
            start_new_session=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        time.sleep(0.15)
        t0 = time.monotonic()
        proc.send_signal(signal.SIGTERM)
        proc.wait(timeout=2.0)
        elapsed = time.monotonic() - t0
        self.assertLess(elapsed, 1.0)

    def test_latest_screenshot_finds_valid_png_and_rejects_stale_or_unsafe(self):
        import struct

        png_valid = (
            b"\x89PNG\r\n\x1a\n"
            + struct.pack(">I", 13)
            + b"IHDR"
            + struct.pack(">II", 1920, 1080)
            + b"\x08\x02\x00\x00\x00"
            + b"\x00\x00\x00\x00IEND\xaeB`\x82"
        )
        with tempfile.TemporaryDirectory() as tmp:
            home = pathlib.Path(tmp)
            shots = home / "Pictures" / "Screenshots"
            shots.mkdir(parents=True)
            outside = home / "outside.png"
            outside.write_bytes(png_valid)

            older = shots / "old.png"
            older.write_bytes(png_valid)
            os.utime(older, (1_700_000_000, 1_700_000_000))

            newer = shots / "fresh capture.png"
            newer.write_bytes(png_valid)
            now_s = 1_700_000_100
            os.utime(newer, (now_s, now_s))

            sym = shots / "symlink.png"
            sym.symlink_to(outside)

            with mock.patch.dict(os.environ, {"HOME": str(home)}):
                found = local_ops.dispatch("latestScreenshot", {"sinceMs": now_s * 1000})
                self.assertTrue(found["ok"])
                self.assertTrue(found["found"])
                self.assertEqual(found["name"], "fresh capture.png")
                self.assertEqual(found["width"], 1920)
                self.assertEqual(found["height"], 1080)
                self.assertTrue(found["url"].startswith("file://"))
                self.assertIn("fresh%20capture.png", found["url"])

                stale = local_ops.dispatch("latestScreenshot", {"sinceMs": (now_s + 10) * 1000})
                self.assertTrue(stale["ok"])
                self.assertFalse(stale["found"])

                exact = local_ops.dispatch("latestScreenshot", {"sinceMs": now_s * 1000, "path": str(newer)})
                self.assertTrue(exact["found"])
                self.assertEqual(exact["path"], str(newer.resolve()))

                missing = local_ops.dispatch("latestScreenshot", {"sinceMs": now_s * 1000, "path": str(shots / "missing.png")})
                self.assertTrue(missing["ok"])
                self.assertFalse(missing["found"])

                with self.assertRaises(ValueError):
                    local_ops.dispatch("latestScreenshot", {"path": str(outside)})

                with self.assertRaises(ValueError):
                    local_ops.dispatch("latestScreenshot", {"path": str(sym)})

    def test_latest_screenshot_rejects_truncated_png_and_prior_cancel_window(self):
        import struct

        png_ihdr_only = (
            b"\x89PNG\r\n\x1a\n"
            + struct.pack(">I", 13)
            + b"IHDR"
            + struct.pack(">II", 1280, 720)
            + b"\x08\x02\x00\x00\x00"
        )
        png_complete = png_ihdr_only + b"\x00\x00\x00\x00IEND\xaeB`\x82"
        with tempfile.TemporaryDirectory() as tmp:
            home = pathlib.Path(tmp)
            shots = home / "Pictures" / "Screenshots"
            shots.mkdir(parents=True)
            partial = shots / "partial.png"
            partial.write_bytes(png_ihdr_only)
            now_s = 1_700_000_200
            os.utime(partial, (now_s, now_s))

            with mock.patch.dict(os.environ, {"HOME": str(home)}):
                res_partial = local_ops.dispatch("latestScreenshot", {"sinceMs": now_s * 1000, "path": str(partial)})
                self.assertFalse(res_partial["found"])

                prev = shots / "prev.png"
                prev.write_bytes(png_complete)
                os.utime(prev, (now_s - 1, now_s - 1))
                res_prior_1s = local_ops.dispatch("latestScreenshot", {"sinceMs": now_s * 1000})
                self.assertFalse(res_prior_1s["found"])

                os.utime(prev, (now_s, now_s))
                res_excluded = local_ops.dispatch("latestScreenshot", {"sinceMs": now_s * 1000, "excludePath": str(prev.resolve())})
                self.assertFalse(res_excluded["found"])


if __name__ == "__main__":
    unittest.main()
