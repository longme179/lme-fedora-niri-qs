#!/usr/bin/env python3
"""Standalone one-shot CLI for local content, notes, notifications, and launcher actions."""
# SPDX-License-Identifier: AGPL-3.0-or-later
from __future__ import annotations

import math
import os
from pathlib import Path


def _lazy(name: str):
    if name in globals():
        return globals()[name]
    if name == "shutil":
        import shutil as sym
    elif name == "subprocess":
        import subprocess as sym
    else:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    globals()[name] = sym
    return sym


def __getattr__(name: str):
    return _lazy(name)


def valid_notifications(value: object) -> list[dict]:
    if not isinstance(value, list):
        return []
    result = []
    for item in value[:200]:
        if not isinstance(item, dict) or item.get("transient"):
            continue
        if (
            not all(isinstance(item.get(k), str) for k in ("id", "appName", "summary", "body"))
            or type(item.get("timestamp")) not in (int, float)
            or not math.isfinite(item["timestamp"])
            or type(item.get("urgency")) is not int
        ):
            continue
        image_path = item.get("imagePath")
        valid_image = (
            image_path
            if isinstance(image_path, str)
            and len(image_path) <= 4096
            and image_path.startswith(("/", "file://"))
            and not any(ord(c) < 32 for c in image_path)
            else ""
        )
        result.append(
            {
                "id": item["id"][:128],
                "appName": item["appName"][:256],
                "summary": item["summary"][:512],
                "body": item["body"][:4096],
                "appIcon": str(item.get("appIcon") or "")[:512],
                "imagePath": valid_image,
                "timestamp": item["timestamp"],
                "urgency": max(0, min(2, item["urgency"])),
                "actions": [],
                "active": False,
                "popup": False,
                "transient": False,
            }
        )
    return result


def _prepare_notes() -> str:
    path = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "lme-shell/notes.txt"
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise ValueError("Notes path must be a regular file")
    descriptor = os.open(path, os.O_CREAT | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
    os.close(descriptor)
    path.chmod(0o600)
    return "Notes storage ready"


def _notification_history_path() -> Path:
    config = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    return config / "lme-shell/notification-history.json"


def calculate(query: object) -> str:
    from desktop_features import calculate as _calculate
    return _calculate(query)


def dispatch(op: str, payload: dict) -> dict:
    if op == "calculate":
        query = payload.get("query")
        result = calculate(query)
        return {"ok": True, "message": result, "query": query}

    if op == "copyText":
        from command_runner import CommandRunner
        from content_types import MAX_TEXT
        text = payload.get("text")
        if not isinstance(text, str) or len(text.encode()) > MAX_TEXT:
            raise ValueError("Invalid copy text")
        CommandRunner().run("wl-copy", "--type", "text/plain;charset=utf-8", input=text)
        return {"ok": True, "message": "Copied"}

    if op == "notesInit":
        return {"ok": True, "message": _prepare_notes()}

    if op == "notificationSave":
        import storage
        entries = payload.get("entries")
        if not isinstance(entries, list):
            raise ValueError("Invalid notification history")
        history = valid_notifications(entries)
        storage.write_json(_notification_history_path(), history)
        return {"ok": True, "message": ""}

    if op == "notificationLoad":
        import storage
        raw = storage.read_json(_notification_history_path(), [])
        return {"ok": True, "notificationHistory": valid_notifications(raw)}

    if op == "launchpadRun":
        from launchpad import Launchpad
        from prefs_store import Preferences
        prefs = Preferences()
        if not prefs.values["launchpadEnabled"]:
            raise ValueError("Launchpad is disabled")
        lp = Launchpad()
        key = payload.get("id")
        msg = lp.run(key, prefs.values["launchpadEntries"], prefs.values["terminal"], payload.get("mode"))
        raw_job = lp.jobs.get(key, {})
        process = raw_job.get("process")
        job = {k: v for k, v in raw_job.items() if k != "process"}
        job["running"] = False
        job["pid"] = process.pid if process is not None else None
        job["startedAt"] = job.get("started")
        return {"ok": True, "message": msg, "job": job}

    if op == "launch":
        entry_id = payload.get("id")
        if (
            not isinstance(entry_id, str)
            or not entry_id.strip()
            or entry_id.startswith("-")
            or entry_id.strip().startswith("-")
            or len(entry_id) > 256
            or "/" in entry_id
            or any(ord(c) < 32 for c in entry_id)
        ):
            raise ValueError("Invalid desktop entry ID")
        shutil_mod = _lazy("shutil")
        subprocess_mod = _lazy("subprocess")
        gtk_launch = shutil_mod.which("gtk-launch")
        gio = shutil_mod.which("gio")
        if gtk_launch:
            argv = [gtk_launch, entry_id]
        elif gio:
            argv = [gio, "launch", entry_id]
        else:
            raise ValueError("No desktop launcher (gtk-launch or gio) is available")
        subprocess_mod.Popen(
            argv,
            start_new_session=True,
            stdin=subprocess_mod.DEVNULL,
            stdout=subprocess_mod.DEVNULL,
            stderr=subprocess_mod.DEVNULL,
            close_fds=True,
        )
        return {"ok": True, "message": f"Launched {entry_id}"}

    if op == "notifyTest":
        shutil_mod = _lazy("shutil")
        subprocess_mod = _lazy("subprocess")
        notify_send = shutil_mod.which("notify-send")
        if not notify_send:
            raise ValueError("Required command is unavailable: notify-send")
        subprocess_mod.Popen(
            [notify_send, "-a", "LME Shell", "LME Shell", "Test notification"],
            start_new_session=True,
            stdin=subprocess_mod.DEVNULL,
            stdout=subprocess_mod.DEVNULL,
            stderr=subprocess_mod.DEVNULL,
            close_fds=True,
        )
        return {"ok": True, "message": "Test notification sent"}

    if op == "launcherHistoryClear":
        from launcher_history import LauncherHistory
        LauncherHistory().clear()
        return {"ok": True, "message": "Launcher usage history cleared"}

    raise ValueError(f"Unsupported operation: {op}")


def main(argv: list[str] | None = None) -> int:
    from storage import run_op_cli
    return run_op_cli(dispatch, "Local one-shot operations", argv)


if __name__ == "__main__":
    raise SystemExit(main())
