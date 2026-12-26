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
            [
                sys.executable,
                "-c",
                "import sys, platform_ops; "
                "leaked = [m for m in ('prefs_store', 'settings_schema', 'command_runner', 'subprocess', 'shutil', 'shlex') if m in sys.modules]; "
                "assert not leaked, f'eager imports leaked: {leaked}'",
            ],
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
            self.assertIn("tempC", data)
            self.assertIn("brightness", data)
            self.assertIn("charging", data)
            self.assertIn("rfkill", data)

    def test_system_probe_reads_sysfs(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            sysfs = pathlib.Path(tmpdir) / "sys"
            hwmon = sysfs / "class/hwmon/hwmon0"
            hwmon.mkdir(parents=True)
            (hwmon / "name").write_text("k10temp\n", encoding="utf-8")
            (hwmon / "temp1_label").write_text("Tctl\n", encoding="utf-8")
            (hwmon / "temp1_input").write_text("45200\n", encoding="utf-8")
            bl = sysfs / "class/backlight/intel_backlight"
            bl.mkdir(parents=True)
            (bl / "brightness").write_text("50\n", encoding="utf-8")
            (bl / "max_brightness").write_text("100\n", encoding="utf-8")
            rfkill = sysfs / "class/rfkill/rfkill0"
            rfkill.mkdir(parents=True)
            (rfkill / "type").write_text("bluetooth\n", encoding="utf-8")
            (rfkill / "soft").write_text("1\n", encoding="utf-8")
            (rfkill / "hard").write_text("0\n", encoding="utf-8")
            (sysfs / "class/power_supply").mkdir(parents=True)
            (sysfs / "bus/platform/devices").mkdir(parents=True)

            hw = platform_ops._HardwareAdapters(platform_ops.CommandRunner(), sysfs=sysfs)
            probe = platform_ops._system_probe(hw)
            self.assertEqual(probe["tempC"], 45.2)
            self.assertEqual(probe["brightness"], {"available": True, "percent": 50})
            self.assertEqual(probe["rfkill"], {"softBlocked": True, "hardBlocked": False})
            self.assertFalse(probe["charging"]["available"])

    def test_process_table_returns_list_and_count(self):
        res = platform_ops.dispatch("processTable", {})
        self.assertTrue(res["ok"])
        self.assertIsInstance(res["processes"], list)
        self.assertIsInstance(res["processCount"], int)
        self.assertGreater(res["processCount"], 0)
        first = res["processes"][0]
        self.assertEqual(set(first.keys()), {"pid", "name", "user", "cpu", "memoryBytes"})

    def test_power_profile_validation_and_set(self):
        bad = self._run_cli("powerProfile", {"value": "turbo"})
        self.assertEqual(bad.returncode, 1)
        data = json.loads(bad.stdout.strip())
        self.assertFalse(data["ok"])
        self.assertIn("Invalid power profile", data["message"])

        with tempfile.TemporaryDirectory() as tmpdir:
            env_patch = {
                "XDG_CONFIG_HOME": str(pathlib.Path(tmpdir) / "cfg"),
                "XDG_STATE_HOME": str(pathlib.Path(tmpdir) / "state"),
                "XDG_RUNTIME_DIR": str(pathlib.Path(tmpdir) / "run"),
            }
            with mock.patch.dict(os.environ, env_patch):
                with mock.patch.object(platform_ops._HardwareAdapters, "set_profile", return_value="Power profile: balanced") as set_mock:
                    res = platform_ops.dispatch("powerProfile", {"value": "balanced"})
                    self.assertTrue(res["ok"])
                    self.assertEqual(res["message"], "Power profile: balanced")
                    self.assertEqual(res["powerProfile"], "balanced")
                    set_mock.assert_called_once_with("balanced")

    def test_power_profile_rejects_unadvertised_and_detects_silent_revert(self):
        import battery_saver

        class FakeRunner:
            def __init__(self, active: str, advertised: list[str], *, sticky: bool = False):
                self.active = active
                self.advertised = advertised
                self.sticky = sticky

            def available(self, name: str) -> bool:
                return name == "busctl"

            def run(self, name: str, *args: str, **_kwargs):
                if args[:2] == ("--system", "get-property"):
                    prop = args[-1]
                    if prop == "ActiveProfile":
                        return f's "{self.active}"'
                    if prop == "Profiles":
                        parts = " ".join(f'1 "Profile" s "{p}"' for p in self.advertised)
                        return f"aa{{sv}} {len(self.advertised)} {parts}"
                    if prop == "PerformanceDegraded":
                        return 's "lap-detected"' if self.sticky else 's ""'
                if args[:2] == ("--system", "set-property") and args[-3] == "ActiveProfile":
                    if not self.sticky:
                        self.active = args[-1]
                    return ""
                raise AssertionError(f"Unexpected command: {name} {args}")

        hw_no_perf = battery_saver.HardwareAdapters(FakeRunner("balanced", ["power-saver", "balanced"]))
        self.assertEqual(hw_no_perf.profiles(), ["power-saver", "balanced"])
        with self.assertRaises(ValueError):
            hw_no_perf.set_profile("performance")

        hw_reverts = battery_saver.HardwareAdapters(FakeRunner("balanced", ["power-saver", "balanced", "performance"], sticky=True))
        with self.assertRaises(battery_saver.CommandError):
            hw_reverts.set_profile("performance")

        hw_ok = battery_saver.HardwareAdapters(FakeRunner("power-saver", ["power-saver", "balanced", "performance"]))
        self.assertEqual(hw_ok.set_profile("performance"), "Power profile: performance")
        state = hw_ok.profile_state()
        self.assertEqual(state, {
            "available": True,
            "profile": "performance",
            "profiles": ["power-saver", "balanced", "performance"],
            "degraded": "",
        })

    def test_battery_saver_restore_falls_back_to_balanced_if_original_disappeared(self):
        import battery_saver

        class FakeRunner:
            def available(self, _name: str) -> bool:
                return False

            def run(self, *_args, **_kwargs):
                return ""

        with tempfile.TemporaryDirectory() as tmpdir:
            state_path = pathlib.Path(tmpdir) / "battery-saver.json"
            current = {"profile": "performance", "available": ["power-saver", "balanced", "performance"]}

            def set_profile(val: str):
                current["profile"] = val

            saver = battery_saver.BatterySaver(
                FakeRunner(),
                state_path,
                outputs=lambda: [],
                read_brightness=lambda: None,
                set_brightness=lambda _v: None,
                read_profile=lambda: current["profile"],
                profiles=lambda: list(current["available"]),
                set_profile=set_profile,
            )
            on_state = saver.toggle(True, 70)
            self.assertTrue(on_state["active"])
            self.assertEqual(current["profile"], "power-saver")

            current["available"] = ["power-saver", "balanced"]
            off_state = saver.toggle(False, 70)
            self.assertFalse(off_state["active"])
            self.assertEqual(off_state["error"], "")
            self.assertEqual(current["profile"], "balanced")
            self.assertTrue(any("balanced" in w for w in off_state["warnings"]))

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

    def test_poweroff_reboot_logout(self):
        with mock.patch.object(platform_ops.CommandRunner, "run", return_value="") as run_mock:
            res_off = platform_ops.dispatch("poweroff", {})
            self.assertEqual(res_off, {"ok": True, "message": "Poweroff requested"})
            res_reb = platform_ops.dispatch("reboot", {})
            self.assertEqual(res_reb, {"ok": True, "message": "Reboot requested"})
            res_out = platform_ops.dispatch("logout", {})
            self.assertEqual(res_out, {"ok": True, "message": "Logout requested"})
            self.assertEqual(
                run_mock.call_args_list,
                [
                    mock.call("systemctl", "poweroff"),
                    mock.call("systemctl", "reboot"),
                    mock.call("niri", "msg", "action", "quit", "--skip-confirmation"),
                ],
            )

    def test_suspend_without_lock(self):
        with mock.patch.object(platform_ops.CommandRunner, "run", return_value="") as run_mock, \
             mock.patch("platform_ops.time.sleep") as sleep_mock:
            res = platform_ops.dispatch("suspend", {"lockBeforeSleep": False})
            self.assertEqual(res, {"ok": True, "message": "Suspend requested"})
            sleep_mock.assert_called_once_with(0.2)
            run_mock.assert_called_once_with("systemctl", "suspend", timeout=30)

    def test_open_settings_validates_and_spawns_detached(self):
        with self.assertRaises(ValueError):
            platform_ops.dispatch("openSettings", {"target": "unknown"})

        with mock.patch("platform_ops.shutil.which", return_value=None):
            with self.assertRaises(ValueError):
                platform_ops.dispatch("openSettings", {"target": "audio"})

        with mock.patch("platform_ops.shutil.which", return_value="/usr/bin/pavucontrol"), \
             mock.patch("platform_ops.subprocess.Popen") as popen_mock:
            res = platform_ops.dispatch("openSettings", {"target": "audio"})
            self.assertEqual(res, {"ok": True, "message": "Opened audio settings"})
            popen_mock.assert_called_once_with(
                ["/usr/bin/pavucontrol"],
                start_new_session=True,
                stdin=platform_ops.subprocess.DEVNULL,
                stdout=platform_ops.subprocess.DEVNULL,
                stderr=platform_ops.subprocess.DEVNULL,
                close_fds=True,
            )

    def test_desktop_edit_ipc(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("LME_SHELL_ENTRY", None)
            with mock.patch.object(platform_ops.CommandRunner, "run", return_value="true\n") as run_mock:
                res = platform_ops.dispatch("desktopEdit", {})
                self.assertEqual(res, {"ok": True, "message": "Desktop edit requested"})
                run_mock.assert_called_once_with("quickshell", "-c", "lme-shell", "ipc", "call", "shell", "desktopEdit")

        with mock.patch.dict(os.environ, {"LME_SHELL_ENTRY": "/tmp/shell.qml"}):
            with mock.patch.object(platform_ops.CommandRunner, "run", return_value="false\n") as run_mock:
                with self.assertRaises(ValueError):
                    platform_ops.dispatch("desktopEdit", {})
                run_mock.assert_called_once_with("quickshell", "-p", "/tmp/shell.qml", "ipc", "call", "shell", "desktopEdit")


if __name__ == "__main__":
    unittest.main()
