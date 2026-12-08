"""Unit tests for the recording-scoped supervisor CLI in screen_recording.py."""
import io
import json
import pathlib
import subprocess
import sys
import unittest

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
SCRIPTS_DIR = REPO_ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

import screen_recording  # noqa: E402


class FakeRecorder:
    def __init__(self, *, start_error: Exception | None = None):
        self.start_error = start_error
        self.closed = False
        self.stopped = False
        self.start_calls = []
        self._state = {"active": False, "owned": False, "preparing": False, "finishing": False, "error": ""}

    def state(self):
        return dict(self._state)

    def start(self, folder, mode, output, audio, encoder, container="mkv", video_codec="auto", fps=30, bitrate=12000):
        self.start_calls.append((folder, mode, output, audio, encoder, container, video_codec, fps, bitrate))
        if self.start_error is not None:
            self._state["error"] = str(self.start_error)
            raise self.start_error
        self._state = {
            "active": True,
            "owned": True,
            "preparing": False,
            "finishing": False,
            "error": "",
            "path": f"{folder}/rec.{container}",
        }
        return f"Recording requested: {folder}/rec.{container}"

    def stop(self):
        self.stopped = True
        self._state.update(active=False, owned=False)
        return "Saved recording: /tmp/rec.mkv"

    def close(self):
        self.closed = True


class RecordingSupervisorTests(unittest.TestCase):
    def test_standalone_no_desktop_backend_import(self):
        proc = subprocess.run(
            [
                sys.executable,
                "-c",
                "import sys; import screen_recording; assert 'desktop_backend' not in sys.modules",
            ],
            cwd=str(SCRIPTS_DIR),
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stderr or proc.stdout)

    def test_supervisor_lifecycle_state_started_stop_stopped(self):
        recorder = FakeRecorder()
        stdin = io.StringIO("stop\n")
        stdout = io.StringIO()
        args_dict = {
            "folder": "/tmp/videos",
            "mode": "output",
            "output": "DP-1",
            "audio": "none",
            "encoder": "auto",
            "container": "mkv",
            "codec": "auto",
            "fps": 60,
            "bitrate": 12000,
        }

        rc = screen_recording.run_supervisor(
            args_dict,
            recorder=recorder,
            stdin=stdin,
            stdout=stdout,
            tick_interval=0.05,
        )

        self.assertEqual(rc, 0)
        self.assertTrue(recorder.stopped)
        self.assertTrue(recorder.closed)
        events = [json.loads(line) for line in stdout.getvalue().strip().splitlines()]
        self.assertEqual(events[0]["event"], "state")
        self.assertTrue(events[0]["state"]["preparing"])
        self.assertEqual(events[1]["event"], "started")
        self.assertIn("Recording requested:", events[1]["message"])
        self.assertEqual(events[-1]["event"], "stopped")
        self.assertTrue(events[-1]["ok"])
        self.assertEqual(events[-1]["message"], "Saved recording: /tmp/rec.mkv")

    def test_supervisor_start_failure_emits_stopped_error(self):
        recorder = FakeRecorder(start_error=ValueError("wf-recorder unavailable"))
        stdin = io.StringIO("")
        stdout = io.StringIO()

        rc = screen_recording.run_supervisor(
            {"folder": "/tmp", "mode": "output", "output": "DP-1"},
            recorder=recorder,
            stdin=stdin,
            stdout=stdout,
            tick_interval=0.05,
        )

        self.assertEqual(rc, 1)
        self.assertTrue(recorder.closed)
        events = [json.loads(line) for line in stdout.getvalue().strip().splitlines()]
        self.assertEqual([e["event"] for e in events], ["state", "stopped"])
        self.assertFalse(events[1]["ok"])
        self.assertIn("wf-recorder unavailable", events[1]["message"])


if __name__ == "__main__":
    unittest.main()
