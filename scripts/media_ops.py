#!/usr/bin/env python3
"""Standalone one-shot CLI for wallpaper, palette, gowall, and image actions."""
# SPDX-License-Identifier: AGPL-3.0-or-later
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import sys
from types import SimpleNamespace


def _lazy(name: str):
    if name in globals():
        return globals()[name]
    if name == "CommandRunner":
        from command_runner import CommandRunner as sym
    elif name == "image_path":
        from content_types import image_path as sym
    elif name == "image_type":
        from content_types import image_type as sym
    elif name in ("APPEARANCE_KEYS", "DRACULA_PROFILE", "PALETTE_CATALOG", "appearance_profile", "validate_palette", "wallpaper_library"):
        import desktop_features as _df
        sym = getattr(_df, name)
    elif name == "ImageUtilities":
        from image_utilities import ImageUtilities as sym
    elif name == "Launchpad":
        from launchpad import Launchpad as sym
    elif name == "palette_sinks":
        import palette_sinks as sym
    elif name in ("DEFAULT_PREFERENCES", "Preferences", "validate_preference"):
        import prefs_store as _ps
        sym = getattr(_ps, name)
    elif name in ("export_document", "read_document"):
        import settings_transfer as _st
        sym = getattr(_st, name)
    elif name == "Wallpapers":
        from wallpaper import Wallpapers as sym
    elif name == "wallpaper_output_name":
        from wallpaper import output_name as sym
    elif name == "wallpaper_palette":
        import wallpaper_palette as sym
    else:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    globals()[name] = sym
    return sym


def __getattr__(name: str):
    return _lazy(name)


def _read_sink_prefs() -> dict:
    cfg = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "lme-shell/settings.json"
    result = {"paletteSinkKitty": False, "paletteSinkKittyInclude": False}
    try:
        raw = json.loads(cfg.read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            if type(raw.get("paletteSinkKitty")) is bool:
                result["paletteSinkKitty"] = raw["paletteSinkKitty"]
            if type(raw.get("paletteSinkKittyInclude")) is bool:
                result["paletteSinkKittyInclude"] = raw["paletteSinkKittyInclude"]
    except (OSError, ValueError):
        pass
    return result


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


def _palette_host(runner, prefs) -> SimpleNamespace:
    return SimpleNamespace(runner=runner, preferences=prefs, palette_preview=None)


def _sync_palette_sinks(runner, prefs) -> dict:
    ps = _lazy("palette_sinks")
    try:
        return ps.sync_now(prefs.values, runner)
    except Exception:
        return ps.inspect_status(prefs.values)


def _follow_and_sync_wallpaper_palette(
    runner, prefs, msg: str, raw: object
) -> str:
    msg = _lazy("wallpaper_palette").follow_wallpaper_palette(_palette_host(runner, prefs), msg, raw)
    if prefs.values.get("wallpaperPaletteAuto") is True and prefs.values.get("paletteSinkKitty") is True:
        _sync_palette_sinks(runner, prefs)
    return msg


def dispatch(op: str, payload: dict) -> dict:
    if op == "wallpaperScan":
        library = _lazy("wallpaper_library")(payload.get("folder"))
        return {"ok": True, "message": "Wallpaper library refreshed", "library": library}

    if op == "paletteSinkStatus":
        return {"ok": True, "paletteSinks": _lazy("palette_sinks").inspect_status(_read_sink_prefs())}

    if op == "gowallSave":
        import shutil
        source = _validate_gowall_preview(payload.get("path"))
        target = Path(_lazy("image_path")(payload.get("destination")))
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

    if op == "imageOpen":
        runner = _lazy("CommandRunner")()
        msg = open_image(runner, payload.get("path"))
        return {"ok": True, "message": msg}

    if op == "gowallThemes":
        runner = _lazy("CommandRunner")()
        utils = _lazy("ImageUtilities")(runner, None, None)
        return {"ok": True, "message": "Gowall themes loaded", "themes": utils.themes()}

    if op == "gowallGenerate":
        runner = _lazy("CommandRunner")()
        utils = _lazy("ImageUtilities")(runner, None, None)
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

    if op == "wallpaper":
        runner = _lazy("CommandRunner")()
        prefs = _lazy("Preferences")()
        wallpapers = _lazy("Wallpapers")(runner, prefs)
        raw = payload.get("path")
        output = payload.get("output", "")
        msg = wallpapers.apply(raw, output)
        msg = _follow_and_sync_wallpaper_palette(runner, prefs, msg, raw)
        return {"ok": True, "message": msg, "preferences": prefs.values}

    if op == "wallpaperNext":
        runner = _lazy("CommandRunner")()
        prefs = _lazy("Preferences")()
        wallpapers = _lazy("Wallpapers")(runner, prefs)
        output = payload.get("output")
        msg = wallpapers.advance(output)
        target = _lazy("wallpaper_output_name")(
            prefs.values["wallpaperPlaylistOutput"] if output is None else output,
            shared=True,
        )
        msg = _follow_and_sync_wallpaper_palette(runner, prefs, msg, wallpapers.current(target))
        return {"ok": True, "message": msg, "preferences": prefs.values}

    if op == "wallpaperResetOutput":
        runner = _lazy("CommandRunner")()
        prefs = _lazy("Preferences")()
        wallpapers = _lazy("Wallpapers")(runner, prefs)
        output = payload.get("output", "")
        msg = wallpapers.reset_output(output)
        msg = _follow_and_sync_wallpaper_palette(runner, prefs, msg, wallpapers.current(""))
        return {"ok": True, "message": msg, "preferences": prefs.values}

    if op == "palettePreview":
        runner = _lazy("CommandRunner")()
        prefs = _lazy("Preferences")()
        runner.executable("matugen")
        preview_doc = _lazy("wallpaper_palette").preview(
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
        runner = _lazy("CommandRunner")()
        prefs = _lazy("Preferences")()
        preview_doc = payload.get("preview")
        if not isinstance(preview_doc, dict):
            raise ValueError("Generate a preview for this image first")
        colors = _lazy("validate_palette")(preview_doc.get("colors"))
        if (
            not colors
            or preview_doc.get("path") != payload.get("path")
            or any(
                preview_doc.get(key) != prefs.values[key]
                for key in ("paletteScheme", "paletteMode", "paletteContrast")
            )
        ):
            raise ValueError("Generate a preview for this image first")
        updates = {"wallpaperPalette": colors, "paletteSource": "wallpaper"}
        if "accent" in colors:
            updates["accent"] = colors["accent"]
        prefs.update(updates)
        sinks = _sync_palette_sinks(runner, prefs)
        return {
            "ok": True,
            "message": "Wallpaper palette applied; element overrides preserved",
            "preferences": prefs.values,
            "paletteSinks": sinks,
        }

    if op == "paletteSync":
        runner = _lazy("CommandRunner")()
        prefs = _lazy("Preferences")()
        runner.executable("matugen")
        preview_doc = _lazy("wallpaper_palette").preview(
            runner,
            payload.get("path"),
            prefs.values.get("paletteScheme", "tonal-spot"),
            prefs.values.get("paletteMode", "dark"),
            prefs.values.get("paletteContrast", 0),
        )
        colors = _lazy("validate_palette")(preview_doc.get("colors"))
        if not colors:
            raise ValueError("Generate a preview for this image first")
        updates = {"wallpaperPalette": colors, "paletteSource": "wallpaper"}
        if "accent" in colors:
            updates["accent"] = colors["accent"]
        prefs.update(updates)
        sinks = _sync_palette_sinks(runner, prefs)
        return {
            "ok": True,
            "message": "Wallpaper palette updated",
            "palettePreview": preview_doc,
            "preferences": prefs.values,
            "paletteSinks": sinks,
        }

    if op == "paletteSinkSync":
        runner = _lazy("CommandRunner")()
        changes = {}
        if isinstance(payload.get("enabled"), bool):
            changes["paletteSinkKitty"] = payload["enabled"]
        if isinstance(payload.get("include"), bool):
            changes["paletteSinkKittyInclude"] = payload["include"]
        prefs = _lazy("Preferences")(preload=not changes)
        if changes:
            prefs.update(changes)
        sinks = _lazy("palette_sinks").sync_now(prefs.values, runner)
        kitty = sinks.get("kitty", {})
        if kitty.get("validated") is True and kitty.get("file") == "written":
            msg = "Kitty palette applied"
        elif not prefs.values.get("paletteSinkKitty"):
            msg = "Kitty palette sink disabled"
        else:
            msg = "Kitty palette not applied: " + str(kitty.get("error") or "not enabled")
        return {
            "ok": True,
            "message": msg,
            "preferences": prefs.values,
            "paletteSinks": sinks,
        }

    if op == "paletteSinkUndo":
        runner = _lazy("CommandRunner")()
        prefs = _lazy("Preferences")()
        ps = _lazy("palette_sinks")
        ps.configure(lambda: prefs.values, runner)
        msg = ps.run_undo(prefs.update)
        return {
            "ok": True,
            "message": msg,
            "preferences": prefs.values,
            "paletteSinks": ps.inspect_status(prefs.values),
        }

    if op == "palettePreset":
        runner = _lazy("CommandRunner")()
        prefs = _lazy("Preferences")(preload=False)
        ident = _lazy("validate_preference")("palettePreset", payload.get("id"))
        selected = next(p for p in _lazy("PALETTE_CATALOG") if p["id"] == ident)
        prefs.update({"palettePreset": ident, "paletteSource": "preset", "accent": selected["colors"]["accent"]})
        sinks = _sync_palette_sinks(runner, prefs)
        return {
            "ok": True,
            "message": selected["name"] + " palette applied; manual overrides preserved",
            "preferences": prefs.values,
            "paletteSinks": sinks,
        }

    if op == "paletteReset":
        runner = _lazy("CommandRunner")()
        prefs = _lazy("Preferences")(preload=False)
        prefs.update({"paletteSource": "dracula", "accent": _lazy("DRACULA_PROFILE")["accent"]})
        sinks = _sync_palette_sinks(runner, prefs)
        return {
            "ok": True,
            "message": "Dracula palette restored; element overrides preserved",
            "preferences": prefs.values,
            "paletteSinks": sinks,
        }

    if op in ("appearanceSave", "appearanceApply", "appearanceDelete"):
        import copy
        prefs = _lazy("Preferences")()
        profiles = copy.deepcopy(prefs.values["appearanceProfiles"])
        name = payload.get("name")
        if not isinstance(name, str):
            raise ValueError("Choose a profile name")
        found = next((p for p in profiles if p["name"].casefold() == name.strip().casefold()), None)
        app_keys = _lazy("APPEARANCE_KEYS")
        val_pref = _lazy("validate_preference")
        if op == "appearanceSave":
            if name.strip().casefold() == "dracula":
                raise ValueError("Dracula is the built-in profile; choose another name")
            profile = _lazy("appearance_profile")(
                {"name": name, **{k: prefs.values[k] for k in app_keys}},
                val_pref,
            )
            profiles = [p for p in profiles if p["name"].casefold() != profile["name"].casefold()] + [profile]
            changes = {"appearanceProfiles": val_pref("appearanceProfiles", profiles)}
        elif op == "appearanceApply" and found:
            changes = {k: found[k] for k in app_keys}
        elif op == "appearanceDelete" and found and found["name"].casefold() != "dracula":
            changes = {"appearanceProfiles": [p for p in profiles if p != found]}
        else:
            raise ValueError("Unknown profile, or the built-in Dracula profile cannot be deleted")
        prefs.update(changes)
        verb = {"appearanceSave": "saved", "appearanceApply": "applied", "appearanceDelete": "deleted"}[op]
        return {"ok": True, "message": "Appearance profile " + verb, "preferences": prefs.values}

    if op == "settingsExport":
        prefs = _lazy("Preferences")()
        msg = "Exported " + _lazy("export_document")(payload.get("path"), prefs.values, payload.get("kind"))
        return {"ok": True, "message": msg}

    if op == "settingsImport":
        prefs = _lazy("Preferences")(preload=False)
        values = _lazy("read_document")(payload.get("path"), _lazy("validate_preference"), _lazy("DEFAULT_PREFERENCES"))
        backup = prefs.update(values, backup=True)
        return {
            "ok": True,
            "message": "Imported settings. Previous settings: " + str(backup),
            "preferences": prefs.values,
        }

    if op == "gowallApply":
        import shutil
        import uuid
        source = _validate_gowall_preview(payload.get("path"))
        runner = _lazy("CommandRunner")()
        prefs = _lazy("Preferences")()
        wallpapers = _lazy("Wallpapers")(runner, prefs)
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
        msg = _follow_and_sync_wallpaper_palette(runner, prefs, msg, str(target))
        return {"ok": True, "message": msg, "preferences": prefs.values}

    if op == "gowallSetup":
        runner = _lazy("CommandRunner")()
        prefs = _lazy("Preferences")()
        utils = _lazy("ImageUtilities")(runner, None, _lazy("Launchpad")())
        msg = utils.setup(payload.get("path"), prefs.values["terminal"])
        return {"ok": True, "message": msg or "Gowall setup started"}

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


def open_image(runner, value: object) -> str:
    import shutil
    import tempfile
    from urllib.parse import unquote, urlsplit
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
        suffix = _lazy("image_type")(source.read(24))[1]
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


def _parse_op_args(argv: list[str]) -> tuple[str, str]:
    if any(tok in ("-h", "--help") for tok in argv):
        import argparse
        parser = argparse.ArgumentParser(description="Media one-shot operations")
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
