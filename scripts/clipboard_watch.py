#!/usr/bin/env python3
"""Single-instance clipboard watcher supervisor with persistent SQLite ingest.

Flocks the per-kind capture lock, arms PR_SET_PDEATHSIG against the shell pid, and
keeps one persistent clipboard.History SQLite connection open while streaming
wl-paste --watch payloads over a private FIFO (zero Python spawn per copy).
Both this supervisor and its wl-paste child arm PR_SET_PDEATHSIG(SIGTERM) so
neither can orphan if the shell crashes or is SIGKILLed.
"""
# SPDX-License-Identifier: AGPL-3.0-or-later
# REL: qml/services/ClipboardState.qml (the native watchers); scripts/clipboard.py (the
# History SQLite store + preferences); scripts/idle_control.py (the prctl pattern).
from __future__ import annotations

import ctypes
import errno
import fcntl
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import threading

PR_SET_PDEATHSIG = 1
_SH_BRIDGE = 'test "${CLIPBOARD_STATE:-data}" = data || exit 0; exec cat > "$1"'


def _arm_pdeathsig(expected_ppid: int) -> bool:
    libc = ctypes.CDLL(None, use_errno=True)
    libc.prctl.argtypes = [ctypes.c_int, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_ulong]
    if libc.prctl(PR_SET_PDEATHSIG, signal.SIGTERM, 0, 0, 0):
        return False
    return os.getppid() == expected_ppid


def _parse_args(argv: list[str]) -> tuple[int, str, Path | None]:
    if any(tok in ("-h", "--help") for tok in argv):
        import argparse
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("--parent", type=int, required=True, help="The shell pid to die with")
        parser.add_argument("--kind", choices=["text", "image"], required=True)
        parser.add_argument("--directory", type=Path, default=None)
        args = parser.parse_args(argv)
        return args.parent, args.kind, args.directory
    parent = None
    kind = None
    directory = None
    i = 0
    while i < len(argv):
        tok = argv[i]
        if tok == "--parent" and i + 1 < len(argv):
            parent = int(argv[i + 1]); i += 2
        elif tok == "--kind" and i + 1 < len(argv):
            kind = argv[i + 1]; i += 2
        elif tok == "--directory" and i + 1 < len(argv):
            directory = Path(argv[i + 1]); i += 2
        else:
            raise ValueError(f"Unknown argument: {tok}")
    if parent is None or kind not in ("text", "image"):
        raise ValueError("Missing required --parent/--kind arguments")
    return parent, kind, directory


def _unblock_fifo(fifo_path: Path) -> None:
    try:
        fd = os.open(fifo_path, os.O_WRONLY | os.O_NONBLOCK)
        os.close(fd)
    except OSError:
        pass


def _read_bounded(fd: int, limit: int) -> bytes:
    chunks: list[bytes] = []
    total = 0
    oversized = False
    while True:
        chunk = os.read(fd, 65536)
        if not chunk:
            break
        if not oversized:
            if total + len(chunk) > limit:
                oversized = True
                chunks.clear()
            else:
                chunks.append(chunk)
                total += len(chunk)
    return b"" if oversized else b"".join(chunks)


def _settings_path() -> Path:
    return Path(os.environ.get("XDG_CONFIG_HOME", str(Path.home() / ".config"))) / "lme-shell/settings.json"


def _load_prefs_if_changed(last_stamp, last_cfg, load_fn):
    path = _settings_path()
    try:
        st = path.stat()
        stamp = (st.st_mtime_ns, st.st_size)
    except OSError:
        stamp = None
    if stamp != last_stamp or last_cfg is None:
        return stamp, load_fn()
    return last_stamp, last_cfg


def main(argv: list[str] | None = None) -> int:
    os.umask(0o077)
    try:
        parent_pid, kind, raw_dir = _parse_args(sys.argv[1:] if argv is None else list(argv))
    except ValueError as exc:
        print(str(exc), flush=True)
        return 2

    from clipboard import History, MAX_IMAGE, MAX_TEXT, history_directory, preferences

    directory = (raw_dir or history_directory()).resolve()
    paste = shutil.which("wl-paste")
    if not paste or not shutil.which("wl-copy"):
        print("Install wl-clipboard to capture and copy clipboard items.", flush=True)
        return 1
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)

    # Hold the per-kind capture lock for the watcher's entire lifetime (rejects duplicate instances).
    lock_fd = os.open(directory / f"capture-{kind}.lock", os.O_WRONLY | os.O_CREAT, 0o600)
    try:
        fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        os.close(lock_fd)
        print("Another shell instance owns clipboard capture.", flush=True)
        return 1

    if not _arm_pdeathsig(parent_pid):
        os.close(lock_fd)
        if os.getppid() != parent_pid:
            return 0
        print("Cannot supervise clipboard capture.", flush=True)
        return 1

    fifo_path = directory / f".ingest-{kind}-{os.getpid()}.fifo"
    try:
        fifo_path.unlink(missing_ok=True)
        os.mkfifo(fifo_path, 0o600)
    except OSError:
        os.close(lock_fd)
        print("Cannot initialize clipboard ingest pipe.", flush=True)
        return 1

    stop = threading.Event()
    my_pid = os.getpid()

    def _on_signal(_signum, _frame):
        stop.set()
        _unblock_fifo(fifo_path)

    signal.signal(signal.SIGTERM, _on_signal)
    signal.signal(signal.SIGINT, _on_signal)

    def _child_preexec():
        if not _arm_pdeathsig(my_pid):
            os._exit(0)

    prefs_stamp, cfg = _load_prefs_if_changed(None, None, preferences)
    history = History(directory, cfg["clipboardLimit"])
    max_bytes = MAX_TEXT if kind == "text" else MAX_IMAGE
    wl_proc = None

    try:
        wl_proc = subprocess.Popen(
            [paste, "--no-newline", "--type", kind, "--watch", "/bin/sh", "-c", _SH_BRIDGE, "_", str(fifo_path)],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            preexec_fn=_child_preexec,
        )

        def _watch_child():
            assert wl_proc is not None
            if wl_proc.stdout is not None:
                for line in wl_proc.stdout:
                    text = line.strip()
                    if text:
                        print(text, flush=True)
            wl_proc.wait()
            stop.set()
            _unblock_fifo(fifo_path)

        monitor = threading.Thread(target=_watch_child, daemon=True)
        monitor.start()

        while not stop.is_set():
            try:
                read_fd = os.open(fifo_path, os.O_RDONLY)
            except OSError as exc:
                if exc.errno == errno.EINTR:
                    continue
                break
            try:
                if stop.is_set():
                    break
                data = _read_bounded(read_fd, max_bytes)
            finally:
                os.close(read_fd)

            if not data or stop.is_set():
                continue
            prefs_stamp, cfg = _load_prefs_if_changed(prefs_stamp, cfg, preferences)
            if not cfg["clipboardEnabled"] or (kind == "image" and not cfg["clipboardImages"]):
                continue
            if history.limit != cfg["clipboardLimit"]:
                history.limit = cfg["clipboardLimit"]
            try:
                ident = history.store(kind, data)
                if ident:
                    if kind == "image":
                        history._reclaim_if_needed()
                    print(json.dumps({"revision": history.revision}), flush=True)
            except ValueError:
                pass
        return wl_proc.returncode if (wl_proc is not None and wl_proc.returncode is not None) else 0
    finally:
        stop.set()
        if wl_proc is not None and wl_proc.poll() is None:
            try:
                wl_proc.terminate()
                wl_proc.wait(timeout=2)
            except (OSError, subprocess.TimeoutExpired):
                try:
                    wl_proc.kill()
                    wl_proc.wait(timeout=1)
                except (OSError, subprocess.TimeoutExpired):
                    pass
        try:
            history.db.close()
        except Exception:
            pass
        fifo_path.unlink(missing_ok=True)
        os.close(lock_fd)


if __name__ == "__main__":
    raise SystemExit(main())
