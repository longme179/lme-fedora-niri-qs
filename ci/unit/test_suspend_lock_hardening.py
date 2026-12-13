"""Unit tests for suspend/resume lockscreen handshake and settle hardening."""
import pathlib
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "scripts"))

import idle_control  # noqa: E402
import platform_ops  # noqa: E402


class WaitPostLockSettleTests(unittest.TestCase):
    def test_clamps_to_remaining_deadline(self):
        with mock.patch("idle_control.time.monotonic", return_value=10.0), \
             mock.patch("idle_control.time.sleep") as sleep_mock:
            idle_control.wait_post_lock_settle(deadline=10.2, duration=0.5)
        sleep_mock.assert_called_once()
        self.assertAlmostEqual(sleep_mock.call_args[0][0], 0.2, places=3)

    def test_skips_sleep_when_deadline_expired(self):
        with mock.patch("idle_control.time.monotonic", return_value=10.5), \
             mock.patch("idle_control.time.sleep") as sleep_mock:
            idle_control.wait_post_lock_settle(deadline=10.2, duration=0.5)
        sleep_mock.assert_not_called()


class PrepareSleepTests(unittest.TestCase):
    def setUp(self):
        import os
        import tempfile
        self._tmp = tempfile.TemporaryDirectory()
        self._env = mock.patch.dict(os.environ, {"XDG_RUNTIME_DIR": self._tmp.name})
        self._env.start()

    def tearDown(self):
        self._env.stop()
        self._tmp.cleanup()

    def test_waits_for_ready_and_post_lock_settle_within_budget(self):
        ipc_calls = []

        def fake_ipc(fn, *args, timeout=3.0):
            ipc_calls.append(fn)
            if fn == "prepareSleep":
                return "locking"
            if fn == "status":
                return "secure"
            if fn == "ready":
                return "secure" if ipc_calls.count("ready") == 1 else "ready"
            return None

        with mock.patch("idle_control.swaylock_engaged", return_value=False), \
             mock.patch("idle_control.shutil.which", return_value="/usr/bin/swaylock"), \
             mock.patch("idle_control.lock_ipc", side_effect=fake_ipc), \
             mock.patch("idle_control.time.sleep") as sleep_mock:
            idle_control.prepare_sleep()

        self.assertIn("ready", ipc_calls)
        self.assertTrue(any(call[0][0] == idle_control.POST_LOCK_SETTLE or call[0][0] <= idle_control.POST_LOCK_SETTLE for call in sleep_mock.call_args_list))

    def test_degrades_cleanly_when_ready_ipc_unavailable(self):
        def fake_ipc(fn, *args, timeout=3.0):
            if fn == "prepareSleep":
                return "secure"
            if fn == "ready":
                return None
            return None

        with mock.patch("idle_control.swaylock_engaged", return_value=False), \
             mock.patch("idle_control.shutil.which", return_value="/usr/bin/swaylock"), \
             mock.patch("idle_control.lock_ipc", side_effect=fake_ipc), \
             mock.patch("idle_control.wait_post_lock_settle") as settle_mock:
            idle_control.prepare_sleep()

        settle_mock.assert_called_once()
        self.assertEqual(settle_mock.call_args[0][1], idle_control.POST_SECURE_INPUT_SETTLE)

    def test_duplicate_prepare_sleep_within_window_skips_second_handshake(self):
        import os
        import tempfile
        with tempfile.TemporaryDirectory() as tmp, \
             mock.patch.dict(os.environ, {"XDG_RUNTIME_DIR": tmp}), \
             mock.patch("idle_control.swaylock_engaged", return_value=False), \
             mock.patch("idle_control.shutil.which", return_value="/usr/bin/swaylock"), \
             mock.patch("idle_control.lock_ipc", side_effect=["secure", "ready", "secure"]) as ipc_mock, \
             mock.patch("idle_control.wait_post_lock_settle") as settle_mock:
            idle_control.prepare_sleep()
            idle_control.prepare_sleep()
        self.assertEqual(settle_mock.call_count, 1)
        self.assertEqual([c[0][0] for c in ipc_mock.call_args_list], ["prepareSleep", "ready", "status"])


class PlatformOpsSuspendTests(unittest.TestCase):
    def test_suspend_calls_prepare_sleep_when_not_secure(self):
        with mock.patch.object(platform_ops.CommandRunner, "run", return_value="") as run_mock, \
             mock.patch("platform_ops.idle_control.lock_ipc", return_value="unlocked"), \
             mock.patch("platform_ops.idle_control.prepare_sleep") as prep_mock, \
             mock.patch("platform_ops.idle_control.wait_post_lock_settle") as settle_mock:
            res = platform_ops.dispatch("suspend", {"lockBeforeSleep": True})
        self.assertTrue(res["ok"])
        self.assertEqual(res["message"], "Suspend requested after locking")
        prep_mock.assert_called_once_with()
        settle_mock.assert_not_called()
        run_mock.assert_called_once_with("systemctl", "suspend", timeout=30)

    def test_suspend_settles_when_already_secure(self):
        with mock.patch.object(platform_ops.CommandRunner, "run", return_value="") as run_mock, \
             mock.patch("platform_ops.idle_control.lock_ipc", return_value="secure"), \
             mock.patch("platform_ops.idle_control.prepare_sleep") as prep_mock, \
             mock.patch("platform_ops.idle_control.wait_post_lock_settle") as settle_mock:
            res = platform_ops.dispatch("suspend", {"lockBeforeSleep": True})
        self.assertTrue(res["ok"])
        self.assertEqual(res["message"], "Suspend requested after locking")
        prep_mock.assert_not_called()
        settle_mock.assert_called_once_with(duration=idle_control.POST_SECURE_INPUT_SETTLE)
        run_mock.assert_called_once_with("systemctl", "suspend", timeout=30)

    def test_suspend_falls_back_to_secure_lock_when_ipc_unavailable(self):
        with mock.patch.object(platform_ops.CommandRunner, "run", return_value="") as run_mock, \
             mock.patch("platform_ops.idle_control.lock_ipc", return_value=None), \
             mock.patch("platform_ops.idle_control.secure_lock") as lock_mock, \
             mock.patch("platform_ops.idle_control.wait_post_lock_settle") as settle_mock:
            res = platform_ops.dispatch("suspend", {"lockBeforeSleep": True})
        self.assertTrue(res["ok"])
        self.assertEqual(res["message"], "Suspend requested after locking")
        lock_mock.assert_called_once_with()
        settle_mock.assert_called_once_with(duration=0.35)
        run_mock.assert_called_once_with("systemctl", "suspend", timeout=30)


if __name__ == "__main__":
    unittest.main()
