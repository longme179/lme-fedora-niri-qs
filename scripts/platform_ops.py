#!/usr/bin/env python3
"""Standalone one-shot CLI for platform, display, battery-saver, and glass-blur actions."""
# SPDX-License-Identifier: AGPL-3.0-or-later
from __future__ import annotations

from itertools import islice
import json
import math
import os
from pathlib import Path
import sys
import time


def _lazy(name: str):
    if name in globals():
        return globals()[name]
    if name == "BatterySaver":
        from battery_saver import BatterySaver as sym
    elif name == "brightness_state":
        from battery_saver import brightness_state as sym
    elif name == "ChargeControl":
        from charge_control import ChargeControl as sym
    elif name == "CommandError":
        from storage import CommandError as sym
    elif name == "CommandRunner":
        from command_runner import CommandRunner as sym
    elif name == "DisplayControl":
        from display_control import DisplayControl as sym
    elif name == "idle_control":
        import idle_control as sym
    elif name == "liquid_glass":
        import liquid_glass as sym
    elif name == "Preferences":
        from prefs_store import Preferences as sym
    elif name == "pwd":
        import pwd as sym
    elif name == "re":
        import re as sym
    elif name == "shlex":
        import shlex as sym
    elif name == "shutil":
        import shutil as sym
    elif name == "subprocess":
        import subprocess as sym
    else:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    globals()[name] = sym
    return sym


def __getattr__(name: str):
    return _lazy(name)


def _config_dir() -> Path:
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "lme-shell"

POWER_PROFILE_SERVICES = (
    ("org.freedesktop.UPower.PowerProfiles", "/org/freedesktop/UPower/PowerProfiles", "org.freedesktop.UPower.PowerProfiles"),
    ("net.hadess.PowerProfiles", "/net/hadess/PowerProfiles", "net.hadess.PowerProfiles"),
)
POWER_PROFILES = {"power-saver", "balanced", "performance"}


def _try_run(runner, name: str, *args: str) -> str | None:
    if not runner.available(name):
        return None
    try:
        return runner.run(name, *args)
    except _lazy("CommandError"):
        return None


def _read_sysfs(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8").strip()
    except (OSError, UnicodeError):
        return None


class _HardwareAdapters:
    """Brightness and power-profile adapters matching desktop_backend without importing it."""

    def __init__(self, runner, sysfs: Path = Path("/sys")) -> None:
        self.runner = runner
        self.sysfs = sysfs
        self.power_profile_provider: tuple[str, ...] | None = None

    def read_brightness(self) -> dict | None:
        devices = list((self.sysfs / "class/backlight").glob("*"))
        if len(devices) == 1:
            device = devices[0]
            try:
                current = int(_read_sysfs(device / "brightness") or "")
                maximum = int(_read_sysfs(device / "max_brightness") or "")
                if maximum > 0 and 0 <= current <= maximum:
                    return {"device": device.name, "current": current, "maximum": maximum}
            except ValueError:
                pass
        elif len(devices) == 0:
            return None
        output = _try_run(self.runner, "brightnessctl", "--class=backlight", "-m")
        for line in (output or "").splitlines():
            fields = line.split(",")
            try:
                if len(fields) == 5 and fields[1] == "backlight":
                    return _lazy("brightness_state")(
                        {"device": fields[0], "current": int(fields[2]), "maximum": int(fields[4])}
                    )
            except ValueError:
                continue
        return None

    def restore_brightness(self, value: dict) -> None:
        value = _lazy("brightness_state")(value)
        device = value["device"]
        if device in (".", "..") or "/" in device or not (self.sysfs / "class/backlight" / device).is_dir():
            raise ValueError("The saved backlight is no longer available")
        maximum = _read_sysfs(self.sysfs / "class/backlight" / device / "max_brightness")
        if maximum != str(value["maximum"]):
            raise ValueError("The backlight range changed; restoration was not applied")
        self.runner.run("brightnessctl", "--class=backlight", "--device", device, "set", str(value["current"]))

    def _read_profile_from(self, provider: tuple[str, ...]) -> str | None:
        if provider[0] == "dbus":
            output = _try_run(self.runner, "busctl", "--system", "get-property", *provider[1:], "ActiveProfile")
            if output is None:
                return None
            try:
                fields = _lazy("shlex").split(output)
            except ValueError:
                return None
            if len(fields) != 2 or fields[0] != "s":
                return None
            value = fields[1]
        else:
            value = _try_run(self.runner, "powerprofilesctl", "get")
        return value if value in POWER_PROFILES else None

    def read_profile(self) -> str | None:
        candidates = [("dbus", *service) for service in POWER_PROFILE_SERVICES] + [("cli",)]
        if self.power_profile_provider in candidates:
            candidates.remove(self.power_profile_provider)
            candidates.insert(0, self.power_profile_provider)
        for provider in candidates:
            value = self._read_profile_from(provider)
            if value is not None:
                self.power_profile_provider = provider
                return value
        self.power_profile_provider = None
        return None

    def profiles(self) -> list[str]:
        provider = self.power_profile_provider
        if provider is None:
            return []
        re_mod = _lazy("re")
        if provider[0] == "dbus":
            raw = _try_run(self.runner, "busctl", "--system", "get-property", *provider[1:], "Profiles") or ""
            advertised = re_mod.findall(r'"Profile"\s+s\s+"([^"]+)"', raw)
        else:
            raw = _try_run(self.runner, "powerprofilesctl", "list") or ""
            advertised = re_mod.findall(r"^\s*\*?\s*(power-saver|balanced|performance):", raw, re_mod.MULTILINE)
        order = ["power-saver", "balanced", "performance"]
        return [profile for profile in order if profile in advertised] if advertised else order

    def set_profile(self, value: str) -> str:
        if value not in POWER_PROFILES:
            raise ValueError("Invalid power profile")
        current = self.read_profile()
        provider = self.power_profile_provider
        if current is None or provider is None:
            raise _lazy("CommandError")("No compatible power-profile service is available")
        if provider[0] == "dbus":
            self.runner.run("busctl", "--system", "set-property", *provider[1:], "ActiveProfile", "s", value, timeout=30)
        else:
            self.runner.run("powerprofilesctl", "set", value, timeout=30)
        return f"Power profile: {value}"

    def _read_temp_sensor(self, sensor: Path) -> float | None:
        raw = _read_sysfs(sensor)
        if raw is None:
            return None
        try:
            value = float(raw) / 1000
            if math.isfinite(value) and -20 <= value <= 150:
                return round(value, 1)
        except ValueError:
            pass
        return None

    def read_temperature(self) -> float | None:
        """Read CPU temperature in Celsius from hwmon or thermal_zone sysfs."""
        candidates: list[Path] = []
        for directory in sorted((self.sysfs / "class/hwmon").glob("hwmon*")):
            name = _read_sysfs(directory / "name")
            if name not in {"k10temp", "zenpower", "coretemp"}:
                continue
            for sensor in sorted(directory.glob("temp*_input")):
                label = _read_sysfs(sensor.with_name(sensor.name.replace("_input", "_label")))
                if not label or label in {"Tctl", "Tdie", "Package id 0"}:
                    candidates.append(sensor)
        for directory in sorted((self.sysfs / "class/thermal").glob("thermal_zone*")):
            if _read_sysfs(directory / "type") in {"x86_pkg_temp", "cpu-thermal", "acpitz"}:
                candidates.append(directory / "temp")
        for sensor in candidates:
            value = self._read_temp_sensor(sensor)
            if value is not None:
                return value
        return None

    def read_brightness_percent(self) -> dict:
        """Read current backlight brightness percentage."""
        raw = self.read_brightness()
        if raw is not None and raw.get("maximum", 0) > 0:
            return {"available": True, "percent": round(raw["current"] * 100 / raw["maximum"])}
        return {"available": False, "percent": None}

    def read_rfkill(self) -> dict:
        """Read Bluetooth rfkill soft/hard block state from sysfs."""
        soft = False
        hard = False
        for path in sorted((self.sysfs / "class/rfkill").glob("rfkill*")):
            if _read_sysfs(path / "type") == "bluetooth":
                soft = soft or (_read_sysfs(path / "soft") == "1")
                hard = hard or (_read_sysfs(path / "hard") == "1")
        return {"softBlocked": soft, "hardBlocked": hard}


def _read_process_table(proc: Path = Path("/proc")) -> tuple[list[dict], int]:
    """Read top processes by memory/PID from /proc/<pid>/stat."""
    page_size = os.sysconf("SC_PAGE_SIZE")
    users: dict[int, str] = {}
    processes: list[dict] = []
    try:
        directories = list(islice((p for p in proc.iterdir() if p.name.isdigit()), 4096))
    except OSError:
        directories = []
    for directory in directories:
        line = _read_sysfs(directory / "stat") or ""
        start, end = line.find("("), line.rfind(")")
        if start < 0 or end < start:
            continue
        try:
            fields = line[end + 1:].split()
            rss = max(0, int(fields[21])) * page_size
            uid = directory.stat().st_uid
            if uid not in users:
                try:
                    users[uid] = _lazy("pwd").getpwuid(uid).pw_name
                except KeyError:
                    users[uid] = str(uid)
            if rss:
                processes.append({
                    "pid": int(directory.name),
                    "name": line[start + 1:end],
                    "user": users[uid],
                    "cpu": None,
                    "memoryBytes": rss,
                })
        except (OSError, ValueError, IndexError):
            continue
    processes.sort(key=lambda p: (-p["memoryBytes"], p["pid"]))
    total = len(processes)
    if total > 120:
        processes = processes[:120]
    return processes, total


def _system_probe(hw: _HardwareAdapters) -> dict:
    return {
        "tempC": hw.read_temperature(),
        "brightness": hw.read_brightness_percent(),
        "charging": _lazy("ChargeControl")(hw.sysfs).state(),
        "rfkill": hw.read_rfkill(),
    }


def _make_saver(runner, config_dir: Path, ctrl) -> object:
    hw = _HardwareAdapters(runner)
    return _lazy("BatterySaver")(
        runner,
        config_dir / "battery-saver.json",
        outputs=ctrl.outputs,
        read_brightness=hw.read_brightness,
        set_brightness=hw.restore_brightness,
        read_profile=hw.read_profile,
        profiles=hw.profiles,
        set_profile=hw.set_profile,
    )


def dispatch(op: str, payload: dict) -> dict:
    if op == "processTable":
        processes, total = _read_process_table()
        return {"ok": True, "processes": processes, "processCount": total}

    if op == "openSettings":
        target = payload.get("target")
        commands = {"network": "nm-connection-editor", "bluetooth": "blueman-manager", "audio": "pavucontrol"}
        if not isinstance(target, str) or target not in commands:
            raise ValueError("Unknown settings panel")
        exe = _lazy("shutil").which(commands[target])
        if not exe:
            raise ValueError(f"Required command is unavailable: {commands[target]}")
        subprocess_mod = _lazy("subprocess")
        subprocess_mod.Popen(
            [exe],
            start_new_session=True,
            stdin=subprocess_mod.DEVNULL,
            stdout=subprocess_mod.DEVNULL,
            stderr=subprocess_mod.DEVNULL,
            close_fds=True,
        )
        return {"ok": True, "message": f"Opened {target} settings"}

    runner = _lazy("CommandRunner")()

    if op == "systemProbe":
        hw = _HardwareAdapters(runner)
        return {"ok": True, **_system_probe(hw)}

    if op == "poweroff":
        runner.run("systemctl", "poweroff")
        return {"ok": True, "message": "Poweroff requested"}

    if op == "reboot":
        runner.run("systemctl", "reboot")
        return {"ok": True, "message": "Reboot requested"}

    if op == "logout":
        runner.run("niri", "msg", "action", "quit", "--skip-confirmation")
        return {"ok": True, "message": "Logout requested"}

    if op == "desktopEdit":
        shell_entry = os.environ.get("LME_SHELL_ENTRY")
        if shell_entry:
            reply = runner.run("quickshell", "-p", shell_entry, "ipc", "call", "shell", "desktopEdit")
        else:
            reply = runner.run("quickshell", "-c", "lme-shell", "ipc", "call", "shell", "desktopEdit")
        if reply.strip() != "true":
            raise ValueError("Enable desktop widgets and start the main shell first")
        return {"ok": True, "message": "Desktop edit requested"}

    if op == "platformRefresh":
        version = _try_run(runner, "niri", "--version") or "Unavailable"
        release = _lazy("re").search(r"\b(\d{2})\.(\d{2})\b", version)
        platform = {
            "niriVersion": version,
            "popupBlurSupported": bool(release and tuple(map(int, release.groups())) >= (26, 4)),
        }
        hw = _HardwareAdapters(runner)
        ctrl = _lazy("DisplayControl")(runner)
        saver = _make_saver(runner, _config_dir(), ctrl)
        return {
            "ok": True,
            "message": "Compositor version checked",
            "platform": platform,
            "batterySaver": saver.snapshot(),
            **_system_probe(hw),
        }

    if op == "powerProfile":
        value = payload.get("value")
        if value not in POWER_PROFILES:
            raise ValueError("Invalid power profile")
        ctrl = _lazy("DisplayControl")(runner)
        saver = _make_saver(runner, _config_dir(), ctrl)
        if saver.snapshot().get("busy"):
            raise ValueError("Wait for Battery saver to finish")
        hw = _HardwareAdapters(runner)
        with saver.guard():
            msg = hw.set_profile(value)
        return {"ok": True, "message": msg}

    if op == "displayApply":
        ctrl = _lazy("DisplayControl")(runner)
        saver = _make_saver(runner, _config_dir(), ctrl)
        if saver.snapshot().get("busy"):
            raise ValueError("Wait for Battery saver to finish")
        with saver.guard():
            ctrl.start(payload.get("layout"))
        return {
            "ok": True,
            "message": "Display preview requested; confirm within 20 seconds",
            "displays": ctrl.snapshot(),
        }

    if op in ("displayConfirm", "displayRevert"):
        ctrl = _lazy("DisplayControl")(runner)
        keep = op == "displayConfirm"
        layout = ctrl.decide(payload.get("token"), keep)
        if keep:
            _lazy("Preferences")(preload=False).set("displayLayout", layout)
        return {
            "ok": True,
            "message": "Display layout saved" if keep else "Restoring displays",
            "displays": ctrl.snapshot(),
        }

    if op == "batterySaver":
        enabled = payload.get("enabled")
        if type(enabled) is not bool:
            raise ValueError("Battery saver must be enabled or disabled")
        prefs = _lazy("Preferences")()
        ctrl = _lazy("DisplayControl")(runner)
        saver = _make_saver(runner, prefs.path.parent, ctrl)

        def preflight(target_enabled: bool, state: dict | None) -> None:
            if target_enabled and not (state or {}).get("active"):
                preview = ctrl.snapshot()["preview"]
                deadline = preview.get("deadline", time.time())
                if type(deadline) not in (int, float) or not math.isfinite(deadline):
                    raise ValueError("The display preview has an invalid deadline")
                if preview.get("status") in {"applying", "pending", "reverting"} and time.time() < deadline + 5:
                    raise ValueError("Confirm or revert the display preview before enabling Battery saver")

        state = saver.toggle(
            enabled,
            brightness_target=prefs.values["batterySaverBrightness"],
            preflight=preflight,
        )
        if state["error"]:
            raise ValueError(state["error"])
        if state["active"] and state["warnings"]:
            msg = "Battery saver enabled with limitations; see Settings → Behavior"
        else:
            msg = "Battery saver " + ("enabled" if state["active"] else "disabled; previous settings restored")
        return {"ok": True, "message": msg, "batterySaver": state}

    if op == "glassBlurApply":
        prefs = _lazy("Preferences")()
        msg = _lazy("liquid_glass").apply_blur(prefs.path.parent, prefs.values["liquidGlass"])
        return {"ok": True, "message": msg}

    if op == "suspend":
        override = payload.get("lockBeforeSleep")
        lock_before_sleep = override if isinstance(override, bool) else bool(_lazy("Preferences")().values.get("idleLockBeforeSleep"))
        ic = _lazy("idle_control")
        if lock_before_sleep:
            status = ic.lock_ipc("status")
            if status is not None:
                if status != "secure":
                    try:
                        ic.prepare_sleep()
                    except RuntimeError as exc:
                        raise _lazy("CommandError")(str(exc)) from exc
                else:
                    ic.wait_post_lock_settle(duration=ic.POST_SECURE_INPUT_SETTLE)
                runner.run("systemctl", "suspend", timeout=30)
                return {"ok": True, "message": "Suspend requested after locking"}
            try:
                ic.secure_lock()
            except RuntimeError as exc:
                raise _lazy("CommandError")(str(exc)) from exc
            ic.wait_post_lock_settle(duration=0.35)
            runner.run("systemctl", "suspend", timeout=30)
            return {"ok": True, "message": "Suspend requested after locking"}
        time.sleep(0.2)
        runner.run("systemctl", "suspend", timeout=30)
        return {"ok": True, "message": "Suspend requested"}

    raise ValueError(f"Unsupported operation: {op}")


def _parse_op_args(argv: list[str]) -> tuple[str, str]:
    if any(tok in ("-h", "--help") for tok in argv):
        import argparse
        parser = argparse.ArgumentParser(description="Platform one-shot operations")
        parser.add_argument("--op", required=True)
        parser.add_argument("--payload", default="{}")
        parsed = parser.parse_args(argv)
        return parsed.op, parsed.payload
    op = None
    payload = "{}"
    i = 0
    while i < len(argv):
        tok = argv[i]
        if tok == "--op" and i + 1 < len(argv):
            op = argv[i + 1]; i += 2
        elif tok.startswith("--op="):
            op = tok.split("=", 1)[1]; i += 1
        elif tok == "--payload" and i + 1 < len(argv):
            payload = argv[i + 1]; i += 2
        elif tok.startswith("--payload="):
            payload = tok.split("=", 1)[1]; i += 1
        else:
            raise ValueError(f"Unknown argument: {tok}")
    if not op:
        raise ValueError("Missing required --op argument")
    return op, payload


def main(argv: list[str] | None = None) -> int:
    try:
        op, raw_payload = _parse_op_args(sys.argv[1:] if argv is None else list(argv))
        payload = json.loads(raw_payload)
        if not isinstance(payload, dict):
            raise ValueError("Payload must be a JSON object")
        result = dispatch(op, payload)
        print(json.dumps(result, ensure_ascii=False), flush=True)
        return 0
    except Exception as exc:
        print(json.dumps({"ok": False, "message": str(exc)[:200]}, ensure_ascii=False), flush=True)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
