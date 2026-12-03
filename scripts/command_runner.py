"""Shared unprivileged command execution and its public error type.

Callers: desktop_backend.py and domain helpers/action modules (see edges.txt fan-in).
Touches: whitelisted external CLIs (TOOLS), env PATH/LME_QS_BINARY/LC_ALL=C; no shell evaluation.
INVARIANT: command whitelist/argv execution boundaries prevent shell injection; timeouts/errors surface as CommandError.
REL: scripts/managed_command.py – supervised process patterns; scripts/command_output.py – output limits/redaction.
"""
from __future__ import annotations

import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
from threading import Event, Lock
import time
from command_output import DEFAULT_LIMIT, LIMITS, capture, text


TOOLS = (
    "wl-mirror", "niri", "nmcli", "bluetoothctl", "wpctl", "brightnessctl",
    "busctl", "powerprofilesctl", "gio", "swaylock", "systemctl",
    "gowall", "awww", "awww-daemon", "pkexec", "nm-connection-editor", "blueman-manager", "pavucontrol", "rfkill", "wl-copy", "swayidle", "quickshell", "wlsunset", "pw-dump", "pw-play", "pw-metadata", "matugen", "wf-recorder", "ffprobe", "ffmpeg", "pactl", "slurp", "flameshot", "xdg-open", "fcitx5-remote", "serpantinum-audio", "kitty",
)


class CommandError(RuntimeError):
    """A missing command, timeout, or unsuccessful subprocess."""


class CommandRunner:
    def __init__(self) -> None:
        # Existing commands stay cached; missing or removed tools are rechecked on demand (with 60 s negative TTL).
        self.commands = {name: shutil.which(name) for name in TOOLS}
        self.commands['quickshell'] = shutil.which(os.environ.get('LME_QS_BINARY', 'quickshell')) or self.commands['quickshell'] or shutil.which('qs')
        now = time.monotonic()
        self._missing_checked = {name: now for name, path in self.commands.items() if not path}
        self.closed = Event()
        self.pending: set[Event] = set()
        self.lock = Lock()

    def available(self, name: str) -> bool:
        if name not in self.commands: return False
        path = self.commands[name]
        if path and os.access(path, os.X_OK):
            return True
        now = time.monotonic()
        if not path and now - self._missing_checked.get(name, 0.0) < 60.0:
            return False
        search = os.pathsep.join([os.environ.get("PATH", ""), str(Path.home()/".local/bin"), "/usr/local/bin", "/usr/bin", "/bin"])
        found = shutil.which(name, path=search)
        if name == 'quickshell':
            found = shutil.which(os.environ.get('LME_QS_BINARY','quickshell'),path=search) or found or shutil.which('qs',path=search)
        self.commands[name] = found
        if found:
            self._missing_checked.pop(name, None)
        else:
            self._missing_checked[name] = now
        return bool(found)

    def executable(self, name: str) -> str:
        if not self.available(name):
            raise CommandError(f"Required command is unavailable: {name}")
        return self.commands[name]

    def run(self, name: str, *args: str, timeout: float = 3.0, input: str | None = None, observe=None, max_output=None) -> str:
        limit = LIMITS.get(name, DEFAULT_LIMIT) if max_output is None else max_output
        if type(limit) is not int or limit <= 0: raise ValueError('Output limit must be a positive integer')
        argv = [self.executable(name), *map(str, args)]
        if name == 'gowall':
            argv = [sys.executable, str(Path(__file__).with_name('managed_command.py')), '--parent', str(os.getpid()), '--', *argv]
        # wl-copy's clipboard owner keeps inherited pipes open after its parent exits.
        output = subprocess.DEVNULL if name == "wl-copy" else subprocess.PIPE
        done = Event()
        process = None
        input_stream = None
        try:
            if input is not None:
                # Keep retries independent of pipe capacity, without staging passwords on disk.
                input_stream = os.fdopen(os.memfd_create("lme-command-input", os.MFD_CLOEXEC), "w+b")
                input_stream.write(input.encode("utf-8"))
                input_stream.seek(0)
            with self.lock:
                if self.closed.is_set(): raise CommandError(f"{name} canceled: backend is closing")
                process = subprocess.Popen(
                    argv, stdin=input_stream,
                    stdout=output, stderr=output, text=True, encoding="utf-8", errors="replace",
                    env={**os.environ, "LC_ALL": "C"}, start_new_session=True,
                )
                self.pending.add(done)
            deadline = time.monotonic() + timeout
            def check():
                if self.closed.is_set():
                    raise CommandError(f"{name} canceled: backend is closing")
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise CommandError(f"{name} timed out")
                return min(.1, remaining)
            stdout, stderr, overflow = capture(process, check, limit, observe)
            if overflow: raise CommandError(f'{name} output exceeds {limit} bytes')
            stdout, stderr = text(stdout), text(stderr)
        except OSError as exc:
            raise CommandError(f"Unable to run {name}: {exc.strerror}") from exc
        finally:
            try:
                if process is not None and process.returncode is None: self.stop(process)
            finally:
                if input_stream: input_stream.close()
                with self.lock: self.pending.discard(done)
                done.set()
        if process.returncode:
            detail = (stderr or "").strip() or (stdout or "").strip()
            detail = re.sub(r'\x1b\[[0-?]*[ -/]*[@-~]', '', detail).strip()
            if input and input.strip(): detail = detail.replace(input.strip(), "[redacted]")
            detail = detail[:350]
            raise CommandError(f"{name} failed ({process.returncode})" + (f": {detail}" if detail else ""))
        return (stdout or "").strip()

    @staticmethod
    def stop(process):
        # The communicating thread alone signals/reaps, keeping the group ID reserved until kill.
        if process.returncode is None:
            try: os.killpg(process.pid, signal.SIGTERM)
            except ProcessLookupError: pass
            time.sleep(.1)
            try: os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError: pass
        try: process.wait(timeout=.5)
        except subprocess.TimeoutExpired: pass
        finally:
            for stream in (process.stdin, process.stdout, process.stderr):
                if stream: stream.close()

    def close(self):
        with self.lock:
            self.closed.set()
            pending = tuple(self.pending)
        deadline = time.monotonic() + 2
        for done in pending: done.wait(max(0, deadline-time.monotonic()))

    def spawn(self, argv: list[str]) -> None:
        try:
            subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, start_new_session=True)
        except OSError as exc:
            raise CommandError(f"Unable to launch {Path(argv[0]).name}: {exc.strerror}") from exc
