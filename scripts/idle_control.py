"""Session-infrastructure helper for locking, prepare-sleep/resume, and PDEATHSIG wrapping."""

import ctypes
import fcntl
import json
import os
from pathlib import Path
import select
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time

PR_SET_PDEATHSIG = 1

DEFAULT_IDLE_PROFILES = {
    "ac": {"display": 10, "lock": 15, "suspend": 0},
    "battery": {"display": 3, "lock": 5, "suspend": 15},
}


def validate_profiles(value):
    if not isinstance(value, dict) or set(value) != {"ac", "battery"}:
        raise ValueError("Provide AC and battery idle profiles")
    for profile in value.values():
        if not isinstance(profile, dict) or set(profile) != {
            "display",
            "lock",
            "suspend",
        }:
            raise ValueError("Invalid idle profile")
        if any(type(v) is not int or not 0 <= v <= 240 for v in profile.values()):
            raise ValueError("Idle timeouts must be 0–240 minutes")
        if (
            profile["lock"]
            and profile["suspend"]
            and profile["lock"] > profile["suspend"]
        ):
            raise ValueError("Lock must happen before automatic suspend")
    return {key: dict(profile) for key, profile in value.items()}


def process_birth(pid):
    try:
        return Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[19]
    except (OSError, IndexError):
        return None


def secure_lock():
    runtime = os.environ.get("XDG_RUNTIME_DIR")
    if not runtime:
        raise RuntimeError("XDG_RUNTIME_DIR is required to lock the session")
    directory = Path(runtime) / "lme-shell"
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    state = directory / "session-lock.json"
    with open(directory / "session-lock.guard", "a+") as guard:
        os.chmod(guard.name, 0o600)
        fcntl.flock(guard, fcntl.LOCK_EX)
        try:
            saved = json.loads(state.read_text())
            if (
                process_birth(saved["pid"]) == saved["born"]
                and saved["born"] is not None
            ):
                return
        except (OSError, ValueError, KeyError, TypeError):
            pass
        executable = shutil.which("swaylock")
        if not executable:
            raise RuntimeError("Install swaylock before enabling session locking")
        read_fd, write_fd = os.pipe()
        child = None
        try:
            with tempfile.TemporaryFile(mode="w+") as log:
                child = subprocess.Popen(
                    [executable, "--ready-fd", str(write_fd), "--color", "22212c"],
                    pass_fds=(write_fd,),
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=log,
                    start_new_session=True,
                )
                os.close(write_fd)
                write_fd = -1
                ready, _, _ = select.select([read_fd], [], [], 12)
                if not ready or not os.read(read_fd, 1) or child.poll() is not None:
                    log.seek(0)
                    raise RuntimeError(
                        "Session lock was not confirmed: " + log.read()[-300:].strip()
                    )
                born = process_birth(child.pid)
                if born is None:
                    raise RuntimeError("Session lock exited before it was confirmed")
                state.write_text(json.dumps({"pid": child.pid, "born": born}))
                os.chmod(state, 0o600)
                threading.Thread(target=child.wait, daemon=True).start()
        except BaseException:
            if child and child.poll() is None:
                child.terminate()
                child.wait(timeout=3)
            raise
        finally:
            os.close(read_fd)
            if write_fd >= 0:
                os.close(write_fd)


def swaylock_engaged():
    """Read-only variant of secure_lock's single-instance guard: is a confirmed
    swaylock still alive? (The native lock is not tracked here — engaging it over a
    live swaylock would stack two session-lock clients.)"""
    runtime = os.environ.get("XDG_RUNTIME_DIR")
    if not runtime:
        return False
    try:
        saved = json.loads((Path(runtime) / "lme-shell/session-lock.json").read_text())
        return (
            process_birth(saved["pid"]) == saved["born"] and saved["born"] is not None
        )
    except (OSError, ValueError, KeyError, TypeError):
        return False


def quickshell_binary():
    binary = os.environ.get("LME_QS_BINARY")
    if binary and Path(binary).exists():
        return binary
    return shutil.which("quickshell")


# logind ignores a delay inhibitor after InhibitDelayMaxSec (default 5s) and sleeps
# anyway; keep the lock-or-fallback handshake inside that window.
HANDSHAKE_BUDGET = 4.0
POST_LOCK_SETTLE = 0.5
POST_SECURE_INPUT_SETTLE = 0.25


def wait_post_lock_settle(deadline=None, duration=POST_LOCK_SETTLE):
    """Give the compositor/DRM/input stack a bounded settle window before suspend."""
    delay = (
        duration
        if deadline is None
        else min(duration, max(0.0, deadline - time.monotonic()))
    )
    if delay > 0.0:
        time.sleep(delay)


def wait_lock_ready(deadline):
    """Poll lock_ipc('ready') briefly until the surface is loaded or budget expires.
    Degrades cleanly if an older shell without ready() returns None."""
    ready_deadline = min(deadline, time.monotonic() + 0.8)
    state = lock_ipc("ready", timeout=0.5)
    if state is None or state == "ready":
        return
    while time.monotonic() < ready_deadline:
        time.sleep(0.05)
        state = lock_ipc("ready", timeout=0.5)
        if state is None or state == "ready":
            return


def lock_ipc(function, *args, timeout=3.0):
    """Call the shell's lock IPC; None when the shell (or its lock target) is unreachable."""
    binary = quickshell_binary()
    if not binary:
        return None
    try:
        result = subprocess.run(
            [binary, "-c", "lme-shell", "ipc", "call", "lock", function, *args],
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return result.stdout.strip() if result.returncode == 0 else None


def wait_lock_status(states, attempts, delay=0.05, timeout=1.0, deadline=None):
    for _ in range(attempts):
        if lock_ipc("status", timeout=timeout) in states:
            return True
        if deadline is not None and time.monotonic() >= deadline:
            return False
        time.sleep(delay)
    return False


from contextlib import contextmanager


@contextmanager
def _lock_op_guard():
    """Serialize native_lock() and prepare_sleep() so neither can deactivate the other's lock."""
    runtime = os.environ.get("XDG_RUNTIME_DIR")
    if not runtime:
        yield
        return
    directory = Path(runtime) / "lme-shell"
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    with open(directory / "lock-op.guard", "a+") as guard:
        os.chmod(guard.name, 0o600)
        fcntl.flock(guard, fcntl.LOCK_EX)
        yield


def _stamp_prepare_sleep():
    runtime = os.environ.get("XDG_RUNTIME_DIR")
    if not runtime:
        return
    try:
        stamp = Path(runtime) / "lme-shell/prepare-sleep.stamp"
        stamp.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        stamp.write_text(repr(time.time()), encoding="utf-8")
        os.chmod(stamp, 0o600)
    except OSError:
        pass


def _recent_prepare_sleep(window=3.0):
    runtime = os.environ.get("XDG_RUNTIME_DIR")
    if not runtime:
        return False
    try:
        ts = float(
            (Path(runtime) / "lme-shell/prepare-sleep.stamp")
            .read_text(encoding="utf-8")
            .strip()
        )
        return 0.0 <= (time.time() - ts) < window
    except (OSError, ValueError):
        return False


def native_lock():
    """The idle-timeout lock: engage the shell's native lock, fall back to swaylock.
    Mirrors Super+L — no secure handshake needed, nothing downstream waits on it."""
    with _lock_op_guard():
        if swaylock_engaged():
            return
        response = lock_ipc("activate")
        if response is not None and wait_lock_status(("locked", "secure"), 20):
            return
        lock_ipc("deactivate")
        wait_lock_status(("unlocked",), 10)
        secure_lock()


def prepare_sleep():
    """The before-sleep handshake (iNiR inir `lock prepareSleep`): swayidle holds
    logind's delay inhibitor while this runs, but a delay inhibitor cannot cancel the
    sleep — logind ignores it after InhibitDelayMaxSec (default 5s) and the command
    keeps running after resume (man swayidle). The shared budget below keeps the
    secure-or-swaylock decision inside that window; the exit code only reports
    whether the session got protected — swayidle releases the inhibitor either way."""
    with _lock_op_guard():
        start = time.monotonic()
        deadline = start + HANDSHAKE_BUDGET
        max_deadline = (
            start + 4.5
        )
        if swaylock_engaged():
            return
        if _recent_prepare_sleep() and lock_ipc("status", timeout=0.5) == "secure":
            return
        have_swaylock = shutil.which("swaylock") is not None
        response = lock_ipc("prepareSleep", timeout=1.0)
        while response is None and time.monotonic() < deadline:
            time.sleep(0.1)
            response = lock_ipc("prepareSleep", timeout=1.0)
        if response is None:
            if have_swaylock:
                secure_lock()
                _stamp_prepare_sleep()
                return
            raise RuntimeError(
                "Lock IPC was unavailable before sleep and no fallback could secure the session"
            )
        if response == "secure":
            wait_lock_ready(deadline)
            wait_post_lock_settle(deadline, POST_SECURE_INPUT_SETTLE)
            _stamp_prepare_sleep()
            return
        if response != "unlocked" and wait_lock_status(
            ("secure",), 20, deadline=deadline
        ):
            wait_lock_ready(deadline)
            wait_post_lock_settle(deadline, POST_LOCK_SETTLE)
            _stamp_prepare_sleep()
            return
        if have_swaylock:
            lock_ipc(
                "deactivate", timeout=1.0
            )  # ext-session-lock forbids a second concurrent client
            wait_lock_status(("unlocked",), 10, deadline=deadline)
            try:
                secure_lock()
                wait_post_lock_settle(max_deadline, 0.35)
                _stamp_prepare_sleep()
                return
            except (OSError, RuntimeError):
                lock_ipc(
                    "prepareSleep", timeout=1.0
                )
        else:
            secure_lock()
            wait_post_lock_settle(max_deadline, 0.35)
            _stamp_prepare_sleep()
            return
        if wait_lock_status(("secure",), 20, deadline=max_deadline):
            wait_post_lock_settle(max_deadline, POST_LOCK_SETTLE)
            _stamp_prepare_sleep()
            return
        raise RuntimeError("Lock did not become secure before sleep")


def resume():
    """The after-resume hook: power the displays back on and refocus the lock input
    (niri drops lock-surface focus after resume). Both steps are best-effort — the
    2s focus heartbeat inside the shell is the safety net."""
    try:
        subprocess.run(
            ["niri", "msg", "action", "power-on-monitors"],
            timeout=5,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except (OSError, subprocess.SubprocessError):
        pass
    lock_ipc("focus")


def main():
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "action",
        choices=["lock", "sleep", "prepare-sleep", "resume", "client", "probe"],
    )
    parser.add_argument("--parent", type=int)
    args, command = parser.parse_known_args()
    if args.action not in ("client", "probe") and command:
        parser.error("Unexpected arguments: " + " ".join(command))
    try:
        if args.action == "probe":
            print(" ".join(name for name in command if not shutil.which(name)))
            return 0
        if args.action == "client":
            if not args.parent or not command:
                raise RuntimeError("Idle client requires its parent and command")
            # PR_SET_PDEATHSIG ensures Linux stops the wrapped client if the parent shell dies.
            libc = ctypes.CDLL(None, use_errno=True)
            libc.prctl.argtypes = [
                ctypes.c_int,
                ctypes.c_ulong,
                ctypes.c_ulong,
                ctypes.c_ulong,
                ctypes.c_ulong,
            ]
            if libc.prctl(PR_SET_PDEATHSIG, signal.SIGTERM, 0, 0, 0):
                raise OSError(ctypes.get_errno(), "Cannot supervise session client")
            if os.getppid() != args.parent:
                return 0
            os.execvp(command[0], command)
        if args.action == "lock":
            native_lock()
        if args.action == "prepare-sleep":
            prepare_sleep()
        if args.action == "resume":
            resume()
        if args.action == "sleep":
            subprocess.run(["systemctl", "suspend"], check=True, timeout=30)
        return 0
    except (OSError, RuntimeError, subprocess.SubprocessError) as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
