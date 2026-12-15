"""Shared unprivileged command execution and its public error type.

Callers: desktop_backend.py and domain helpers/action modules (see edges.txt fan-in).
Touches: whitelisted external CLIs (TOOLS), env PATH/LME_QS_BINARY/LC_ALL=C; no shell evaluation.
INVARIANT: command whitelist/argv execution boundaries prevent shell injection; timeouts/errors surface as CommandError.
REL: scripts/managed_command.py – supervised process patterns; scripts/command_output.py – output limits/redaction.
"""
from __future__ import annotations

from functools import lru_cache
import os
from pathlib import Path
import re
import signal
import sys
from threading import Event, Lock
import time
from command_output import DEFAULT_LIMIT, LIMITS, capture, text


def _lazy_mod(name: str):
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
    return _lazy_mod(name)


TOOLS = (
    "wl-mirror", "niri", "nmcli", "bluetoothctl", "wpctl", "brightnessctl",
    "busctl", "powerprofilesctl", "gio", "swaylock", "systemctl",
    "gowall", "awww", "awww-daemon", "pkexec", "nm-connection-editor", "blueman-manager", "pavucontrol", "rfkill", "wl-copy", "swayidle", "quickshell", "wlsunset", "pw-dump", "pw-play", "pw-metadata", "matugen", "wf-recorder", "ffprobe", "ffmpeg", "pactl", "slurp", "flameshot", "xdg-open", "fcitx5-remote", "serpantinum-audio", "kitty",
)
_TOOL_SET = frozenset(TOOLS)


@lru_cache(maxsize=64)
def _which_cached(name: str, search: str, qs_override: str = "") -> str | None:
    which = _lazy_mod("shutil").which
    if name == "quickshell":
        return (
            which(qs_override or "quickshell", path=search)
            or which("quickshell", path=search)
            or which("qs", path=search)
        )
    return which(name, path=search)


class CommandError(RuntimeError):
    """A missing command, timeout, or unsuccessful subprocess."""


class CommandRunner:
    def __init__(self) -> None:
        # Lazy per-tool resolution avoids 37+ PATH scans on every one-shot CLI startup.
        self.commands: dict[str, str | None] = {}
        self._missing_checked: dict[str, float] = {}
        self.closed = Event()
        self.pending: set[Event] = set()
        self.lock = Lock()

    def available(self, name: str) -> bool:
        if name not in _TOOL_SET:
            return False
        path = self.commands.get(name)
        if path and os.access(path, os.X_OK):
            return True
        now = time.monotonic()
        if path is None and name in self._missing_checked and now - self._missing_checked[name] < 60.0:
            return False
        search = os.pathsep.join([os.environ.get("PATH", ""), str(Path.home() / ".local/bin"), "/usr/local/bin", "/usr/bin", "/bin"])
        qs_override = os.environ.get("LME_QS_BINARY", "quickshell") if name == "quickshell" else ""
        # Bypass lru_cache if a previously-cached path disappeared or was negative-expired.
        if path is not None or name in self._missing_checked:
            _which_cached.cache_clear()
        found = _which_cached(name, search, qs_override)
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
        subprocess_mod = _lazy_mod("subprocess")
        output = subprocess_mod.DEVNULL if name == "wl-copy" else subprocess_mod.PIPE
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
                process = subprocess_mod.Popen(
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
        except _lazy_mod("subprocess").TimeoutExpired: pass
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
        subprocess_mod = _lazy_mod("subprocess")
        try:
            subprocess_mod.Popen(argv, stdin=subprocess_mod.DEVNULL, stdout=subprocess_mod.DEVNULL,
                                 stderr=subprocess_mod.DEVNULL, start_new_session=True)
        except OSError as exc:
            raise CommandError(f"Unable to launch {Path(argv[0]).name}: {exc.strerror}") from exc
