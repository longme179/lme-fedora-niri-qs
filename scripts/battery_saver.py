#!/usr/bin/env python3
"""Reversible hardware changes for the shell's battery-saver overlay."""
from __future__ import annotations

import contextlib
import fcntl
import json
import math
import os
from pathlib import Path
import time

from display_layout import apply_layout, current_layout, validate_layout  # REL: scripts/display_layout.py
from storage import CommandError, locked, write_json  # REL: scripts/storage.py::locked,write_json

# Allow nominal 60 Hz EDID timings below 60.5 Hz; send the exact timing to niri.
MAX_REFRESH_MILLIHZ = 60_500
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
    except CommandError:
        return None


def _read_sysfs(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8").strip()
    except (OSError, UnicodeError):
        return None


class HardwareAdapters:
    """Brightness and power-profile adapters shared by BatterySaver and platform_ops."""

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
                    return brightness_state(
                        {"device": fields[0], "current": int(fields[2]), "maximum": int(fields[4])}
                    )
            except ValueError:
                continue
        return None

    def restore_brightness(self, value: dict) -> None:
        value = brightness_state(value)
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
            import shlex
            try:
                fields = shlex.split(output)
            except ValueError:
                return None
            if len(fields) != 2 or fields[0] != "s":
                return None
            value = fields[1]
        else:
            raw = _try_run(self.runner, "powerprofilesctl", "get")
            value = raw.strip() if isinstance(raw, str) else None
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
        if self.power_profile_provider is None:
            self.read_profile()
        provider = self.power_profile_provider
        if provider is None:
            return []
        import re
        if provider[0] == "dbus":
            raw = _try_run(self.runner, "busctl", "--system", "get-property", *provider[1:], "Profiles") or ""
            advertised = re.findall(r'"Profile"\s+s\s+"([^"]+)"', raw)
        else:
            raw = _try_run(self.runner, "powerprofilesctl", "list") or ""
            advertised = re.findall(r"^\s*\*?\s*(power-saver|balanced|performance):", raw, re.MULTILINE)
        order = ["power-saver", "balanced", "performance"]
        return [profile for profile in order if profile in advertised] if advertised else order

    def read_degraded(self) -> str:
        provider = self.power_profile_provider
        if provider is None or provider[0] != "dbus":
            return ""
        output = _try_run(self.runner, "busctl", "--system", "get-property", *provider[1:], "PerformanceDegraded")
        if output is None:
            return ""
        import shlex
        try:
            fields = shlex.split(output)
        except ValueError:
            return ""
        if len(fields) == 2 and fields[0] == "s":
            return fields[1].strip()
        return ""

    def profile_state(self) -> dict:
        current = self.read_profile()
        if current is None:
            return {"available": False, "profile": "", "profiles": [], "degraded": ""}
        return {
            "available": True,
            "profile": current,
            "profiles": self.profiles(),
            "degraded": self.read_degraded(),
        }

    def set_profile(self, value: str) -> str:
        if value not in POWER_PROFILES:
            raise ValueError("Invalid power profile")
        current = self.read_profile()
        provider = self.power_profile_provider
        if current is None or provider is None:
            raise CommandError("No compatible power-profile service is available")
        available = self.profiles()
        if available and value not in available:
            raise ValueError(f"Power profile '{value}' is unavailable on this hardware")
        if provider[0] == "dbus":
            self.runner.run("busctl", "--system", "set-property", *provider[1:], "ActiveProfile", "s", value, timeout=30)
        else:
            self.runner.run("powerprofilesctl", "set", value, timeout=30)
        actual = self.read_profile()
        if actual != value:
            time.sleep(0.08)
            actual = self.read_profile()
        if actual != value:
            degraded = self.read_degraded()
            suffix = f" ({degraded})" if degraded else ""
            raise CommandError(f"Power profile remained on {actual or 'unknown'} instead of {value}{suffix}")
        return f"Power profile: {value}"


def brightness_state(value):
    if not isinstance(value, dict):
        raise ValueError("Invalid saved backlight state")
    device = value.get("device")
    current, maximum = value.get("current"), value.get("maximum")
    if (not isinstance(device, str) or not device or len(device) > 256
            or any(ord(char) < 32 for char in device)
            or type(current) is not int or type(maximum) is not int
            or not 0 <= current <= maximum or maximum <= 0):
        raise ValueError("Invalid saved backlight state")
    return {"device": device, "current": current, "maximum": maximum}


class BatterySaver:
    def __init__(self, runner, path, *, outputs, read_brightness, set_brightness,
                 read_profile, profiles, set_profile):
        self.runner, self.path = runner, Path(path)
        self.outputs = outputs
        self.read_brightness, self.set_brightness = read_brightness, set_brightness
        self.read_profile, self.profiles, self.set_profile = read_profile, profiles, set_profile
        self._load_stamp = ()
        self._load_state = None
        self._load_error = None

    def _load(self, *, fresh=False):
        try:
            st = os.stat(self.path)
            stamp = (st.st_mtime_ns, st.st_size, st.st_ino)
        except FileNotFoundError:
            self._load_stamp = None
            self._load_state = None
            self._load_error = None
            return None
        except OSError:
            stamp = ()
        if not fresh and stamp and stamp == self._load_stamp:
            if self._load_error is not None:
                raise ValueError(self._load_error)
            return self._load_state
        try:
            state = json.loads(self.path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            self._load_stamp = None
            self._load_state = None
            self._load_error = None
            return None
        except (OSError, ValueError, UnicodeError) as exc:
            msg = "Battery-saver restore data cannot be read; keep the saved journal for recovery"
            self._load_stamp = stamp
            self._load_state = None
            self._load_error = msg
            raise ValueError(msg) from exc
        try:
            if (not isinstance(state, dict) or type(state.get("version")) is not int or state["version"] != 1
                    or type(state.get("active")) is not bool
                    or not isinstance(state.get("original"), dict)
                    or not isinstance(state.get("pending"), dict)
                    or not isinstance(state.get("warnings"), list)
                    or not all(isinstance(item, str) for item in state["warnings"])
                    or not isinstance(state.get("socket"), str)
                    or not isinstance(state.get("error"), str)):
                raise ValueError()
            original, pending = state["original"], state["pending"]
            layouts = original.get("displays", [])
            if layouts:
                validate_layout(layouts)
            elif layouts != []:
                raise ValueError()
            if (not isinstance(pending.get("displays"), list)
                    or not all(isinstance(name, str) for name in pending["displays"])
                    or len(set(pending["displays"])) != len(pending["displays"])
                    or not set(pending["displays"]) <= {item["name"] for item in layouts}
                    or type(pending.get("brightness")) is not bool
                    or type(pending.get("profile")) is not bool):
                raise ValueError()
            if original.get("brightness") is not None:
                brightness_state(original["brightness"])
            if pending["brightness"] and original.get("brightness") is None:
                raise ValueError()
            profile = original.get("profile")
            if profile is not None and profile not in {"power-saver", "balanced", "performance"}:
                raise ValueError()
            if pending["profile"] and profile is None:
                raise ValueError()
            if not state["active"] and (pending["displays"] or pending["brightness"] or pending["profile"]):
                raise ValueError()
        except (ValueError, KeyError, TypeError) as exc:
            msg = "Battery-saver restore data is invalid; keep the saved journal for recovery"
            self._load_stamp = stamp
            self._load_state = None
            self._load_error = msg
            raise ValueError(msg) from exc
        self._load_stamp = stamp
        self._load_state = state
        self._load_error = None
        return state

    def snapshot(self):
        busy = False
        lock_path = self.path.with_suffix(".lock")
        state = None
        state_unchanged = False
        try:
            st = self.path.stat()
            stamp = (st.st_mtime_ns, st.st_size, st.st_ino)
            if stamp == self._load_stamp and self._load_error is None:
                state = self._load_state
                state_unchanged = True
        except OSError:
            if self._load_stamp is None and self._load_state is None and self._load_error is None:
                state_unchanged = True
        if not state_unchanged and lock_path.exists():
            try:
                with open(lock_path, "a", encoding="utf-8") as stream:
                    try:
                        fcntl.flock(stream, fcntl.LOCK_SH | fcntl.LOCK_NB)
                    except BlockingIOError:
                        busy = True
            except OSError:
                pass
        try:
            if not state_unchanged:
                state = self._load() or {}
            elif state is None:
                state = {}
            warnings = list(state.get("warnings", []))
            socket = os.environ.get("NIRI_SOCKET", "")
            if (state.get("active") and state["pending"]["displays"] and state["socket"]
                    and socket and state["socket"] != socket):
                warnings.append("The niri session changed; temporary display caps expired. Turn Battery saver off and on to apply them to current displays")
            return {"active": state.get("active", False), "busy": busy,
                    "error": state.get("error", ""), "warnings": warnings}
        except ValueError as exc:
            return {"active": False, "busy": busy, "error": str(exc), "warnings": []}

    @contextlib.contextmanager
    def guard(self, *, allow_active=False):
        """Serialize conflicting display/profile writes with saver transitions."""
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        with open(self.path.with_suffix(".lock"), "a", encoding="utf-8") as stream:
            os.chmod(stream.name, 0o600)
            deadline = time.monotonic() + .25
            while True:
                try:
                    fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except BlockingIOError as exc:
                    if time.monotonic() >= deadline:
                        raise ValueError("Battery saver is changing settings; wait for it to finish") from exc
                    time.sleep(.01)
            state = self._load(fresh=True)
            if state and state["active"] and not allow_active:
                raise ValueError("Turn off Battery saver before changing display modes or the power profile")
            yield

    def toggle(self, enabled, brightness_target=70, *, preflight=None):
        if type(enabled) is not bool:
            raise ValueError("Battery saver must be enabled or disabled")
        if (type(brightness_target) not in (int, float) or not math.isfinite(brightness_target)
                or not 1 <= brightness_target <= 100):
            raise ValueError("Battery-saver brightness must be between 1 and 100")
        with locked(self.path.with_suffix(".lock")):
            state = self._load(fresh=True)
            if enabled:
                if not state or not state["active"]:
                    if preflight is not None:
                        preflight(enabled, state)
                    self._enable(brightness_target)
            elif state and state["active"]:
                if preflight is not None:
                    preflight(enabled, state)
                self._restore(state)
        return self.snapshot()

    def _enable(self, target):
        original = {"displays": [], "brightness": None, "profile": None}
        pending = {"displays": [], "brightness": False, "profile": False}
        warnings, desired = [], []
        try:
            outputs = self.outputs()
            for item in current_layout(outputs):
                if item["width"] <= 1920 and item["height"] <= 1080 and item["refresh"] < MAX_REFRESH_MILLIHZ:
                    continue
                output = next(output for output in outputs if output["name"] == item["name"])
                modes = [mode for mode in output["modes"]
                         if mode["width"] <= min(item["width"], 1920)
                         and mode["height"] <= min(item["height"], 1080)
                         and mode["refresh"] <= item["refresh"] and mode["refresh"] < MAX_REFRESH_MILLIHZ]
                if not modes:
                    warnings.append(f'{item["name"]}: no supported lower mode within 1920 × 1080 / 60 Hz')
                    continue
                mode = max(modes, key=lambda mode: (mode["width"] * mode["height"], mode["refresh"]))
                original["displays"].append(item)
                desired.append({**item, **{key: mode[key] for key in ("width", "height", "refresh")}})
                pending["displays"].append(item["name"])
            if not outputs:
                warnings.append("No niri displays are available; display modes were not changed")
        except (RuntimeError, OSError, ValueError) as exc:
            warnings.append(f"Display modes were not changed: {exc}")
        backlight = None
        try:
            value = self.read_brightness()
            if value is not None:
                backlight = brightness_state(value)
                capped = max(1, math.floor(backlight["maximum"] * target / 100))
                if backlight["current"] > capped:
                    original["brightness"] = backlight
                    pending["brightness"] = True
            else:
                warnings.append("No controllable backlight is available")
        except (RuntimeError, OSError, ValueError) as exc:
            warnings.append(f"Brightness was not changed: {exc}")
        try:
            profile = self.read_profile()
            available = self.profiles()
            if profile in {"balanced", "performance"} and "power-saver" in available:
                original["profile"] = profile
                pending["profile"] = True
            elif profile != "power-saver":
                warnings.append("A compatible power-saver profile is not available")
        except (RuntimeError, OSError, ValueError) as exc:
            warnings.append(f"Power profile was not changed: {exc}")
        if original["displays"]:
            validate_layout(original["displays"])
            validate_layout(desired)
        state = {"version": 1, "active": True, "socket": os.environ.get("NIRI_SOCKET", ""),
                 "original": original, "pending": pending,
                 "warnings": warnings, "error": ""}
        write_json(self.path, state)
        errors = []
        for item in desired:
            try:
                self._apply_display(item)
            except (RuntimeError, OSError, ValueError) as exc:
                errors.append(f'{item["name"]}: {exc}')
        if pending["brightness"]:
            try:
                self.set_brightness({**backlight, "current": max(1, math.floor(backlight["maximum"] * target / 100))})
            except (RuntimeError, OSError, ValueError) as exc:
                errors.append(f"Brightness: {exc}")
        if pending["profile"]:
            try:
                self.set_profile("power-saver")
            except (RuntimeError, OSError, ValueError) as exc:
                errors.append(f"Power profile: {exc}")
        state["error"] = "; ".join(errors)[:2000]
        write_json(self.path, state)

    def _apply_display(self, item):
        apply_layout([item], self.runner.run)
        deadline = time.monotonic() + 1
        while True:
            output = next((output for output in self.outputs() if output['name'] == item['name']), None)
            current = output.get('current') if output else None
            if current and all(current[key] == item[key] for key in ('width', 'height', 'refresh')):
                return
            if time.monotonic() >= deadline:
                actual = f'{current["width"]} × {current["height"]} @ {current["refresh"] / 1000:g} Hz' if current else 'unavailable'
                raise ValueError(f'niri did not confirm {item["width"]} × {item["height"]} @ {item["refresh"] / 1000:g} Hz (current: {actual})')
            time.sleep(.1)

    def _restore(self, state):
        original, pending = state["original"], state["pending"]
        errors, warnings = [], []
        socket = os.environ.get("NIRI_SOCKET", "")
        if pending["displays"] and state["socket"] and socket and state["socket"] != socket:
            # niri output overrides disappear with their compositor session.
            pending["displays"] = []
            warnings.append("The previous niri session ended; its temporary display overrides were discarded")
            write_json(self.path, state)
        if pending["displays"]:
            try:
                outputs = self.outputs()
            except (RuntimeError, OSError, ValueError) as exc:
                outputs = []
                errors.append(f"Displays: {exc}")
            for item in original["displays"]:
                if item["name"] not in pending["displays"]:
                    continue
                try:
                    validate_layout([item], outputs)
                    if item not in current_layout(outputs):
                        self._apply_display(item)
                    pending["displays"].remove(item["name"])
                    write_json(self.path, state)
                except (RuntimeError, OSError, ValueError) as exc:
                    errors.append(f'{item["name"]}: restore pending ({exc})')
        if pending["brightness"]:
            try:
                if self.read_brightness() != original["brightness"]:
                    self.set_brightness(original["brightness"])
                pending["brightness"] = False
                write_json(self.path, state)
            except (RuntimeError, OSError, ValueError) as exc:
                errors.append(f"Brightness: restore pending ({exc})")
        if pending["profile"]:
            try:
                if self.read_profile() != original["profile"]:
                    available = self.profiles()
                    target = original["profile"]
                    if target not in available:
                        if "balanced" in available:
                            warnings.append(
                                f"Original power profile ({target}) is unavailable; restored balanced instead"
                            )
                            target = "balanced"
                        else:
                            raise ValueError("The original power profile is not available")
                    self.set_profile(target)
                pending["profile"] = False
                write_json(self.path, state)
            except (RuntimeError, OSError, ValueError) as exc:
                errors.append(f"Power profile: restore pending ({exc})")
        state.update(active=bool(pending["displays"] or pending["brightness"] or pending["profile"]),
                     error="; ".join(errors)[:2000], warnings=warnings)
        if not state["active"]:
            state["original"] = {}
        write_json(self.path, state)


def make_battery_saver(runner, config_dir: Path, ctrl, *, hw: HardwareAdapters | None = None) -> BatterySaver:
    hw = hw if hw is not None else HardwareAdapters(runner)
    return BatterySaver(
        runner,
        Path(config_dir) / "battery-saver.json",
        outputs=ctrl.outputs,
        read_brightness=hw.read_brightness,
        set_brightness=hw.restore_brightness,
        read_profile=hw.read_profile,
        profiles=hw.profiles,
        set_profile=hw.set_profile,
    )
