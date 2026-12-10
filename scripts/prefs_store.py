#!/usr/bin/env python3
"""Standalone validated preferences store and CLI for the native StorageState.

Owns PREFERENCE_SCHEMA, DEFAULT_PREFERENCES, preference validation and the
locked, atomic Preferences persistence path without importing desktop_backend.
Preserves settings.lock flock, reload-under-lock, per-key/token merge,
unknown-key preservation, retired-key stripping, and 0o600 temp + fsync +
atomic os.replace semantics.
"""
# SPDX-License-Identifier: AGPL-3.0-or-later
# REL: scripts/storage.py; scripts/settings_schema.py; qml/services/StorageState.qml.
from __future__ import annotations

import argparse
import copy
from functools import lru_cache
import json
import math
import os
from pathlib import Path
import re
import sys
import tempfile
import threading
import time
from typing import Any

from command_runner import CommandError
from desktop_features import (
    DRACULA_PROFILE,
    DEFAULT_CONTROL_LAYOUT,
    DEFAULT_CONTROL_GRID,
    MOTION_DEFAULTS,
    MOTION_PRESET_IDS,
    THEME_DEFAULTS,
    PALETTE_DEFAULTS,
    appearance_profile,
    control_layout,
    control_grid,
    theme_overrides,
    theme_token,
    bar_corners,
    bar_island_styles,
    PALETTE_IDS,
    PALETTE_SCHEMES,
)
from desktop_widgets import widgets as desktop_widgets, widget_patch, merge as merge_widgets
from display_control import validate_layout
from feature_catalog import CatalogError, catalog as feature_catalog
from file_search import roots as search_roots
from idle_control import DEFAULT_IDLE_PROFILES, validate_profiles
from launchpad import entries as launchpad_entries
from liquid_glass import DEFAULTS as GLASS_DEFAULTS, validate as validate_glass
from settings_schema import Schema as PreferenceSchema
from settings_transfer import document, RETIRED_PERSISTENCE
from storage import acquire_exclusive, finite_number, fsync_directory, write_json
from wallpaper import DEFAULTS as WALLPAPER_DEFAULTS, validate as validate_wallpaper
from wallpaper_palette import validate_palette


def clock_minutes(value: Any) -> int:
    if not isinstance(value, str) or not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", value):
        raise ValueError("Use a time in HH:MM format")
    hour, minute = map(int, value.split(":"))
    return hour * 60 + minute


def location(value: Any) -> dict[str, Any]:
    if value == {}:
        return {}
    if not isinstance(value, dict) or not {"name", "latitude", "longitude"} <= value.keys():
        raise ValueError("A location needs a name, latitude and longitude.")
    name, country = value["name"], value.get("country", "")
    if not isinstance(name, str) or not 1 <= len(name.strip()) <= 120 or not isinstance(country, str) or len(country) > 100:
        raise ValueError("Invalid location name.")
    for key, bound in [("latitude", 90), ("longitude", 180)]:
        if type(value[key]) not in (int, float) or not math.isfinite(value[key]) or not -bound <= value[key] <= bound:
            raise ValueError("Invalid location coordinates.")
    return {
        "name": name.strip(),
        "country": country.strip(),
        "latitude": round(value["latitude"], 6),
        "longitude": round(value["longitude"], 6),
    }


BASE_BAR_MODULES = frozenset({
    "launcher", "overview", "workspaces", "windowTitle", "media", "resources", "tray",
    "notifications", "audio", "network", "battery", "clock", "settings", "activity",
    "privacy", "power", "desktop", "launchpad",
})

_BASE_GESTURE_ACTIONS = frozenset({
    "default", "none", "control", "audio", "devices", "agenda", "system", "wifi",
    "notifications", "activity", "launchpad", "launcher", "settings", "power",
    "overview", "workspaceBoard", "mute", "dnd", "volumeUp", "volumeDown",
    "mediaToggle", "mediaNext", "mediaPrevious", "workspaceNext", "workspacePrevious",
})

_CORRUPT_SETTINGS_MESSAGE = "settings.json could not be read; it was left unchanged. Repair it before changing settings."


@lru_cache(maxsize=1)
def _catalog_bar_and_gestures() -> tuple[frozenset[str], frozenset[str]]:
    try:
        data = feature_catalog()
    except CatalogError:
        return BASE_BAR_MODULES, frozenset()
    ids = data.get("ids", {})
    return BASE_BAR_MODULES | frozenset(ids.get("bar", ())), frozenset(ids.get("gesture", ()))


def _vpn_profile_uuid(value: Any) -> str:
    if not isinstance(value, str):
        raise ValueError("Invalid VPN profile UUID")
    cleaned = value.strip().lower()
    if cleaned == "" or re.fullmatch(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", cleaned):
        return cleaned
    raise ValueError("Invalid VPN profile UUID")


def _vpn_kill_switch_mode(value: Any) -> str:
    if isinstance(value, str) and value in ("off", "allow-lan", "strict"):
        return value
    raise ValueError("Invalid VPN kill switch mode")


def _vpn_split_mode(value: Any) -> str:
    if isinstance(value, str) and value in ("off", "inclusive", "bypass", "vpn-only"):
        return value
    raise ValueError("Invalid VPN split mode")


def _vpn_split_apps(value: Any) -> list[str]:
    if not isinstance(value, list) or len(value) > 100:
        raise ValueError("Invalid VPN split apps list")
    result: list[str] = []
    for item in value:
        if not isinstance(item, str) or not re.fullmatch(r"[A-Za-z0-9_.:-]{1,128}", item):
            raise ValueError("Invalid VPN split app ID")
        if item not in result:
            result.append(item)
    return result


def _vpn_country_key(value: Any) -> str:
    if not isinstance(value, str):
        raise ValueError("Invalid VPN country slot key")
    cleaned = value.strip().lower()
    if cleaned == "" or re.fullmatch(r"[a-z0-9][a-z0-9_]{0,15}", cleaned):
        return cleaned
    raise ValueError("Invalid VPN country slot key")


def _vpn_country_presets(value: Any) -> list[dict[str, Any]]:
    if not isinstance(value, list) or len(value) > 64:
        raise ValueError("Invalid VPN country presets list")
    result: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for item in value:
        if not isinstance(item, dict):
            raise ValueError("Invalid VPN country preset entry")
        pid = str(item.get("id") or "").strip()
        if not pid or len(pid) > 64 or not re.fullmatch(r"[A-Za-z0-9_.:-]+", pid):
            raise ValueError("Invalid VPN country preset id")
        if pid in seen_ids:
            continue
        seen_ids.add(pid)
        cc = str(item.get("countryCode") or "").strip().upper()
        if cc and not re.fullmatch(r"[A-Z]{2}", cc):
            raise ValueError("Invalid VPN preset countryCode")
        source = str(item.get("source") or "nm").strip().lower()
        if source not in ("nm", "vpngate", "riseup", "byo"):
            raise ValueError("Invalid VPN preset source")
        uuid = _vpn_profile_uuid(item.get("profileUuid") or "")
        label = str(item.get("label") or cc or pid).strip()[:80]
        cname = str(item.get("countryName") or cc).strip()[:64]
        result.append({
            "id": pid,
            "countryCode": cc,
            "countryName": cname,
            "label": label,
            "source": source,
            "profileUuid": uuid,
            "pinned": bool(item.get("pinned", True)),
        })
    return result


def _vpn_app_routes(value: Any) -> dict[str, dict[str, Any]]:
    if not isinstance(value, dict) or len(value) > 100:
        raise ValueError("Invalid VPN app routes map")
    result: dict[str, dict[str, Any]] = {}
    for app_id, entry in value.items():
        if not isinstance(app_id, str) or not re.fullmatch(r"[A-Za-z0-9_.:-]{1,128}", app_id):
            raise ValueError("Invalid VPN app route app ID")
        if not isinstance(entry, dict):
            raise ValueError("Invalid VPN app route entry")
        enabled = bool(entry.get("enabled", False))
        country = _vpn_country_key(entry.get("country") or "default") or "default"
        result[app_id] = {"enabled": enabled, "country": country}
    return result


PREFERENCE_SCHEMA = PreferenceSchema(
    legacy_validator=lambda key, value: _validate_legacy_preference(key, value),
    validators={
        **{
            key: lambda value, key=key: _validate_legacy_preference(key, value)
            for key in (
                "bluetoothAdapter", "lyricsMode", "weatherUnit", "osdPosition",
                "osdLayout", "osdOutput", "nightLightMode", "nightLightStart",
                "nightLightEnd", "idleProfiles", "niriConfigPath", "weatherLocation",
            )
        },
        "fileSearchRoots": search_roots,
        "vpnProfileUuid": _vpn_profile_uuid,
        "vpnKillSwitchMode": _vpn_kill_switch_mode,
        "vpnSplitMode": _vpn_split_mode,
        "vpnSplitApps": _vpn_split_apps,
        "vpnCountryKey": _vpn_country_key,
        "vpnCountryPresets": _vpn_country_presets,
        "vpnAppRoutes": _vpn_app_routes,
    },
    resolvers={
        "glass": lambda key: GLASS_DEFAULTS,
        "profiles": lambda key: [DRACULA_PROFILE],
        "controlLayout": lambda key: DEFAULT_CONTROL_LAYOUT,
        "controlGrid": lambda key: DEFAULT_CONTROL_GRID,
        "idleProfiles": lambda key: DEFAULT_IDLE_PROFILES,
        "motion": lambda key: MOTION_DEFAULTS[key],
        "theme": lambda key: THEME_DEFAULTS[key],
        "palette": lambda key: PALETTE_DEFAULTS[key],
        "wallpaper": lambda key: WALLPAPER_DEFAULTS[key],
    },
)
DEFAULT_PREFERENCES = PREFERENCE_SCHEMA.defaults()


def validate_preference(key: str, value: Any) -> Any:
    return PREFERENCE_SCHEMA.validate(key, value)


def _validate_legacy_preference(key: str, value: Any) -> Any:
    if key in WALLPAPER_DEFAULTS: return validate_wallpaper(key, value)
    if key == "liquidGlass": return validate_glass(value)
    if key == "surfaceStyle" and value in ("smoked", "liquid"): return value
    if key in ("glassSelection", "reducedTransparency") and type(value) is bool: return value
    if key == "launchpadEntries": return launchpad_entries(value)
    if key == "launchpadEnabled" and type(value) is bool: return value
    if key == "launcherRanking" and type(value) is bool: return value
    if key == "shellName" and isinstance(value, str):
        name = value.strip()
        if 1 <= len(name) <= 48 and not any(ord(c) < 32 or ord(c) == 127 for c in value): return name
    if key in {"themeOverrides", "fontOverrides"}: return theme_overrides(value, fonts=key == "fontOverrides")
    if key == "fontSize" and type(value) is int and 12 <= value <= 20: return value
    if key == "barEdge" and value in ("top", "bottom"): return value
    if key in {"barEdgeMargin", "barSideMargin", "barHeight"} and type(value) is int:
        low, high = {"barEdgeMargin": (0, 64), "barSideMargin": (0, 160), "barHeight": (36, 64)}[key]
        if low <= value <= high: return value
    if key == "nightLightMode" and value in ("manual", "schedule", "sunset"): return value
    if key in {"nightLightStart", "nightLightEnd"}: clock_minutes(value); return value
    if key in {
        "desktopEnabled", "desktopShapes", "mediaShapes", "mediaStability", "mediaControls",
        "springMotion", "shapeMorph", "animatedTabs", "mediaWave", "fontPicker", "pointerRipple",
        "colorPicker", "privacyIndicators", "dndWhileSharing", "batteryDetails", "audioVisualizer",
        "quickNotes", "recordingEnabled", "wallpaperPaletteAuto", "paletteSinkKitty",
        "paletteSinkKittyInclude",
    } and type(value) is bool:
        return value
    if key == "desktopShapeRotation" and type(value) is bool: return value
    if key == "desktopShapeCount" and type(value) is int and 1 <= value <= 12: return value
    if key == "desktopShapeStyle" and value in ("mixed", "flower", "circle", "square"): return value
    if key in {"desktopShapeScale", "desktopShapeOpacity", "desktopShapeSpeed"} and finite_number(value):
        low, high = {"desktopShapeScale": (.5, 2), "desktopShapeOpacity": (.02, .6), "desktopShapeSpeed": (.1, 3)}[key]
        if low <= value <= high: return float(value)
    if key == "lyricsMode" and value in ("scroll", "line"): return value
    if key == "notificationIdleAnimation" and type(value) is bool: return value
    if key == "notificationPosition" and value in ("bar", "top-left", "top-center", "top-right", "bottom-left", "bottom-center", "bottom-right"): return value
    if key == "statusToastPosition" and value in ("bar", "top-left", "top-center", "top-right", "bottom-left", "bottom-center", "bottom-right"): return value
    if key == "notificationOpacity" and finite_number(value) and .6 <= value <= 1: return float(value)
    if key in {
        "notificationWidth", "notificationMargin", "notificationRadius", "notificationPadding",
        "notificationBorderWidth", "notificationTitleSize", "notificationBodySize", "notificationIdleSpeed",
    } and type(value) is int:
        low, high = {
            "notificationWidth": (300, 640), "notificationMargin": (0, 64), "notificationRadius": (0, 48),
            "notificationPadding": (12, 28), "notificationBorderWidth": (0, 4), "notificationTitleSize": (12, 24),
            "notificationBodySize": (11, 22), "notificationIdleSpeed": (6, 40),
        }[key]
        if low <= value <= high: return value
    if key == "osdPosition" and value in ("top-left", "top-center", "top-right", "center-left", "center", "center-right", "bottom-left", "bottom-center", "bottom-right"): return value
    if key == "osdLayout" and value in ("horizontal", "vertical"): return value
    if key == "osdOutput" and isinstance(value, str) and 1 <= len(value) <= 128 and not any(ord(c) < 32 for c in value): return value
    if key == "paletteSource" and value in ("dracula", "wallpaper", "preset"): return value
    if key == "palettePreset" and isinstance(value, str) and value in PALETTE_IDS: return value
    if key == "paletteScheme" and value in PALETTE_SCHEMES: return value
    if key == "paletteMode" and value in ("dark", "light"): return value
    if key == "paletteContrast" and finite_number(value) and -1 <= value <= 1: return float(value)
    if key == "wallpaperPalette": return validate_palette(value)
    if key == "recordingEncoder" and value in ("auto", "nvidia", "cpu", "radeon"): return value
    if key == "recordingAudio" and value in ("none", "system", "microphone"): return value
    if key == "recordingFormat" and value in ("mkv", "mp4", "mov", "webm"): return value
    if key == "recordingCodec" and value in ("auto", "h264", "hevc", "av1", "vp9"): return value
    if key == "recordingFps" and type(value) is int and value in (24, 30, 60, 120): return value
    if key == "recordingBitrate" and type(value) is int and 1000 <= value <= 100000: return value
    if key == "recordingFolder" and isinstance(value, str) and 1 <= len(value) <= 4096 and not any(ord(c) < 32 for c in value): return str(Path(value).expanduser().resolve())
    if key == "motionPreset" and isinstance(value, str) and value in MOTION_PRESET_IDS: return value
    if key == "motionSpeed" and finite_number(value) and .5 <= value <= 2: return float(value)
    if key == "motionBounce" and finite_number(value) and 0 <= value <= 1: return float(value)
    if key in {"popupBlur", "barBlur", "barPillShadow"} and type(value) is bool: return value
    if key == "idleProfiles": return validate_profiles(value)
    if key == "niriConfigPath" and isinstance(value, str) and len(value) <= 4096 and not any(ord(c) < 32 for c in value):
        return str(Path(value).expanduser().resolve()) if value else ""
    if key == "density" and value in ("compact", "comfortable"): return value
    if key == "appearanceProfiles" and isinstance(value, list) and 1 <= len(value) <= 20:
        profiles = [appearance_profile(item, validate_preference) for item in value]
        if len({p["name"].casefold() for p in profiles}) != len(profiles): raise ValueError("Duplicate profile names")
        normalized = [dict(DRACULA_PROFILE), *[p for p in profiles if p["name"].casefold() != "dracula"]]
        if len(normalized) > 20: raise ValueError("Keep at most 19 custom profiles plus Dracula")
        return normalized
    if key == "controlLayout": return control_layout(value)
    if key == "controlGrid": return control_grid(value)
    if key in {"activityCompactMaxWidth", "activityPopupMaxWidth", "activityPopupMaxHeight"} and type(value) is int:
        low, high = {"activityCompactMaxWidth": (120, 1200), "activityPopupMaxWidth": (400, 1600), "activityPopupMaxHeight": (320, 2160)}[key]
        if low <= value <= high or key == "activityPopupMaxHeight" and value == 0: return value
    if key == "controlWidth" and type(value) is int and 480 <= value <= 900: return value
    if key == "displayLayout" and value == []: return []
    if key == "displayLayout": return validate_layout(value)
    if key == "dndUntil" and type(value) is int and -1 <= value <= 4102444800000: return value
    if key in {"wallpaperFolder"} and isinstance(value, str) and len(value) <= 4096 and "\x00" not in value:
        return str(Path(value).expanduser().resolve()) if value else ""
    if key == "notificationMutedApps" and isinstance(value, list) and len(value) <= 100:
        if all(isinstance(item, str) and 0 < len(item) <= 256 and not any(ord(c) < 32 for c in item) for item in value):
            return list(dict.fromkeys(value))
        raise ValueError("Invalid notification rule")
    if key == "notificationBlockedApps" and isinstance(value, list) and len(value) <= 100:
        if all(isinstance(item, str) and 0 < len(item) <= 256 and not any(ord(c) < 32 for c in item) for item in value):
            return list(dict.fromkeys(value))
        raise ValueError("Invalid notification rule")
    if key in {"notificationQuietHours", "notificationPopups", "statusToasts"} and type(value) is bool: return value
    # The quiet-hours window shares night light's clock format (HH:MM, wraps midnight).
    if key in {"notificationQuietStart", "notificationQuietEnd"}:
        clock_minutes(value); return value
    if key == "activityEnabled" and type(value) is bool: return value
    if key == "barStyle" and isinstance(value, str) and value in {"islands", "connected"}:
        return value
    if key == "barBorderWidth" and type(value) is int and 0 <= value <= 4: return value
    if key == "barCorners": return bar_corners(value)
    if key == "barIslandStyles": return bar_island_styles(value)
    if key == "barFontSize" and type(value) is int and 12 <= value <= 16:
        return value
    if key == "desktopWidgets": return desktop_widgets(value)
    if key == "barGestures":
        bar_modules, extra_gestures = _catalog_bar_and_gestures()
        actions = _BASE_GESTURE_ACTIONS | extra_gestures
        gestures = {"left", "right", "middle", "scrollUp", "scrollDown"}
        if (isinstance(value, dict) and set(value) <= bar_modules
                and all(isinstance(bindings, dict) and set(bindings) <= gestures
                        and all(isinstance(action, str) and action in actions for action in bindings.values())
                        for bindings in value.values())):
            return copy.deepcopy(value)
    if key == "barLayout" and isinstance(value, dict) and set(value) == {"left", "center", "right"}:
        bar_modules, _ = _catalog_bar_and_gestures()
        seen, normalized = set(), {}
        for zone in ("left", "center", "right"):
            modules = value[zone]
            if not isinstance(modules, list) or len(modules) > len(bar_modules):
                raise ValueError("Invalid bar zone")
            for module in modules:
                if not isinstance(module, str) or module not in bar_modules or module in seen:
                    raise ValueError("Unknown or duplicate bar module")
                seen.add(module)
            normalized[zone] = list(modules)
        return normalized
    if key == "animations" and type(value) is bool: return value
    if key == "weatherLocation":
        return location(value)
    if key == "weatherUnit" and isinstance(value, str) and value in {"celsius", "fahrenheit"}:
        return value
    if key == "opacity" and type(value) in {int, float} and math.isfinite(value) and 0.60 <= value <= 1:
        return float(value)
    if key == "accent" and isinstance(value, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", value):
        return value.lower()
    if key == "language" and value == "en":
        return value
    if key == "terminal" and isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9_.+-]{1,80}", value):
        return value
    if key == "bluetoothAdapter" and isinstance(value, str) and (value == "" or re.fullmatch(r"/org/bluez/hci[0-9]+", value)):
        return value
    if key == "tasks" and isinstance(value, list) and len(value) <= 100:
        tasks, ids = [], set()
        for item in value:
            if not isinstance(item, dict):
                raise ValueError("Invalid task")
            ident, text, done = item.get("id"), item.get("text"), item.get("done")
            if (not isinstance(ident, str) or not re.fullmatch(r"[A-Za-z0-9-]{1,64}", ident)
                    or ident in ids or not isinstance(text, str) or not 1 <= len(text.strip()) <= 240 or type(done) is not bool):
                raise ValueError("Invalid task")
            ids.add(ident)
            tasks.append({"id": ident, "text": text.strip(), "done": done})
        return tasks
    if key == "wallpaper" and isinstance(value, str) and (value == "" or (Path(value).is_absolute() and Path(value).is_file())):
        return value
    raise ValueError(f"Invalid preference: {key}")


class Preferences:
    def __init__(self, path: Path | None = None) -> None:
        config = Path(os.environ.get("XDG_CONFIG_HOME", str(Path.home() / ".config")))
        self.path = path or config / "lme-shell/settings.json"
        self.values = copy.deepcopy(DEFAULT_PREFERENCES)
        self._stamp: tuple[int, int, int] | None = None
        self._corrupt = False
        self._unknown: dict[str, Any] = {}
        self._lock = threading.RLock()
        self.revision = 0
        self.reload()

    def reload(self, force: bool = False) -> None:
        with self._lock:
            try:
                stat = self.path.stat()
                stamp = (stat.st_mtime_ns, stat.st_size, stat.st_ino)
                if not force and stamp == self._stamp: return
                self.revision += 1
                saved = json.loads(self.path.read_text(encoding="utf-8"))
                if isinstance(saved, dict):
                    values = copy.deepcopy(DEFAULT_PREFERENCES)
                    for key, value in saved.items():
                        try: values[key] = validate_preference(key, value)
                        except ValueError: pass
                    if saved.get("recordingEncoder") == "cpu" and "recordingFormat" not in saved:
                        values["recordingEncoder"] = "auto"
                    self.values = values
                    self._unknown = {k: v for k, v in saved.items() if k not in DEFAULT_PREFERENCES and k not in RETIRED_PERSISTENCE}
                    self._stamp = stamp
                    self._corrupt = False
            except FileNotFoundError:
                if self._stamp is not None:
                    self.values = copy.deepcopy(DEFAULT_PREFERENCES)
                    self._stamp = None
                    self._unknown = {}
                    self._corrupt = False
            except (OSError, UnicodeError, json.JSONDecodeError, ArithmeticError):
                self._corrupt = True

    def set(self, key: str, value: Any, token: str | None = None) -> None:
        if token is not None:
            if not isinstance(token, str): raise ValueError("Invalid setting token")
            value = (
                ({} if value is None else {token: value})
                if key in ("wallpaperOutputs", "launchpadEntries")
                else {token: value}
                if key == "liquidGlass"
                else widget_patch(token, value)
                if key == "desktopWidgets"
                else theme_token(key, token, value)
            )
            if key == "wallpaperOutputs":
                if not token: raise ValueError("A display name is required")
                validate_wallpaper("wallpaperPlaylistOutput", token)
        self.update({key: value}, token=token)

    def update(self, values: dict[str, Any], token: str | None = None, backup: bool = False) -> Path | None:
        with self._lock:
            values = dict(values)
            for key, value in values.items():
                if token is not None and key == "liquidGlass": values[key] = validate_glass(value, partial=True)
                elif token is not None and key == "desktopWidgets": values[key] = desktop_widgets(value, partial=True)
                else: values[key] = validate_preference(key, value)
            self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            lock_fd = os.open(self.path.with_suffix(".lock"), os.O_CREAT | os.O_RDWR, 0o600)
            with os.fdopen(lock_fd, "w") as lock:
                try: acquire_exclusive(lock, self.path.with_suffix(".lock"))
                except TimeoutError as exc: raise CommandError(f"{self.path.name} is locked by another process") from exc
                self.reload(force=True)
                if self._corrupt: raise CommandError(_CORRUPT_SETTINGS_MESSAGE)
                if token is not None:
                    key = next(iter(values))
                    if key == "desktopWidgets":
                        values[key] = merge_widgets(self.values[key], values[key], token)
                    else:
                        merged = dict(self.values[key])
                        merged.pop(token, None)
                        merged.update(values[key])
                        values[key] = merged
                        if key == "wallpaperOutputs": values[key] = validate_wallpaper(key, values[key])
                backup_path = self.path.parent / ("settings-before-import-" + str(time.time_ns()) + ".json") if backup else None
                if backup_path: write_json(backup_path, document({**self._unknown, **self.values}, "backup"))
                self._write({**self.values, **values})
                return backup_path

    def _write(self, updated: dict[str, Any]) -> None:
        temporary: str | None = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w", encoding="utf-8", dir=self.path.parent,
                prefix=".settings-", suffix=".json", delete=False,
            ) as handle:
                temporary = handle.name
                os.chmod(temporary, 0o600)
                json.dump({**self._unknown, **updated}, handle, indent=2, allow_nan=False)
                handle.write("\n")
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary, self.path)
            fsync_directory(self.path.parent)
            self.values = updated
            self.revision += 1
            stat = self.path.stat()
            self._stamp = (stat.st_mtime_ns, stat.st_size, stat.st_ino)
        finally:
            if temporary and os.path.exists(temporary): os.unlink(temporary)


def reply(ok: bool, **payload: Any) -> int:
    print(json.dumps(dict(ok=ok, **payload), ensure_ascii=False, separators=(",", ":")), flush=True)
    return 0 if ok else 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--path", type=Path, default=None, help="The settings document (default: the user's)")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--read", action="store_true", help="Read and validate preferences merged over defaults")
    mode.add_argument("--set", dest="values", help="A JSON object of preference values")
    mode.add_argument("--key", help="A single preference key to update")
    parser.add_argument("--value", default=None, help="JSON-encoded value for --key")
    parser.add_argument("--token", default=None, help="Optional token for partial/map updates with --key")
    args = parser.parse_args()

    if args.read:
        if args.value is not None or args.token is not None:
            parser.error("--value/--token cannot be used with --read")
        prefs = Preferences(args.path)
        if prefs._corrupt:
            return reply(False, message=_CORRUPT_SETTINGS_MESSAGE)
        return reply(True, preferences=prefs.values, defaults=DEFAULT_PREFERENCES)

    if args.values is not None:
        if args.value is not None or args.token is not None:
            parser.error("--value/--token cannot be used with --set")
        try:
            values = json.loads(args.values)
        except ValueError:
            return reply(False, message="Invalid settings payload.")
        if not isinstance(values, dict) or not values:
            return reply(False, message="Invalid settings payload.")
        try:
            prefs = Preferences(args.path)
            prefs.update(values)
        except (CommandError, ValueError) as error:
            return reply(False, message=str(error)[:180])
        except OSError:
            return reply(False, message="Settings could not be written. Check the session and local storage.")
        return reply(True, message="Settings updated", preferences=prefs.values)

    if args.key == "wallpaper":
        return reply(False, message="Use the wallpaper action to change wallpaper")
    if args.value is None:
        return reply(False, message="Missing --value for --key")
    try:
        value = json.loads(args.value)
    except ValueError:
        return reply(False, message="Invalid setting value.")
    try:
        prefs = Preferences(args.path)
        prefs.set(args.key, value, token=args.token)
    except (CommandError, ValueError) as error:
        return reply(False, message=str(error)[:180])
    except OSError:
        return reply(False, message="Settings could not be written. Check the session and local storage.")
    return reply(True, message="Preferences saved", preferences=prefs.values)


if __name__ == "__main__":
    raise SystemExit(main())
