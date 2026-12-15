"""Unit tests for PR-2 CLI latency, IPC fast-paths, persistent clipboard watcher, and batching."""
import json
import os
import pathlib
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))


def _read(rel_path: str) -> str:
    return (REPO_ROOT / rel_path).read_text(encoding="utf-8")


def _run_node(script: str):
    proc = subprocess.run(
        ["node", "-e", script],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise AssertionError(f"node exited {proc.returncode}:\n{proc.stderr}\n{proc.stdout}")
    return json.loads(proc.stdout.strip())


class TestPr2CliLatencyAndLazyImports(unittest.TestCase):
    def test_command_runner_init_does_not_eagerly_scan_which(self):
        import command_runner

        with mock.patch.object(command_runner.shutil, "which", return_value="/usr/bin/niri") as which_mock:
            runner = command_runner.CommandRunner()
            self.assertEqual(which_mock.call_count, 0, "CommandRunner.__init__ must not eagerly call shutil.which")
            self.assertFalse(runner.available("not-a-whitelisted-tool"))
            self.assertEqual(which_mock.call_count, 0)
            with mock.patch.object(command_runner.os, "access", return_value=True):
                self.assertTrue(runner.available("niri"))
                self.assertEqual(which_mock.call_count, 1)
                self.assertTrue(runner.available("niri"))
                self.assertEqual(which_mock.call_count, 1, "Positive lookup must stay cached")

    def test_desktop_features_and_settings_schema_import_lazily(self):
        code = (
            "import sys\n"
            "sys.path.insert(0, 'scripts')\n"
            "import desktop_features, settings_schema\n"
            "assert 'palettes.json' not in str(desktop_features.__dict__), 'palettes loaded eagerly'\n"
            "assert 'MOTION_DOCUMENT' not in desktop_features.__dict__, 'motion loaded eagerly'\n"
            "assert settings_schema.metadata.cache_info().currsize == 0, 'settings_schema.metadata() ran at import'\n"
            "assert desktop_features.calculate('2+2') == '4'\n"
            "assert settings_schema.metadata.cache_info().currsize == 0, 'calculate() must not load schema'\n"
            "assert 'lme-dracula' in desktop_features.PALETTE_IDS\n"
            "assert 'fluid' in desktop_features.MOTION_PRESET_IDS\n"
        )
        proc = subprocess.run([sys.executable, "-c", code], cwd=REPO_ROOT, capture_output=True, text=True, check=False)
        self.assertEqual(proc.returncode, 0, proc.stderr or proc.stdout)

    def test_hot_cli_ops_skip_heavy_imports(self):
        checks = [
            ("local_ops", "calculate", '{"query":"2+2"}', ("prefs_store", "settings_schema", "argparse")),
            ("platform_ops", "processTable", "{}", ("prefs_store", "settings_schema", "argparse")),
            ("media_ops", "wallpaperScan", '{"folder":"assets/wallpapers"}', ("prefs_store", "settings_schema", "argparse")),
        ]
        for mod, op, payload, forbidden in checks:
            code = (
                "import sys\n"
                "sys.path.insert(0, 'scripts')\n"
                f"import {mod}\n"
                f"rc = {mod}.main(['--op', {op!r}, '--payload', {payload!r}])\n"
                "assert rc == 0, f'rc={rc}'\n"
                f"leaked = [m for m in {forbidden!r} if m in sys.modules]\n"
                "assert not leaked, f'leaked heavy modules: {leaked}'\n"
            )
            proc = subprocess.run([sys.executable, "-c", code], cwd=REPO_ROOT, capture_output=True, text=True, check=False)
            self.assertEqual(proc.returncode, 0, f"{mod} --op {op}: {proc.stderr or proc.stdout}")


class TestPr2IpcAndJsFastpaths(unittest.TestCase):
    def test_window_state_uses_niri_ipc_for_focus_and_overview(self):
        src = _read("qml/services/WindowState.qml")
        self.assertIn("NiriIpc.act({FocusWindow:", src)
        self.assertIn("NiriIpc.act({ToggleOverview:", src)
        self.assertNotIn('"focus-window"', src)
        self.assertNotIn('"toggle-overview"', src)

    def test_calculator_js_parity_with_python_calculate(self):
        import desktop_features

        js_path = REPO_ROOT / "qml/services/Calculator.js"
        self.assertTrue(js_path.is_file(), "qml/services/Calculator.js must exist")

        valid_cases = [
            "2+2",
            "3 * 4 + 5",
            "(1 + 2) ^ 3",
            "2 × 3 ÷ 2",
            "10 // 3",
            "-7 // 2",
            "10 % 3",
            "-5 % 3",
            "2 ** 3 ** 2",
            "-2 ** 2",
            "1 / 3",
            "0.1 + 0.2",
            "+42 - 12.5",
        ]
        invalid_cases = [
            "",
            "1 / 0",
            "2 ^ 20",
            "foo + 1",
            "1 + ",
            "x" * 161,
        ]
        script = f"""
const fs = require("fs");
const vm = require("vm");
const src = fs.readFileSync({json.dumps(str(js_path))}, "utf8").replace(/^\\.pragma\\s+library\\s*$/m, "");
const ctx = {{}};
vm.runInNewContext(src + "\\nthis.evaluate = evaluate;", ctx);
const valid = {json.dumps(valid_cases)}.map(e => ctx.evaluate(e));
const invalid = {json.dumps(invalid_cases)}.map(e => ctx.evaluate(e));
console.log(JSON.stringify({{valid, invalid}}));
"""
        out = _run_node(script)
        for expr, res in zip(valid_cases, out["valid"]):
            expected = desktop_features.calculate(expr)
            self.assertTrue(res.get("ok"), f"{expr!r} failed in JS: {res}")
            self.assertEqual(res.get("value"), expected, f"Parity mismatch for {expr!r}")
        for expr, res in zip(invalid_cases, out["invalid"]):
            self.assertFalse(res.get("ok"), f"Expected invalid for {expr!r}, got {res}")

        local_ops_qml = _read("qml/services/LocalOpsState.qml")
        self.assertIn("Calculator.js", local_ops_qml)
        self.assertIn("Calculator.evaluate", local_ops_qml)


class TestPr2ClipboardWatcherPersistentSqlite(unittest.TestCase):
    def test_persistent_watcher_captures_multiple_items_without_spawning_clipboard_py(self):
        import clipboard

        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            hist_dir = root / "clip"
            bin_dir = root / "bin"
            bin_dir.mkdir()

            # Minimal valid 1x1 PNG bytes for image capture check.
            png_bytes = (
                b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
                b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc`\x00\x00"
                b"\x00\x02\x00\x01\xe2!\xbc3\x00\x00\x00\x00IEND\xaeB`\x82"
            )
            fake_wl_paste = bin_dir / "wl-paste"
            fake_wl_paste.write_text(
                "#!/bin/sh\n"
                "# Fake wl-paste --no-newline --type <kind> --watch <cmd...>\n"
                "while [ \"$#\" -gt 0 ]; do\n"
                "  if [ \"$1\" = \"--watch\" ]; then shift; break; fi\n"
                "  shift\n"
                "done\n"
                "CLIPBOARD_STATE=data printf 'alpha one' | \"$@\"\n"
                "CLIPBOARD_STATE=data printf 'beta two' | \"$@\"\n"
                "CLIPBOARD_STATE=clear printf 'ignored' | \"$@\"\n"
                "sleep 30\n",
                encoding="utf-8",
            )
            fake_wl_paste.chmod(0o755)
            fake_wl_copy = bin_dir / "wl-copy"
            fake_wl_copy.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
            fake_wl_copy.chmod(0o755)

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
            lines = []
            try:
                deadline = time.monotonic() + 5.0
                while len(lines) < 2 and time.monotonic() < deadline:
                    line = proc.stdout.readline()
                    if not line:
                        break
                    lines.append(line.strip())
                # Verify persistent watcher did not exec into wl-paste calling clipboard.py.
                watch_src = _read("scripts/clipboard_watch.py")
                self.assertNotIn("os.execvp", watch_src)
                self.assertIn("History(", watch_src)
            finally:
                proc.send_signal(signal.SIGTERM)
                try:
                    proc.wait(timeout=4)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(timeout=2)
                    raise

            self.assertEqual(len(lines), 2, f"Expected 2 revision events, got {lines}")
            revs = [json.loads(ln)["revision"] for ln in lines]
            self.assertEqual(revs, [1, 2])

            hist = clipboard.History(hist_dir)
            try:
                previews = [e["preview"] for e in hist.entries()]
                self.assertEqual(previews, ["beta two", "alpha one"])
                # Also ensure image capture works through History.store.
                self.assertIsNotNone(hist.store("image", png_bytes))
            finally:
                hist.db.close()


class TestPr2VpnNetworkAndGlassBatching(unittest.TestCase):
    def test_vpn_control_snapshot_batches_probes_and_static_cache(self):
        import vpn_control

        self.assertTrue(hasattr(vpn_control, "_snapshot"), "vpn_control must expose _snapshot()")
        fake_procs = {
            "nmcli_list": subprocess.CompletedProcess([], 0, "11111111-1111-4111-8111-111111111111:wireguard:wg0:wg0:activated:/active/1:\n", ""),
            "nmcli_detail": subprocess.CompletedProcess([], 0, "connection.uuid:11111111-1111-4111-8111-111111111111\n", ""),
            "nmcli_dev": subprocess.CompletedProcess([], 0, "GENERAL.DEVICE:wg0\nIP4.ADDRESS[1]:10.0.0.2/32\n", ""),
            "resolvectl": subprocess.CompletedProcess([], 0, "Global\n", ""),
        }

        def fake_run(argv, *, stdin_text=None, timeout=15):
            joined = " ".join(argv)
            if "connection show" in joined and "multiline" in joined:
                return fake_procs["nmcli_detail"]
            if "connection show" in joined:
                return fake_procs["nmcli_list"]
            if "device show" in joined:
                return fake_procs["nmcli_dev"]
            if "resolvectl" in joined:
                return fake_procs["resolvectl"]
            return subprocess.CompletedProcess(argv, 1, "", "")

        with mock.patch.object(vpn_control, "_run", side_effect=fake_run), \
             mock.patch.object(vpn_control, "_status", return_value={"helperInstalled": True}), \
             mock.patch.object(vpn_control.shutil, "which", side_effect=lambda b: f"/usr/bin/{b}" if b in ("nmcli", "resolvectl") else None):
            snap_static = vpn_control._snapshot(include_static=True, providers=())
            self.assertIn("rawList", snap_static)
            self.assertIn("rawDetails", snap_static)
            self.assertIn("rawDev", snap_static)
            self.assertIn("rawResolvectl", snap_static)
            self.assertIn("helperStatus", snap_static)
            self.assertIn("uid", snap_static)
            self.assertIn("plugins", snap_static)
            self.assertIn("hasTailscale", snap_static)

            snap_fast = vpn_control._snapshot(include_static=False, providers=())
            self.assertNotIn("plugins", snap_fast)

        vpn_qml = _read("qml/services/VpnState.qml")
        self.assertIn('"snapshot"', vpn_qml)
        self.assertIn("_staticProbed", vpn_qml)
        self.assertIn("isRelevantNmMonitorLine", vpn_qml)

    def test_network_inventory_batches_reads_and_liquid_glass_batches_preset(self):
        net_qml = _read("qml/services/NetworkInventoryState.qml")
        self.assertIn("readBatch", net_qml)

        glass_qml = _read("qml/settings/LiquidGlassSettings.qml")
        self.assertNotIn("for (const key in values) root.save(key, values[key])", glass_qml)
        self.assertIn('ShellState.run("setting", {key: "liquidGlass", value:', glass_qml)


if __name__ == "__main__":
    unittest.main()
