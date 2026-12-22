"""Red-before-Green regression tests for P0, P1, and P2 audit fixes."""
import ast
import fcntl
import importlib.util
import inspect
import json
import os
import pathlib
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
SCRIPTS_DIR = REPO_ROOT / "scripts"
CI_DIR = REPO_ROOT / "ci"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

NODE = shutil.which("node")


def _read(rel_path: str) -> str:
    return (REPO_ROOT / rel_path).read_text(encoding="utf-8")


def _strip_js_comments(text: str) -> str:
    pattern = re.compile(
        r'("(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'|`(?:\\.|[^`\\])*`)|//[^\n]*|/\*.*?\*/',
        re.S,
    )
    return pattern.sub(lambda m: m.group(1) or "", text)


def _find_matching_brace(text: str, open_idx: int) -> int:
    depth = 0
    i = open_idx
    n = len(text)
    in_str = None
    while i < n:
        ch = text[i]
        if in_str is not None:
            if ch == "\\":
                i += 2
                continue
            if ch == in_str:
                in_str = None
        else:
            if ch in ('"', "'", "`"):
                in_str = ch
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    return i
        i += 1
    raise AssertionError("Unclosed brace block")


def _extract_block(text: str, signature_re: str) -> str:
    match = re.search(signature_re, text, re.S)
    if not match:
        raise AssertionError(f"Could not find block matching {signature_re!r}")
    start = text.find("{", match.start())
    if start < 0:
        raise AssertionError(f"Missing opening brace for {signature_re!r}")
    end = _find_matching_brace(text, start)
    return text[start + 1 : end]


def _extract_py_func(src: str, func_name: str) -> str:
    tree = ast.parse(src)
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == func_name:
            seg = ast.get_source_segment(src, node)
            if seg is not None:
                return seg
    raise AssertionError(f"Could not find Python function {func_name!r}")


def _extract_all_blocks(text: str, signature_re: str) -> list[str]:
    blocks = []
    pos = 0
    pattern = re.compile(signature_re)
    while True:
        match = pattern.search(text, pos)
        if not match:
            break
        start = text.find("{", match.start())
        if start < 0:
            break
        end = _find_matching_brace(text, start)
        blocks.append(text[start + 1 : end])
        pos = end + 1
    return blocks


def _run_node_eval(js_code: str):
    if not NODE:
        raise RuntimeError("node binary is required")
    proc = subprocess.run(
        [NODE, "-e", js_code],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )
    if proc.returncode != 0:
        raise AssertionError(f"node failed ({proc.returncode}):\n{proc.stderr}\n{proc.stdout}")
    return json.loads(proc.stdout.strip())


def _load_module(name: str, rel_path: str):
    spec = importlib.util.spec_from_file_location(name, REPO_ROOT / rel_path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _make_fake_wl_tools(bin_dir: pathlib.Path, wl_paste_body: str) -> None:
    bin_dir.mkdir(parents=True, exist_ok=True)
    paste = bin_dir / "wl-paste"
    paste.write_text("#!/bin/sh\n" + wl_paste_body, encoding="utf-8")
    paste.chmod(0o755)
    copy = bin_dir / "wl-copy"
    copy.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    copy.chmod(0o755)


class TestP0PythonRuntimeFixes(unittest.TestCase):
    def test_p0_1_clipboard_watch_exits_on_sigterm_with_zero_fifo_writers(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            hist_dir = root / "clip"
            bin_dir = root / "bin"
            # Fake wl-paste never opens or writes to the FIFO ($NF).
            _make_fake_wl_tools(bin_dir, "sleep 30\n")

            env = dict(os.environ)
            env["PATH"] = f"{bin_dir}:{env.get('PATH', '')}"
            env["XDG_CONFIG_HOME"] = str(root / "cfg")

            proc = subprocess.Popen(
                [
                    sys.executable,
                    "-u",
                    str(SCRIPTS_DIR / "clipboard_watch.py"),
                    "--parent",
                    str(os.getpid()),
                    "--kind",
                    "text",
                    "--directory",
                    str(hist_dir),
                ],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                env=env,
            )
            try:
                deadline = time.monotonic() + 3.0
                while time.monotonic() < deadline:
                    if list(hist_dir.glob(".ingest-text-*.fifo")):
                        break
                    time.sleep(0.02)
                self.assertTrue(
                    list(hist_dir.glob(".ingest-text-*.fifo")),
                    "clipboard_watch.py did not create its ingest FIFO in time",
                )
                # Allow main loop to enter FIFO open before sending SIGTERM.
                time.sleep(0.15)
                proc.send_signal(signal.SIGTERM)
                try:
                    proc.wait(timeout=3)
                except subprocess.TimeoutExpired as exc:
                    proc.kill()
                    proc.wait(timeout=2)
                    raise AssertionError("P0 #1 deadlock: clipboard_watch.py hung on SIGTERM with no FIFO writer") from exc
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait(timeout=2)
                for stream in (proc.stdout, proc.stderr):
                    if stream:
                        stream.close()

            self.assertEqual(list(hist_dir.glob(".ingest-text-*.fifo")), [], "FIFO leaked after SIGTERM")
            lock_fd = os.open(hist_dir / "capture-text.lock", os.O_WRONLY | os.O_CREAT, 0o600)
            try:
                fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            finally:
                os.close(lock_fd)

    def test_p0_2_json_store_processes_newline_without_eof_and_validates_limits(self):
        import json_store

        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            target = root / "eq.json"
            proc = subprocess.Popen(
                [sys.executable, "-u", str(SCRIPTS_DIR / "json_store.py"), "--path", str(target)],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
            )
            try:
                assert proc.stdin is not None
                proc.stdin.write(b'{"bands":[0,2,-1]}\n')
                proc.stdin.flush()
                # Deliberately keep proc.stdin open (no EOF) like EqualizerState.qml before fix.
                try:
                    rc = proc.wait(timeout=3)
                except subprocess.TimeoutExpired as exc:
                    proc.kill()
                    proc.wait(timeout=2)
                    raise AssertionError("P0 #2 deadlock: json_store.py blocked waiting for stdin EOF") from exc
                self.assertEqual(rc, 0, proc.stderr.read().decode("utf-8", errors="replace"))
                self.assertEqual(proc.stdout.read().decode("utf-8").strip(), "stored")
                self.assertEqual(json.loads(target.read_text(encoding="utf-8")), {"bands": [0, 2, -1]})
            finally:
                if proc.stdin:
                    proc.stdin.close()
                if proc.stdout:
                    proc.stdout.close()
                if proc.stderr:
                    proc.stderr.close()

            # Oversized single line without EOF must fail quickly without hanging.
            big_target = root / "big.json"
            proc_big = subprocess.Popen(
                [sys.executable, "-u", str(SCRIPTS_DIR / "json_store.py"), "--path", str(big_target)],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
            )
            try:
                assert proc_big.stdin is not None
                oversized = b'{"x":"' + (b"a" * (json_store.LIMIT + 32)) + b'"}\n'
                try:
                    proc_big.stdin.write(oversized)
                    proc_big.stdin.flush()
                except BrokenPipeError as exc:
                    self.assertIsInstance(exc, BrokenPipeError)
                try:
                    rc_big = proc_big.wait(timeout=3)
                except subprocess.TimeoutExpired as exc:
                    proc_big.kill()
                    proc_big.wait(timeout=2)
                    raise AssertionError("Oversized single-line payload blocked on stdin") from exc
                self.assertNotEqual(rc_big, 0)
                self.assertFalse(big_target.exists())
            finally:
                if proc_big.stdin:
                    proc_big.stdin.close()
                if proc_big.stdout:
                    proc_big.stdout.close()
                if proc_big.stderr:
                    proc_big.stderr.close()

            # Multi-line pretty JSON must still work once EOF is sent.
            multi_target = root / "multi.json"
            proc_multi = subprocess.run(
                [sys.executable, "-u", str(SCRIPTS_DIR / "json_store.py"), "--path", str(multi_target)],
                input=b'{\n  "preset": "Flat"\n}\n',
                capture_output=True,
                timeout=3,
                check=False,
            )
            self.assertEqual(proc_multi.returncode, 0, proc_multi.stderr.decode("utf-8", errors="replace"))
            self.assertEqual(json.loads(multi_target.read_text(encoding="utf-8")), {"preset": "Flat"})


class TestP1AndP2PythonFixes(unittest.TestCase):
    def test_p1_10_clipboard_watch_survives_sqlite_and_os_errors(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            hist_dir = root / "clip"
            bin_dir = root / "bin"
            # Fake wl-paste emits 3 items (sqlite error, OSError, success).
            _make_fake_wl_tools(
                bin_dir,
                'while [ "$#" -gt 0 ]; do\n'
                '  if [ "$1" = "--watch" ]; then shift; break; fi\n'
                '  shift\n'
                'done\n'
                'sleep 0.15\n'
                'printf "item-1" | CLIPBOARD_STATE=data "$@"\n'
                'sleep 0.08\n'
                'printf "item-2" | CLIPBOARD_STATE=data "$@"\n'
                'sleep 0.08\n'
                'printf "item-3" | CLIPBOARD_STATE=data "$@"\n'
                'sleep 30\n',
            )
            harness = (
                "import signal, sqlite3, sys\n"
                "sys.path.insert(0, sys.argv[1])\n"
                "import clipboard, clipboard_watch\n"
                "orig_store = clipboard.History.store\n"
                "calls = {'n': 0}\n"
                "def flaky_store(self, kind, data):\n"
                "    calls['n'] += 1\n"
                "    if calls['n'] == 1:\n"
                "        raise sqlite3.OperationalError('database is locked')\n"
                "    if calls['n'] == 2:\n"
                "        raise OSError('disk busy')\n"
                "    return orig_store(self, kind, data)\n"
                "clipboard.History.store = flaky_store\n"
                "raise SystemExit(clipboard_watch.main(['--parent', sys.argv[2], '--kind', 'text', '--directory', sys.argv[3]]))\n"
            )
            env = dict(os.environ)
            env["PATH"] = f"{bin_dir}:{env.get('PATH', '')}"
            env["XDG_CONFIG_HOME"] = str(root / "cfg")

            proc = subprocess.Popen(
                [sys.executable, "-u", "-c", harness, str(SCRIPTS_DIR), str(os.getpid()), str(hist_dir)],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                env=env,
            )
            line = ""
            try:
                deadline = time.monotonic() + 5.0
                while time.monotonic() < deadline:
                    if proc.poll() is not None:
                        break
                    chunk = proc.stdout.readline()
                    if chunk:
                        line = chunk.strip()
                        break
            finally:
                if proc.poll() is None:
                    proc.send_signal(signal.SIGTERM)
                    try:
                        proc.wait(timeout=3)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                        proc.wait(timeout=2)
                stderr_text = proc.stderr.read() if proc.stderr else ""
                for stream in (proc.stdout, proc.stderr):
                    if stream:
                        stream.close()

            self.assertTrue(line, f"Watcher crashed instead of surviving sqlite3.Error/OSError; stderr={stderr_text!r}")
            self.assertEqual(json.loads(line)["revision"], 1)
            self.assertIn("database is locked", stderr_text)
            self.assertIn("disk busy", stderr_text)

    def test_p1_11_vpn_app_sync_disables_dbus_activatable_and_uses_xdg_exec_quoting(self):
        import vpn_app_sync

        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            sys_apps = root / "sys"
            user_apps = root / "user"
            sys_apps.mkdir()
            user_apps.mkdir()
            desktop = (
                "[Desktop Entry]\n"
                "Name=Element\n"
                "DBusActivatable = True\n"
                "Exec=/usr/bin/element-desktop %U\n"
                "[Desktop Action New]\n"
                "DBusActivatable=true\n"
                "Exec=/usr/bin/element-desktop --new\n"
            )
            (sys_apps / "element.desktop").write_text(desktop, encoding="utf-8")

            special_runner = '/opt/My VPN/$bin/`id`/"run"/\\tail'
            res = vpn_app_sync.sync_desktop_wrappers(
                mode="inclusive",
                app_routes={"element.desktop": {"enabled": True, "country": "nl"}},
                lme_vpn_run=special_runner,
                user_apps_dir=user_apps,
                system_apps_dirs=[sys_apps],
            )
            self.assertEqual(res["wrapped"], ["element.desktop"])
            wrapped = (user_apps / "element.desktop").read_text(encoding="utf-8")
            self.assertNotRegex(wrapped, re.compile(r"^\s*DBusActivatable\s*=\s*true\s*$", re.I | re.M))
            self.assertEqual(wrapped.count("DBusActivatable=false"), 2)
            # Must use XDG KeyFile + Exec double-quoting with escaped \\, \", \$, \`, NOT POSIX single-quotes.
            expected_quoted = '"/opt/My VPN/\\\\$bin/\\\\`id\\\\`/\\\\"run\\\\"/\\\\\\\\tail"'
            self.assertIn(f"Exec={expected_quoted} nl /usr/bin/element-desktop %U", wrapped)
            self.assertNotIn("Exec='", wrapped)

            if importlib.util.find_spec("gi") is not None:
                import gi
                gi.require_version("GLib", "2.0")
                from gi.repository import GLib
                kf = GLib.KeyFile()
                kf.load_from_data(wrapped, len(wrapped.encode("utf-8")), GLib.KeyFileFlags.NONE)
                exec_val = kf.get_string("Desktop Entry", "Exec")
                ok, argv = GLib.shell_parse_argv(exec_val)
                self.assertTrue(ok)
                self.assertEqual(argv, [special_runner, "nl", "/usr/bin/element-desktop", "%U"])

            # Simple path stays unquoted.
            vpn_app_sync.sync_desktop_wrappers(
                mode="inclusive",
                app_routes={"element.desktop": {"enabled": True, "country": "fr"}},
                lme_vpn_run="/opt/lme-shell/scripts/lme-vpn-run",
                user_apps_dir=user_apps,
                system_apps_dirs=[sys_apps],
            )
            simple_wrapped = (user_apps / "element.desktop").read_text(encoding="utf-8")
            self.assertIn("Exec=/opt/lme-shell/scripts/lme-vpn-run fr /usr/bin/element-desktop %U", simple_wrapped)

    def test_p1_12_vpn_control_apply_split_clears_stale_multi_slot_state(self):
        import vpn_control

        with tempfile.TemporaryDirectory() as tmp:
            state_path = pathlib.Path(tmp) / "state.json"
            old_slots = vpn_control.parse_slot_specs(["fr:tun0@10.42.0.1"])
            vpn_control._write_state(
                {
                    "appSplitMode": "inclusive",
                    "appSplitUid": 1000,
                    "appSplitSlots": old_slots,
                    "appSplitFailClosed": True,
                },
                path=state_path,
            )

            def ok_run(argv, *, stdin_text=None, timeout=15):
                return subprocess.CompletedProcess(argv, 0, "", "")

            with mock.patch.object(vpn_control, "STATE_PATH", state_path), \
                 mock.patch.object(os, "geteuid", return_value=0), \
                 mock.patch.object(vpn_control.shutil, "which", return_value="/usr/sbin/ip"), \
                 mock.patch.object(vpn_control, "_query_default_uplink", return_value={"dev": "enp3s0", "gateway": "10.0.0.1"}), \
                 mock.patch.object(vpn_control, "_ensure_slice_cgroups"), \
                 mock.patch.object(vpn_control, "_apply_nft"), \
                 mock.patch.object(vpn_control, "_run", side_effect=ok_run):
                vpn_control._apply_split("bypass", 1000, iface="wg0", dry_run=False)
                persisted = json.loads(state_path.read_text(encoding="utf-8"))
                self.assertEqual(persisted["appSplitMode"], "bypass")
                self.assertEqual(persisted["appSplitIface"], "wg0")
                self.assertEqual(persisted["appSplitUid"], 1000)
                self.assertEqual(persisted["appSplitSlots"], [])
                self.assertIs(persisted["appSplitFailClosed"], False)

                # Legacy iface_down must now match wg0 rather than misrouting through stale multi-slot list.
                down = vpn_control._iface_down("wg0", dry_run=True)
                self.assertTrue(down["matched"])
                self.assertEqual(down["removedSlots"], [])
                self.assertEqual(down["remainingSlots"], [])

    def test_p2_10_vpn_control_run_timeout_default_and_read_optional_cmd_forward(self):
        import vpn_control

        sig = inspect.signature(vpn_control._run)
        self.assertIn("timeout", sig.parameters)
        self.assertEqual(sig.parameters["timeout"].default, 15)

        seen_kwargs = {}

        def fake_run(argv, **kwargs):
            seen_kwargs.update(kwargs)
            return subprocess.CompletedProcess(argv, 0, "ok-out\n", "")

        with mock.patch.object(vpn_control, "_run", side_effect=fake_run):
            out = vpn_control._read_optional_cmd(["fake", "arg"], timeout=7)
        self.assertEqual(out, "ok-out\n")
        self.assertEqual(seen_kwargs.get("timeout"), 7)

        with self.assertRaises(subprocess.TimeoutExpired):
            vpn_control._run([sys.executable, "-c", "import time; time.sleep(2)"], timeout=0.1)

    def test_p2_11_clipboard_watch_cleans_fifo_and_lock_if_history_init_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            hist_dir = root / "clip"
            bin_dir = root / "bin"
            _make_fake_wl_tools(bin_dir, "sleep 5\n")

            harness = (
                "import sys\n"
                "sys.path.insert(0, sys.argv[1])\n"
                "import clipboard, clipboard_watch\n"
                "def boom(*_a, **_kw):\n"
                "    raise RuntimeError('db init failed')\n"
                "clipboard.History = boom\n"
                "clipboard_watch.main(['--parent', sys.argv[2], '--kind', 'text', '--directory', sys.argv[3]])\n"
            )
            env = dict(os.environ)
            env["PATH"] = f"{bin_dir}:{env.get('PATH', '')}"
            env["XDG_CONFIG_HOME"] = str(root / "cfg")

            proc = subprocess.run(
                [sys.executable, "-c", harness, str(SCRIPTS_DIR), str(os.getpid()), str(hist_dir)],
                env=env,
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
            )
            self.assertNotEqual(proc.returncode, 0)
            self.assertEqual(list(hist_dir.glob(".ingest-text-*.fifo")), [], "FIFO leaked on History() failure")

    def test_p2_12_media_ops_palette_apply_and_sync_without_accent(self):
        import media_ops

        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            cfg = root / "cfg"
            state = root / "state"
            cfg.mkdir()
            state.mkdir()
            with mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": str(cfg), "XDG_STATE_HOME": str(state)}):
                prefs = media_ops.Preferences()
                initial_accent = prefs.values["accent"]
                colors_no_accent = {"background": "#111111", "surface": "#222222"}
                preview = {
                    "path": "/tmp/wall.png",
                    "paletteScheme": prefs.values["paletteScheme"],
                    "paletteMode": prefs.values["paletteMode"],
                    "paletteContrast": prefs.values["paletteContrast"],
                    "colors": colors_no_accent,
                }
                res_apply = media_ops.dispatch("paletteApply", {"path": "/tmp/wall.png", "preview": preview})
                self.assertTrue(res_apply["ok"])
                self.assertEqual(res_apply["preferences"]["paletteSource"], "wallpaper")
                self.assertEqual(res_apply["preferences"]["accent"], initial_accent)

                wp_mod = mock.Mock()
                wp_mod.preview.return_value = preview
                try:
                    with mock.patch.object(media_ops.CommandRunner, "executable", return_value="/usr/bin/matugen"), \
                         mock.patch.dict(sys.modules, {"wallpaper_palette": wp_mod}):
                        vars(media_ops).pop("wallpaper_palette", None)
                        res_sync = media_ops.dispatch("paletteSync", {"path": "/tmp/wall.png"})
                finally:
                    vars(media_ops).pop("wallpaper_palette", None)
                self.assertTrue(res_sync["ok"])
                self.assertEqual(res_sync["preferences"]["wallpaperPalette"], colors_no_accent)

    def test_p2_13_screen_recording_cancel_selector_is_lock_free_and_aborts_before_slurp(self):
        import screen_recording

        runner = mock.Mock()
        runner.executable.side_effect = lambda name: f"/usr/bin/{name}"
        runner.run.return_value = " V..... libx264\n"

        recorder = screen_recording.Recorder(runner)
        self.assertTrue(hasattr(recorder, "cancel_selector"), "Recorder must expose cancel_selector()")

        fake_selector = mock.Mock()
        fake_selector.poll.return_value = None
        recorder.selector = fake_selector

        # cancel_selector must succeed without acquiring recorder.lock (signal safety).
        recorder.lock.acquire()
        try:
            err = []
            t = threading.Thread(target=lambda: err.append(recorder.cancel_selector()))
            t.start()
            t.join(timeout=1.0)
            self.assertFalse(t.is_alive(), "cancel_selector() deadlocked on recorder.lock")
        finally:
            recorder.lock.release()

        self.assertTrue(recorder.closed)
        fake_selector.terminate.assert_called_once()

        # Pre-Popen cancellation must prevent slurp from spawning.
        recorder2 = screen_recording.Recorder(runner)
        recorder2.cancel_selector()
        with mock.patch.object(screen_recording.subprocess, "Popen") as popen_mock:
            with self.assertRaises(ValueError):
                recorder2.start("/tmp", "region", "DP-1", "none", "cpu")
            popen_mock.assert_not_called()

        # TOCTOU race: cancel_selector() invoked during Popen() construction must terminate
        # the spawned process immediately without calling communicate().
        recorder3 = screen_recording.Recorder(runner)
        toctou_proc = mock.Mock()
        toctou_proc.poll.return_value = None

        def racing_popen(*_args, **_kwargs):
            recorder3.cancel_selector()
            return toctou_proc

        with mock.patch.object(screen_recording.subprocess, "Popen", side_effect=racing_popen):
            with self.assertRaises(ValueError):
                recorder3.start("/tmp", "region", "DP-1", "none", "cpu")
        toctou_proc.terminate.assert_called_once()
        toctou_proc.communicate.assert_not_called()
        self.assertIsNone(recorder3.selector)

        src = _read("scripts/screen_recording.py")
        on_sig = _extract_py_func(src, "_on_signal")
        self.assertIn("cancel_selector", on_sig)
        watch_stdin = _extract_py_func(src, "_watch_stdin")
        self.assertIn("cancel_selector", watch_stdin)


class TestP1AndP2CiInfraFixes(unittest.TestCase):
    def test_p1_19_mutation_overlay_copies_all_python_files_and_resolves_tmp(self):
        check_mutations = _load_module("check_mutations_under_test", "ci/check_mutations.py")
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp).resolve()
            check_mutations._build_overlay(root, ("scripts/vpn_control.py", "ci/unit/test_vpn_control.py"))
            for rel in ("ci/ci_lib.py", "ci/qml_ratchet.py", "scripts/prefs_store.py", "scripts/clipboard.py"):
                dst = root / rel
                self.assertTrue(dst.is_file(), f"Missing {rel} in overlay")
                self.assertFalse(dst.is_symlink(), f"{rel} must be copied, not symlinked to REPO_ROOT")
                self.assertTrue(dst.resolve().is_relative_to(root), f"{rel} escaped overlay root")
            # qml/ and config/ directories must also resolve inside overlay root (for check_architecture.py).
            self.assertTrue((root / "qml").resolve().is_relative_to(root))
            self.assertTrue((root / "qml" / "services").resolve().is_relative_to(root))
            self.assertTrue((root / "config").resolve().is_relative_to(root))
            # Non-Python assets remain symlinked to keep overlay lightweight.
            self.assertTrue((root / "qml").is_symlink() or (root / "shell.qml").is_symlink() or (root / "qml" / "services" / "ShellState.qml").is_symlink())

    def test_p2_14_mutation_runner_and_node_worker_enforce_timeouts(self):
        check_mutations = _load_module("check_mutations_under_test_p2", "ci/check_mutations.py")
        seen_timeouts = []

        def timeout_run(*args, **kwargs):
            seen_timeouts.append(kwargs.get("timeout"))
            raise subprocess.TimeoutExpired(args[0], kwargs.get("timeout") or 60)

        mutant = dict(check_mutations.MUTANTS[0])
        with mock.patch.object(check_mutations.subprocess, "run", side_effect=timeout_run):
            name, status = check_mutations._run_mutant(mutant)
            self.assertEqual(name, mutant["name"])
            self.assertEqual(status, "KILLED")

            test_path, ok, detail = check_mutations._check_baseline(mutant["test"])
            self.assertEqual(test_path, mutant["test"])
            self.assertFalse(ok)
            self.assertIn("timed out", detail.lower())

        self.assertEqual(len(seen_timeouts), 2)
        self.assertTrue(all(isinstance(t, (int, float)) and t > 0 for t in seen_timeouts))

        js_test_src = _read("ci/unit/test_qml_js_logic.py")
        run_node_body = _extract_py_func(js_test_src, "_run_node")
        self.assertIn("select.select", run_node_body)


class TestP0P1P2QmlAndJsFixes(unittest.TestCase):
    def test_p1_6_glass_nesting_ignores_hidden_siblings_and_bar_panelstage_gate_allowed(self):
        res = _run_node_eval(
            f"""
            const fs = require('fs');
            const vm = require('vm');
            const src = fs.readFileSync({json.dumps(str(REPO_ROOT / "qml/components/GlassNesting.js"))}, 'utf8')
                .replace(/^\\.pragma\\s+library\\s*$/m, '');
            const ctx = {{}};
            vm.createContext(ctx);
            vm.runInContext(src, ctx);
            const root = {{parent: null, children: []}};
            const hiddenGlass = {{isGlassFill: true, allowed: true, visible: false}};
            const disallowedGlass = {{isGlassFill: true, allowed: false, visible: true}};
            const visibleGlass = {{isGlassFill: true, allowed: true, visible: true}};
            const implicitVisibleGlass = {{isGlassFill: true, allowed: true}};
            const carrier1 = {{parent: root, children: []}};
            root.children = [hiddenGlass, carrier1];
            const onlyHidden = ctx.nestLevel(carrier1, null);
            root.children = [disallowedGlass, carrier1];
            const onlyDisallowed = ctx.nestLevel(carrier1, null);
            root.children = [hiddenGlass, visibleGlass, carrier1];
            const withVisible = ctx.nestLevel(carrier1, null);
            const stoppedAtRoot = ctx.nestLevel(carrier1, root);
            root.children = [implicitVisibleGlass, carrier1];
            const withImplicit = ctx.nestLevel(carrier1, null);
            console.log(JSON.stringify({{onlyHidden, onlyDisallowed, withVisible, stoppedAtRoot, withImplicit}}));
            """
        )
        self.assertEqual(res["onlyHidden"], 0)
        self.assertEqual(res["onlyDisallowed"], 0)
        self.assertEqual(res["withVisible"], 1)
        self.assertEqual(res["stoppedAtRoot"], 0)
        self.assertEqual(res["withImplicit"], 1)

    def test_p1_17_monitor_state_gates_detail_poll_on_lock_and_clears_cores_when_disabled(self):
        src = _strip_js_comments(_read("qml/services/MonitorState.qml"))
        parse_stat = "function parseStat(text, previous, includeCores) {" + _extract_block(src, r"function\s+parseStat\s*\([^)]*\)\s*\{") + "}"
        pct_between = "function percentBetween(total, idle, old) {" + _extract_block(src, r"function\s+percentBetween\s*\([^)]*\)\s*\{") + "}"
        round1 = "function round1(value) {" + _extract_block(src, r"function\s+round1\s*\([^)]*\)\s*\{") + "}"
        js_payload = json.dumps(round1 + "\n" + pct_between + "\n" + parse_stat)
        res = _run_node_eval(
            f"""
            const vm = require('vm');
            const ctx = {{}};
            vm.createContext(ctx);
            vm.runInContext({js_payload}, ctx);
            const statText = "cpu  100 0 50 500 0 0 0 0\\ncpu0 50 0 25 250 0 0 0 0\\n";
            const prev = {{total: [100, 50], cores: {{CPU0: [50, 25]}}}};
            const noCores = ctx.parseStat(statText, prev, false);
            const withCores = ctx.parseStat(statText, prev, true);
            console.log(JSON.stringify({{noCores, withCores}}));
            """
        )
        self.assertEqual(res["noCores"]["totals"]["cores"], {})
        self.assertIn("CPU0", res["withCores"]["totals"]["cores"])
        self.assertIsNotNone(res["withCores"]["cpu"])


if __name__ == "__main__":
    unittest.main()
