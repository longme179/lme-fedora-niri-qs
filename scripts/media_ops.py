#!/usr/bin/env python3
"""Standalone one-shot CLI for wallpaper, palette, gowall, and image actions."""
# SPDX-License-Identifier: AGPL-3.0-or-later
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import shutil
import sys
import tempfile
from types import SimpleNamespace
from urllib.parse import unquote, urlsplit
import uuid

from command_runner import CommandRunner
from content_types import image_path, image_type
from desktop_features import validate_palette, wallpaper_library
from image_utilities import ImageUtilities
from launchpad import Launchpad
import palette_sinks
from prefs_store import Preferences
from wallpaper import Wallpapers, output_name as wallpaper_output_name
import wallpaper_palette


def _gowall_cache_root() -> Path:
    base = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache")
    return (base / "lme-shell" / "gowall").resolve()


def _validate_gowall_preview(raw_path: object) -> Path:
    if not isinstance(raw_path, str) or not raw_path or len(raw_path) > 4096 or "\x00" in raw_path:
        raise ValueError("Generate an image preview first")
    cache_root = _gowall_cache_root()
    source = Path(raw_path).resolve()
    if (
        source == cache_root
        or not source.is_relative_to(cache_root)
        or not source.is_file()
        or source.suffix.lower() != ".png"
    ):
        raise ValueError("Generate an image preview first")
    return source


def _palette_host(runner: CommandRunner, prefs: Preferences) -> SimpleNamespace:
    return SimpleNamespace(runner=runner, preferences=prefs, palette_preview=None)


def _sync_palette_sinks(runner: CommandRunner, prefs: Preferences) -> dict:
    palette_sinks.configure(lambda: prefs.values, runner)
    try:
        palette_sinks.run_apply_now()
    except Exception:
        pass
    return palette_sinks.status()


def dispatch(op: str, payload: dict) -> dict:
    if op == "wallpaperScan":
        library = wallpaper_library(payload.get("folder"))
        return {"ok": True, "message": "Wallpaper library refreshed", "library": library}

    runner = CommandRunner()
    prefs = Preferences()

    if op == "wallpaper":
        wallpapers = Wallpapers(runner, prefs)
        raw = payload.get("path")
        output = payload.get("output", "")
        msg = wallpapers.apply(raw, output)
        msg = wallpaper_palette.follow_wallpaper_palette(_palette_host(runner, prefs), msg, raw)
        return {"ok": True, "message": msg, "preferences": prefs.values}

    if op == "wallpaperNext":
        wallpapers = Wallpapers(runner, prefs)
        output = payload.get("output")
        msg = wallpapers.advance(output)
        target = wallpaper_output_name(
            prefs.values["wallpaperPlaylistOutput"] if output is None else output,
            shared=True,
        )
        msg = wallpaper_palette.follow_wallpaper_palette(
            _palette_host(runner, prefs), msg, wallpapers.current(target)
        )
        return {"ok": True, "message": msg, "preferences": prefs.values}

    if op == "wallpaperResetOutput":
        wallpapers = Wallpapers(runner, prefs)
        output = payload.get("output", "")
        msg = wallpapers.reset_output(output)
        msg = wallpaper_palette.follow_wallpaper_palette(
            _palette_host(runner, prefs), msg, wallpapers.current("")
        )
        return {"ok": True, "message": msg, "preferences": prefs.values}

    if op == "palettePreview":
        runner.executable("matugen")
        preview_doc = wallpaper_palette.preview(
            runner,
            payload.get("path"),
            prefs.values.get("paletteScheme", "tonal-spot"),
            prefs.values.get("paletteMode", "dark"),
            prefs.values.get("paletteContrast", 0),
        )
        return {
            "ok": True,
            "message": "Wallpaper palette preview ready",
            "palettePreview": preview_doc,
        }

    if op == "paletteApply":
        preview_doc = payload.get("preview")
        if not isinstance(preview_doc, dict):
            raise ValueError("Generate a preview for this image first")
        colors = validate_palette(preview_doc.get("colors"))
        if (
            not colors
            or preview_doc.get("path") != payload.get("path")
            or any(
                preview_doc.get(key) != prefs.values[key]
                for key in ("paletteScheme", "paletteMode", "paletteContrast")
            )
        ):
            raise ValueError("Generate a preview for this image first")
        prefs.update({"wallpaperPalette": colors, "paletteSource": "wallpaper", "accent": colors["accent"]})
        sinks = _sync_palette_sinks(runner, prefs)
        return {
            "ok": True,
            "message": "Wallpaper palette applied; element overrides preserved",
            "preferences": prefs.values,
            "paletteSinks": sinks,
        }

    if op == "paletteSync":
        runner.executable("matugen")
        preview_doc = wallpaper_palette.preview(
            runner,
            payload.get("path"),
            prefs.values.get("paletteScheme", "tonal-spot"),
            prefs.values.get("paletteMode", "dark"),
            prefs.values.get("paletteContrast", 0),
        )
        colors = validate_palette(preview_doc.get("colors"))
        if not colors:
            raise ValueError("Generate a preview for this image first")
        prefs.update({"wallpaperPalette": colors, "paletteSource": "wallpaper", "accent": colors["accent"]})
        sinks = _sync_palette_sinks(runner, prefs)
        return {
            "ok": True,
            "message": "Wallpaper palette updated",
            "palettePreview": preview_doc,
            "preferences": prefs.values,
            "paletteSinks": sinks,
        }

    if op == "paletteSinkStatus":
        palette_sinks.configure(lambda: prefs.values, runner)
        return {"ok": True, "paletteSinks": palette_sinks.status()}

    if op == "paletteSinkSync":
        palette_sinks.configure(lambda: prefs.values, runner)
        msg = palette_sinks.run_apply_now()
        return {"ok": True, "message": msg, "paletteSinks": palette_sinks.status()}

    if op == "paletteSinkUndo":
        palette_sinks.configure(lambda: prefs.values, runner)
        msg = palette_sinks.run_undo(prefs.update)
        return {
            "ok": True,
            "message": msg,
            "preferences": prefs.values,
            "paletteSinks": palette_sinks.status(),
        }

    if op == "gowallThemes":
        utils = ImageUtilities(runner, Wallpapers(runner, prefs), Launchpad())
        return {"ok": True, "message": "Gowall themes loaded", "themes": utils.themes()}

    if op == "gowallGenerate":
        utils = ImageUtilities(runner, Wallpapers(runner, prefs), Launchpad())
        # Do not close() on exit so generated job-* previews remain on disk for gowallSave/gowallApply.
        result = utils.generate(payload)
        return {
            "ok": True,
            "message": "Gowall preview ready",
            "imageUtilities": {
                "images": result["images"],
                "colors": result["colors"],
                "operation": result["operation"],
                "log": result["log"],
            },
        }

    if op == "gowallSave":
        source = _validate_gowall_preview(payload.get("path"))
        target = Path(image_path(payload.get("destination")))
        if target.suffix.lower() != ".png":
            raise ValueError("Save the processed image with a .png extension")
        created = False
        try:
            with source.open("rb") as content, target.open("xb") as output:
                created = True
                shutil.copyfileobj(content, output)
                output.flush()
                os.fsync(output.fileno())
        except OSError:
            if created:
                target.unlink(missing_ok=True)
            raise
        return {"ok": True, "message": "Image saved to " + str(target)}

    if op == "gowallApply":
        source = _validate_gowall_preview(payload.get("path"))
        wallpapers = Wallpapers(runner, prefs)
        directory = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "lme-shell/wallpapers"
        directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        target = directory / (uuid.uuid4().hex + ".png")
        try:
            with target.open("xb") as stream, source.open("rb") as content:
                shutil.copyfileobj(content, stream)
            msg = wallpapers.apply(str(target), payload.get("output", ""))
        except BaseException:
            target.unlink(missing_ok=True)
            raise
        msg = wallpaper_palette.follow_wallpaper_palette(_palette_host(runner, prefs), msg, str(target))
        return {"ok": True, "message": msg, "preferences": prefs.values}

    if op == "gowallSetup":
        utils = ImageUtilities(runner, Wallpapers(runner, prefs), Launchpad())
        msg = utils.setup(payload.get("path"), prefs.values["terminal"])
        return {"ok": True, "message": msg or "Gowall setup started"}

    if op == "imageOpen":
        msg = open_image(runner, payload.get("path"))
        return {"ok": True, "message": msg}

    raise ValueError(f"Unsupported operation: {op}")


def _pictures_directory() -> Path:
    home = Path.home()
    config = Path(os.environ.get("XDG_CONFIG_HOME", home / ".config")) / "user-dirs.dirs"
    try:
        match = re.search(r'^XDG_PICTURES_DIR="([^"\n]+)"', config.read_text(), re.M)
        if match:
            value = match[1].replace("$HOME", str(home))
            if Path(value).is_absolute() and "\x00" not in value:
                return Path(value)
    except OSError:
        pass
    return home / "Pictures"


def open_image(runner: CommandRunner, value: object) -> str:
    if not isinstance(value, str) or not value or len(value) > 4096:
        raise ValueError("Choose a local image")
    url = urlsplit(value)
    if url.scheme:
        if url.scheme != "file" or url.netloc not in ("", "localhost") or url.query or url.fragment:
            raise ValueError("Choose a local image")
        value = unquote(url.path)
    if not Path(value).is_absolute() or any(ord(c) < 32 for c in value):
        raise ValueError("Choose a local image")
    image = Path(value).resolve(strict=True)
    if not image.is_file() or image.stat().st_uid != os.getuid():
        raise ValueError("Choose an image owned by your user")
    if image.stat().st_size > 64 * 1024 * 1024:
        raise ValueError("Image exceeds 64 MiB")
    with image.open("rb") as source:
        suffix = image_type(source.read(24))[1]
        source.seek(0)
        folder = _pictures_directory() / "Screenshots"
        folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        # The viewer needs a stable path outside the clipboard cache; keep a private copy.
        with tempfile.NamedTemporaryFile(dir=folder, prefix="Annotation-", suffix="." + suffix, delete=False) as output:
            target = Path(output.name)
            try:
                shutil.copyfileobj(source, output)
            except OSError:
                target.unlink(missing_ok=True)
                raise
    runner.spawn([runner.executable("xdg-open"), str(target)])
    return "Opened image · copy saved at " + str(target)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Media one-shot operations")
    parser.add_argument("--op", required=True)
    parser.add_argument("--payload", default="{}")
    try:
        args = parser.parse_args(argv)
        payload = json.loads(args.payload)
        if not isinstance(payload, dict):
            raise ValueError("Payload must be a JSON object")
        result = dispatch(args.op, payload)
        print(json.dumps(result, ensure_ascii=False), flush=True)
        return 0
    except Exception as exc:
        print(json.dumps({"ok": False, "message": str(exc)[:200]}, ensure_ascii=False), flush=True)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
