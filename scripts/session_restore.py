#!/usr/bin/env python3
"""Standalone one-shot session restoration host for wallpaper and confirmed display layouts.

Extracted from desktop_backend.py so scripts/start.sh restores wallpaper and
confirmed display modes without importing desktop_backend or starting the
long-lived backend.
"""
# SPDX-License-Identifier: AGPL-3.0-or-later
from __future__ import annotations

import argparse
from pathlib import Path
import sys

from battery_saver import BatterySaver
from command_runner import CommandError, CommandRunner
from display_control import DisplayControl, apply_layout, current_layout, validate_layout
from prefs_store import Preferences
from wallpaper import Wallpapers


def _build_services(prefs_path: Path | None = None):
    runner = CommandRunner()
    prefs = Preferences(prefs_path)
    wallpapers = Wallpapers(runner, prefs)
    displays = DisplayControl(runner)
    battery_saver = BatterySaver(
        runner,
        prefs.path.parent / "battery-saver.json",
        outputs=displays.outputs,
        read_brightness=lambda: None,
        set_brightness=lambda _value: None,
        read_profile=lambda: None,
        profiles=lambda: [],
        set_profile=lambda _profile: None,
    )
    return runner, prefs, wallpapers, displays, battery_saver


def restore_displays(runner, prefs: Preferences, displays: DisplayControl, battery_saver: BatterySaver) -> int:
    """Restore confirmed modes on currently attached displays unless battery saver is active."""
    if battery_saver.snapshot()["active"]:
        print("Displays: Battery saver is active; keeping current modes", file=sys.stderr)
        return 0
    try:
        with battery_saver.guard():
            saved = prefs.values["displayLayout"]
            if not saved:
                return 0
            outputs = displays.outputs()
            original = current_layout(outputs)
            compatible = []
            for item in saved:
                try:
                    compatible.extend(validate_layout([item], outputs))
                except ValueError:
                    continue
            if not compatible:
                return 0
            try:
                apply_layout(compatible, runner.run)
            except (CommandError, ValueError, OSError):
                if original:
                    apply_layout(original, runner.run, best_effort=True)
                raise
    except (CommandError, ValueError, OSError) as error:
        print("Displays: " + str(error), file=sys.stderr)
        return 1
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--restore-wallpaper", metavar="FILE", help="Restore with awww, without changing saved preferences")
    parser.add_argument("--restore-displays", action="store_true", help="Restore confirmed modes on currently attached displays")
    parser.add_argument(
        "--restore-session",
        action="store_true",
        help="Restore saved wallpaper (unless --no-wallpaper) and confirmed display layout in one invocation",
    )
    parser.add_argument("--no-wallpaper", action="store_true", help="Skip wallpaper restoration during --restore-session")
    parser.add_argument("--path", type=Path, default=None, help="Optional preferences file path")
    args = parser.parse_args(argv)

    if not (args.restore_session or args.restore_displays or args.restore_wallpaper):
        parser.error("Specify --restore-session, --restore-displays, or --restore-wallpaper")

    runner, prefs, wallpapers, displays, battery_saver = _build_services(args.path)

    if args.restore_session:
        if not args.no_wallpaper:
            wp = args.restore_wallpaper or prefs.values.get("wallpaper", "")
            if isinstance(wp, str) and wp and "\n" not in wp and "\0" not in wp:
                if not Path(wp).is_file():
                    print(f"Warning: saved wallpaper is unavailable: {wp}", file=sys.stderr)
                else:
                    try:
                        wallpapers.apply(wp, "", save=False, animate=False)
                    except (CommandError, ValueError, OSError) as error:
                        print(f"Wallpaper: {error}", file=sys.stderr)
                        print("Warning: wallpaper restoration failed; starting the shell anyway.", file=sys.stderr)
        if restore_displays(runner, prefs, displays, battery_saver) != 0:
            print("Warning: confirmed display restoration failed; starting the shell anyway.", file=sys.stderr)
        return 0

    if args.restore_displays:
        return restore_displays(runner, prefs, displays, battery_saver)

    try:
        wallpapers.apply(args.restore_wallpaper, "", save=False, animate=False)
        return 0
    except (CommandError, ValueError, OSError) as error:
        print(f"Wallpaper: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
