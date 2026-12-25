"""Bounded, unprivileged helpers for desktop preferences and local content."""

from __future__ import annotations

from functools import lru_cache
import json
import math
import operator
from pathlib import Path
import re

_ROOT = Path(__file__).resolve().parents[1]

THEME_DEFAULTS = {
    "themeOverrides": {},
    "fontOverrides": {},
    "fontSize": 14,
    "headingFontSize": 18,
    "labelFontSize": 12,
    "buttonFontSize": 13,
    "barFontSize": 13,
    "monoFontSize": 13,
    "clockFontScale": 100,
    "notificationTitleSize": 14,
    "notificationBodySize": 13,
    "bodyFontWeight": 0,
    "headingFontWeight": 0,
    "barFontWeight": 0,
    "buttonFontWeight": 0,
    "emphasisFontWeight": 0,
    "activityCompactMaxWidth": 300,
    "activityPopupMaxWidth": 460,
    "activityPopupMaxHeight": 0,
}
PALETTE_DEFAULTS = {
    "paletteSource": "dracula",
    "palettePreset": "lme-dracula",
    "paletteScheme": "tonal-spot",
    "paletteMode": "dark",
    "paletteContrast": 0.0,
    "wallpaperPalette": {},
    "wallpaperPaletteAuto": False,
    "paletteSinkKitty": False,
    "paletteSinkKittyInclude": False,
}
LEGACY_CONTROL_MODULES = {
    "weather",
    "charging",
    "wifi",
    "bluetooth",
    "microphone",
    "dnd",
    "stayAwake",
    "motion",
    "nightLight",
    "sliders",
    "powerProfile",
    "media",
    "resources",
    "capture",
    "overview",
}
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp"}


@lru_cache(maxsize=1)
def _motion_doc():
    return json.loads((_ROOT / "config/motion-presets.json").read_text())


@lru_cache(maxsize=1)
def _motion_defaults():
    return {
        "springMotion": True,
        "shapeMorph": True,
        "animatedTabs": True,
        "pointerRipple": True,
        "mediaWave": True,
        "mediaShapes": True,
        "motionPreset": _motion_doc()["default"],
        "motionSpeed": 1.0,
        "motionBounce": 0.35,
    }


@lru_cache(maxsize=1)
def _theme_schema():
    return json.loads((_ROOT / "config/theme-tokens.json").read_text())


@lru_cache(maxsize=1)
def _font_size_specs():
    return {item["key"]: dict(item) for item in _theme_schema().get("fontSizes", ())}


@lru_cache(maxsize=1)
def _font_weight_specs():
    return {item["key"]: dict(item) for item in _theme_schema().get("fontWeights", ())}


@lru_cache(maxsize=1)
def _allowed_font_weights():
    return frozenset(
        item["value"] for item in _theme_schema().get("fontWeightChoices", ())
    )


@lru_cache(maxsize=1)
def _palette_doc():
    return json.loads((_ROOT / "config/palettes.json").read_text())


@lru_cache(maxsize=1)
def _appearance_keys():
    from settings_schema import appearance_keys

    return appearance_keys()


@lru_cache(maxsize=1)
def _dracula_profile():
    return {
        "name": "Dracula",
        "accent": "#9580ff",
        "opacity": 0.90,
        "density": "comfortable",
        "animations": True,
        **_motion_defaults(),
        **THEME_DEFAULTS,
        **PALETTE_DEFAULTS,
    }


@lru_cache(maxsize=1)
def _control_catalog():
    return json.loads((_ROOT / "config/control-grid.json").read_text())


@lru_cache(maxsize=1)
def _control_meta():
    cat = _control_catalog()
    tiles = cat["tiles"]
    modules = tuple(item["id"] for item in [*cat["cards"], *tiles])
    default_layout = [
        {
            "id": item["id"],
            "enabled": True,
            "size": item.get("size", "full" if item.get("cols", 0) >= 4 else "half"),
        }
        for item in [*cat["cards"], *tiles]
    ]
    spans = {tile["id"]: tile["cols"] for tile in tiles}
    default_grid = {
        "columns": 4,
        "rows": max(8, 1 + max(tile["row"] for tile in tiles)),
        "tiles": [{key: tile[key] for key in ("id", "col", "row")} for tile in tiles],
    }
    legacy_grid_ids = set(spans) - {
        "volume",
        "micLevel",
        "brightness",
        "powerProfile",
        "settings",
        "power",
        "batterySaver",
        "equalizer",
        "wallpaper",
    }
    return tiles, modules, default_layout, spans, default_grid, legacy_grid_ids


@lru_cache(maxsize=1)
def _allowed_palette_keys():
    return {k for group in _theme_schema()["colors"] for k in group["tokens"]} | {
        "accent"
    }


def __getattr__(name: str):
    if name == "MOTION_DOCUMENT":
        return _motion_doc()
    if name == "MOTION_PRESETS":
        return _motion_doc()["presets"]
    if name == "MOTION_PRESET_IDS":
        return tuple(p["id"] for p in _motion_doc()["presets"])
    if name == "MOTION_DEFAULTS":
        return _motion_defaults()
    if name == "THEME_SCHEMA":
        return _theme_schema()
    if name == "FONT_SIZE_SPECS":
        return _font_size_specs()
    if name == "FONT_WEIGHT_SPECS":
        return _font_weight_specs()
    if name == "ALLOWED_FONT_WEIGHTS":
        return _allowed_font_weights()
    if name == "PALETTE_CATALOG":
        return _palette_doc()["palettes"]
    if name == "PALETTE_IDS":
        return {p["id"] for p in _palette_doc()["palettes"]}
    if name == "PALETTE_SCHEMES":
        return tuple(_palette_doc()["schemes"])
    if name == "APPEARANCE_KEYS":
        return _appearance_keys()
    if name == "DRACULA_PROFILE":
        return _dracula_profile()
    if name == "DEFAULT_CONTROL_LAYOUT":
        return _control_meta()[2]
    if name == "DEFAULT_CONTROL_GRID":
        return _control_meta()[4]
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def validate_palette(value):
    if (
        not isinstance(value, dict)
        or not set(value) <= _allowed_palette_keys()
        or not all(
            isinstance(c, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", c)
            for c in value.values()
        )
    ):
        raise ValueError("Invalid wallpaper palette")
    return {k: c.lower() for k, c in value.items()}


def appearance_profile(value, validate):
    keys = _appearance_keys()
    if (
        not isinstance(value, dict)
        or set(value) - {"name", "connectedPopups", *keys}
        or not {"name", "accent", "opacity", "density", "animations"} <= set(value)
    ):
        raise ValueError("Invalid appearance profile")
    name = value["name"]
    if (
        not isinstance(name, str)
        or not 1 <= len(name.strip()) <= 40
        or any(ord(c) < 32 for c in name)
    ):
        raise ValueError("Use a profile name between 1 and 40 characters")
    defaults = {**_motion_defaults(), **THEME_DEFAULTS, **PALETTE_DEFAULTS}
    return {
        "name": name.strip(),
        **{key: validate(key, value.get(key, defaults.get(key))) for key in keys},
    }


def theme_overrides(value, fonts=False):
    schema = _theme_schema()
    keys = (
        {item["key"] for item in schema["fonts"]}
        if fonts
        else {key for group in schema["colors"] for key in group["tokens"]}
    )
    if not isinstance(value, dict) or set(value) - keys:
        raise ValueError("Unknown theme element")
    result = {}
    for key, item in value.items():
        if not isinstance(item, str):
            raise ValueError("Theme values must be text")
        if fonts:
            if not 1 <= len(item.strip()) <= 80 or not item.isprintable():
                raise ValueError("Use a font family name between 1 and 80 characters")
            result[key] = item.strip()
        else:
            if not re.fullmatch(r"#(?:[0-9a-fA-F]{6}|[0-9a-fA-F]{8})", item):
                raise ValueError("Use #RRGGBB or #AARRGGBB")
            result[key] = item.lower()
    return result


def theme_token(key, token, value):
    if key == "barIslandStyles":
        if token not in ("left", "center", "right"):
            raise ValueError("Unknown bar island")
        return bar_island_styles({token: value}) if value != "" else {}
    if (
        key not in ("themeOverrides", "fontOverrides")
        or not isinstance(token, str)
        or not isinstance(value, str)
    ):
        raise ValueError("Invalid theme token update")
    validated = theme_overrides(
        {token: value or ("Roboto" if key == "fontOverrides" else "#000000")},
        fonts=key == "fontOverrides",
    )
    return validated if value else {}


def bar_corners(value):
    if (
        not isinstance(value, dict)
        or set(value) != {"topLeft", "topRight", "bottomLeft", "bottomRight"}
        or not all(type(v) is int and -1 <= v <= 32 for v in value.values())
    ):
        raise ValueError("Use four corner radii between -1 (automatic) and 32 px")
    return dict(value)


def bar_island_styles(value):
    if not isinstance(value, dict) or set(value) - {"left", "center", "right"}:
        raise ValueError("Unknown bar island")
    result = {}
    for zone, style in value.items():
        if not isinstance(style, dict) or set(style) - {
            "corners",
            "borderWidth",
            "borderColor",
            "fillColor",
        }:
            raise ValueError("Unknown island style")
        normalized = dict(style)
        if "corners" in style:
            normalized["corners"] = bar_corners(style["corners"])
        if "borderWidth" in style and (
            type(style["borderWidth"]) is not int or not 0 <= style["borderWidth"] <= 4
        ):
            raise ValueError("Island borders must be 0–4 px")
        for key in ("borderColor", "fillColor"):
            if key in style:
                if (
                    not isinstance(style[key], str)
                    or style[key]
                    and not re.fullmatch(
                        r"#(?:[0-9a-fA-F]{6}|[0-9a-fA-F]{8})", style[key]
                    )
                ):
                    raise ValueError("Use #RRGGBB or #AARRGGBB")
                normalized[key] = style[key].lower()
        result[zone] = normalized
    return result


def control_layout(value):
    modules = _control_meta()[1]
    if not isinstance(value, list) or len(value) > len(modules):
        raise ValueError("The layout must include every control module exactly once")
    result, seen = [], set()
    for item in value:
        if (
            not isinstance(item, dict)
            or set(item) != {"id", "enabled", "size"}
            or not isinstance(item["id"], str)
            or item["id"] not in {*modules, "sliders"}
            or item["id"] in seen
            or type(item["enabled"]) is not bool
            or item["size"] not in ("half", "full")
        ):
            raise ValueError("Invalid control module")
        seen.add(item["id"])
        result.append(dict(item))
    if seen in (
        set(modules) - {"nightLight"},
        set(modules) - {"nightLight", "batterySaver"},
        LEGACY_CONTROL_MODULES - {"nightLight"},
    ):
        result.append({"id": "nightLight", "enabled": True, "size": "half"})
        seen.add("nightLight")
    if seen == LEGACY_CONTROL_MODULES:
        actions_enabled = next(
            item["enabled"] for item in result if item["id"] == "capture"
        )
        migrated = []
        for item in result:
            ids = (
                ("volume", "micLevel", "brightness")
                if item["id"] == "sliders"
                else ("capture", "captureScreen", "captureArea", "captureWindow")
                if item["id"] == "capture"
                else (item["id"],)
            )
            migrated.extend({**item, "id": id} for id in ids)
        result = [
            *migrated,
            {"id": "settings", "enabled": actions_enabled, "size": "half"},
            {"id": "power", "enabled": actions_enabled, "size": "half"},
        ]
    missing = set(modules) - {item["id"] for item in result}
    if missing and missing <= {"batterySaver", "equalizer", "wallpaper"}:
        for module_id in ("batterySaver", "equalizer", "wallpaper"):
            if module_id in missing:
                result.append({"id": module_id, "enabled": True, "size": "half"})
    if {item["id"] for item in result} != set(modules):
        raise ValueError("The layout must include every control module exactly once")
    return result


def control_grid(value):
    tiles, _, _, spans, _, legacy_grid_ids = _control_meta()
    if (
        not isinstance(value, dict)
        or set(value) != {"columns", "rows", "tiles"}
        or type(value["columns"]) is not int
        or value["columns"] not in (4, 8)
        or type(value["rows"]) is not int
        or not 4 <= value["rows"] <= 32
    ):
        raise ValueError("Choose 4 or 8 columns and 4–32 rows")
    if not isinstance(value["tiles"], list):
        raise ValueError("Include every quick control exactly once")
    occupied, seen, result = set(), set(), []
    for tile in value["tiles"]:
        if (
            not isinstance(tile, dict)
            or set(tile) != {"id", "col", "row"}
            or not isinstance(tile["id"], str)
            or tile["id"] not in spans
            or tile["id"] in seen
            or type(tile["col"]) is not int
            or type(tile["row"]) is not int
            or not 0 <= tile["col"] <= value["columns"] - spans[tile["id"]]
            or not 0 <= tile["row"] < value["rows"]
        ):
            raise ValueError("Quick controls must fit within the canvas")
        cells = {
            (tile["row"], col)
            for col in range(tile["col"], tile["col"] + spans[tile["id"]])
        }
        if occupied & cells:
            raise ValueError("Quick controls cannot overlap")
        occupied |= cells
        seen.add(tile["id"])
        result.append(dict(tile))
    if seen not in (set(spans), set(spans) - {"batterySaver"}, legacy_grid_ids):
        raise ValueError("Include every quick control exactly once")
    rows = value["rows"]
    for tile in tiles:
        if tile["id"] in seen:
            continue
        placed = False
        while not placed:
            for row in range(rows):
                for col in range(value["columns"] - tile["cols"] + 1):
                    cells = {(row, x) for x in range(col, col + tile["cols"])}
                    if not occupied & cells:
                        result.append({"id": tile["id"], "col": col, "row": row})
                        occupied |= cells
                        placed = True
                        break
                if placed:
                    break
            if not placed:
                if rows == 32:
                    raise ValueError("No space remains for new controls")
                rows += 1
    return {**value, "rows": rows, "tiles": result}


def wallpaper_library(raw):
    if not isinstance(raw, str) or not raw.strip():
        raise ValueError("Choose a wallpaper folder first")
    directory = Path(raw).expanduser().resolve()
    if not directory.is_dir():
        raise ValueError("Wallpaper folder does not exist")
    entries, visited, truncated = [], 0, False
    from urllib.parse import quote

    for path in directory.rglob("*"):
        visited += 1
        if visited > 10000 or len(entries) >= 500:
            truncated = True
            break
        if path.is_file() and path.suffix.lower() in IMAGE_SUFFIXES:
            resolved = path.resolve()
            if resolved.is_relative_to(directory):
                entries.append(
                    {
                        "path": str(resolved),
                        "name": path.name,
                        "url": "file://" + quote(str(resolved), safe="/:@"),
                    }
                )
    entries.sort(key=lambda item: (item["name"].casefold(), item["path"]))
    return {
        "entries": entries,
        "folder": str(directory),
        "truncated": truncated,
        "error": "",
    }


def calculate(raw):
    """Arithmetic only: no eval, calls, attributes or unbounded exponents."""
    import ast

    if not isinstance(raw, str) or not 1 <= len(raw) <= 160:
        raise ValueError("Enter a short arithmetic expression")
    try:
        tree = ast.parse(
            raw.replace("×", "*").replace("÷", "/").replace("^", "**"), mode="eval"
        )
    except (SyntaxError, ValueError) as exc:
        raise ValueError("Invalid expression") from exc
    if len(list(ast.walk(tree))) > 60:
        raise ValueError("Expression is too complex")
    binary = {
        ast.Add: operator.add,
        ast.Sub: operator.sub,
        ast.Mult: operator.mul,
        ast.Div: operator.truediv,
        ast.FloorDiv: operator.floordiv,
        ast.Mod: operator.mod,
        ast.Pow: operator.pow,
    }

    def visit(node):
        if isinstance(node, ast.Constant) and type(node.value) in (int, float):
            value = node.value
        elif isinstance(node, ast.UnaryOp) and isinstance(
            node.op, (ast.UAdd, ast.USub)
        ):
            value = visit(node.operand) * (-1 if isinstance(node.op, ast.USub) else 1)
        elif isinstance(node, ast.BinOp) and type(node.op) in binary:
            left, right = visit(node.left), visit(node.right)
            if isinstance(node.op, ast.Pow) and (abs(right) > 12 or abs(left) > 1e12):
                raise ValueError("Exponent is too large")
            value = binary[type(node.op)](left, right)
        else:
            raise ValueError("Only numbers and arithmetic operators are supported")
        if (
            type(value) not in (int, float)
            or not math.isfinite(value)
            or abs(value) > 1e15
        ):
            raise ValueError("Result is outside the supported range")
        return value

    try:
        result = visit(tree.body)
    except (ZeroDivisionError, OverflowError) as exc:
        raise ValueError("Cannot divide by zero or overflow") from exc
    return format(result, ".12g")
