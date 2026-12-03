"""Background watcher for the settings file (P2.3 two-way hot-reload).
Callers/callees: see config/architecture.json and docs/WORKSPACE_MAP.md (owner: shared; P2.3 hot-reload).
A daemon thread stat-polls the preferences file; when the on-disk stamp
changes and the reload is not this process's own atomic write
(Preferences._write refreshes the stamp reload() compares against), it
reloads the values and wakes the serve loop through the callback, so an
external edit reaches the UI within the poll interval plus loop latency —
well under a second. Own writes stay silent: reload() no-ops and the values
object is unchanged by the time the watcher looks at it.
"""
# SPDX-License-Identifier: AGPL-3.0-or-later
import ctypes
import errno
import os
from pathlib import Path
import select
import struct
import threading

_IN_NONBLOCK = 0o4000
_IN_CLOEXEC = 0o2000000
_IN_CLOSE_WRITE = 0x00000008
_IN_MOVED_TO = 0x00000080
_IN_CREATE = 0x00000100
_IN_DELETE = 0x00000200
_IN_DELETE_SELF = 0x00000400
_IN_MOVE_SELF = 0x00000800
_IN_IGNORED = 0x00008000
_WATCH_MASK = _IN_CLOSE_WRITE | _IN_MOVED_TO | _IN_CREATE | _IN_DELETE | _IN_DELETE_SELF | _IN_MOVE_SELF
_EVENT_STRUCT = struct.Struct("iIII")


def _load_libc():
    try:
        libc = ctypes.CDLL(None, use_errno=True)
        libc.inotify_init1.argtypes = [ctypes.c_int]
        libc.inotify_init1.restype = ctypes.c_int
        libc.inotify_add_watch.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_uint32]
        libc.inotify_add_watch.restype = ctypes.c_int
        return libc
    except (OSError, AttributeError):
        return None


_LIBC = _load_libc()


class PrefsWatcher:
    def __init__(self, path, preferences, on_change, interval=0.25):
        self._path = Path(path)
        self._preferences = preferences
        self._on_change = on_change
        self._interval = interval
        self._stop = threading.Event()
        self._thread = None
        self._inotify_fd = -1
        self._wd = -1
        self._target_name = os.fsencode(self._path.name)
        self._wake_pipe = None

    @property
    def inotify_fd(self):
        return self._inotify_fd

    def setup_inotify(self):
        """Register a Linux inotify watch on the preferences directory (0 polling wakeups)."""
        if self._inotify_fd >= 0:
            return True
        if _LIBC is None or not self._path.parent.is_dir():
            return False
        fd = _LIBC.inotify_init1(_IN_NONBLOCK | _IN_CLOEXEC)
        if fd < 0:
            return False
        wd = _LIBC.inotify_add_watch(fd, os.fsencode(self._path.parent), _WATCH_MASK)
        if wd < 0:
            os.close(fd)
            return False
        self._inotify_fd = fd
        self._wd = wd
        return True

    def _reload_if_changed(self):
        before = self._preferences.values
        self._preferences.reload()
        # A no-op reload keeps the values object; a real one replaces it
        # (external edit, or the file disappearing back to defaults).
        return self._preferences.values is not before

    def process_inotify(self):
        """Drain pending inotify events and reload preferences if the target file changed."""
        if self._inotify_fd < 0:
            return False
        relevant = False
        rewatch = False
        while True:
            try:
                data = os.read(self._inotify_fd, 4096)
            except BlockingIOError:
                break
            except OSError as exc:
                if exc.errno in (errno.EAGAIN, errno.EWOULDBLOCK):
                    break
                return False
            if not data:
                break
            offset = 0
            size = len(data)
            while offset + _EVENT_STRUCT.size <= size:
                _wd, mask, _cookie, name_len = _EVENT_STRUCT.unpack_from(data, offset)
                name_start = offset + _EVENT_STRUCT.size
                name_end = name_start + name_len
                if mask & (_IN_DELETE_SELF | _IN_MOVE_SELF | _IN_IGNORED):
                    relevant = True
                    rewatch = True
                elif name_len > 0:
                    name = data[name_start:name_end].rstrip(b"\x00")
                    if name == self._target_name:
                        relevant = True
                offset = name_end
        if rewatch and _LIBC is not None and self._path.parent.is_dir():
            wd = _LIBC.inotify_add_watch(self._inotify_fd, os.fsencode(self._path.parent), _WATCH_MASK)
            if wd >= 0:
                self._wd = wd
        return relevant and self._reload_if_changed()

    def _stat(self):
        try:
            stat = os.stat(self._path)
            return (stat.st_mtime_ns, stat.st_size, stat.st_ino)
        except OSError:
            return None

    def _run_inotify(self):
        wake_r = self._wake_pipe[0]
        while not self._stop.is_set():
            try:
                ready, _, _ = select.select([self._inotify_fd, wake_r], [], [])
            except (OSError, ValueError):
                break
            if wake_r in ready or self._stop.is_set():
                break
            if self._inotify_fd in ready and self.process_inotify():
                self._on_change()

    def _run_poll(self):
        last = self._stat()
        while not self._stop.wait(self._interval):
            current = self._stat()
            if current == last:
                continue
            last = current
            if self._reload_if_changed():
                self._on_change()

    def start(self):
        if self.setup_inotify():
            self._wake_pipe = os.pipe()
            target = self._run_inotify
        else:
            target = self._run_poll
        self._thread = threading.Thread(target=target, name="lme-prefs-watch", daemon=True)
        self._thread.start()
        return self

    def close_inotify(self):
        if self._inotify_fd >= 0:
            try:
                os.close(self._inotify_fd)
            except OSError:
                pass
            self._inotify_fd = -1
            self._wd = -1

    def stop(self):
        self._stop.set()
        if self._wake_pipe is not None:
            try:
                os.write(self._wake_pipe[1], b"1")
            except OSError:
                pass
        if self._thread is not None:
            self._thread.join(timeout=2)
            self._thread = None
        if self._wake_pipe is not None:
            for fd in self._wake_pipe:
                try:
                    os.close(fd)
                except OSError:
                    pass
            self._wake_pipe = None
        self.close_inotify()
