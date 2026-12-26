#!/usr/bin/env python3
"""Standalone one-shot CLI for platform, display, battery-saver, and glass-blur actions."""
# SPDX-License-Identifier: AGPL-3.0-or-later
from __future__ import annotations

from itertools import islice
import math
import os
from pathlib import Path
import time


def _lazy(name: str):
    if name in globals():
        return globals()[name]
    if name == "BatterySaver":
        from battery_saver import BatterySaver as sym
    elif name in ("HardwareAdapters", "_HardwareAdapters"):
        from battery_saver import HardwareAdapters as sym
    elif name in ("make_battery_saver", "_make_saver"):
        from battery_saver import make_battery_saver as sym
    elif name == "POWER_PROFILES":
        from battery_saver import POWER_PROFILES as sym
    elif name == "POWER_PROFILE_SERVICES":
        from battery_saver import POWER_PROFILE_SERVICES as sym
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


def _read_temp_sensor(sensor: Path) -> float | None:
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


def _read_temperature(sysfs: Path) -> float | None:
    """Read CPU temperature in Celsius from hwmon or thermal_zone sysfs."""
    candidates: list[Path] = []
    for directory in sorted((sysfs / "class/hwmon").glob("hwmon*")):
        name = _read_sysfs(directory / "name")
        if name not in {"k10temp", "zenpower", "coretemp"}:
            continue
        for sensor in sorted(directory.glob("temp*_input")):
            label = _read_sysfs(sensor.with_name(sensor.name.replace("_input", "_label")))
            if not label or label in {"Tctl", "Tdie", "Package id 0"}:
                candidates.append(sensor)
    for directory in sorted((sysfs / "class/thermal").glob("thermal_zone*")):
        if _read_sysfs(directory / "type") in {"x86_pkg_temp", "cpu-thermal", "acpitz"}:
            candidates.append(directory / "temp")
    for sensor in candidates:
        value = _read_temp_sensor(sensor)
        if value is not None:
            return value
    return None


def _read_brightness_percent(hw) -> dict:
    """Read current backlight brightness percentage."""
    raw = hw.read_brightness()
    if raw is not None and raw.get("maximum", 0) > 0:
        return {"available": True, "percent": round(raw["current"] * 100 / raw["maximum"])}
    return {"available": False, "percent": None}


def _read_rfkill(sysfs: Path) -> dict:
    """Read Bluetooth rfkill soft/hard block state from sysfs."""
    soft = False
    hard = False
    for path in sorted((sysfs / "class/rfkill").glob("rfkill*")):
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


def _system_probe(hw) -> dict:
    profile = hw.profile_state()
    return {
        "tempC": _read_temperature(hw.sysfs),
        "brightness": _read_brightness_percent(hw),
        "charging": _lazy("ChargeControl")(hw.sysfs).state(),
        "rfkill": _read_rfkill(hw.sysfs),
        "powerProfile": profile["profile"],
        "powerProfiles": profile["profiles"],
        "powerProfileAvailable": profile["available"],
        "powerProfileDegraded": profile["degraded"],
    }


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
        hw = _lazy("_HardwareAdapters")(runner)
        ctrl = _lazy("DisplayControl")(runner)
        saver = _lazy("make_battery_saver")(runner, _config_dir(), ctrl, hw=hw)
        return {"ok": True, "batterySaver": saver.snapshot(), **_system_probe(hw)}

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
        hw = _lazy("_HardwareAdapters")(runner)
        ctrl = _lazy("DisplayControl")(runner)
        saver = _lazy("make_battery_saver")(runner, _config_dir(), ctrl, hw=hw)
        return {
            "ok": True,
            "message": "Compositor version checked",
            "platform": platform,
            "batterySaver": saver.snapshot(),
            **_system_probe(hw),
        }

    if op == "powerProfile":
        value = payload.get("value")
        if value not in _lazy("POWER_PROFILES"):
            raise ValueError("Invalid power profile")
        ctrl = _lazy("DisplayControl")(runner)
        hw = _lazy("_HardwareAdapters")(runner)
        saver = _lazy("make_battery_saver")(runner, _config_dir(), ctrl, hw=hw)
        if saver.snapshot().get("busy"):
            raise ValueError("Wait for Battery saver to finish")
        with saver.guard():
            msg = hw.set_profile(value)
        profiles = hw.profiles() if hw.power_profile_provider is not None else ["power-saver", "balanced", "performance"]
        degraded = hw.read_degraded() if hw.power_profile_provider is not None else ""
        return {
            "ok": True,
            "message": msg,
            "powerProfile": value,
            "powerProfiles": profiles,
            "powerProfileAvailable": True,
            "powerProfileDegraded": degraded,
            "batterySaver": saver.snapshot(),
        }

    if op == "displayApply":
        ctrl = _lazy("DisplayControl")(runner)
        saver = _lazy("make_battery_saver")(runner, _config_dir(), ctrl)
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
        saver = _lazy("make_battery_saver")(runner, prefs.path.parent, ctrl)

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


def main(argv: list[str] | None = None) -> int:
    from storage import run_op_cli
    return run_op_cli(dispatch, "Platform one-shot operations", argv)


if __name__ == "__main__":
    raise SystemExit(main())
