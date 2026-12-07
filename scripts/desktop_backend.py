#!/usr/bin/env python3
"""LME shell's unprivileged JSON-lines backend (Python standard library only).

Every output line is a complete state snapshot. Input lines are objects such as
{"action":"volume","value":45}. System commands never go through a shell; user-authored Launchpad Bash is explicit. --demo is
explicitly isolated from the live machine; --once performs read-only sampling.
"""

from __future__ import annotations

import argparse
import configparser
from concurrent.futures import CancelledError, ThreadPoolExecutor
import copy
import json
import math
import os
from pathlib import Path
import re
import selectors
import shlex
import signal
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
from typing import Any

from command_runner import CommandError, CommandRunner, TOOLS
from wallpaper_actions import WallpaperChangeCapabilities, provide_changes as provide_wallpaper_changes
from action_pending import acknowledge, emit as publish, handle_line  # REL: scripts/action_pending.py::handle_line/emit – JSON-lines ack/snapshot protocol
from settings_schema import Schema as PreferenceSchema

from desktop_widgets import widgets as desktop_widgets, widget_patch, merge as merge_widgets
from charge_control import ChargeControl, HELPER_PATH, trusted_helper
from weather import WeatherClient, location
from weather_actions import WeatherCapabilities, provide as provide_weather
from charge_actions import ChargeCapabilities, provide as provide_charge
from desktop_features import (APPEARANCE_KEYS, DRACULA_PROFILE, DEFAULT_CONTROL_LAYOUT, DEFAULT_CONTROL_GRID, MOTION_DEFAULTS, MOTION_PRESET_IDS, THEME_DEFAULTS, PALETTE_DEFAULTS,
                              appearance_profile, control_layout, control_grid, wallpaper_library, calculate, theme_overrides, theme_token, bar_corners, bar_island_styles, PALETTE_CATALOG, PALETTE_IDS, PALETTE_SCHEMES)
from display_control import DisplayControl, validate_layout, apply_layout, current_layout
from display_actions import PreviewCapabilities, PlatformCapabilities, provide as provide_display, provide_platform
from storage import acquire_exclusive, finite_number, fsync_directory, read_json, write_json
from system_monitor import SystemMonitor
from idle_control import IdleControl, DEFAULT_IDLE_PROFILES, validate_profiles, secure_lock, lock_ipc, prepare_sleep, POST_SECURE_INPUT_SETTLE, wait_post_lock_settle
from niri_keybinds import read_keybinds
from niri_events import NiriStateCache, read_niri_state
from night_light import NightLight, clock_minutes
from privacy import captures
from content_types import MAX_TEXT
from gowall_actions import GowallCapabilities, provide as provide_gowall
from saver_actions import SaverCapabilities, provide as provide_saver
from recording_actions import RecordingCapabilities, provide as provide_recording
from palette_actions import PaletteCapabilities, provide as provide_palette
import palette_sinks
from image_actions import ImageCapabilities, open_image, provide_image
from lock_actions import LockCapabilities, provide as provide_lock
from screen_recording import Recorder
from display_mirror import DisplayMirror
from mirror_actions import MirrorCapabilities, provide as provide_mirror
from file_search_actions import SearchCapabilities, provide as provide_file_search
from file_search import roots as search_roots, search as search_files
from threading import Event
from prefs_watcher import PrefsWatcher
from wallpaper_palette import preview as palette_preview, validate_palette, follow_wallpaper_palette
from battery_info import battery_details, aggregate as aggregate_batteries
from peripheral_battery import bluetooth_device, kernel_batteries, merge_batteries
from settings_transfer import export_document, read_document, document, RETIRED_PERSISTENCE
from liquid_glass import DEFAULTS as GLASS_DEFAULTS, validate as validate_glass, provide_blur
from wallpaper import Wallpapers, DEFAULTS as WALLPAPER_DEFAULTS, TRANSITIONS as WALLPAPER_TRANSITIONS, output_name as wallpaper_output_name, validate as validate_wallpaper
from launcher_history import LauncherHistory
from launchpad import Launchpad, entries as launchpad_entries
from local_content_actions import LocalContentCapabilities, provide as provide_local_content
from audio_actions import AudioCapabilities, provide as provide_audio
from audio_device_actions import DeviceCapabilities, provide as provide_audio_devices
from ime_actions import ImeCapabilities, provide as provide_ime
from equalizer_actions import EqualizerCapabilities, provide as provide_equalizer
from window_actions import WindowCapabilities, provide as provide_windows
from appearance_actions import AppearanceCapabilities, provide as provide_appearance
from wallpaper_actions import (WallpaperScanCapabilities, provide as provide_wallpaper_scan,
                               WallpaperDaemonCapabilities, provide_daemon as provide_wallpaper_daemon)
from wifi_actions import WifiCapabilities, provide as provide_wifi, perform as perform_wifi, busy as wifi_busy, toggle as toggle_wifi, ConnectionsCapabilities, provide_connections
from backend_actions import ActionRegistry
from backend_providers import provider_factories
from launchpad_actions import LaunchpadCapabilities, provide as provide_launchpad
from night_light_actions import NightLightCapabilities, provide as provide_night_light
from idle_actions import IdleCapabilities, provide as provide_idle
from keybind_actions import KeybindCapabilities, provide as provide_keybinds
from image_utilities import ImageUtilities
from battery_saver import BatterySaver, brightness_state
from feature_catalog import CatalogError, catalog as feature_catalog, empty_catalog, legacy_ids, validate_legacy, bounded


PREFERENCE_SCHEMA = PreferenceSchema(
    legacy_validator=lambda key, value: _validate_legacy_preference(key, value),
    validators={**{key: lambda value, key=key: _validate_legacy_preference(key, value) for key in ("bluetoothAdapter", "lyricsMode", "weatherUnit", "osdPosition", "osdLayout", "osdOutput", "nightLightMode", "nightLightStart", "nightLightEnd", "idleProfiles", "niriConfigPath", "weatherLocation")}, "fileSearchRoots": search_roots},
    resolvers={
        "glass": lambda key: GLASS_DEFAULTS, "profiles": lambda key: [DRACULA_PROFILE],
        "controlLayout": lambda key: DEFAULT_CONTROL_LAYOUT, "controlGrid": lambda key: DEFAULT_CONTROL_GRID,
        "idleProfiles": lambda key: DEFAULT_IDLE_PROFILES, "motion": lambda key: MOTION_DEFAULTS[key], "theme": lambda key: THEME_DEFAULTS[key],
        "palette": lambda key: PALETTE_DEFAULTS[key], "wallpaper": lambda key: WALLPAPER_DEFAULTS[key],
    })
DEFAULT_PREFERENCES = PREFERENCE_SCHEMA.defaults()

BAR_MODULES = {"launcher", "overview", "workspaces", "windowTitle", "media", "resources", "tray",
               "notifications", "audio", "network", "battery", "clock", "settings", "activity", "privacy", "power", "desktop", "launchpad"}
FEATURE_CATALOG_ERROR, FEATURE_CATALOG, _catalog_initialized = '', empty_catalog(), False
BACKEND_PROVIDER_FALLBACKS = BACKEND_FACTORIES = {'nightLight': provide_night_light, 'idle': provide_idle, 'keybinds': provide_keybinds, 'weather': provide_weather, 'batterySaver': provide_saver, 'mirroring': provide_mirror, 'audio': provide_audio_devices, 'wifi': provide_connections, 'ime': provide_ime, 'equalizer': provide_equalizer}


def initialize_catalog():
    global FEATURE_CATALOG, FEATURE_CATALOG_ERROR, BAR_MODULES, _catalog_initialized, BACKEND_FACTORIES
    if _catalog_initialized: return
    _catalog_initialized = True
    try:
        data = validate_legacy(feature_catalog(), {**legacy_ids(Path(__file__).resolve().parents[1]), 'bar': BAR_MODULES}, PREFERENCE_SCHEMA.legacy_keys)
        FEATURE_CATALOG, BACKEND_FACTORIES = data, bounded(lambda: provider_factories(data, BACKEND_PROVIDER_FALLBACKS))
    except CatalogError as error:
        FEATURE_CATALOG_ERROR = str(error)
        print(f'Feature catalog: {error}', file=sys.stderr)
    BAR_MODULES = BAR_MODULES | set(FEATURE_CATALOG['ids']['bar'])


POWER_PROFILE_SERVICES = (
    ("org.freedesktop.UPower.PowerProfiles", "/org/freedesktop/UPower/PowerProfiles", "org.freedesktop.UPower.PowerProfiles"),
    ("net.hadess.PowerProfiles", "/net/hadess/PowerProfiles", "net.hadess.PowerProfiles"),
)
POWER_PROFILES = {"power-saver", "balanced", "performance"}
NETWORK_SUMMARY_FIELDS = "GENERAL.DEVICE,GENERAL.TYPE,GENERAL.STATE,AP.IN-USE,AP.SSID,AP.SIGNAL"


def desktop_unescape(value: str) -> str:
    """Decode desktop-entry string escapes, leaving Exec quoting escapes intact."""
    mapping = {"s": " ", "n": "\n", "t": "\t", "r": "\r", "\\": "\\"}
    return re.sub(r"\\([sntr\\])", lambda match: mapping[match[1]], value)


def desktop_exec(value: str, name: str, icon: str, path: str) -> list[str]:
    """Tokenize Exec without shell expansion and implement desktop field codes.

    File/URL codes are omitted for an ordinary launcher invocation. %i expands
    to two arguments; %c and %k are values, never parsed as executable syntax.
    Invalid field codes and embedded multi-argument codes reject the entry.
    """
    tokens = shlex.split(desktop_unescape(value), posix=True)
    result: list[str] = []
    removed = set("fFuUdDnNvm")  # Includes deprecated codes still in older entries.
    for token in tokens:
        if token == "%i":
            if icon:
                result.extend(["--icon", icon])
            continue
        if token in {f"%{code}" for code in removed}:
            continue
        expanded = ""
        index = 0
        while index < len(token):
            if token[index] != "%":
                expanded += token[index]
                index += 1
                continue
            index += 1
            if index >= len(token):
                raise ValueError("Incomplete desktop field code")
            code = token[index]
            index += 1
            if code == "%":
                expanded += "%"
            elif code == "c":
                expanded += name
            elif code == "k":
                expanded += path
            elif code in "FUi":
                raise ValueError("Multi-argument field code embedded in token")
            elif code in removed:
                continue
            else:
                raise ValueError(f"Unknown desktop field code: %{code}")
        if expanded:
            result.append(expanded)
    if not result or not result[0]:
        raise ValueError("Desktop entry has no executable")
    return result


def locale_candidates() -> list[str]:
    raw = os.environ.get("LC_ALL") or os.environ.get("LC_MESSAGES") or os.environ.get("LANG") or ""
    language = raw.split(".")[0]
    if language in {"C", "POSIX", ""}:
        return []
    base, _, modifier = language.partition("@")
    short = base.split("_")[0]
    return list(dict.fromkeys([language, base, short + (f"@{modifier}" if modifier else ""), short]))


class Applications:
    def __init__(self, paths: list[Path] | None = None) -> None:
        if paths is None:
            user = Path(os.environ.get("XDG_DATA_HOME", str(Path.home() / ".local/share")))
            system = os.environ.get("XDG_DATA_DIRS", "/usr/local/share:/usr/share").split(":")
            paths = [user / "applications", *[Path(p) / "applications" for p in system if p]]
        self.paths = paths
        self.entries: dict[str, dict[str, Any]] = {}

    def scan(self) -> list[dict[str, Any]]:
        self.entries = {}
        seen: set[str] = set()
        for base in self.paths:
            if not base.is_dir(): continue
            for path in sorted(base.rglob("*.desktop")):
                desktop_id = str(path.relative_to(base)).replace(os.sep, "-")
                if desktop_id in seen:
                    continue
                # A Hidden user override must suppress its system counterpart.
                seen.add(desktop_id)
                try:
                    parser = configparser.ConfigParser(interpolation=None, strict=False)
                    parser.optionxform = str
                    parser.read(path, encoding="utf-8")
                    entry = parser["Desktop Entry"]
                    if entry.get("Type") != "Application" or entry.get("Hidden", "false").lower() == "true":
                        continue
                    if entry.get("NoDisplay", "false").lower() == "true":
                        continue
                    desktops = set(os.environ.get("XDG_CURRENT_DESKTOP", "niri").split(":"))
                    only = set(filter(None, entry.get("OnlyShowIn", "").split(";")))
                    excluded = set(filter(None, entry.get("NotShowIn", "").split(";")))
                    if (only and not only.intersection(desktops)) or excluded.intersection(desktops):
                        continue
                    try_exec = desktop_unescape(entry.get("TryExec", ""))
                    if try_exec and not shutil.which(try_exec):
                        continue
                    name = entry.get("Name", "")
                    for candidate in locale_candidates():
                        if entry.get(f"Name[{candidate}]"):
                            name = entry[f"Name[{candidate}]"]
                            break
                    name = desktop_unescape(name)
                    if not name:
                        continue
                    icon = desktop_unescape(entry.get("Icon", ""))
                    absolute = str(path.resolve())
                    argv = desktop_exec(entry.get("Exec", ""), name, icon, absolute)
                    terminal = entry.get("Terminal", "false").lower() == "true"
                    self.entries[desktop_id] = {
                        "id": desktop_id, "name": name, "icon": icon, "path": absolute,
                        "terminal": terminal, "argv": argv,
                    }
                    for field, key in [("GenericName", "genericName"), ("Comment", "comment"), ("Keywords", "keywords")]:
                        value = entry.get(field, "")
                        for candidate in locale_candidates():
                            if entry.get(f"{field}[{candidate}]"):
                                value = entry[f"{field}[{candidate}]"]
                                break
                        value = desktop_unescape(value)
                        self.entries[desktop_id][key] = [word for word in value.split(";") if word] if key == "keywords" else value
                except (OSError, UnicodeError, configparser.Error, KeyError, ValueError):
                    continue
        return sorted(
            [{key: value for key, value in entry.items() if key != "argv"} for entry in self.entries.values()],
            key=lambda app: (app["name"].casefold(), app["id"]))


def validate_preference(key: str, value: Any) -> Any:
    return PREFERENCE_SCHEMA.validate(key, value)


def _validate_legacy_preference(key: str, value: Any) -> Any:
    if key in ("barLayout", "barGestures"): initialize_catalog()
    if key in WALLPAPER_DEFAULTS: return validate_wallpaper(key,value)
    if key == 'liquidGlass': return validate_glass(value)
    if key == "surfaceStyle" and value in ("smoked", "liquid"): return value
    if key in ("glassSelection", "reducedTransparency") and type(value) is bool: return value
    if key == 'launchpadEntries': return launchpad_entries(value)
    if key == 'launchpadEnabled' and type(value) is bool: return value
    if key == 'launcherRanking' and type(value) is bool: return value
    if key == "shellName" and isinstance(value, str):
        name = value.strip()
        if 1 <= len(name) <= 48 and not any(ord(c) < 32 or ord(c) == 127 for c in value): return name
    if key in {'themeOverrides', 'fontOverrides'}: return theme_overrides(value, fonts=key == 'fontOverrides')
    if key == 'fontSize' and type(value) is int and 12 <= value <= 20: return value
    if key == 'barEdge' and value in ('top', 'bottom'): return value
    if key in {'barEdgeMargin', 'barSideMargin', 'barHeight'} and type(value) is int:
        low, high = {'barEdgeMargin': (0, 64), 'barSideMargin': (0, 160), 'barHeight': (36, 64)}[key]
        if low <= value <= high: return value
    if key == "nightLightMode" and value in ("manual", "schedule", "sunset"): return value
    if key in {"nightLightStart", "nightLightEnd"}: clock_minutes(value); return value
    if key in {"desktopEnabled", "desktopShapes", "mediaShapes", "mediaStability", "mediaControls", "springMotion", "shapeMorph", "animatedTabs", "mediaWave", "fontPicker", "pointerRipple", "colorPicker", "privacyIndicators", "dndWhileSharing", "batteryDetails", "audioVisualizer", "quickNotes", "recordingEnabled", "wallpaperPaletteAuto", "paletteSinkKitty", "paletteSinkKittyInclude"} and type(value) is bool: return value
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
    if key in {"notificationWidth", "notificationMargin", "notificationRadius", "notificationPadding", "notificationBorderWidth", "notificationTitleSize", "notificationBodySize", "notificationIdleSpeed"} and type(value) is int:
        low, high = {"notificationWidth": (300, 640), "notificationMargin": (0, 64), "notificationRadius": (0, 48),
                     "notificationPadding": (12, 28), "notificationBorderWidth": (0, 4), "notificationTitleSize": (12, 24),
                     "notificationBodySize": (11, 22), "notificationIdleSpeed": (6, 40)}[key]
        if low <= value <= high: return value
    if key == "osdPosition" and value in ("top-left","top-center","top-right","center-left","center","center-right","bottom-left","bottom-center","bottom-right"): return value
    if key == "osdLayout" and value in ("horizontal","vertical"): return value
    if key == "osdOutput" and isinstance(value,str) and 1 <= len(value) <= 128 and not any(ord(c)<32 for c in value): return value
    if key == "paletteSource" and value in ("dracula","wallpaper","preset"): return value
    if key == "palettePreset" and isinstance(value,str) and value in PALETTE_IDS: return value
    if key == "paletteScheme" and value in PALETTE_SCHEMES: return value
    if key == "paletteMode" and value in ("dark","light"): return value
    if key == "paletteContrast" and finite_number(value) and -1 <= value <= 1: return float(value)
    if key == "wallpaperPalette": return validate_palette(value)
    if key == "recordingEncoder" and value in ("auto","nvidia","cpu","radeon"): return value
    if key == "recordingAudio" and value in ("none","system","microphone"): return value
    if key == "recordingFormat" and value in ("mkv","mp4","mov","webm"): return value
    if key == "recordingCodec" and value in ("auto","h264","hevc","av1","vp9"): return value
    if key == "recordingFps" and type(value) is int and value in (24,30,60,120): return value
    if key == "recordingBitrate" and type(value) is int and 1000 <= value <= 100000: return value
    if key == "recordingFolder" and isinstance(value,str) and 1<=len(value)<=4096 and not any(ord(c)<32 for c in value): return str(Path(value).expanduser().resolve())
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
        if all(isinstance(item, str) and 0 < len(item) <= 256
               and not any(ord(c) < 32 for c in item) for item in value):
            return list(dict.fromkeys(value))
        raise ValueError("Invalid notification rule")
    if key == "notificationBlockedApps" and isinstance(value, list) and len(value) <= 100:
        if all(isinstance(item, str) and 0 < len(item) <= 256
               and not any(ord(c) < 32 for c in item) for item in value):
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
        actions = {"default", "none", "control", "audio", "devices", "agenda", "system", "wifi", "notifications", "activity",
                   "launchpad", "launcher", "settings", "power", "overview", "workspaceBoard", "mute", "dnd",
                   "volumeUp", "volumeDown", "mediaToggle", "mediaNext", "mediaPrevious", "workspaceNext", "workspacePrevious"}
        actions |= set(FEATURE_CATALOG["ids"]["gesture"])
        gestures = {"left", "right", "middle", "scrollUp", "scrollDown"}
        if (isinstance(value, dict) and set(value) <= BAR_MODULES
                and all(isinstance(bindings, dict) and set(bindings) <= gestures
                        and all(isinstance(action, str) and action in actions for action in bindings.values())
                        for bindings in value.values())):
            return copy.deepcopy(value)
    if key == "barLayout" and isinstance(value, dict) and set(value) == {"left", "center", "right"}:
        seen, normalized = set(), {}
        for zone in ("left", "center", "right"):
            modules = value[zone]
            if not isinstance(modules, list) or len(modules) > len(BAR_MODULES):
                raise ValueError("Invalid bar zone")
            for module in modules:
                if not isinstance(module, str) or module not in BAR_MODULES or module in seen:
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
        self._corrupt = False; self._unknown = {}; self._lock = threading.RLock(); self.revision = 0
        self.reload()

    def reload(self, force: bool = False) -> None:
        with self._lock:
            try:
                stat = self.path.stat()
                stamp = (stat.st_mtime_ns, stat.st_size, stat.st_ino)
                if not force and stamp == self._stamp: return
                self.revision += 1; saved = json.loads(self.path.read_text(encoding="utf-8"))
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
                    self.values = copy.deepcopy(DEFAULT_PREFERENCES); self._stamp = None; self._unknown = {}; self._corrupt = False
            except (OSError, UnicodeError, json.JSONDecodeError, ArithmeticError): self._corrupt = True

    def set(self, key: str, value: Any, token: str | None = None) -> None:
        if token is not None:
            if not isinstance(token, str): raise ValueError('Invalid setting token')
            value = ({} if value is None else {token:value}) if key in ('wallpaperOutputs','launchpadEntries') else {token:value} if key == 'liquidGlass' else widget_patch(token,value) if key == 'desktopWidgets' else theme_token(key,token,value)
            if key == 'wallpaperOutputs':
                if not token: raise ValueError('A display name is required')
                validate_wallpaper('wallpaperPlaylistOutput',token)
        self.update({key:value}, token=token)

    def update(self, values: dict[str, Any], token: str | None = None, backup: bool = False) -> Path | None:
        with self._lock:
            values = dict(values)
            for key, value in values.items():
                if token is not None and key == 'liquidGlass': values[key] = validate_glass(value, partial=True)
                elif token is not None and key == 'desktopWidgets': values[key] = desktop_widgets(value, partial=True)
                else: values[key] = validate_preference(key, value)
            self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            lock_fd = os.open(self.path.with_suffix(".lock"), os.O_CREAT | os.O_RDWR, 0o600)
            with os.fdopen(lock_fd, "w") as lock:
                try: acquire_exclusive(lock, self.path.with_suffix(".lock"))
                except TimeoutError as exc: raise CommandError(f"{self.path.name} is locked by another process") from exc
                self.reload(force=True)
                if self._corrupt: raise CommandError("settings.json could not be read; it was left unchanged. Repair it before changing settings.")
                if token is not None:
                    key = next(iter(values))
                    if key == "desktopWidgets": values[key] = merge_widgets(self.values[key],values[key],token)
                    else:
                        merged = dict(self.values[key]); merged.pop(token, None); merged.update(values[key])
                        values[key] = merged
                        if key == 'wallpaperOutputs': values[key] = validate_wallpaper(key,values[key])
                backup_path = self.path.parent / ("settings-before-import-" + str(time.time_ns()) + ".json") if backup else None
                if backup_path: write_json(backup_path, document({**self._unknown, **self.values}, "backup"))
                self._write({**self.values, **values})
                return backup_path

    def _write(self, updated: dict[str, Any]) -> None:
        temporary: str | None = None
        try:
            with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=self.path.parent,
                                             prefix=".settings-", suffix=".json", delete=False) as handle:
                temporary = handle.name
                os.chmod(temporary, 0o600)
                json.dump({**self._unknown, **updated}, handle, indent=2, allow_nan=False)
                handle.write("\n")
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary, self.path); fsync_directory(self.path.parent)
            self.values = updated; self.revision += 1
            stat = self.path.stat(); self._stamp = (stat.st_mtime_ns, stat.st_size, stat.st_ino)
        finally:
            if temporary and os.path.exists(temporary): os.unlink(temporary)


def emit(backend: DesktopBackend, *, force: bool = True) -> bool:  # publishes snapshot+actionPending/lastResult via action_pending.py
    return publish(backend, FEATURE_CATALOG_ERROR, force=force)


def split_nmcli(line: str) -> list[str]:
    fields, current, escaped = [], "", False
    for character in line:
        if escaped:
            current += character
            escaped = False
        elif character == "\\":
            escaped = True
        elif character == ":":
            fields.append(current)
            current = ""
        else:
            current += character
    fields.append(current + ("\\" if escaped else ""))
    return fields


class DesktopBackend:
    def __init__(self, runner: CommandRunner | None = None, preferences: Preferences | None = None,
                 apps: Applications | None = None, proc: Path = Path("/proc"), sysfs: Path = Path("/sys"),
                 demo: bool = False, settings_only: bool = False, weather: WeatherClient | None = None,
                 weather_fetch: bool = True, manage_idle: bool = False, session_daemons: bool = True, no_wallpaper: bool = False,
                 no_system_probes: bool = False, no_native_overlap: bool = False) -> None:
        self.demo = demo
        self.settings_only = settings_only
        self.no_system_probes = no_system_probes
        self.no_native_overlap = no_native_overlap
        self.shell_entry = os.environ.get('LME_SHELL_ENTRY') or str(Path(__file__).resolve().parents[1] / 'shell.qml')
        self.manage_idle = manage_idle
        self.no_wallpaper = no_wallpaper
        self.session_daemons = session_daemons
        self.runner = runner or CommandRunner()
        self.preferences = preferences or Preferences()
        self.applications = apps or Applications()
        self.proc, self.sysfs = proc, sysfs
        self.weather = weather or WeatherClient()  # DEPRECATED(Q5->Q6): real sessions fetch natively (qml/services/WeatherState.qml); this client stays the A/B window
        self.weather_fetch = weather_fetch
        self.charger = ChargeControl(sysfs)
        self.charge_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="lme-charge")
        self.charge_job = None
        self.feature_executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="lme-feature")
        self.feature_jobs = {}
        self.wallpapers = Wallpapers(self.runner,self.preferences)
        self.launcher_history = LauncherHistory()
        self.launchpad = Launchpad()
        def refresh_action_niri():
            self.niri = self.niri_state()
            return self.niri
        self._wifi_capabilities = WifiCapabilities(lambda **kwargs: self.network(**kwargs),
            lambda *args, **kwargs: self.runner.run(*args, **kwargs), lambda: self.demo_snapshot()['system']['network'])
        self.actions = ActionRegistry(start_feature=lambda action, operation, **options: self.start_feature(action, operation, **options))  # REL: scripts/backend_actions.py::ActionRegistry
        palette_sinks.configure(lambda: self.preferences.values, self.runner, proc_root=self.proc)
        self.action_state = self.actions.provide([  # REL: scripts/backend_providers.py::provide (factories) – narrow capabilities per provider
            (lambda cap:provide_blur(*cap), (lambda:self.preferences.path.parent,lambda:self.preferences.values['liquidGlass'])),
            (BACKEND_FACTORIES['mirroring'], MirrorCapabilities(settings_only=lambda:self.settings_only,
                preferences=lambda:self.preferences.values,shell_entry=lambda:self.shell_entry,
                available=lambda:self.runner.available('wl-mirror'),run=lambda *args:self.runner.run(*args),
                try_run=lambda *args:self.try_run(*args),start=lambda *args:self.mirror.start(*args),
                stop=lambda:self.mirror.stop(),state=lambda:self.mirror.state(),outputs=lambda:self.display_control.outputs(),
                current=lambda:self.mirror_state,install=lambda value:setattr(self,'mirror_state',value),
                refresh_displays=lambda:self.perform_demo('displayRefresh',{}),displays=lambda:self.displays['outputs'])),
            (provide_display, PreviewCapabilities(lambda:self.displays,lambda value:setattr(self,'displays',value),
                lambda:self.display_control.snapshot(),lambda layout:self.display_control.start(layout),
                lambda token,keep:self.display_control.decide(token,keep),lambda:'batterySaver' in self.feature_jobs,
                lambda:self.battery_saver.guard(),lambda layout:self.preferences.set('displayLayout',layout),
                lambda layout:self.preferences.values.__setitem__('displayLayout',layout))),
            (provide_platform, PlatformCapabilities(lambda:self.compositor_features(),lambda value:setattr(self,'platform',value))),
            (provide_gowall, GowallCapabilities(lambda:tuple(self.feature_jobs), lambda:self.image_utilities.themes(),
                lambda request:self.image_utilities.generate(request), lambda path,destination:self.image_utilities.save(path,destination),
                lambda path,output:self.image_utilities.apply(path,output),lambda:self.image_utilities.state,
                lambda value:setattr(self.image_utilities,'state',value),
                lambda path,terminal:self.image_utilities.setup(path,terminal),lambda:self.preferences.values['terminal'])),
            (BACKEND_FACTORIES['batterySaver'], SaverCapabilities(lambda:self.saver_snapshot(),lambda *args:self.saver_preflight(*args),
                lambda value:self.toggle_battery_saver(value),lambda value:setattr(self,'battery_saver_state',value))),
            (provide_file_search, SearchCapabilities(lambda:self.preferences.values,self.replace_file_search,
                lambda value:setattr(self,'file_search',value),lambda *args:search_files(*args))),
            (BACKEND_FACTORIES['weather'], WeatherCapabilities(lambda:self.preferences.values,lambda query:self.weather.search(query),
                lambda:self.weather.detect(),lambda automatic:self.weather.refresh(automatic),lambda:self.demo_snapshot(),
                lambda values:self.preferences.update(values))),
            (provide_charge, ChargeCapabilities(lambda:self.charging(),lambda:self.charge_job is not None,
                lambda value:setattr(self,'charge_job',self.charge_executor.submit(self.set_charge,value)),
                lambda:setattr(self,'system_cache',None),lambda:self.demo_snapshot()['system']['charging'])),
            (provide_wallpaper_changes, WallpaperChangeCapabilities(lambda:tuple(self.feature_jobs),
                lambda *args,**kwargs:self.apply_wallpaper(*args,**kwargs),lambda output:self.advance_wallpaper(output),
                lambda output:self.reset_wallpaper_output(output),lambda:self.preferences.values,
                lambda path:validate_preference('wallpaper',path),lambda value:validate_wallpaper('wallpaperOutputs',value))),
            (Recorder.provide_stop, lambda: self.recorder.stop()),
            (provide_recording, RecordingCapabilities(lambda:self.preferences.values, lambda:tuple(self.feature_jobs),
                lambda:self.saver_snapshot(), lambda:self.niri_state(), lambda **options:self.battery_saver.guard(**options),
                lambda *args:self.recorder.start(*args))),
            (provide_palette, PaletteCapabilities(self.runner.executable, lambda:self.preferences.values,
                lambda value:setattr(self,'palette_preview',value), lambda *args:palette_preview(self.runner,*args),
                lambda:self.palette_preview,lambda values:self.preferences.update(values))),
            (provide_image, ImageCapabilities(lambda path:open_image(self.runner,path))),
            (provide_lock, LockCapabilities(self.runner.executable,lambda:self.lock_session)),
            (BACKEND_FACTORIES['wifi'], ConnectionsCapabilities(self._wifi_capabilities, self.runner.available, lambda:tuple(self.feature_jobs), split_nmcli, lambda argv:self.runner.spawn(argv), lambda name:self.runner.executable(name))),
            (provide_wallpaper_scan, WallpaperScanCapabilities(lambda folder: wallpaper_library(folder),
                lambda: self.wallpaper_library, lambda value: setattr(self, 'wallpaper_library', value))),
            (provide_wallpaper_daemon, WallpaperDaemonCapabilities(lambda name: self.runner.available(name),
                lambda *args, **kwargs: self.runner.run(*args, **kwargs), lambda: self.wallpapers.ready(),
                lambda value: setattr(self, 'wallpaper_daemon', value))),
            (provide_appearance, AppearanceCapabilities(lambda: self.preferences.values,
                lambda **kwargs: self.preferences.reload(**kwargs), lambda *args, **kwargs: self.preferences.update(*args, **kwargs),
                lambda key, value: validate_preference(key, value), lambda: DEFAULT_PREFERENCES,
                lambda action, request: self.appearance_action(action, request))),
            (provide_windows, WindowCapabilities(lambda *args, **kwargs: self.runner.run(*args, **kwargs),  # DEPRECATED(Q4->Q6): compositor actions route natively (WindowState.qml); A/B window
                lambda argv: self.runner.spawn(argv), lambda name: self.runner.executable(name), lambda name: self.runner.available(name),
                lambda: self.preferences.values, lambda: self.applications.entries, lambda: self.file_search['entries'],
                lambda ident: self.launcher_history.record(ident), self.identifier, lambda: self.niri, refresh_action_niri,
                lambda value: self.niri_action(value), lambda: self.demo_snapshot()['niri'], lambda: self.demo_snapshot()['apps'])),
            (BACKEND_FACTORIES['audio'], DeviceCapabilities(AudioCapabilities(lambda *args, **kwargs:self.runner.run(*args, **kwargs),self.percentage,lambda:self.bluetooth(),lambda enabled:self.set_bluetooth(enabled),
                lambda:{key:value for key,value in self.demo_snapshot()['system'].items() if key in ('audio','microphone','brightness','bluetooth')},lambda:setattr(self,'bluetooth_cache',None)),self.runner.available,lambda:tuple(self.feature_jobs))),
            (BACKEND_FACTORIES['equalizer'], EqualizerCapabilities(lambda *args, **kwargs: self.runner.run(*args, **kwargs), lambda name: self.runner.available(name))),
            (provide_local_content, LocalContentCapabilities(lambda *args, **kwargs: self.runner.run(*args, **kwargs), lambda: self.prepare_notes(),
                self.valid_notifications, lambda history: setattr(self, 'notification_history', history), lambda: self.notification_path,
                lambda value: self.demo_snapshot().__setitem__('calculator', value))),
            (provide_launchpad, LaunchpadCapabilities(lambda: self.preferences.values, self.launchpad.run, self.launchpad.snapshot)),
            (BACKEND_FACTORIES['nightLight'], NightLightCapabilities(lambda: self.preferences.values, lambda: self.settings_only, lambda: self.shell_entry, self.runner.available,
                self.runner.run, self.try_run, lambda state: setattr(self, 'night_state', state), lambda: setattr(self.night_light, 'signature', None))),
            (BACKEND_FACTORIES['idle'], IdleCapabilities(lambda: self.preferences.values, lambda: self.settings_only, lambda: self.shell_entry, lambda: self.ac_online(),
                self.runner.available, self.try_run, lambda state: setattr(self, 'idle_state', state), lambda value: setattr(self.idle_control, 'paused', value))),
            (BACKEND_FACTORIES['keybinds'], KeybindCapabilities(lambda: self.preferences.values['niriConfigPath'], lambda state: setattr(self, 'keybinds', state))),  # DEPRECATED(Q4->Q6): native KeybindsState serves; A/B window
            (BACKEND_FACTORIES['ime'], ImeCapabilities(lambda *args, **kwargs: self.runner.run(*args, **kwargs), lambda name: self.runner.available(name)))])  # DEPRECATED(Q4->Q6): native ImeState serves; A/B window
        self.image_utilities = ImageUtilities(self.runner,self.wallpapers,self.launchpad)
        self.wallpaper_daemon = {}
        self.wallpaper_library = {"entries": [], "folder": "", "error": "", "truncated": False}
        self.displays = {"outputs": [], "preview": {}}
        self.palette_preview = {"colors": {}, "path": ""}
        self.file_search = {"query":"", "entries":[], "truncated":False}
        self.file_search_cancel = Event()
        self.monitor_enabled = False
        self.wifi_watching = False
        self.monitor = SystemMonitor(proc)
        self.idle_control = IdleControl(self.runner)
        self.idle_state = {}
        self.keybinds = {"path": "", "bindings": [], "errors": []}
        self.night_light = NightLight(self.runner); self.night_state = {}
        self.recorder = Recorder(self.runner,sysfs)
        self.mirror = DisplayMirror(self.runner)
        self.mirror_state = {'active': False, 'available': True, 'error': ''} if (demo or no_native_overlap) else self.mirror.state()
        self.platform = {"niriVersion": "Demo" if demo else "Not checked", "popupBlurSupported": demo}
        if manage_idle and not demo and not settings_only: self.platform = self.compositor_features()
        self.display_control = DisplayControl(self.runner)
        self.notification_path = self.preferences.path.parent / "notification-history.json"
        self.notification_history = self.valid_notifications(read_json(self.notification_path, [])) if not demo and not settings_only else []
        self._notification_history_sent = False
        self.apps = [] if (demo or settings_only or no_native_overlap) else self.applications.scan(); self.apps_revision = 0  # DEPRECATED(Q2->Q6): apps list is native (LauncherState.qml); kept for the A/B window
        self.last_app_scan = time.monotonic()
        self.last_cpu: tuple[int, int] | None = None
        self.system_cache: dict[str, Any] | None = None
        self.last_system_sample = 0.0
        self._temp_sensor: Path | None = None
        self._temp_sensor_checked = 0.0
        self._temp_cache: float | int | None = None
        self._last_temp_sample = 0.0
        self._backlight_path: Path | None = None
        self._backlight_max: int | None = None
        self._backlight_multi = False
        self._backlight_checked = 0.0
        self._recording_cache: dict[str, Any] | None = None
        self._last_recording_sample = 0.0
        self._charging_cache: dict[str, Any] | None = None
        self._last_charging_sample = 0.0
        self._controls_dirty = True
        self._inotify_active = False
        self._last_idle_digest: Any = None
        self._last_emitted_line: str | None = None
        self.privacy_cache = None
        self.last_privacy_sample = 0.0
        self.bluetooth_cache = None
        self.peripheral_cache = []
        self.last_bluetooth_sample = 0.0
        self.sampled_bluetooth_adapter = None
        self.power_cache = None
        self.last_power_sample = 0.0
        self.power_profile_provider: tuple[str, ...] | None = None
        self.battery_saver = BatterySaver(self.runner, self.preferences.path.parent / 'battery-saver.json',
            outputs=self.display_control.outputs, read_brightness=lambda: self.brightness(raw=True),
            set_brightness=self.restore_brightness, read_profile=self.power_profile,
            profiles=self.power_profiles, set_profile=self.set_power_profile)
        self.battery_saver_state = {"active": False, "busy": False, "error": "", "warnings": []}
        self.result_sequence = 0
        self.client_serial = 0
        self.result_unemitted = False
        self.last_result = {"ok": True, "action": "ready", "message": "Backend ready", "sequence": 0}
        self.niri = {"available": False, "workspaces": [], "windows": []}; self.niri_cache = NiriStateCache()

    def try_run(self, name: str, *args: str) -> str | None:
        if not self.runner.available(name):
            return None
        try:
            return self.runner.run(name, *args)
        except CommandError:
            return None

    @staticmethod
    def read(path: Path) -> str | None:
        try:
            return path.read_text(encoding="utf-8").strip()
        except (OSError, UnicodeError):
            return None

    def cpu_memory(self) -> dict[str, Any]:
        result = {"cpu": None, "memoryPercent": None, "memoryUsedGiB": None, "memoryTotalGiB": None}
        stat = self.read(self.proc / "stat")
        if stat:
            try:
                # guest and guest_nice already count in user and nice.
                times = [int(v) for v in stat.splitlines()[0].split()[1:9]]
                total, idle = sum(times), times[3] + (times[4] if len(times) > 4 else 0)
                if self.last_cpu:
                    delta_total = total - self.last_cpu[0]
                    delta_idle = idle - self.last_cpu[1]
                    if delta_total > 0:
                        result["cpu"] = round(max(0, min(100, 100 * (1 - delta_idle / delta_total))), 1)
                self.last_cpu = (total, idle)
            except (ValueError, IndexError):
                pass
        memory = self.read(self.proc / "meminfo")
        if memory:
            data = {}
            for line in memory.splitlines():
                key, _, value = line.partition(":")
                try:
                    data[key] = int(value.split()[0])
                except (ValueError, IndexError):
                    continue
            total = data.get("MemTotal", 0)
            available = data.get("MemAvailable")
            if total > 0 and available is not None:
                used = max(0, total - available)
                result.update(memoryPercent=round(100 * used / total, 1),
                              memoryUsedGiB=round(used / 1024 ** 2, 2), memoryTotalGiB=round(total / 1024 ** 2, 2))
        return result

    def _read_temp_sensor(self, sensor: Path) -> float | None:
        raw = self.read(sensor)
        if raw is None:
            return None
        try:
            value = float(raw) / 1000
            if math.isfinite(value) and -20 <= value <= 150:
                return round(value, 1)
        except ValueError:
            pass
        return None

    def temperature(self) -> float | None:
        # Read CPU sensors only: querying the NVIDIA GPU can wake a sleeping dGPU.
        if self._temp_sensor is not None:
            cached = self._read_temp_sensor(self._temp_sensor)
            if cached is not None:
                return cached
            self._temp_sensor = None
        now = time.monotonic()
        if self._temp_sensor_checked and now - self._temp_sensor_checked < 60.0:
            return None
        self._temp_sensor_checked = now
        candidates: list[Path] = []
        for directory in sorted((self.sysfs / "class/hwmon").glob("hwmon*")):
            name = self.read(directory / "name")
            if name not in {"k10temp", "zenpower", "coretemp"}:
                continue
            for sensor in sorted(directory.glob("temp*_input")):
                label = self.read(sensor.with_name(sensor.name.replace("_input", "_label")))
                if not label or label in {"Tctl", "Tdie", "Package id 0"}:
                    candidates.append(sensor)
        for directory in sorted((self.sysfs / "class/thermal").glob("thermal_zone*")):
            if self.read(directory / "type") in {"x86_pkg_temp", "cpu-thermal", "acpitz"}:
                candidates.append(directory / "temp")
        for sensor in candidates:
            value = self._read_temp_sensor(sensor)
            if value is not None:
                self._temp_sensor = sensor
                return value
        return None

    def battery(self) -> dict[str, Any]:
        supplies = self.sysfs / "class/power_supply"
        batteries = [p for p in sorted(supplies.glob("*")) if self.read(p / "type") == "Battery" and self.read(p / "scope") != "Device"]
        capacities: list[float] = []
        charging = False
        for battery in batteries:
            try:
                capacity = float(self.read(battery / "capacity") or "nan")
                if math.isfinite(capacity) and 0 <= capacity <= 100:
                    capacities.append(capacity)
            except ValueError:
                pass
            status = self.read(battery / "status")
            charging = charging or status == "Charging"
        return {"available": bool(capacities), "percent": round(sum(capacities) / len(capacities)) if capacities else None,
                "charging": charging, "acOnline": self.ac_online(),
                **aggregate_batteries([battery_details(p,self.read) for p in batteries])}

    def privacy(self):
        if not (self.preferences.values["privacyIndicators"] or self.preferences.values["dndWhileSharing"]):
            self.privacy_cache = None
            return {"captures": []}
        now = time.monotonic()
        if self.privacy_cache is not None and now - self.last_privacy_sample < 5:
            return self.privacy_cache
        output = self.try_run("pw-dump")
        try: self.privacy_cache = {"captures": captures(json.loads(output or "null")), "available": True}
        except (ValueError, TypeError, AttributeError): self.privacy_cache = {"captures": [], "available": False}
        self.last_privacy_sample = time.monotonic()
        return self.privacy_cache

    def compositor_features(self):
        version = self.try_run("niri", "--version") or "Unavailable"
        release = re.search(r"\b(\d{2})\.(\d{2})\b", version)
        return {"niriVersion": version, "popupBlurSupported": bool(release and tuple(map(int, release.groups())) >= (26, 4))}

    def ac_online(self):
        supplies = [p for p in (self.sysfs / "class/power_supply").glob("*") if self.read(p / "scope") != "Device"]
        online = [self.read(p / "online") for p in supplies if self.read(p / "type") != "Battery"]
        if any(v in {"0", "1"} for v in online): return "1" in online
        statuses = [self.read(p / "status") for p in supplies if self.read(p / "type") == "Battery"]
        return not statuses or "Charging" in statuses or "Full" in statuses

    def network(self, details: bool = False) -> dict[str, Any]:
        result = {"available": False, "enabled": False, "connected": False, "wifiConnected": False, "ssid": "", "strength": None, "networks": [], "saved": [], "device": ""}
        radio = self.try_run("nmcli", "radio", "wifi")
        if radio is None:
            return result
        result.update(available=True, enabled=radio.strip() == "enabled")
        output = self.try_run("nmcli", "-t", "-m", "multiline", "-f", NETWORK_SUMMARY_FIELDS, "device", "show")
        devices = []
        for line in (output or "").splitlines():
            fields = split_nmcli(line)
            if len(fields) != 2: continue
            key, value = fields
            if key == "GENERAL.DEVICE": devices.append({"device": value, "type": "", "connected": False, "aps": {}})
            elif devices:
                device = devices[-1]
                if key == "GENERAL.TYPE": device["type"] = value
                elif key == "GENERAL.STATE": device["connected"] = value.split(" ", 1)[0] == "100"
                else:
                    match = re.fullmatch(r"AP\[(\d+)\]\.(IN-USE|SSID|SIGNAL)", key)
                    if match: device["aps"].setdefault(match[1], {})[match[2]] = value
        selected = None
        for device in devices:
            if device["type"] == "wifi" and (selected is None or device["connected"]): selected = device
            if device["connected"] and device["type"] in {"wifi", "ethernet"}:
                result["connected"] = True
                if device["type"] == "ethernet": result["ssid"] = "Ethernet"
        if selected:
            result["device"] = selected["device"]
            if selected["connected"] and result["enabled"]:
                active = next((ap for ap in selected["aps"].values() if ap.get("IN-USE") == "*"), {})
                result.update(wifiConnected=True, ssid=active.get("SSID", ""))
                try: result["strength"] = max(0, min(100, int(active.get("SIGNAL", ""))))
                except ValueError: pass
        if not details: return result
        connections = self.try_run("nmcli", "-t", "-f", "UUID,TYPE,NAME", "connection", "show")
        for line in (connections or "").splitlines():
            fields = split_nmcli(line)
            if len(fields) == 3 and fields[1] in {"wifi", "802-11-wireless"}:
                result["saved"].append({"uuid": fields[0], "name": fields[2]})  # DEPRECATED(Q3->Q6): saved list is native (NetworkState.qml); kept for the A/B window
        if not result["enabled"] or not result["device"]: return result
        wireless = self.try_run("nmcli", "-t", "-f", "ACTIVE,SSID,SIGNAL,SECURITY,BSSID,DEVICE", "device", "wifi", "list", "--rescan", "no")
        seen = set()
        for line in (wireless or "").splitlines():
            fields = split_nmcli(line)
            if len(fields) < 6 or fields[5] != result["device"]: continue
            if fields[1] and fields[1] not in seen:
                seen.add(fields[1])
                try:
                    strength = max(0, min(100, int(fields[2])))
                except ValueError:
                    strength = 0
                result["networks"].append({"ssid": fields[1], "strength": strength,
                                          "connected": fields[0] == "yes" and result["wifiConnected"] and fields[1] == result["ssid"],
                                          "security": fields[3], "secured": fields[3] not in {"", "--"},
                                          "enterprise": "802.1X" in fields[3] or "EAP" in fields[3], "bssid": fields[4]})  # DEPRECATED(Q3->Q6): scan list is native (NetworkState.qml); kept for the A/B window
        result["networks"] = sorted(result["networks"], key=lambda item: (not item["connected"], -item["strength"]))[:60]
        return result

    def bluez_objects(self) -> dict[str, Any] | None:
        output = self.try_run("busctl", "--system", "--json=short", "call", "org.bluez", "/",
                              "org.freedesktop.DBus.ObjectManager", "GetManagedObjects")
        try:
            data = json.loads(output or "null")["data"]
            if isinstance(data, list) and len(data) == 1:
                data = data[0]
            return data if isinstance(data, dict) else None
        except (ValueError, TypeError, KeyError):
            return None

    def bluetooth_blocks(self) -> list[dict[str, Any]]:
        blocks = []
        for path in sorted((self.sysfs / "class/rfkill").glob("rfkill*")):
            if self.read(path / "type") == "bluetooth":
                blocks.append({"id": path.name.removeprefix("rfkill"),
                               "soft": self.read(path / "soft") == "1", "hard": self.read(path / "hard") == "1"})
        return blocks

    def bluetooth_rfkill(self) -> dict[str, Any]:
        blocks = self.bluetooth_blocks()
        return {"available": False, "enabled": False, "adapters": [], "devices": [], "batteries": [], "adapter": "",
                "softBlocked": any(item["soft"] for item in blocks), "hardBlocked": any(item["hard"] for item in blocks)}

    def bluetooth(self) -> dict[str, Any]:
        blocks = self.bluetooth_blocks()
        result = {"available": False, "enabled": False, "adapters": [], "devices": [], "batteries": [], "adapter": "",
                  "softBlocked": any(item["soft"] for item in blocks), "hardBlocked": any(item["hard"] for item in blocks)}
        objects = self.bluez_objects()
        if objects is not None:
            for path, interfaces in sorted(objects.items()):
                if not isinstance(interfaces, dict) or not re.fullmatch(r"/org/bluez/hci[0-9]+", path):
                    continue
                adapter = interfaces.get("org.bluez.Adapter1")
                if isinstance(adapter, dict):
                    result["adapters"].append({"path": path, "name": self.bluez_value(adapter, "Alias", path.rsplit("/", 1)[-1]),
                                               "enabled": self.bluez_value(adapter, "Powered", False) is True})
            preferred = self.preferences.values["bluetoothAdapter"]
            selected = next((item for item in result["adapters"] if item["path"] == preferred), None)
            selected = selected or next(iter(result["adapters"]), None)
            if selected: result.update(available=True, enabled=selected["enabled"], adapter=selected["path"])
            for path, interfaces in sorted(objects.items()):
                props = interfaces.get("org.bluez.Device1") if isinstance(interfaces, dict) else None
                if not isinstance(props, dict): continue
                device = bluetooth_device(path, interfaces, self.bluez_value)
                if not (device['paired'] or device['connected']): continue
                result['batteries'].append(device)
                if selected and path.startswith(selected['path'] + '/dev_'): result['devices'].append(device)
            return result
        output = self.try_run("bluetoothctl", "show")
        if output is not None and re.search(r"^\s*Controller\s", output, re.MULTILINE):
            result.update(available=True, enabled=bool(re.search(r"Powered:\s+yes", output)))
        return result

    @staticmethod
    def bluez_value(properties: dict[str, Any], key: str, default: Any) -> Any:
        value = properties.get(key, default)
        return value.get("data", default) if isinstance(value, dict) else value

    def set_bluetooth(self, enabled: bool) -> str:  # DEPRECATED(Q3->Q6): the radio write routes natively (qml/services/BluetoothState.qml); this stays the A/B fallback for rfkill-blocked enables
        state = self.bluetooth()
        if not state["available"]:
            raise CommandError("No Bluetooth adapter is available. Check bluetooth.service and the adapter firmware.")
        if enabled and state["hardBlocked"]:
            raise CommandError("Bluetooth is hardware-blocked. Disable airplane mode or use the laptop's radio switch.")

        def write_power() -> None:
            if state["adapter"]:
                self.runner.run("busctl", "--system", "set-property", "org.bluez", state["adapter"],
                                "org.bluez.Adapter1", "Powered", "b", "true" if enabled else "false", timeout=12.0)
            else:
                output = self.runner.run("bluetoothctl", "--timeout", "10", "power", "on" if enabled else "off", timeout=12.0)
                # bluetoothctl can return exit code zero while BlueZ reports a failure.
                if re.search(r"failed|not available|not authorized|blocked|error", output, re.IGNORECASE):
                    raise CommandError(output.strip()[:240])

        try:
            write_power()
        except CommandError as exc:
            if enabled and state["softBlocked"]:
                if not self.runner.available("rfkill"):
                    raise CommandError("Bluetooth is software-blocked. Install rfkill and unblock Bluetooth.") from exc
                try:
                    for block in self.bluetooth_blocks():
                        if block["soft"] and not block["hard"] and block["id"].isdigit():
                            self.runner.run("rfkill", "unblock", block["id"])
                    write_power()
                except CommandError as unblock_error:
                    raise CommandError("Bluetooth is software-blocked; unblock it in Fedora's radio settings or run rfkill unblock bluetooth. " + str(unblock_error)) from exc
            else:
                raise CommandError("BlueZ could not change Bluetooth power. Check the Bluetooth service, firmware and session authorization. " + str(exc)) from exc
        for attempt in range(3):
            if self.bluetooth()["enabled"] == enabled:
                return "Bluetooth turned " + ("on" if enabled else "off")
            if attempt < 2:
                time.sleep(0.12)
        raise CommandError("BlueZ did not confirm the requested power state. Check journalctl -b -u bluetooth and rfkill list bluetooth.")

    def audio(self, source: str = "@DEFAULT_AUDIO_SINK@") -> dict[str, Any]:
        output = self.try_run("wpctl", "get-volume", source)
        match = re.search(r"Volume:\s+([0-9.]+)", output or "")
        if not match:
            return {"available": False, "volume": None, "muted": False}
        try:
            value = float(match[1])
        except ValueError:
            return {"available": False, "volume": None, "muted": False}
        if not math.isfinite(value) or value < 0:
            return {"available": False, "volume": None, "muted": False}
        return {"available": True, "volume": round(value * 100), "muted": "[MUTED]" in (output or "")}

    def brightness(self, *, raw=False) -> dict[str, Any] | None:
        now = time.monotonic()
        if self._backlight_path is None and not self._backlight_multi and (not self._backlight_checked or now - self._backlight_checked >= 60.0):
            devices = list((self.sysfs / "class/backlight").glob("*"))
            self._backlight_checked = now
            if len(devices) == 1:
                self._backlight_path = devices[0]
                try:
                    maximum = int(self.read(self._backlight_path / "max_brightness") or "")
                    self._backlight_max = maximum if maximum > 0 else None
                except ValueError:
                    self._backlight_max = None
            elif len(devices) > 1:
                self._backlight_multi = True
        if self._backlight_path is not None:
            try:
                current = int(self.read(self._backlight_path / "brightness") or "")
                maximum = self._backlight_max
                if maximum is None:
                    maximum = int(self.read(self._backlight_path / "max_brightness") or "")
                    self._backlight_max = maximum if maximum > 0 else None
                if maximum is not None and maximum > 0 and 0 <= current <= maximum:
                    if raw: return {"device": self._backlight_path.name, "current": current, "maximum": maximum}
                    return {"available": True, "percent": round(current * 100 / maximum)}
            except ValueError:
                pass
            self._backlight_path = None
            self._backlight_max = None
            self._backlight_checked = 0.0
        elif not self._backlight_multi:
            return None if raw else {"available": False, "percent": None}
        output = self.try_run("brightnessctl", "--class=backlight", "-m")
        # Backlight-only class excludes keyboard and wireless status LEDs.
        for line in (output or "").splitlines():
            if raw:
                fields = line.split(',')
                try:
                    if len(fields) == 5 and fields[1] == 'backlight':
                        return brightness_state({"device": fields[0], "current": int(fields[2]), "maximum": int(fields[4])})
                except ValueError:
                    continue
                continue
            match = re.search(r",([0-9]+)%,", line)
            if match:
                return {"available": True, "percent": min(100, int(match[1]))}
        return None if raw else {"available": False, "percent": None}

    def restore_brightness(self, value):
        value = brightness_state(value)
        device = value['device']
        if device in ('.', '..') or '/' in device or not (self.sysfs / 'class/backlight' / device).is_dir():
            raise ValueError('The saved backlight is no longer available')
        maximum = self.read(self.sysfs / 'class/backlight' / device / 'max_brightness')
        if maximum != str(value['maximum']): raise ValueError('The backlight range changed; restoration was not applied')
        self.runner.run('brightnessctl', '--class=backlight', '--device', device, 'set', str(value['current']))

    def read_power_profile(self, provider: tuple[str, ...]) -> str | None:
        if provider[0] == "dbus":
            output = self.try_run("busctl", "--system", "get-property", *provider[1:], "ActiveProfile")
            if output is None:
                return None
            try:
                fields = shlex.split(output)
            except ValueError:
                return None
            # busctl prints the D-Bus signature followed by its quoted value.
            if len(fields) != 2 or fields[0] != "s":
                return None
            value = fields[1]
        else:
            value = self.try_run("powerprofilesctl", "get")
        return value if value in POWER_PROFILES else None

    def power_profile(self) -> str | None:
        # Fedora uses tuned-ppd. Both tuned-ppd and power-profiles-daemon expose
        # this standard API, so neither swapping the provider nor its CLI is
        # required. Keep the working endpoint first on later samples.
        candidates = [("dbus", *service) for service in POWER_PROFILE_SERVICES] + [("cli",)]
        current_provider = self.power_profile_provider
        if current_provider in candidates:
            candidates.remove(current_provider)
            candidates.insert(0, current_provider)
        for provider in candidates:
            value = self.read_power_profile(provider)
            if value is not None:
                self.power_profile_provider = provider
                return value
        self.power_profile_provider = None
        return None

    def power_profiles(self) -> list[str]:
        provider = self.power_profile_provider
        if provider is None: return []
        if provider[0] == 'dbus':
            raw = self.try_run('busctl', '--system', 'get-property', *provider[1:], 'Profiles') or ''
            advertised = re.findall(r'"Profile"\s+s\s+"([^\"]+)"', raw)
        else:
            raw = self.try_run('powerprofilesctl', 'list') or ''
            advertised = re.findall(r'^\s*\*?\s*(power-saver|balanced|performance):', raw, re.MULTILINE)
        order = ['power-saver', 'balanced', 'performance']
        return [profile for profile in order if profile in advertised] if advertised else order

    def set_power_profile(self, value):
        if value not in POWER_PROFILES: raise ValueError('Invalid power profile')
        current = self.power_profile()
        provider = self.power_profile_provider
        if current is None or provider is None:
            raise CommandError('No compatible power-profile service is available')
        if provider[0] == 'dbus':
            self.runner.run('busctl', '--system', 'set-property', *provider[1:], 'ActiveProfile', 's', value, timeout=30)
        else:
            self.runner.run('powerprofilesctl', 'set', value, timeout=30)
        return f'Power profile: {value}'

    def saver_snapshot(self):
        previous = self.battery_saver_state
        if not self.demo: self.battery_saver_state = self.battery_saver.snapshot()
        if previous['active'] != self.battery_saver_state['active'] or previous['busy'] and not self.battery_saver_state['busy']:
            self.system_cache = None
            self.power_cache = None
        self.wallpapers.power_saving = self.battery_saver_state['active']
        return dict(self.battery_saver_state)

    def saver_preflight(self, enabled, state):
        if self.recording().get('active') or 'recordStart' in self.feature_jobs:
            raise ValueError('Stop screen recording before changing Battery saver')
        if enabled and not (state or {}).get('active'):
            preview = self.display_control.snapshot()['preview']
            deadline = preview.get('deadline', time.time())
            if type(deadline) not in (int, float) or not math.isfinite(deadline):
                raise ValueError('The display preview has an invalid deadline')
            if preview.get('status') in {'applying', 'pending', 'reverting'} and time.time() < deadline + 5:
                raise ValueError('Confirm or revert the display preview before enabling Battery saver')

    def toggle_battery_saver(self, enabled):
        self.preferences.reload()
        state = self.battery_saver.toggle(enabled, brightness_target=self.preferences.values['batterySaverBrightness'],
                                          preflight=self.saver_preflight)
        self.battery_saver_state = state
        self.wallpapers.power_saving = state['active']
        if state['error']: raise ValueError(state['error'])
        if state['active'] and state['warnings']: return 'Battery saver enabled with limitations; see Settings → Behavior'
        return 'Battery saver ' + ('enabled' if state['active'] else 'disabled; previous settings restored')

    def niri_state(self) -> dict[str, Any]:
        return read_niri_state(self.try_run)

    def snapshot(self) -> dict[str, Any]:
        if self.demo:
            return self.demo_snapshot()
        if not self._inotify_active:
            self.preferences.reload()
        self.saver_snapshot()
        # Emit each input acknowledgement before a completed background job
        # replaces lastResult. Otherwise a fast charge job could hide another
        # action's acknowledgement and leave its QML button pending forever.
        if not self.result_unemitted:
            if self.charge_job is not None and self.charge_job.done(): self.finish_charge()
            else: self.finish_features()
        self.result_unemitted = False
        weather = self.weather.snapshot(self.preferences.values, allow_fetch=self.weather_fetch and not self.settings_only)
        if self.manage_idle and self.session_daemons and not self.settings_only:
            place = self.weather.auto_location if self.preferences.values['weatherAutoLocation'] else self.preferences.values['weatherLocation']
            self.night_state = self.night_light.sync(self.preferences.values, place)  # DEPRECATED(Q4->Q6): native NightLightState owns wlsunset; A/B window
        if not self.settings_only and not self.no_native_overlap:
            self.mirror_state = self.mirror.state(
                outputs=self.display_control.outputs() if self.mirror.child else None,
                enabled=self.preferences.values['mirroringEnabled'])
        if self.settings_only:
            # Only Liquid floating windows need compositor coordinates for their rim sampler.
            liquid = self.preferences.values['surfaceStyle'] == 'liquid' and not self.battery_saver_state['active']
            if liquid and self.platform['niriVersion'] == 'Not checked': self.platform = self.compositor_features()
            self.niri = self.niri_state() if liquid else {"available": False, "windows": [], "workspaces": []}; self.niri_cache.seed(self.niri)
            return {"apps": [], "niri": self.niri, "system": {}, "weather": weather, **self.feature_snapshot()}
        if not self.no_native_overlap:
            if time.monotonic() - self.last_app_scan > 60:
                self.apps = self.applications.scan(); self.apps_revision += 1  # DEPRECATED(Q2->Q6): native DesktopEntries list is live; A/B window
                self.last_app_scan = time.monotonic()
            self.niri = self.niri_cache.snapshot() or self.niri_state()  # DEPRECATED(Q4->Q6): native NiriState serves; A/B window
            if not self.niri_cache.valid: self.niri_cache.seed(self.niri)
        if self.manage_idle and not self.no_wallpaper and os.environ.get('LME_NO_WALLPAPER') != '1' and not any(key.startswith('wallpaper') for key in self.feature_jobs):
            job=self.wallpapers.due(item.get('output') for item in self.niri['workspaces'] if item.get('output'))
            # A scheduler advance changes the wallpaper: follow with a palette regeneration
            # like apply_wallpaper, so even a backend that still schedules never strands the palette.
            if job: self.start_feature('wallpaperCycle', lambda: follow_wallpaper_palette(self, job(), self.wallpapers.current(self.preferences.values['wallpaperPlaylistOutput'] or '')))
        # Window/focus event bursts must not cause expensive hardware probes.
        now = time.monotonic()
        if self.system_cache is None or now - self.last_system_sample >= 1.5:
            if self.no_native_overlap:
                panel_interval = 2.0 if self.monitor_enabled else 30.0
                if self._controls_dirty or self._last_temp_sample == 0.0 or now - self._last_temp_sample >= (2.0 if self.monitor_enabled else panel_interval):
                    raw_temp = self.temperature()
                    # Hysteresis: a sensor hovering on a .5 boundary (52.4 <-> 52.6) must not
                    # flip the integer and force a full snapshot emit every few seconds.
                    if raw_temp is None:
                        self._temp_cache = None
                    elif self._temp_cache is None or abs(raw_temp - self._temp_cache) >= 1.0:
                        self._temp_cache = round(raw_temp)
                    self._last_temp_sample = now
                if self._controls_dirty or self._charging_cache is None or now - self._last_charging_sample >= panel_interval:
                    self._charging_cache = self.charging()
                    self._last_charging_sample = now
                system = {
                    "cpu": None, "memoryPercent": None, "memoryUsedGiB": None, "memoryTotalGiB": None,
                    "tempC": self._temp_cache, "battery": None,
                    "network": self.network(details=self.wifi_watching) if self.wifi_watching else None,
                    "audio": None, "microphone": None,
                    "brightness": self.brightness(),
                    "charging": self._charging_cache,
                    "recording": self.recording(),
                }
            else:
                # CPU plan P3 (idle): the DEPRECATED(Q1->Q6) sections below (network/audio/microphone,
                # power profiles) are native QML now (NativeState/SystemMerge: the native side wins the
                # merge), and each of their probes is a fork+exec on this poll loop (4x nmcli sync per
                # snapshot, 2x wpctl, busctl — measured 2.2-3.2% of one core and a stretched poll
                # cadence, P1 session 2026-12-01). With --no-system-probes the backend stops spawning
                # them entirely (a missing section is passthrough in the merge); the file-gap sections
                # (tempC/brightness/charging), privacy and recording stay — they have no native source.
                probes = not self.no_system_probes
                system = self.cpu_memory()
                system.update(tempC=self.temperature(), battery=self.battery(),
                              network=self.network(details=self.wifi_watching) if probes or self.wifi_watching else None,  # DEPRECATED(Q2->Q6): tempC/brightness stay backend-fed (no directory globs in quickshell 0.3.2); cpu/memory are native (MonitorState.qml)
                              audio=self.audio() if probes else None, microphone=self.audio("@DEFAULT_AUDIO_SOURCE@") if probes else None, brightness=self.brightness(),
                              charging=self.charging(), recording=self.recording())  # DEPRECATED(Q1->Q6): audio/microphone/battery/network sections are now native QML (qml/services/NativeState.qml); kept for the A/B window
            self.system_cache = system
            self.last_system_sample = time.monotonic()
        if "audio" not in self.system_cache: self.system_cache["audio"] = None if (self.no_system_probes or self.no_native_overlap) else self.audio()
        if "microphone" not in self.system_cache: self.system_cache["microphone"] = None if (self.no_system_probes or self.no_native_overlap) else self.audio("@DEFAULT_AUDIO_SOURCE@")
        if "brightness" not in self.system_cache: self.system_cache["brightness"] = self.brightness()
        self.system_cache["privacy"] = {"captures": [], "available": True} if self.no_native_overlap else self.privacy()
        adapter = self.preferences.values["bluetoothAdapter"]
        bt_interval = 30.0 if (self.no_native_overlap and not self.monitor_enabled) else 5.0
        if self.bluetooth_cache is None or self._controls_dirty or adapter != self.sampled_bluetooth_adapter or time.monotonic() - self.last_bluetooth_sample >= bt_interval:
            if self.no_native_overlap:
                self.bluetooth_cache = self.bluetooth_rfkill()
                self.peripheral_cache = []
            else:
                self.bluetooth_cache = self.bluetooth()  # DEPRECATED(Q1->Q6): bluetooth section is now native QML (BluetoothState.sectionFor); A/B window
                self.peripheral_cache = merge_batteries(self.bluetooth_cache['batteries'], kernel_batteries(self.sysfs, self.read))  # DEPRECATED(Q1->Q6): native merge in NativeState.mergePeripherals
            self.sampled_bluetooth_adapter = adapter
            self.last_bluetooth_sample = time.monotonic()
        self._controls_dirty = False
        if self.power_cache is None or time.monotonic() - self.last_power_sample >= 5:
            # CPU plan P3 (idle): busctl/powerprofilesctl forks retire with --no-system-probes
            # (native PowerState owns the profile); the cache still refreshes so an explicit
            # "refresh" action (power_cache = None) re-probes once on demand.
            if self.no_system_probes or self.no_native_overlap:
                self.power_cache = {"powerProfile": None, "powerProfiles": []}
            else:
                self.power_cache = {"powerProfile": self.power_profile(), "powerProfiles": self.power_profiles()}  # DEPRECATED(Q1->Q6): power profiles are now native QML (PowerState.profile/.profiles)
            self.last_power_sample = time.monotonic()
        self.system_cache.update(bluetooth=self.bluetooth_cache, peripheralBatteries=self.peripheral_cache, **self.power_cache)
        if self.manage_idle and self.session_daemons and self.system_cache.get("battery"): self.idle_state = self.idle_control.sync(self.preferences.values, self.system_cache["battery"]["acOnline"])  # DEPRECATED(Q4->Q6): native IdleState owns swayidle; A/B window
        if self.monitor_enabled and (not self.monitor.state or time.monotonic() - self.monitor.state["sampledAt"] >= 1.5):
            self.monitor.sample(self.system_cache, processes_only=self.no_native_overlap)  # DEPRECATED(Q2->Q6): cores/interfaces/history are native (MonitorState.qml); the process table stays backend-fed
        result = {"apps": self.apps, "niri": self.niri, "system": self.system_cache, "weather": weather,
                  **self.feature_snapshot(),
                  "monitor": self.monitor.state if self.monitor_enabled else {}, "revisions": {"apps": self.apps_revision, "niri": self.niri_cache.revision, "preferences": self.preferences.revision, "launcherUsage": self.launcher_history.revision}}
        if not self.no_native_overlap or not self._notification_history_sent:
            result["notificationHistory"] = self.notification_history
            self._notification_history_sent = True
        return result

    def feature_snapshot(self):
        return {"batterySaver": dict(self.battery_saver_state), "imageUtilities": dict(self.image_utilities.state), **self.action_state(), "preferences": dict(self.preferences.values), "lastResult": dict(self.last_result),
                "launcherUsage": {} if self.no_native_overlap else self.launcher_history.snapshot(enabled=self.preferences.values['launcherRanking']), "launcherHistoryError": "" if self.no_native_overlap else self.launcher_history.error,  # DEPRECATED(Q2->Q6): usage store is native (LauncherState.qml FileView)
                "mirror": self.mirror_state, "recorder": self.recorder.state(), "fileSearch": self.file_search,
                "palettePreview": self.palette_preview, "wallpaperLibrary": self.wallpaper_library, "wallpaperTransitions": WALLPAPER_TRANSITIONS, "wallpaperDaemon": self.wallpaper_daemon, "displays": self.displays,
                "idle": self.idle_state, "keybinds": self.keybinds, "platform": self.platform,
                "nightLight": self.night_state}

    @staticmethod
    def valid_notifications(value):
        if not isinstance(value, list): return []
        result = []
        for item in value[:200]:
            if not isinstance(item, dict) or item.get("transient"): continue
            if (not all(isinstance(item.get(k), str) for k in ("id", "appName", "summary", "body"))
                    or type(item.get("timestamp")) not in (int, float) or not math.isfinite(item["timestamp"])
                    or type(item.get("urgency")) is not int): continue
            result.append({"id": item["id"][:128], "appName": item["appName"][:256], "summary": item["summary"][:512],
                           "body": item["body"][:4096], "appIcon": str(item.get("appIcon") or "")[:512],
                           "imagePath": item.get('imagePath') if isinstance(item.get('imagePath'), str) and len(item['imagePath']) <= 4096 and item['imagePath'].startswith(('/', 'file://')) and not any(ord(c) < 32 for c in item['imagePath']) else '',
                           "timestamp": item["timestamp"], "urgency": max(0, min(2, item["urgency"])),
                           "actions": [], "active": False, "popup": False, "transient": False})
        return result

    def start_feature(self, action, operation, *, metadata=None):  # INVARIANT: host owns worker admission/executor; registry delegates
        if action in self.feature_jobs or wifi_busy(action, self.feature_jobs): raise ValueError("This operation is already running")
        tags = dict(metadata or {})
        self.feature_jobs[action] = self.feature_executor.submit(operation)
        self.feature_jobs[action].__dict__.update(tags)
        return "Working…"

    def finish_features(self):
        for action, job in list(self.feature_jobs.items()):
            if not job.done(): continue
            self.result_sequence += 1; spec = self.actions.get(action)  # INVARIANT: one completion published per cycle (sequence)
            try:
                value = job.result()
                if spec is not None and spec.execution == 'worker':
                    spec.complete(value)
                    message = value if spec.presentation is None else spec.presentation(value) if callable(spec.presentation) else spec.presentation
                elif action == 'wallpaperCycle': message = ''
                else: message = value
                self.last_result = {"ok": True, "action": action, "message": message, "sequence": self.result_sequence}  # reply envelope
            except (CommandError, ValueError, OSError) as error:
                if spec is not None and spec.execution == 'worker': spec.complete(error)
                self.last_result = {"ok": False, "action": action, "message": str(error)[:400], "sequence": self.result_sequence}  # bounded error
            except CancelledError: raise  # locked: cancelled futures still raise (action_registry_async)
            except Exception as error:
                # An unexpected completion type must not wedge the job registry and later snapshots.
                if spec is not None and spec.execution == 'worker':
                    try: spec.complete(error)
                    except Exception: pass
                self.last_result = {"ok": False, "action": action, "message": f"{type(error).__name__}: {str(error)[:380]}", "sequence": self.result_sequence}
            del self.feature_jobs[action]
            if action in {"recordStart", "recordStop"}: self.privacy_cache = None
            if action == 'batterySaver': self.power_cache = None; self.displays = self.display_control.snapshot()
            self.system_cache = None
            # Deliver each completion separately so every pending QML action clears.  # INVARIANT: pending/sequence
            break

    def recording(self) -> dict[str, Any]:
        """Read supported recorder processes belonging to this session's user."""
        owned = self.recorder.state()
        if owned["active"]:
            self._recording_cache = owned
            self._last_recording_sample = time.monotonic()
            return owned
        if self.no_native_overlap and not self.preferences.values.get("recordingEnabled", True):
            self._recording_cache = {"active": False}
            return self._recording_cache
        now = time.monotonic()
        scan_interval = 30.0 if self.no_native_overlap else 10.0
        if self._recording_cache is not None and not self._recording_cache.get("active") and not self._controls_dirty and now - self._last_recording_sample < scan_interval:
            return self._recording_cache
        supported = {"wf-recorder": "wf-recorder", "gpu-screen-recorder": "GPU Screen Recorder"}
        comm_candidates = {"wf-recorder", "gpu-screen-reco"}
        try:
            uid = os.getuid()
            uptime = float((self.proc / "uptime").read_text().split()[0])
            ticks = os.sysconf("SC_CLK_TCK")
            matches = []
            with os.scandir(self.proc) as entries:
                for entry in entries:
                    if not entry.name.isdigit(): continue
                    try:
                        if entry.stat(follow_symlinks=False).st_uid != uid: continue
                        epath = Path(entry.path)
                        comm = (epath / "comm").read_text(encoding="utf-8", errors="ignore").strip()
                        if comm not in comm_candidates: continue
                        name = Path(os.readlink(epath / "exe")).name
                        if name not in supported: continue
                        fields = (epath / "stat").read_text().rsplit(")", 1)[1].split()
                        if fields[0] == "Z": continue
                        elapsed = max(0, int(uptime - int(fields[19]) / ticks))
                        matches.append({"active": True, "name": supported[name], "elapsed": elapsed})
                    except (OSError, ValueError, IndexError): continue
            result = max(matches, key=lambda item: item["elapsed"]) if matches else {"active": False}
            self._recording_cache = result
            self._last_recording_sample = now
            return result
        except (OSError, ValueError):
            self._recording_cache = {"active": False}
            self._last_recording_sample = now
            return {"active": False}

    def demo_snapshot(self) -> dict[str, Any]:
        if hasattr(self, "_demo_state"):
            self._demo_state['batterySaver'] = self.saver_snapshot()
            self._demo_state["preferences"] = dict(self.preferences.values)
            self._demo_state["lastResult"] = dict(self.last_result)
            self._demo_state['wallpaperTransitions'] = WALLPAPER_TRANSITIONS
            self._demo_state['imageUtilities']=dict(self.image_utilities.state)
            self._demo_state['wallpaperDaemon']=self.wallpaper_daemon
            self._demo_state.update(mirror=self.mirror_state, wallpaperLibrary=self.wallpaper_library, displays=self.displays, notificationHistory=[],
                monitor=self.monitor.state if self.monitor_enabled else {}, idle=self.idle_state, keybinds=self.keybinds, platform=self.platform, nightLight=self.night_state)
            unit = self.preferences.values["weatherUnit"]
            self._demo_state["weather"].update(automatic=self.preferences.values["weatherAutoLocation"],
                unit="°F" if unit == "fahrenheit" else "°C", temperature=84 if unit == "fahrenheit" else 29,
                feelsLike=90 if unit == "fahrenheit" else 32,
                wind=6 if unit == "fahrenheit" else 10, windUnit="mph" if unit == "fahrenheit" else "km/h",
                daily=[{"date": date, "min": low if unit == "celsius" else round(low * 1.8 + 32),
                        "max": high if unit == "celsius" else round(high * 1.8 + 32), "rainChance": rain}
                       for date, low, high, rain in [("2026-10-11", 25, 31, 30), ("2026-10-12", 24, 30, 65), ("2026-10-13", 25, 32, 20)]])
            if not self.preferences.values["weatherAutoLocation"]:
                self._demo_state["weather"]["location"] = self.preferences.values["weatherLocation"]
            else:
                self._demo_state["weather"]["location"] = {"name": "Ho Chi Minh City", "country": "Vietnam", "latitude": 10.82, "longitude": 106.63}
            self._demo_state.update({k:v for k,v in self.action_state().items() if k!='launchpadJobs'}); return self._demo_state
        self._demo_state = {
            "apps": [{"id": "org.mozilla.firefox.desktop", "name": "Firefox", "icon": "firefox", "path": "", "terminal": False},
                     {"id": "kitty.desktop", "name": "Kitty", "icon": "kitty", "path": "", "terminal": False},
                     {"id": "org.gnome.Nautilus.desktop", "name": "Files", "icon": "org.gnome.Nautilus", "path": "", "terminal": False}],
            "niri": {"available": True, "workspaces": [
                {"id": i, "idx": i, "name": None, "output": "eDP-1", "is_focused": i == 1, "is_active": i == 1}
                for i in range(1, 5)], "windows": [
                    {"id": 1, "title": "Desktop preview", "app_id": "firefox", "workspace_id": 1, "is_focused": True},
                    {"id": 2, "title": "Terminal · project", "app_id": "kitty", "workspace_id": 1, "is_focused": False},
                    {"id": 3, "title": "Documents", "app_id": "org.gnome.Nautilus", "workspace_id": 2, "is_focused": False}]},
            "system": {"cpu": 12.4, "memoryPercent": 34.2, "memoryUsedGiB": 5.47, "memoryTotalGiB": 16,
                       "tempC": 47, "battery": {"available": True, "percent": 82, "charging": False, "acOnline": False},
                       "network": {"available": True, "enabled": True, "connected": True, "ssid": "Home Wi-Fi", "strength": 88,
                                   "device": "wlp1s0", "saved": [{"uuid": "demo-home", "name": "Home Wi-Fi"}],
                                   "networks": [{"ssid": "Home Wi-Fi", "strength": 88, "connected": True, "secured": True, "security": "WPA2", "bssid": "AA:BB:CC:DD:EE:01"}, {"ssid": "Guest", "strength": 62, "connected": False, "secured": True, "security": "WPA2", "bssid": "AA:BB:CC:DD:EE:02"}]},
                       "bluetooth": {"available": True, "enabled": True, "softBlocked": False, "hardBlocked": False, "adapter": "/org/bluez/hci0",
                                     "adapters": [{"path": "/org/bluez/hci0", "name": "Laptop Bluetooth", "enabled": True}],
                                     "devices": [{"path": "/org/bluez/hci0/dev_AA_BB_CC_DD_EE_FF", "id": "bluetooth:AA:BB:CC:DD:EE:FF", "name": "Headphones", "kind": "headphones", "connected": True, "percentage": 58, "charging": None}]},
                       "peripheralBatteries": [{"id": "bluetooth:AA:BB:CC:DD:EE:FF", "name": "Headphones", "kind": "headphones", "connected": True, "percentage": 58, "charging": None},
                                               {"id": "power_supply:demo-keyboard", "name": "Wireless keyboard", "kind": "keyboard", "connected": True, "percentage": 18, "charging": False}],
                       "audio": {"available": True, "volume": 42, "muted": False}, "microphone": {"available": True, "volume": 60, "muted": False},
                       "brightness": {"available": True, "percent": 65}, "powerProfile": "balanced", "powerProfiles": ["power-saver", "balanced", "performance"],
                       "charging": {"available": True, "canSet": True, "kind": "threshold", "mode": "conservation",
                                    "limitPercent": 85, "supports85": True, "reason": "", "busy": False}},
            "weather": {"available": True, "configured": True, "automatic": True, "loading": False, "stale": False, "error": "",
                        "location": {"name": "Ho Chi Minh City", "country": "Vietnam", "latitude": 10.82, "longitude": 106.63},
                        "temperature": 29, "feelsLike": 32, "humidity": 76, "wind": 10, "windUnit": "km/h", "unit": "°C",
                        "condition": "Partly cloudy", "icon": "weather-cloud", "updatedAt": time.time(),
                        "daily": [{"date": "2026-10-11", "min": 25, "max": 31, "rainChance": 30},
                                  {"date": "2026-10-12", "min": 24, "max": 30, "rainChance": 65},
                                  {"date": "2026-10-13", "min": 25, "max": 32, "rainChance": 20}],
                        "search": {"query": "", "loading": False, "results": [], "error": ""}},
            "preferences": dict(self.preferences.values), "lastResult": dict(self.last_result),
        }
        return self.demo_snapshot()

    def charging(self) -> dict[str, Any]:
        state = self.charger.state()
        state["canSet"] = state["available"] and (state["writable"] or (self.runner.available("pkexec") and trusted_helper()))
        state["busy"] = self.charge_job is not None
        if state["available"] and not state["canSet"]:
            state["reason"] = "Install the administrator charge helper. See docs/CHARGING.md."
        return state

    def set_charge(self, limit: int) -> str:  # DEPRECATED(Q3->Q6): chargeMode routes natively (qml/services/PowerState.qml); this stays the A/B fallback
        if self.charger.state()["writable"]:
            self.charger.set_mode(limit)
        else:
            self.runner.run("pkexec", "--disable-internal-agent", "/usr/bin/python3", "-I", str(HELPER_PATH), str(limit), timeout=90)
        state = self.charger.state()
        desired = "conservation" if limit == 85 else "max"
        if not state["available"] or state["mode"] != desired or (state["supports85"] and state["limitPercent"] != limit):
            raise ValueError("The kernel did not confirm the requested charge mode.")
        return "Charge mode updated" + (f" · {limit}%" if state["supports85"] else " · firmware limit")

    def finish_charge(self) -> None:
        if self.charge_job is None or not self.charge_job.done(): return
        self.result_sequence += 1
        try:
            self.last_result = {"ok": True, "action": "chargeMode", "message": self.charge_job.result()}
        except (CommandError, ValueError, OSError) as error:
            self.last_result = {"ok": False, "action": "chargeMode", "message": str(error)[:400]}
        self.last_result["sequence"] = self.result_sequence
        self.charge_job = None
        self.system_cache = None

    def apply_wallpaper(self, raw: Any, save: bool = True, animate: bool = True, output: str = '') -> str:
        if self.demo:
            raise ValueError("Wallpaper commands are disabled in demo mode")
        return follow_wallpaper_palette(self, self.wallpapers.apply(raw,output,save=save,animate=animate), raw)

    def advance_wallpaper(self, output: Any = None) -> str:
        if self.demo:
            raise ValueError("Wallpaper commands are disabled in demo mode")
        # A playlist advance is a wallpaper change: follow with a palette regeneration like apply_wallpaper.
        message = self.wallpapers.advance(output)
        return follow_wallpaper_palette(self, message, self.wallpapers.current(
            wallpaper_output_name(self.preferences.values['wallpaperPlaylistOutput'] if output is None else output, shared=True)))

    def reset_wallpaper_output(self, output: Any = '') -> str:
        if self.demo:
            raise ValueError("Wallpaper commands are disabled in demo mode")
        # Resetting an output to the shared wallpaper changes what it shows: follow too.
        return follow_wallpaper_palette(self, self.wallpapers.reset_output(output), self.wallpapers.current(''))

    @staticmethod
    def percentage(value: Any, minimum: int = 0) -> int:
        if type(value) not in {int, float} or not math.isfinite(value) or not minimum <= value <= 100:
            raise ValueError(f"Value must be between {minimum} and 100")
        return round(value)

    @staticmethod
    def identifier(value: Any) -> str:
        if type(value) is not int or value < 0:
            raise ValueError("A non-negative numeric ID is required")
        return str(value)

    def handle(self, request: Any) -> dict[str, Any]:  # JSON-lines request dispatch; reply: action/ok/message/sequence/pending
        self.client_serial = acknowledge(self.client_serial, request); self.result_sequence += 1; self.result_unemitted = True  # Related (see docs/WORKSPACE_MAP.md/config/architecture.json)
        action = request.get("action", "") if isinstance(request, dict) else ""
        try:
            if not isinstance(request, dict) or not isinstance(action, str) or not action: raise ValueError("Input must be an object with an action")
            spec, context = self.actions.get(action), 'settings' if self.settings_only else 'shell'
            if spec is not None: self.actions.check_context(action, context)
            elif self.settings_only and action not in {"batterySaver", "gowallThemes", "gowallGenerate", "gowallSave", "gowallApply", "desktopEdit","palettePreview","paletteSync", "setting", "wallpaper", "wallpaperNext", "wallpaperResetOutput", "launcherHistoryClear", "refresh", "weatherSearch", "weatherDetect"}: raise ValueError("This action is unavailable in the settings app")
            if self.demo:
                if spec is not None: self.demo_snapshot(); self.actions.dispatch(action, request, context=context, demo=True)
                else: self.perform_demo(action, request)
                self.last_result = {"ok": True, "action": action, "message": "Demo preview: no system command executed", "sequence": self.result_sequence}
                if action == "calculate": self.last_result.update(query=request.get("query"), message=calculate(request.get("query")))
                return dict(self.last_result)
            self.saver_snapshot()
            if action in {"refresh", "micMute", "recordStart", "recordStop", "mirrorStart", "mirrorStop"}:
                self.privacy_cache = None
            if action in {"refresh", "controlsRefresh", "bluetoothToggle", "bluetoothDevice"}: self.bluetooth_cache = None
            if action in {"refresh", "controlsRefresh", "chargeMode", "bluetoothToggle", "bluetoothDevice", "monitor"}: self._controls_dirty = True
            if action == "refresh": self.preferences.reload(force=True)
            if action in {"refresh", "controlsRefresh", "powerProfile"}: self.power_cache = None
            # Read back only the changed control, including writes that partially fail.
            field = {"volume": "audio", "mute": "audio", "micVolume": "microphone", "micMute": "microphone", "brightness": "brightness"}.get(action)
            if field and self.system_cache is not None: self.system_cache.pop(field, None)
            message = self.actions.dispatch(action, request, context=context, demo=False) if spec is not None else self.perform(action, request)
            if action == "chargeMode" or action in self.feature_jobs:
                self.last_result = {"ok": True, "action": action, "message": message, "pending": True, "sequence": self.result_sequence}  # worker pending
                return dict(self.last_result)
            if action in {"refresh", "wifiToggle", "bluetoothToggle", "bluetoothDevice", "powerProfile"}:
                self.system_cache = None
            self.last_result = {"ok": True, "action": action, "message": message}
        except Exception as exc:
            self.last_result = {"ok": False, "action": action if isinstance(action, str) else "", "message": str(exc)[:400]}
            if isinstance(action, str) and action in {"bluetoothToggle", "bluetoothDevice"}:
                self.system_cache = None
        self.last_result["sequence"] = self.result_sequence
        if action == "calculate": self.last_result["query"] = request.get("query")
        return dict(self.last_result)

    def perform_demo(self, action: str, request: dict[str, Any]) -> None:
        state = self.demo_snapshot()
        if spec := self.actions.get(action): return spec.demo(request)
        system = state["system"]
        if action == "wifiWatch":
            if type(request.get("enabled")) is not bool: raise ValueError("Wi-Fi watch enabled must be boolean")
            self.wifi_watching = request["enabled"]
        elif action == "controlsRefresh": pass
        elif action == "monitor":
            if type(request.get("enabled")) is not bool: raise ValueError("Monitor enabled must be boolean")
            self.monitor_enabled = request["enabled"]
            self.monitor.state = {"history": [{"cpu": 18+12*math.sin(i/4), "memory": 34+i/20, "download": 200000+80000*math.sin(i/3), "upload": 16000} for i in range(60)],
                "cores": [{"name": "CPU"+str(i), "percent": 12+i*2} for i in range(12)],
                "interfaces": [{"name": "wlp1s0", "download": 245760, "upload": 18432}],
                "processes": [{"pid": 1820, "name": "firefox", "user": "user", "cpu": 18.4, "memoryBytes": 943718400}, {"pid": 1142, "name": "niri", "user": "user", "cpu": 3.8, "memoryBytes": 188743680}, {"pid": 1250, "name": "quickshell", "user": "user", "cpu": 1.2, "memoryBytes": 125829120}],
                "processCount": 3, "sampledAt": 1, "error": ""}
        elif action.startswith("gowall"): pass
        elif action.startswith("appearance"):
            self.appearance_action(action, request)
        elif action == 'launcherHistoryClear': pass
        elif action == "setting":
            key = request.get("key")
            if not isinstance(key, str) or key == "wallpaper":
                raise ValueError("Use the wallpaper action to change wallpaper")
            if 'token' in request:
                if key in ('wallpaperOutputs','launchpadEntries'):
                    token=request['token']
                    if key=='wallpaperOutputs': validate_wallpaper('wallpaperOutputs',{token:request.get('value') or '/preview.png'})
                    current=dict(self.preferences.values[key]); current.pop(token,None)
                    if request.get('value') is not None: current.update(validate_preference(key,{token:request['value']}))
                    self.preferences.values[key]=validate_preference(key,current)
                    return 'Display wallpaper saved'
                if key == 'desktopWidgets':
                    self.preferences.values[key] = merge_widgets(self.preferences.values[key],widget_patch(request['token'],request.get('value')),request['token'])
                    return 'Desktop widget saved'
                if not isinstance(request['token'], str): raise ValueError('Invalid setting token')
                delta = validate_glass({request['token']:request.get('value')}, partial=True) if key == 'liquidGlass' else theme_token(key, request['token'], request.get('value'))
                current = dict(self.preferences.values[key]); current.pop(request['token'], None); current.update(delta)
                self.preferences.values[key] = current
            else: self.preferences.values[key] = validate_preference(key, request.get("value"))
        elif action == "wifiToggle":
            network = system["network"]
            network["enabled"] = not network["enabled"]
            network["connected"] = network["enabled"]
        elif action == "powerProfile":
            value = request.get("value")
            if value not in POWER_PROFILES:
                raise ValueError("Invalid power profile")
            system["powerProfile"] = value
        elif action == "openSettings":
            if request.get("target") not in {"network", "bluetooth", "audio"}:
                raise ValueError("Unknown settings panel")
        elif action not in {"refresh", "lock", "logout", "suspend", "reboot", "poweroff"}:
            raise ValueError(f"Unknown action: {action}")

    def replace_file_search(self):
        self.file_search_cancel.set()
        previous=self.feature_jobs.pop('fileSearch',None)
        if previous: previous.cancel()
        self.file_search_cancel=Event()
        return self.file_search_cancel

    def prepare_notes(self):
        path = Path(os.environ.get("XDG_STATE_HOME") or Path.home()/".local/state") / "lme-shell/notes.txt"
        path.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
        if path.is_symlink() or path.exists() and not path.is_file(): raise ValueError("Notes path must be a regular file")
        descriptor=os.open(path,os.O_CREAT|os.O_WRONLY|os.O_NOFOLLOW,0o600)
        os.close(descriptor);path.chmod(0o600)
        return "Notes storage ready"

    def perform(self, action: str, request: dict[str, Any]) -> str:
        if self.actions.get(action) is not None: return self.actions.invoke_live(action, request)
        run = self.runner.run
        if action == "wifiWatch":
            if type(request.get("enabled")) is not bool: raise ValueError("Wi-Fi watch enabled must be boolean")
            if self.wifi_watching != request["enabled"]:
                self.wifi_watching = request["enabled"]
                self.system_cache = None
            return ""
        if action == "controlsRefresh": return ""
        if action == "monitor":
            if type(request.get("enabled")) is not bool: raise ValueError("Monitor enabled must be boolean")
            self.monitor_enabled = request["enabled"]
            self.monitor = SystemMonitor(self.proc)
            return "System monitor started" if self.monitor_enabled else "System monitor stopped"
        if action.startswith("appearance"): return self.appearance_action(action, request)
        if action == "refresh":
            if self.settings_only:
                self.preferences.reload(force=True)
                return "Preferences refreshed"
            self.apps = self.applications.scan(); self.apps_revision += 1
            self.last_app_scan = time.monotonic()
            return "State refreshed"
        if action == 'launcherHistoryClear':
            self.launcher_history.clear()
            return 'Launcher usage history cleared'
        if action == "wifiToggle": return toggle_wifi(run, self.feature_jobs)
        if action == "powerProfile":
            if 'batterySaver' in self.feature_jobs: raise ValueError('Wait for Battery saver to finish')
            with self.battery_saver.guard():
                return self.set_power_profile(request.get('value'))
        if action == "logout":
            run("niri", "msg", "action", "quit", "--skip-confirmation")
            return "Logout requested"
        if action == "suspend" and self.preferences.values["idleLockBeforeSleep"]:
            return self.start_feature(action, lambda: self.lock_session(suspend=True))
        if action in {"suspend", "reboot", "poweroff"}:
            if action == "suspend":
                time.sleep(0.2)
            run("systemctl", action)
            return f"{action.capitalize()} requested"
        if action == "setting":
            key = request.get("key")
            if not isinstance(key, str) or key == "wallpaper":
                raise ValueError("Use the wallpaper action to change wallpaper")
            if 'token' in request and not isinstance(request['token'], str): raise ValueError('Invalid theme token')
            self.preferences.set(key, request.get("value"), token=request.get('token'))
            return "Preferences saved"
        if action == "desktopEdit":
            if self.settings_only:
                reply = run('quickshell','-p',self.shell_entry,'ipc','call','shell','desktopEdit')
                if reply.strip() != 'true': raise ValueError('Enable desktop widgets and start the main shell first')
            return 'Desktop edit requested'
        if action == "openSettings":
            target = request.get("target")
            commands = {"network": "nm-connection-editor", "bluetooth": "blueman-manager", "audio": "pavucontrol"}
            if not isinstance(target, str) or target not in commands:
                raise ValueError("Unknown settings panel")
            self.runner.spawn([self.runner.executable(commands[target])])
            return f"Opened {target} settings"
        raise ValueError(f"Unknown action: {action}")

    def lock_session(self, suspend=False):
        # PowerMenu suspend runs the native before-sleep handshake; swaylock is only its fallback.
        if suspend and (status := lock_ipc('status')) is not None:
            if status != 'secure':
                try: prepare_sleep()
                except RuntimeError as exc: raise CommandError(str(exc)) from exc
            else:
                wait_post_lock_settle(duration=POST_SECURE_INPUT_SETTLE)
            self.runner.run("systemctl", "suspend", timeout=30)
            return "Suspend requested after locking"
        try: secure_lock()
        except RuntimeError as exc: raise CommandError(str(exc)) from exc
        if suspend:
            wait_post_lock_settle(duration=0.35)
            self.runner.run("systemctl", "suspend", timeout=30)
        return "Session locked" if not suspend else "Suspend requested after locking"

    def appearance_action(self, action, request):
        if not self.demo: self.preferences.reload(force=True)
        profiles = copy.deepcopy(self.preferences.values["appearanceProfiles"])
        name = request.get("name")
        if not isinstance(name, str): raise ValueError("Choose a profile name")
        found = next((p for p in profiles if p["name"].casefold() == name.strip().casefold()), None)
        if action == "appearanceSave":
            if name.strip().casefold() == "dracula": raise ValueError("Dracula is the built-in profile; choose another name")
            profile = appearance_profile({"name": name, **{k: self.preferences.values[k] for k in APPEARANCE_KEYS}}, validate_preference)
            profiles = [p for p in profiles if p["name"].casefold() != profile["name"].casefold()] + [profile]
            changes = {"appearanceProfiles": validate_preference("appearanceProfiles", profiles)}
        elif action == "appearanceApply" and found:
            changes = {k: found[k] for k in APPEARANCE_KEYS}
        elif action == "appearanceDelete" and found and found["name"].casefold() != "dracula":
            changes = {"appearanceProfiles": [p for p in profiles if p != found]}
        else: raise ValueError("Unknown profile, or the built-in Dracula profile cannot be deleted")
        if self.demo: self.preferences.values.update(changes)
        else: self.preferences.update(changes)
        return "Appearance profile " + {"appearanceSave": "saved", "appearanceApply": "applied", "appearanceDelete": "deleted"}[action]

    def wifi_action(self, action, request):
        return perform_wifi(self._wifi_capabilities, action, request, pending=self.feature_jobs)

    @staticmethod
    def niri_action(action: dict[str, Any]) -> None:
        path = os.environ.get("NIRI_SOCKET")
        if not path:
            raise CommandError("NIRI_SOCKET is unavailable. Run the shell inside the niri session.")
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
            client.settimeout(3.0)
            client.connect(path)
            client.sendall(json.dumps({"Action": action}, separators=(",", ":")).encode() + b"\n")
            with client.makefile("rb") as stream:
                line = stream.readline(1024 * 1024 + 1)
            if len(line) > 1024 * 1024:
                raise CommandError("The niri reply was too large")
            try:
                reply = json.loads(line)
            except (ValueError, UnicodeError) as exc:
                raise CommandError("Invalid niri reply") from exc
            if not isinstance(reply, dict) or "Ok" not in reply:
                raise CommandError(str(reply.get("Err", "The niri action failed")) if isinstance(reply, dict) else "Invalid niri reply")

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--once", action="store_true", help="Print one read-only state snapshot and exit")
    parser.add_argument("--demo", action="store_true", help="Use sample state; never mutate system or saved preferences")
    parser.add_argument("--settings", action="store_true", help="Preferences and wallpaper only; no desktop probes")
    parser.add_argument("--restore-wallpaper", metavar="FILE", help="Restore with awww, without changing saved preferences")
    parser.add_argument("--restore-displays", action="store_true", help="Restore confirmed modes on currently attached displays")
    parser.add_argument("--restore-session", action="store_true", help="Restore saved wallpaper (unless --no-wallpaper) and confirmed display layout in one invocation")
    parser.add_argument("--interval", type=float, default=2.0, help="Polling interval in seconds (minimum 0.5)")
    parser.add_argument("--no-session-daemons", action="store_true", help="The native QML services own wlsunset/swayidle; this backend stays read-only for them")
    parser.add_argument("--no-weather", action="store_true", help="The native QML service (WeatherState.qml) owns weather; this backend stays fetch-idle for the A/B window")
    parser.add_argument("--no-wallpaper", action="store_true", help="The native QML service (WallpaperState.qml) owns the playlist scheduler; this backend keeps user saves (A/B window)")
    parser.add_argument("--no-system-probes", action="store_true", help="Native QML owns audio/microphone/network/power profiles (NativeState/SystemMerge); this backend stops their fork+exec probes (CPU plan P3)")
    parser.add_argument("--no-native-overlap", action="store_true", help="Native QML owns battery/cpu/memory/bluetooth/privacy/apps/niri/launcherUsage; backend keeps only file-gap probes and omits unchanged snapshots")
    args = parser.parse_args(argv)
    if not math.isfinite(args.interval) or args.interval < 0.5:
        parser.error("--interval must be at least 0.5 seconds")
    if args.demo and (args.restore_wallpaper or args.restore_displays or args.restore_session):
        parser.error("Wallpaper restoration is disabled in demo mode")
    initialize_catalog()
    one_shot_restore = bool(args.restore_wallpaper) or args.restore_displays or args.restore_session
    backend = DesktopBackend(demo=args.demo, settings_only=args.settings or one_shot_restore, weather_fetch=not (args.once or args.no_weather), manage_idle=not (args.once or args.settings or args.demo or one_shot_restore), session_daemons=not args.no_session_daemons, no_wallpaper=bool(args.once or args.no_wallpaper or args.settings or args.demo or one_shot_restore), no_system_probes=bool(args.no_system_probes), no_native_overlap=bool(args.no_native_overlap))
    def run_restore_displays() -> int:
        if backend.saver_snapshot()['active']:
            print('Displays: Battery saver is active; keeping current modes', file=sys.stderr)
            return 0
        try:
            with backend.battery_saver.guard():
                saved = backend.preferences.values["displayLayout"]
                if not saved: return 0
                outputs = backend.display_control.outputs()
                original = current_layout(outputs)
                compatible = []
                for item in saved:
                    try: compatible.extend(validate_layout([item], outputs))
                    except ValueError: continue
                if not compatible: return 0
                try: apply_layout(compatible, backend.runner.run)
                except (CommandError, ValueError, OSError):
                    if original: apply_layout(original, backend.runner.run, best_effort=True)
                    raise
        except (CommandError, ValueError, OSError) as error:
            print("Displays: " + str(error), file=sys.stderr)
            return 1
        return 0
    if args.restore_session:
        if not args.no_wallpaper:
            wp = args.restore_wallpaper or backend.preferences.values.get("wallpaper", "")
            if isinstance(wp, str) and wp and "\n" not in wp and "\0" not in wp:
                if not Path(wp).is_file():
                    print(f"Warning: saved wallpaper is unavailable: {wp}", file=sys.stderr)
                else:
                    try:
                        backend.apply_wallpaper(wp, save=False, animate=False)
                    except (CommandError, ValueError, OSError) as error:
                        print(f"Wallpaper: {error}", file=sys.stderr)
                        print("Warning: wallpaper restoration failed; starting the shell anyway.", file=sys.stderr)
        if run_restore_displays() != 0:
            print("Warning: confirmed display restoration failed; starting the shell anyway.", file=sys.stderr)
        return 0
    if args.restore_displays:
        return run_restore_displays()
    if args.restore_wallpaper:
        try:
            backend.apply_wallpaper(args.restore_wallpaper, save=False, animate=False)
            return 0
        except (CommandError, ValueError, OSError) as error:
            print(f"Wallpaper: {error}", file=sys.stderr)
            return 1
    if args.once:
        emit(backend)
        return 0
    selector = selectors.DefaultSelector()
    event_process: subprocess.Popen | None = None
    next_event_retry = 0.0
    input_buffer = b""
    next_poll = time.monotonic() + args.interval
    event_refresh_due: float | None = None
    def stop_backend(_signal, _frame): raise KeyboardInterrupt
    def close_event_stream():
        nonlocal event_process
        backend.niri_cache.close()
        if event_process is None: return
        if event_process.stdout:
            try: selector.unregister(event_process.stdout)
            except (KeyError, ValueError): pass
            event_process.stdout.close()
        if event_process.poll() is None:
            event_process.terminate()
            try: event_process.wait(timeout=1)
            except subprocess.TimeoutExpired:
                event_process.kill()
                event_process.wait(timeout=1)
        event_process = None
    watcher = None
    wake = None
    try:
        signal.signal(signal.SIGTERM, stop_backend)
        emit(backend, force=True)
        try:
            selector.register(sys.stdin, selectors.EVENT_READ, "input")
        except PermissionError:
            # epoll does not accept regular files or /dev/null as stdin.
            selector.close()
            selector = selectors.SelectSelector()
            selector.register(sys.stdin, selectors.EVENT_READ, "input")
        if not args.demo:
            watcher = PrefsWatcher(backend.preferences.path, backend.preferences, lambda: None)
            if watcher.setup_inotify():
                backend._inotify_active = True
                selector.register(watcher.inotify_fd, selectors.EVENT_READ, "prefs_inotify")
            else:
                wake = os.pipe()
                watcher = PrefsWatcher(backend.preferences.path, backend.preferences, lambda: os.write(wake[1], b"1")).start()
                selector.register(wake[0], selectors.EVENT_READ, "prefs")
        while True:  # main event loop: stdin JSON-lines + niri events + feature completions -> emit snapshots
            changed = False
            if args.settings and (backend.preferences.values['surfaceStyle'] != 'liquid' or backend.battery_saver_state['active']) and event_process is not None:
                close_event_stream()
            if not args.demo and not backend.no_native_overlap and event_process is None and backend.niri["available"] and time.monotonic() >= next_event_retry:
                try:
                    event_process = subprocess.Popen(  # DEPRECATED(Q4->Q6): native NiriState owns the stream; A/B window
                        [backend.runner.executable("niri"), "msg", "--json", "event-stream"],
                        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                    )
                    selector.register(event_process.stdout, selectors.EVENT_READ, "niri"); backend.niri_cache.connect()
                except (OSError, CommandError):
                    close_event_stream()
                    next_event_retry = time.monotonic() + 5
            deadline = min(next_poll, event_refresh_due) if event_refresh_due is not None else next_poll
            if not args.demo and not backend.no_native_overlap and event_process is None and backend.niri["available"]:
                deadline = min(deadline, next_event_retry)
            if backend.feature_jobs or backend.charge_job is not None: deadline = min(deadline, time.monotonic() + .2)
            for key, _mask in selector.select(max(0, deadline - time.monotonic())):
                if key.data == "prefs_inotify":
                    if watcher is not None and watcher.process_inotify():
                        changed = True
                    continue
                data = os.read(key.fd, 65536)
                if not data:
                    selector.unregister(key.fileobj)
                    if key.data == "input":
                        return 0
                    close_event_stream()
                    next_event_retry = time.monotonic() + 5
                    continue
                if key.data == "niri":
                    backend.niri_cache.feed(data)
                    if event_refresh_due is None:
                        event_refresh_due = time.monotonic() + 0.1
                    continue
                if key.data == "prefs":
                    # The watcher thread saw an external settings-file edit.
                    changed = True
                    continue
                input_buffer += data
                if len(input_buffer) > 8 * 1024 * 1024:
                    backend.last_result = {"ok": False, "action": "", "message": "Input exceeds 8 MiB limit"}
                    input_buffer = b""
                    changed = True
                while b"\n" in input_buffer:
                    line, input_buffer = input_buffer.split(b"\n", 1)
                    if not line.strip():
                        continue
                    error = handle_line(backend.handle, line)   # REL: scripts/action_pending.py::handle_line – stdin JSON-lines
                    if error is not None: backend.last_result = error
                    # Send each result even if several commands arrived together.
                    emit(backend, force=True)
                    next_poll = time.monotonic() + args.interval
                    event_refresh_due = None
            now = time.monotonic()
            job_done = (backend.charge_job is not None and backend.charge_job.done()) or any(job.done() for job in backend.feature_jobs.values())
            niri_due = event_refresh_due is not None and now >= event_refresh_due
            if changed or job_done or niri_due or now >= next_poll:
                force_emit = bool(changed or job_done or niri_due)
                skip_idle_emit = False
                if not force_emit and backend.no_native_overlap and not backend.wifi_watching and not backend.monitor_enabled and backend._last_emitted_line is not None:
                    b_val = backend.brightness()
                    b_pct = b_val.get("percent") if b_val else None
                    rec_val = backend.recording()
                    digest = (
                        b_pct,
                        backend._temp_cache,
                        (backend._charging_cache or {}).get("mode") if backend._charging_cache else None,
                        (backend._charging_cache or {}).get("limit") if backend._charging_cache else None,
                        rec_val.get("active"),
                        backend.preferences.revision,
                        backend.saver_snapshot().get("active"),
                        backend.result_sequence,
                    )
                    # Only skip full snapshot/json.dumps when periodic 30s panel probes aren't due.
                    if (digest == backend._last_idle_digest
                            and now - backend._last_temp_sample < 30.0
                            and now - backend._last_charging_sample < 30.0
                            and now - backend.last_bluetooth_sample < 30.0):
                        skip_idle_emit = True
                    else:
                        backend._last_idle_digest = digest
                if not skip_idle_emit:
                    emit(backend, force=force_emit)
                next_poll = time.monotonic() + args.interval
                event_refresh_due = None
    except (KeyboardInterrupt, BrokenPipeError):
        return 0
    finally:
        backend.idle_control.close()
        backend.night_light.close()
        backend.recorder.close()
        backend.mirror.close()
        backend.wallpapers.close()
        backend.weather.close()
        backend.runner.close()
        backend.image_utilities.close()
        backend.charge_executor.shutdown(wait=False, cancel_futures=True)
        backend.feature_executor.shutdown(wait=False, cancel_futures=True)
        close_event_stream()
        if watcher is not None: watcher.stop()
        if wake is not None: os.close(wake[0]); os.close(wake[1])
        selector.close()


if __name__ == "__main__":
    raise SystemExit(main())
