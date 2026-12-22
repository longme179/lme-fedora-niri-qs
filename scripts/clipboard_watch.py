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
import queue
import select
import shutil
import signal
import sqlite3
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
        parser.add_argument("--kind", choices=["text", "image", "both"], required=True)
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
    if parent is None or kind not in ("text", "image", "both"):
        raise ValueError("Missing required --parent/--kind arguments")
    return parent, kind, directory


def _read_bounded(fd: int, limit: int, wake_r: int, stop: threading.Event) -> bytes:
    chunks: list[bytes] = []
    total = 0
    oversized = False
    while True:
        if stop.is_set():
            return b""
        try:
            readable, _, _ = select.select([fd, wake_r], [], [])
        except InterruptedError:
            continue
        if stop.is_set() or wake_r in readable:
            return b""
        try:
            chunk = os.read(fd, 65536)
        except (BlockingIOError, InterruptedError):
            continue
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

    kinds = ("text", "image") if kind == "both" else (kind,)
    # Hold each per-kind capture lock for the watcher's entire lifetime (rejects duplicate instances).
    lock_fds: list[int] = []
    for k in kinds:
        fd = os.open(directory / f"capture-{k}.lock", os.O_WRONLY | os.O_CREAT, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            os.close(fd)
            for prev in lock_fds:
                os.close(prev)
            print("Another shell instance owns clipboard capture.", flush=True)
            return 1
        lock_fds.append(fd)

    if not _arm_pdeathsig(parent_pid):
        for fd in lock_fds:
            os.close(fd)
        if os.getppid() != parent_pid:
            return 0
        print("Cannot supervise clipboard capture.", flush=True)
        return 1

    my_pid = os.getpid()
    fifo_paths = {k: directory / f".ingest-{k}-{my_pid}.fifo" for k in kinds}
    stop = threading.Event()
    ingest_q: queue.Queue[tuple[str, bytes] | None] = queue.Queue(maxsize=64)
    wake_r = -1
    wake_w = -1
    history = None
    wl_procs: list[subprocess.Popen[str]] = []
    reader_threads: list[threading.Thread] = []

    def _request_stop() -> None:
        if stop.is_set():
            return
        stop.set()
        if wake_w >= 0:
            try:
                os.write(wake_w, b"\x01")
            except OSError:
                pass
        try:
            ingest_q.put_nowait(None)
        except queue.Full:
            pass

    def _on_signal(_signum, _frame):
        _request_stop()

    def _child_preexec():
        if not _arm_pdeathsig(my_pid):
            os._exit(0)

    try:
        try:
            for fifo_path in fifo_paths.values():
                fifo_path.unlink(missing_ok=True)
                os.mkfifo(fifo_path, 0o600)
        except OSError:
            print("Cannot initialize clipboard ingest pipe.", flush=True)
            return 1

        wake_r, wake_w = os.pipe()
        os.set_blocking(wake_r, False)
        os.set_blocking(wake_w, False)

        signal.signal(signal.SIGTERM, _on_signal)
        signal.signal(signal.SIGINT, _on_signal)

        prefs_stamp, cfg = _load_prefs_if_changed(None, None, preferences)
        history = History(directory, cfg["clipboardLimit"])

        def _watch_child(proc: subprocess.Popen[str]) -> None:
            if proc.stdout is not None:
                for line in proc.stdout:
                    text = line.strip()
                    if text:
                        print(text, flush=True)
            proc.wait()
            _request_stop()

        def _read_fifo_loop(item_kind: str, fifo_path: Path, max_bytes: int) -> None:
            while not stop.is_set():
                try:
                    read_fd = os.open(fifo_path, os.O_RDONLY | os.O_NONBLOCK)
                except OSError as exc:
                    if exc.errno == errno.EINTR:
                        continue
                    break
                try:
                    if stop.is_set():
                        break
                    data = _read_bounded(read_fd, max_bytes, wake_r, stop)
                finally:
                    os.close(read_fd)
                if not data or stop.is_set():
                    continue
                while not stop.is_set():
                    try:
                        ingest_q.put((item_kind, data), timeout=0.1)
                        break
                    except queue.Full:
                        continue

        for k in kinds:
            proc = subprocess.Popen(
                [paste, "--no-newline", "--type", k, "--watch", "/bin/sh", "-c", _SH_BRIDGE, "_", str(fifo_paths[k])],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                start_new_session=True,
                preexec_fn=_child_preexec,
            )
            wl_procs.append(proc)
            threading.Thread(target=_watch_child, args=(proc,), daemon=True).start()
            limit = MAX_TEXT if k == "text" else MAX_IMAGE
            reader = threading.Thread(target=_read_fifo_loop, args=(k, fifo_paths[k], limit), daemon=True)
            reader.start()
            reader_threads.append(reader)

        while not stop.is_set():
            item = ingest_q.get()
            if item is None or stop.is_set():
                break
            item_kind, data = item
            prefs_stamp, cfg = _load_prefs_if_changed(prefs_stamp, cfg, preferences)
            if not cfg["clipboardEnabled"] or (item_kind == "image" and not cfg["clipboardImages"]):
                continue
            if history.limit != cfg["clipboardLimit"]:
                history.limit = cfg["clipboardLimit"]
            try:
                ident = history.store(item_kind, data)
                if ident:
                    if item_kind == "image":
                        history._reclaim_if_needed()
                    print(json.dumps({"revision": history.revision}), flush=True)
            except ValueError:
                pass
            except (sqlite3.Error, OSError) as exc:
                print(f"clipboard_watch: {exc}", file=sys.stderr, flush=True)
        for proc in wl_procs:
            if proc.returncode is not None and proc.returncode != 0:
                return proc.returncode
        return 0
    finally:
        _request_stop()
        for proc in wl_procs:
            if proc.poll() is None:
                try:
                    os.killpg(proc.pid, signal.SIGTERM)
                    proc.wait(timeout=2)
                except (OSError, subprocess.TimeoutExpired):
                    try:
                        os.killpg(proc.pid, signal.SIGKILL)
                        proc.wait(timeout=1)
                    except (OSError, subprocess.TimeoutExpired):
                        try:
                            proc.kill()
                            proc.wait(timeout=1)
                        except (OSError, subprocess.TimeoutExpired):
                            pass
        for reader in reader_threads:
            reader.join(timeout=1)
        if history is not None:
            try:
                history.db.close()
            except Exception:
                pass
        for fd in (wake_r, wake_w):
            if fd >= 0:
                try:
                    os.close(fd)
                except OSError:
                    pass
        for fifo_path in fifo_paths.values():
            fifo_path.unlink(missing_ok=True)
        for fd in lock_fds:
            os.close(fd)


if __name__ == "__main__":
    raise SystemExit(main())
