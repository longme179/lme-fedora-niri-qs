#!/usr/bin/env python3
"""One-shot startup restoration for saved wallpaper and confirmed display layout."""
# SPDX-License-Identifier: AGPL-3.0-or-later
from __future__ import annotations

import argparse
from pathlib import Path
import sys

from battery_saver import make_battery_saver
from command_runner import CommandError, CommandRunner
from display_control import DisplayControl
from display_layout import apply_layout, current_layout, validate_layout
from prefs_store import Preferences
from wallpaper import Wallpapers


def restore_displays(runner: CommandRunner, prefs: Preferences) -> int:
    ctrl = DisplayControl(runner)
    saver = make_battery_saver(runner, prefs.path.parent, ctrl)
    if saver.snapshot().get("active"):
        print("Displays: Battery saver is active; keeping current modes", file=sys.stderr)
        return 0
    try:
        with saver.guard():
            saved = prefs.values["displayLayout"]
            if not saved:
                return 0
            outputs = ctrl.outputs()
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


def restore_wallpaper(runner: CommandRunner, prefs: Preferences, path: str) -> int:
    try:
        Wallpapers(runner, prefs).apply(path, save=False, animate=False)
        return 0
    except (CommandError, ValueError, OSError) as error:
        print(f"Wallpaper: {error}", file=sys.stderr)
        return 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Restore saved wallpaper and display layout")
    parser.add_argument("--restore-wallpaper", metavar="FILE", help="Restore with awww, without changing saved preferences")
    parser.add_argument("--no-wallpaper", action="store_true", help="Skip restoring the saved wallpaper")
    parser.add_argument("--restore-displays", action="store_true", help="Apply the saved display layout and exit")
    parser.add_argument("--restore-session", action="store_true", help="Restore saved wallpaper and confirmed display layout")
    args = parser.parse_args(argv)

    runner = CommandRunner()
    prefs = Preferences()

    if args.restore_session:
        if not args.no_wallpaper:
            wp = args.restore_wallpaper or prefs.values.get("wallpaper", "")
            if isinstance(wp, str) and wp and "\n" not in wp and "\0" not in wp:
                if not Path(wp).is_file():
                    print(f"Warning: saved wallpaper is unavailable: {wp}", file=sys.stderr)
                elif restore_wallpaper(runner, prefs, wp) != 0:
                    print("Warning: wallpaper restoration failed; starting the shell anyway.", file=sys.stderr)
        if restore_displays(runner, prefs) != 0:
            print("Warning: confirmed display restoration failed; starting the shell anyway.", file=sys.stderr)
        return 0

    if args.restore_displays:
        return restore_displays(runner, prefs)
    if args.restore_wallpaper:
        return restore_wallpaper(runner, prefs, args.restore_wallpaper)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
