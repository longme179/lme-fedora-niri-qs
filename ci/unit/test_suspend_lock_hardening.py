"""Unit tests for suspend/resume lockscreen handshake and settle hardening."""
import pathlib
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "scripts"))

import desktop_backend  # noqa: E402
import idle_control  # noqa: E402
from test_no_system_probes import make_backend  # noqa: E402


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


class DesktopBackendSuspendTests(unittest.TestCase):
    def test_lock_session_suspend_calls_prepare_sleep_when_not_secure(self):
        backend, runner = make_backend(no_system_probes=True, no_native_overlap=True)
        with mock.patch("desktop_backend.lock_ipc", return_value="unlocked"), \
             mock.patch("desktop_backend.prepare_sleep") as prep_mock, \
             mock.patch("desktop_backend.wait_post_lock_settle") as settle_mock:
            result = backend.lock_session(suspend=True)
        prep_mock.assert_called_once_with()
        settle_mock.assert_not_called()
        self.assertIn("systemctl", runner.calls)
        self.assertEqual(result, "Suspend requested after locking")

    def test_lock_session_suspend_settles_when_already_secure(self):
        backend, runner = make_backend(no_system_probes=True, no_native_overlap=True)
        with mock.patch("desktop_backend.lock_ipc", return_value="secure"), \
             mock.patch("desktop_backend.prepare_sleep") as prep_mock, \
             mock.patch("desktop_backend.wait_post_lock_settle") as settle_mock:
            result = backend.lock_session(suspend=True)
        prep_mock.assert_not_called()
        settle_mock.assert_called_once_with(duration=desktop_backend.POST_SECURE_INPUT_SETTLE)
        self.assertIn("systemctl", runner.calls)
        self.assertEqual(result, "Suspend requested after locking")


class IdleControlSuspendTests(unittest.TestCase):
    def test_suspend_session_calls_prepare_sleep_when_not_secure(self):
        with mock.patch("idle_control.lock_ipc", return_value="unlocked"), \
             mock.patch("idle_control.prepare_sleep") as prep_mock, \
             mock.patch("idle_control.wait_post_lock_settle") as settle_mock, \
             mock.patch("idle_control.subprocess.run") as run_mock:
            result = idle_control.suspend_session(lock_before_sleep=True)
        prep_mock.assert_called_once_with()
        settle_mock.assert_not_called()
        run_mock.assert_called_once_with(["systemctl", "suspend"], check=True, timeout=30)
        self.assertEqual(result, "Suspend requested after locking")

    def test_suspend_session_settles_when_already_secure(self):
        with mock.patch("idle_control.lock_ipc", return_value="secure"), \
             mock.patch("idle_control.prepare_sleep") as prep_mock, \
             mock.patch("idle_control.wait_post_lock_settle") as settle_mock, \
             mock.patch("idle_control.subprocess.run") as run_mock:
            result = idle_control.suspend_session(lock_before_sleep=True)
        prep_mock.assert_not_called()
        settle_mock.assert_called_once_with(duration=idle_control.POST_SECURE_INPUT_SETTLE)
        run_mock.assert_called_once_with(["systemctl", "suspend"], check=True, timeout=30)
        self.assertEqual(result, "Suspend requested after locking")

    def test_suspend_session_falls_back_to_swaylock_when_ipc_missing(self):
        with mock.patch("idle_control.lock_ipc", return_value=None), \
             mock.patch("idle_control.secure_lock") as lock_mock, \
             mock.patch("idle_control.wait_post_lock_settle") as settle_mock, \
             mock.patch("idle_control.subprocess.run") as run_mock:
            result = idle_control.suspend_session(lock_before_sleep=True)
        lock_mock.assert_called_once_with()
        settle_mock.assert_called_once_with(duration=0.35)
        run_mock.assert_called_once_with(["systemctl", "suspend"], check=True, timeout=30)
        self.assertEqual(result, "Suspend requested after locking")

    def test_suspend_session_no_lock(self):
        with mock.patch("idle_control.time.sleep") as sleep_mock, \
             mock.patch("idle_control.subprocess.run") as run_mock:
            result = idle_control.suspend_session(lock_before_sleep=False)
        sleep_mock.assert_called_once_with(0.2)
        run_mock.assert_called_once_with(["systemctl", "suspend"], check=True, timeout=30)
        self.assertEqual(result, "Suspend requested")


if __name__ == "__main__":
    unittest.main()
