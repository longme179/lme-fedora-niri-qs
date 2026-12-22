#!/usr/bin/env python3
"""niri output previews with an independent, crash-resistant revert timer.

Callers: scripts/platform_ops.py display preview/confirm actions; scripts/session_restore.py.
Touches: `niri msg --json outputs`/layout application via display_layout.py; XDG runtime/state preview journal.
INVARIANT: preview state is scoped to NIRI_SOCKET/session; revert/confirm decisions must not apply stale sessions.
"""
from __future__ import annotations

import fcntl
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time
import uuid

from storage import read_json, write_json, locked
from display_layout import validate_layout, current_layout, apply_layout


def normalized_outputs(raw):
    if not isinstance(raw, dict):
        raise ValueError("Invalid niri outputs response")
    outputs = []
    for name, output in raw.items():
        if not isinstance(output, dict) or not isinstance(name, str): continue
        raw_modes = output.get("modes") or []
        modes = []
        index = output.get("current_mode")
        current = None
        for i, m in enumerate(raw_modes):
            if not (isinstance(m, dict) and all(type(m.get(k)) is int and m[k] > 0 for k in ("width", "height", "refresh_rate"))):
                continue
            entry = {
                "width": m["width"], "height": m["height"], "refresh": m["refresh_rate"],
                "label": f'{m["width"]} × {m["height"]} · {m["refresh_rate"] / 1000:g} Hz',
            }
            modes.append(entry)
            if type(index) is int and i == index:
                current = entry
        logical = output.get("logical") or {}
        outputs.append({"name": name, "description": " ".join(str(output.get(k) or "") for k in ("make", "model")).strip(),
                        "modes": modes, "current": current, "enabled": current is not None,
                        "scale": logical.get("scale", 1), "x": logical.get("x", 0), "y": logical.get("y", 0),
                        "width": logical.get("width", 0), "height": logical.get("height", 0)})
    return sorted(outputs, key=lambda item: item["name"])


class DisplayControl:
    def __init__(self, runner, directory=None):
        self.runner = runner
        self.directory = directory or Path(os.environ.get("XDG_RUNTIME_DIR", os.environ.get("XDG_STATE_HOME", str(Path.home() / ".local/state")))) / "lme-shell"
        self.path = self.directory / "display-preview.json"

    def outputs(self):
        try: return normalized_outputs(json.loads(self.runner.run("niri", "msg", "--json", "outputs")))
        except (RuntimeError, OSError, ValueError): return []

    def snapshot(self):
        state = read_json(self.path, {})
        # A previous compositor session cannot be confirmed or applied here.
        if state.get("socket") != os.environ.get("NIRI_SOCKET", ""): state = {}
        return {"outputs": self.outputs(), "preview": {k: state[k] for k in ("token", "status", "deadline", "error") if k in state}}

    def start(self, layout):
        state = read_json(self.path, {})
        if state.get("status") in {"applying", "pending", "reverting"} and time.time() < state.get("deadline", 0) + 5:
            raise ValueError("Confirm or revert the current preview first")
        outputs = self.outputs()
        layout = validate_layout(layout, outputs)
        original = current_layout(outputs)
        if not original: raise ValueError("No active niri displays")
        token = uuid.uuid4().hex
        self.directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        payload = {"token": token, "original": original, "layout": layout, "socket": os.environ.get("NIRI_SOCKET", "")}
        process = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "--watch", str(self.path)],
                                   stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        try: process.communicate(json.dumps(payload).encode(), timeout=3)
        except subprocess.TimeoutExpired as exc:
            process.kill(); process.communicate()
            raise ValueError("The display preview worker did not start") from exc
        deadline = time.monotonic() + 2
        while time.monotonic() < deadline:
            state = read_json(self.path, {})
            if state.get("token") == token: return
            time.sleep(.01)
        raise ValueError("Another display preview is running, or the preview worker could not start")

    def decide(self, token, keep):
        with locked(self.path.with_suffix(".lock")):
            state = read_json(self.path, {})
            deadline = state.get("deadline")
            if (not isinstance(token, str) or state.get("token") != token or state.get("status") != "pending"
                    or state.get("socket") != os.environ.get("NIRI_SOCKET", "")
                    or not isinstance(deadline, (int, float)) or time.time() >= deadline):
                raise ValueError("This display preview has expired")
            state["status"] = "confirmed" if keep else "reverting"
            write_json(self.path, state)
            return state["layout"]


def watch(path, payload, run, duration=20):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with open(path.with_suffix(".owner"), "a") as owner:
        try: fcntl.flock(owner, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError: return
        state = {**payload, "status": "applying", "deadline": time.time() + duration, "error": ""}
        validate_layout(state["original"]); validate_layout(state["layout"])
        write_json(path, state)
        confirmed = False
        try:
            apply_layout(state["layout"], run)
            with locked(path.with_suffix(".lock")):
                state.update(status="pending", deadline=time.time() + duration)
                write_json(path, state)
            # NTP/manual clock changes must not extend the safety timeout.
            revert_at = time.monotonic() + duration
            while time.monotonic() < revert_at:
                with locked(path.with_suffix(".lock")):
                    latest = read_json(path, {})
                    if latest.get("status") == "confirmed": confirmed = True; break
                    if latest.get("status") == "reverting": break
                time.sleep(.15)
        except (RuntimeError, OSError, ValueError) as exc:
            state["error"] = str(exc)[:400]
        finally:
            if not confirmed:
                errors = apply_layout(state["original"], run, best_effort=True)
                state.update(status="reverted" if not errors else "error", error=state["error"] or "; ".join(errors)[:400])
                write_json(path, state)


def main():
    if len(sys.argv) != 3 or sys.argv[1] != "--watch": return 2
    payload = json.loads(sys.stdin.buffer.read(65536))
    # Detach the wait from the initiating Settings/backend process.
    if os.fork(): return 0
    from command_runner import CommandRunner
    signal.signal(signal.SIGTERM, lambda *_: (_ for _ in ()).throw(RuntimeError("Display preview interrupted")))
    watch(Path(sys.argv[2]), payload, CommandRunner().run)
    return 0


if __name__ == "__main__": raise SystemExit(main())
