"""Real-boundary unit tests for the remaining utility and diagnostic scripts."""
# SPDX-License-Identifier: AGPL-3.0-or-later
from __future__ import annotations

import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock
import wave

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import bluetooth_agent  # noqa: E402
import command_runner  # noqa: E402
import content_types  # noqa: E402
import deploy_runtime  # noqa: E402
import desktop_widgets  # noqa: E402
import detached_log  # noqa: E402
import image_utilities  # noqa: E402
import memory_report  # noqa: E402
import memory_workload  # noqa: E402
import palette_render  # noqa: E402
import regen_equalizer_test_tone  # noqa: E402


def _make_fake_proc_entry(
    proc_root: Path,
    pid: int,
    *,
    ppid: int,
    starttime: int,
    comm: str,
    argv: list[str],
    cwd: Path,
    pss_kib: int,
    rss_kib: int,
) -> Path:
    entry = proc_root / str(pid)
    entry.mkdir(parents=True, exist_ok=True)
    padding = " ".join("0" for _ in range(17))
    (entry / "stat").write_text(
        f"{pid} ({comm}) S {ppid} {padding} {starttime} 0 0\n",
        encoding="utf-8",
    )
    (entry / "cmdline").write_bytes(b"\0".join(a.encode("utf-8") for a in argv) + b"\0")
    cwd_link = entry / "cwd"
    if cwd_link.is_symlink() or cwd_link.exists():
        cwd_link.unlink()
    os.symlink(cwd, cwd_link)
    (entry / "smaps_rollup").write_text(
        "00000000-ffffffff ---p 00000000 00:00 0          [rollup]\n"
        f"Rss:                {rss_kib} kB\n"
        f"Pss:                {pss_kib} kB\n",
        encoding="utf-8",
    )
    return entry


def _make_fake_checkout(root: Path) -> Path:
    scripts = root / "scripts"
    scripts.mkdir(parents=True, exist_ok=True)
    (root / "shell.qml").write_text("// fake shell\n", encoding="utf-8")
    for name in (
        "prefs_store.py",
        "clipboard_watch.py",
        "clipboard.py",
        "detached_log.py",
    ):
        (scripts / name).write_text("# fake\n", encoding="utf-8")
    return root.resolve()


class TestMemoryReportAndWorkload(unittest.TestCase):
    def test_script_arg_parsing_and_proc_readers(self):
        self.assertEqual(memory_report.script_arg(["scripts/clipboard_watch.py"]), "scripts/clipboard_watch.py")
        self.assertEqual(
            memory_report.script_arg(["python3", "-u", "-X", "utf8", "scripts/clipboard_watch.py", "--kind", "both"]),
            "scripts/clipboard_watch.py",
        )
        self.assertEqual(memory_report.script_arg(["python3.14", "--", "scripts/lyrics.py"]), "scripts/lyrics.py")
        self.assertIsNone(memory_report.script_arg(["python3", "-c", "print(1)"]))
        self.assertIsNone(memory_report.script_arg(["python3", "-m", "http.server"]))
        self.assertIsNone(memory_report.script_arg(["bash", "scripts/start.sh"]))

        with tempfile.TemporaryDirectory() as tmp:
            proc = Path(tmp)
            entry = _make_fake_proc_entry(
                proc,
                4200,
                ppid=1234,
                starttime=987654,
                comm="qs (main)",
                argv=["quickshell"],
                cwd=proc,
                pss_kib=512,
                rss_kib=1024,
            )
            self.assertEqual(memory_report.read_identity(entry), (1234, 987654))
            self.assertEqual(memory_report.read_memory(entry), {"rss_kib": 1024, "pss_kib": 512})
            (entry / "smaps_rollup").write_text("Pss: -5 kB\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                memory_report.read_memory(entry)

    def test_collect_tags_clipboard_watch_as_clipboard_worker_and_splits_payload(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            checkout = _make_fake_checkout(base / "repo")
            proc = base / "proc"
            proc.mkdir()

            _make_fake_proc_entry(
                proc,
                100,
                ppid=1,
                starttime=10,
                comm="quickshell",
                argv=["quickshell", "-p", str(checkout / "shell.qml")],
                cwd=checkout,
                pss_kib=10000,
                rss_kib=20000,
            )
            _make_fake_proc_entry(
                proc,
                101,
                ppid=100,
                starttime=11,
                comm="python3",
                argv=["python3", str(checkout / "scripts/clipboard_watch.py"), "--kind", "both"],
                cwd=checkout,
                pss_kib=2000,
                rss_kib=4000,
            )
            _make_fake_proc_entry(
                proc,
                102,
                ppid=100,
                starttime=12,
                comm="python3",
                argv=["python3", str(checkout / "scripts/clipboard.py"), "list"],
                cwd=checkout,
                pss_kib=500,
                rss_kib=1000,
            )
            _make_fake_proc_entry(
                proc,
                103,
                ppid=1,
                starttime=13,
                comm="python3",
                argv=["python3", "-S", str(checkout / "scripts/detached_log.py")],
                cwd=checkout,
                pss_kib=300,
                rss_kib=600,
            )
            _make_fake_proc_entry(
                proc,
                104,
                ppid=103,
                starttime=14,
                comm="sleep",
                argv=["sleep", "60"],
                cwd=checkout,
                pss_kib=100,
                rss_kib=200,
            )

            report = memory_report.collect(proc=proc, uid=os.getuid())
            self.assertTrue(report["complete"])
            by_pid = {row["pid"]: row["role"] for row in report["processes"]}
            self.assertEqual(by_pid[100], "Quickshell")
            self.assertEqual(by_pid[101], "clipboard worker")
            self.assertEqual(by_pid[102], "clipboard helper")
            self.assertEqual(by_pid[103], "Launchpad relay")
            self.assertEqual(by_pid[104], "job payload")
            self.assertEqual(report["pss_kib"], 12900)
            self.assertEqual(report["shell_pss_kib"], 12800)
            self.assertEqual(report["payload_pss_kib"], 100)
            self.assertEqual(report["checkouts"], [str(checkout)])
            self.assertIn("clipboard worker", memory_report.render(report))

    def test_workload_verify_tracks_clipboard_watch_ownership_and_restarts(self):
        self.assertEqual(memory_workload.timing("2.5"), 2.5)
        for bad in ("0.05", "30.1", "nan", "inf"):
            with self.assertRaises(ValueError):
                memory_workload.timing(bad)

        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            checkout = _make_fake_checkout(base / "repo")
            proc = base / "proc"
            proc.mkdir()

            _make_fake_proc_entry(
                proc,
                200,
                ppid=1,
                starttime=20,
                comm="quickshell",
                argv=["quickshell", "-p", str(checkout / "shell.qml")],
                cwd=checkout,
                pss_kib=8000,
                rss_kib=12000,
            )
            _make_fake_proc_entry(
                proc,
                201,
                ppid=200,
                starttime=21,
                comm="python3",
                argv=["python3", str(checkout / "scripts/clipboard_watch.py"), "--kind", "both"],
                cwd=checkout,
                pss_kib=1500,
                rss_kib=3000,
            )

            fake_read = lambda folder: memory_report.read_identity(proc / folder.name)
            session = memory_workload.Session(checkout, None, [])
            expected = [{"id": "main", "pid": 200, "config_path": str(checkout / "shell.qml")}]

            with mock.patch.object(memory_workload, "read_identity", side_effect=fake_read):
                report1 = memory_report.collect(proc=proc, uid=os.getuid())
                core1 = session.verify(report1, expected)
                self.assertIn((201, "clipboard worker", 21), core1)
                session.baseline = core1

                # A duplicate clipboard_watch.py supervisor must fail ownership verification.
                _make_fake_proc_entry(
                    proc,
                    202,
                    ppid=200,
                    starttime=22,
                    comm="python3",
                    argv=["python3", str(checkout / "scripts/clipboard_watch.py"), "--kind", "image"],
                    cwd=checkout,
                    pss_kib=1500,
                    rss_kib=3000,
                )
                report_dup = memory_report.collect(proc=proc, uid=os.getuid())
                with self.assertRaisesRegex(ValueError, "Unexpected history worker ownership"):
                    session.verify(report_dup, expected)

                # Removing duplicate and restarting PID 201 with a new starttime must fail identity check.
                for f in (proc / "202").iterdir():
                    f.unlink()
                (proc / "202").rmdir()
                _make_fake_proc_entry(
                    proc,
                    201,
                    ppid=200,
                    starttime=999,
                    comm="python3",
                    argv=["python3", str(checkout / "scripts/clipboard_watch.py"), "--kind", "both"],
                    cwd=checkout,
                    pss_kib=1500,
                    rss_kib=3000,
                )
                report_restart = memory_report.collect(proc=proc, uid=os.getuid())
                with self.assertRaisesRegex(ValueError, "Persistent process identity changed"):
                    session.verify(report_restart, expected)


class TestBluetoothAndPeripherals(unittest.TestCase):
    def test_bluetooth_response_value_validation(self):
        self.assertEqual(bluetooth_agent.response_value("pin", "1234"), ("(s)", ("1234",)))
        self.assertEqual(bluetooth_agent.response_value("pin", "é" * 8), ("(s)", ("é" * 8,)))
        # 9 two-byte UTF-8 chars = 18 bytes (> 16-byte BlueZ PIN limit), even though len(str) == 9.
        with self.assertRaises(ValueError):
            bluetooth_agent.response_value("pin", "é" * 9)
        for bad_pin in ("", "12345678901234567", "12\n34", "12\x0034", "12\x7f34", 1234):
            with self.assertRaises(ValueError):
                bluetooth_agent.response_value("pin", bad_pin)

        self.assertEqual(bluetooth_agent.response_value("passkey", "000123"), ("(u)", (123,)))
        self.assertEqual(bluetooth_agent.response_value("passkey", "999999"), ("(u)", (999999,)))
        for bad_key in ("", "1234567", "-1", "12a4", 123456):
            with self.assertRaises(ValueError):
                bluetooth_agent.response_value("passkey", bad_key)

        self.assertEqual(bluetooth_agent.response_value("confirm", "ignored"), ("()", ()))

    def test_peripheral_values_normalization(self):
        self.assertEqual(bluetooth_agent.percentage(0), 0)
        self.assertEqual(bluetooth_agent.percentage(87.5), 87.5)
        self.assertEqual(bluetooth_agent.percentage(100), 100)
        for bad in (True, False, -1, 100.1, float("nan"), float("inf"), "50", None):
            self.assertIsNone(bluetooth_agent.percentage(bad))

        self.assertEqual(
            bluetooth_agent.identity("aa-bb_cc:dd:ee:ff", "fallback"),
            "bluetooth:AA:BB:CC:DD:EE:FF",
        )
        self.assertEqual(bluetooth_agent.identity("not-a-mac", "bluez:/dev"), "bluez:/dev")
        self.assertEqual(bluetooth_agent.kind("audio-headphones"), "headphones")
        self.assertEqual(bluetooth_agent.kind("My Earbuds"), "headphones")
        self.assertEqual(bluetooth_agent.kind("input-mouse"), "mouse")
        self.assertEqual(bluetooth_agent.kind("input-keyboard"), "keyboard")
        self.assertEqual(bluetooth_agent.kind("phone"), "device")

        dev_off = bluetooth_agent.bluetooth_device(
            "/org/bluez/hci0/dev_AA_BB_CC_DD_EE_FF",
            {
                "org.bluez.Device1": {
                    "Address": "aa:bb:cc:dd:ee:ff",
                    "Alias": "WH-1000XM5",
                    "Icon": "audio-headset",
                    "Paired": True,
                    "Connected": False,
                },
                "org.bluez.Battery1": {"Percentage": 80},
            },
            lambda props, key, default: props.get(key, default),
        )
        self.assertEqual(dev_off["id"], "bluetooth:AA:BB:CC:DD:EE:FF")
        self.assertEqual(dev_off["kind"], "headphones")
        self.assertIsNone(dev_off["percentage"])

        dev_on = bluetooth_agent.bluetooth_device(
            "/org/bluez/hci0/dev_AA_BB_CC_DD_EE_FF",
            {
                "org.bluez.Device1": {
                    "Address": "aa:bb:cc:dd:ee:ff",
                    "Name": "MX Master",
                    "Icon": "input-mouse",
                    "Paired": True,
                    "Connected": True,
                },
                "org.bluez.Battery1": {"Percentage": 65},
            },
            lambda props, key, default: props.get(key, default),
        )
        self.assertEqual(dev_on["name"], "MX Master")
        self.assertEqual(dev_on["kind"], "mouse")
        self.assertEqual(dev_on["percentage"], 65)
        self.assertEqual(
            bluetooth_agent.validate_device_path(
                "/org/bluez/hci0/dev_AA_BB_CC_DD_EE_FF", "/org/bluez/hci0"
            ),
            "/org/bluez/hci0/dev_AA_BB_CC_DD_EE_FF",
        )
        for bad_path in (
            "/org/bluez/hci1/dev_AA_BB_CC_DD_EE_FF",
            "/org/bluez/hci0/invalid",
            "../dev_AA_BB_CC_DD_EE_FF",
            "",
        ):
            with self.assertRaises(ValueError):
                bluetooth_agent.validate_device_path(bad_path, "/org/bluez/hci0")


class TestContentTypesAndWidgets(unittest.TestCase):
    def test_image_type_and_image_path(self):
        self.assertEqual(content_types.image_type(b"\x89PNG\r\n\x1a\nrest"), ("image/png", "png"))
        self.assertEqual(content_types.image_type(b"\xff\xd8\xff\xe0"), ("image/jpeg", "jpg"))
        self.assertEqual(content_types.image_type(b"GIF87a..."), ("image/gif", "gif"))
        self.assertEqual(content_types.image_type(b"GIF89a..."), ("image/gif", "gif"))
        self.assertEqual(content_types.image_type(b"BM1234"), ("image/bmp", "bmp"))
        self.assertEqual(content_types.image_type(b"RIFF\x00\x00\x00\x00WEBP"), ("image/webp", "webp"))
        for bad in (b"", b"RIFF\x00\x00\x00\x00WAVE", b"<svg></svg>"):
            with self.assertRaises(ValueError):
                content_types.image_type(bad)

        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp).resolve()
            png = base / "wall.PNG"
            png.write_bytes(b"\x89PNG\r\n\x1a\n")
            self.assertEqual(content_types.image_path(str(png)), str(png))

            loop_a = base / "loop_a.png"
            loop_b = base / "loop_b.png"
            os.symlink(loop_b, loop_a)
            os.symlink(loop_a, loop_b)
            with self.assertRaisesRegex(ValueError, "symlink loop"):
                content_types.image_path(str(loop_a))

            for bad_path in ("relative/wall.png", str(base / "wall.svg"), str(base / "bad\n.png"), ""):
                with self.assertRaises(ValueError):
                    content_types.image_path(bad_path)

    def test_desktop_widgets_validation_patch_and_merge(self):
        valid = {
            "type": "clock",
            "output": "eDP-1",
            "x": 0.1,
            "y": 0.2,
            "width": 320,
            "height": 220,
            "enabled": True,
            "interactive": False,
        }
        cur = desktop_widgets.widgets({"clock_1": valid})
        patch = desktop_widgets.widget_patch("clock_1", {"width": 400, "interactive": True})
        merged = desktop_widgets.merge(cur, patch, "clock_1")
        self.assertEqual(merged["clock_1"]["width"], 400)
        self.assertTrue(merged["clock_1"]["interactive"])

        removed = desktop_widgets.merge(merged, desktop_widgets.widget_patch("clock_1", ""), "clock_1")
        self.assertEqual(removed, {})

        with self.assertRaises(ValueError):
            desktop_widgets.widgets({f"w{i}": valid for i in range(13)})
        with self.assertRaises(ValueError):
            desktop_widgets.widgets({"bad id!": valid})
        with self.assertRaises(ValueError):
            desktop_widgets.widgets({"w1": {**valid, "type": "unknown"}})
        with self.assertRaises(ValueError):
            desktop_widgets.widgets({"w1": {**valid, "width": True}})
        with self.assertRaises(ValueError):
            desktop_widgets.widgets({"w1": {**valid, "x": float("nan")}})
        with self.assertRaises(ValueError):
            desktop_widgets.widgets({"w1": {**valid, "height": 179}})
        with self.assertRaises(ValueError):
            desktop_widgets.widgets({"w1": {**valid, "extra": 1}})


class TestPaletteRender(unittest.TestCase):
    def _sample_palette(self) -> dict[str, str]:
        return {
            "background": "#1e1e2e",
            "panel": "#181825",
            "surface": "#313244",
            "text": "#cdd6f4",
            "accent": "#89b4fa",
            "red": "#f38ba8",
            "green": "#a6e3a1",
            "yellow": "#f9e2af",
            "purple": "#cba6f7",
            "pink": "#f5c2e7",
            "cyan": "#94e2d5",
        }

    def test_contrast_enforcement_and_kitty_rendering(self):
        self.assertEqual(palette_render.hex_to_rgb("#ff0080")[0], 1.0)
        with self.assertRaises(ValueError):
            palette_render.hex_to_rgb("not-hex")

        # Low-contrast text on dark background must be adjusted to meet >= 4.5 WCAG contrast.
        adjusted_fg, changed = palette_render.ensure_contrast("#303040", "#1e1e2e", 4.5)
        self.assertTrue(changed)
        self.assertGreaterEqual(palette_render.contrast_ratio(adjusted_fg, "#1e1e2e"), 4.5)

        # Low-contrast text on light background must also reach >= 4.5.
        adjusted_light, changed_light = palette_render.ensure_contrast("#d8d8d8", "#f5f5f5", 4.5)
        self.assertTrue(changed_light)
        self.assertGreaterEqual(palette_render.contrast_ratio(adjusted_light, "#f5f5f5"), 4.5)

        # effective_palette branches
        preset_pal = palette_render.effective_palette(
            {"paletteSource": "preset", "palettePreset": "cat"},
            [{"id": "cat", "colors": self._sample_palette()}],
        )
        self.assertIn("secondaryContainer", preset_pal)
        self.assertEqual(preset_pal["onPrimary"], "#1e1e2e")
        self.assertEqual(
            palette_render.effective_palette({"paletteSource": "wallpaper", "wallpaperPalette": {}}, []),
            {"unsupported": "empty-wallpaper-palette"},
        )
        self.assertEqual(
            palette_render.effective_palette({"paletteSource": "dracula"}, []),
            {"unsupported": "dracula-literals-live-in-qml"},
        )
        with self.assertRaises(ValueError):
            palette_render.effective_palette({"paletteSource": "preset", "palettePreset": "missing"}, [])

        # Full render_details / render_kitty contract
        details = palette_render.render_details(preset_pal)
        colors = details["colors"]
        self.assertEqual(set(colors.keys()), set(palette_render.ORDER))
        self.assertGreaterEqual(palette_render.contrast_ratio(colors["foreground"], colors["background"]), 4.5)
        self.assertGreaterEqual(
            palette_render.contrast_ratio(colors["selection_foreground"], colors["selection_background"]), 4.5
        )
        for idx in (1, 2, 3, 4, 5, 6, 8, 9, 10, 11, 12, 13, 14):
            self.assertGreaterEqual(palette_render.contrast_ratio(colors[f"color{idx}"], colors["background"]), 3.0)
        kitty_text = palette_render.render_kitty(preset_pal)
        self.assertTrue(kitty_text.startswith(palette_render.HEADER + "\n"))
        self.assertEqual(len(kitty_text.splitlines()), 1 + len(palette_render.ORDER))

        incomplete = dict(preset_pal)
        del incomplete["red"]
        with self.assertRaises(ValueError):
            palette_render.render_details(incomplete)


class TestImageUtilities(unittest.TestCase):
    def test_command_builder_and_validation(self):
        self.assertEqual(
            image_utilities.command("palette", "/in.png", "/out.png", {"theme": "catppuccin-mocha"}),
            ["convert", "/in.png", "--theme", "catppuccin-mocha", "--output", "/out.png", "--preview", "false"],
        )
        self.assertEqual(
            image_utilities.command("upscale", "/in.png", "/out.png", {"scale": 3}),
            ["upscale", "/in.png", "--scale", "3", "--output", "/out.png", "--preview", "false"],
        )
        self.assertEqual(
            image_utilities.command("extract", "/in.png", "/out.png", {"colors": 6}),
            ["extract", "/in.png", "--colors", "6"],
        )
        self.assertEqual(
            image_utilities.command("brightness", "/in.png", "/out.png", {"amount": 1.5}),
            ["effects", "br", "/in.png", "--factor", "1.5", "--output", "/out.png", "--preview", "false"],
        )
        self.assertEqual(
            image_utilities.command("saturation", "/in.png", "/out.png", {"amount": 20}),
            ["effects", "saturation", "/in.png", "--percentage", "20", "--output", "/out.png", "--preview", "false"],
        )
        self.assertEqual(
            image_utilities.command("resize", "/in.png", "/out.png", {"dimensions": "1920x1080"}),
            ["resize", "/in.png", "--dimensions", "1920x1080", "--output", "/out.png", "--preview", "false"],
        )
        self.assertEqual(
            image_utilities.command("grayscale", "/in.png", "/out.png", {}),
            ["effects", "grayscale", "/in.png", "--output", "/out.png", "--preview", "false"],
        )
        self.assertEqual(
            image_utilities.command("invert", "/in.png", "/out.png", {}),
            ["invert", "/in.png", "--output", "/out.png", "--preview", "false"],
        )
        self.assertEqual(
            image_utilities.command("pixelate", "/in.png", "/out.png", {"amount": 8}),
            ["pixelate", "/in.png", "--scale", "8", "--output", "/out.png", "--preview", "false"],
        )

        for op, opts in (
            ("bogus", {}),
            ("palette", {"theme": "../etc/passwd"}),
            ("upscale", {"scale": 5}),
            ("upscale", {"scale": True}),
            ("extract", {"colors": 1}),
            ("brightness", {"amount": True}),
            ("resize", {"dimensions": "0x1080"}),
            ("resize", {"dimensions": "1920x1080;rm -rf /"}),
        ):
            with self.assertRaises(ValueError):
                image_utilities.command(op, "/in.png", "/out.png", opts)

    def test_save_uses_exclusive_create_and_requires_png(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp).resolve()
            src = base / "preview.png"
            src.write_bytes(b"\x89PNG\r\n\x1a\npayload")
            util = image_utilities.ImageUtilities(None, None, None)
            util.state["images"] = [{"path": str(src), "url": src.as_uri(), "name": src.name}]

            dest = base / "exported.png"
            msg = util.save(str(src), str(dest))
            self.assertIn(str(dest), msg)
            self.assertEqual(dest.read_bytes(), b"\x89PNG\r\n\x1a\npayload")

            with self.assertRaises(FileExistsError):
                util.save(str(src), str(dest))
            with self.assertRaises(ValueError):
                util.save(str(src), str(base / "exported.jpg"))


class TestCommandOutputDetachedLogDeployRuntimeAndTone(unittest.TestCase):
    def test_command_output_capture_bounds_and_text_normalization(self):
        proc = subprocess.Popen(
            [sys.executable, "-c", "import sys; sys.stdout.write('A'*200); sys.stderr.write('B'*200)"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        deadline = time.monotonic() + 5.0
        out, err, overflow = command_runner.capture(proc, lambda: max(0.05, deadline - time.monotonic()), limit=64)
        self.assertTrue(overflow)
        self.assertEqual(len(out) + len(err), 64)
        self.assertEqual(proc.returncode, 0)

        self.assertEqual(command_runner.text(b"a\r\nb\rc\xff"), "a\nb\nc\ufffd")

    def test_detached_log_truncates_with_marker_at_cap(self):
        with tempfile.TemporaryDirectory() as tmp:
            log_path = Path(tmp) / "job.log"
            fd = os.open(log_path, os.O_RDWR | os.O_CREAT | os.O_TRUNC, 0o600)
            try:
                small_cap = len(detached_log.MARKER) + 16
                with mock.patch.object(detached_log, "MAX_LOG", small_cap):
                    sink = detached_log.LimitedLog(fd)
                    sink.write(b"0123456789abcdef")
                    self.assertFalse(sink.truncated)
                    sink.write(b"X" * 200)
                    self.assertTrue(sink.truncated)
                    sink.write(b"IGNORED_AFTER_TRUNCATION")
            finally:
                os.close(fd)

            content = log_path.read_bytes()
            self.assertEqual(len(content), small_cap)
            self.assertTrue(content.endswith(detached_log.MARKER))
            self.assertNotIn(b"IGNORED_AFTER_TRUNCATION", content)

    def test_deploy_runtime_version_and_candidates(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp).resolve()
            fake_qs = base / "quickshell"
            fake_qs.write_text("#!/bin/sh\necho 'quickshell 0.3.2, revision abc'\n", encoding="utf-8")
            fake_qs.chmod(fake_qs.stat().st_mode | stat.S_IXUSR)
            self.assertEqual(deploy_runtime.version(fake_qs), (0, 3, 2))

            bad_qs = base / "bad-qs"
            bad_qs.write_text("#!/bin/sh\necho 'unknown'\nexit 1\n", encoding="utf-8")
            bad_qs.chmod(bad_qs.stat().st_mode | stat.S_IXUSR)
            with self.assertRaises(ValueError):
                deploy_runtime.version(bad_qs)

            alias = base / "qs"
            os.symlink(fake_qs, alias)
            with mock.patch.object(deploy_runtime.shutil, "which", side_effect=[str(fake_qs), str(alias)]):
                found = deploy_runtime.candidates(None, fake_qs)
            self.assertEqual(found, [fake_qs])

            with self.assertRaises(ValueError):
                deploy_runtime.candidates(str(base / "does-not-exist"), None)

    def test_regen_equalizer_test_tone_generates_deterministic_stereo_wav(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "assets").mkdir()
            scripts = root / "scripts"
            scripts.mkdir()
            copy = scripts / "regen_equalizer_test_tone.py"
            copy.write_text((SCRIPTS_DIR / "regen_equalizer_test_tone.py").read_text(encoding="utf-8"), encoding="utf-8")
            res = subprocess.run([sys.executable, str(copy)], capture_output=True, text=True, check=False)
            self.assertEqual(res.returncode, 0, res.stderr)

            wav_path = root / "assets" / "equalizer-test.wav"
            expected_frames = sum(int(d * regen_equalizer_test_tone.RATE) for d, _, _ in regen_equalizer_test_tone.SEGMENTS)
            with wave.open(str(wav_path), "rb") as stream:
                self.assertEqual(stream.getnchannels(), 2)
                self.assertEqual(stream.getsampwidth(), 2)
                self.assertEqual(stream.getframerate(), regen_equalizer_test_tone.RATE)
                self.assertEqual(stream.getnframes(), expected_frames)
                raw = stream.readframes(expected_frames)
            # First segment (0.75 s) is left-only: right channel samples must be 0, left non-zero.
            first_n = int(0.75 * regen_equalizer_test_tone.RATE)
            left_peak = max(abs(int.from_bytes(raw[i * 4 : i * 4 + 2], "little", signed=True)) for i in range(0, first_n, 100))
            right_peak = max(abs(int.from_bytes(raw[i * 4 + 2 : i * 4 + 4], "little", signed=True)) for i in range(0, first_n, 100))
            self.assertGreater(left_peak, 1000)
            self.assertEqual(right_peak, 0)


if __name__ == "__main__":
    unittest.main()
