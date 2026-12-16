"""Behavioral regression tests for PR #250 Singularity Closure (C01, S01-S03, Q01-Q03, P01-P03, P2)."""
import importlib.util
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest import mock

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
for _p in (REPO_ROOT / "scripts", REPO_ROOT / "ci", REPO_ROOT / "scripts/perf"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import analyze  # noqa: E402
import deploy_niri  # noqa: E402
import deploy_niri_tree  # noqa: E402
import probe as perf_probe  # noqa: E402
import run as perf_run  # noqa: E402
import sampler as perf_sampler  # noqa: E402
import vpn_app_sync  # noqa: E402
import vpn_control  # noqa: E402
import vpn_presets  # noqa: E402


def _read(rel: str) -> str:
    return (REPO_ROOT / rel).read_text(encoding="utf-8")


SAMPLE_CA = "-----BEGIN CERTIFICATE-----\nMIIFakeCaCert==\n-----END CERTIFICATE-----"


class TestLaneASecurity(unittest.TestCase):
    def test_s01_ovpn_sanitizer_blocks_quoted_and_dangerous_directives(self):
        bypasses = [
            '"script-security" 2',
            "'up' /bin/sh -c id",
            '"--plugin" /tmp/evil.so',
            "config /etc/passwd",
            "cd /tmp",
            "writepid /tmp/vpn.pid",
            "redirect-private def1",
            'pull-filter ignore "route"',
            "dns server 1 address 9.9.9.9",
            "ifconfig 10.0.0.2 10.0.0.1",
            "auth-user-pass /etc/shadow",
            "ca /etc/ssl/private.pem",
        ]
        raw = "\n".join([
            "client",
            "dev tun",
            "proto udp",
            "remote 203.0.113.20 1194",
            "auth-user-pass",
            *bypasses,
            f"<ca>\n{SAMPLE_CA}\n</ca>",
        ])
        clean = vpn_presets.sanitize_ovpn_text(raw)
        for bad in (
            "script-security",
            "/bin/sh",
            "evil.so",
            "/etc/passwd",
            "cd ",
            "writepid",
            "redirect-private",
            "pull-filter",
            "9.9.9.9",
            "ifconfig",
            "/etc/shadow",
            "/etc/ssl/private.pem",
        ):
            self.assertNotIn(bad, clean, f"Bypass leaked through sanitize_ovpn_text: {bad}")
        self.assertIn("remote 203.0.113.20 1194", clean)
        self.assertIn("auth-user-pass\n", clean)
        self.assertIn("route-nopull", clean)

    def test_s01_ovpn_sanitizer_rejects_malformed_quotes(self):
        bad = f'client\nremote 203.0.113.20 1194\n"unclosed\n<ca>\n{SAMPLE_CA}\n</ca>\n'
        with self.assertRaises(ValueError):
            vpn_presets.sanitize_ovpn_text(bad)

    def test_s02_fail_closed_rejects_no_block_ipv6(self):
        with mock.patch.object(vpn_control, "_require_root"):
            with self.assertRaises(ValueError):
                vpn_control._apply_multi_split(
                    ["us:wg0@1.1.1.1"], 1000, fail_closed=True, block_ipv6=False, dry_run=True
                )

    def test_s02_multi_split_populates_routes_before_rule_cleanup_and_preserves_blackhole_on_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            state_path = pathlib.Path(tmp) / "state.json"
            calls = []

            def fake_run(cmd, **kwargs):
                calls.append((list(cmd), kwargs.get("stdin_text", "")))
                return subprocess.CompletedProcess(cmd, 0, "", "")

            with mock.patch.object(vpn_control, "STATE_PATH", state_path), \
                 mock.patch.object(vpn_control, "_require_root"), \
                 mock.patch.object(vpn_control.shutil, "which", side_effect=lambda c: f"/usr/sbin/{c}"), \
                 mock.patch.object(vpn_control, "_run", side_effect=fake_run), \
                 mock.patch.object(vpn_control, "_ensure_slice_cgroups"), \
                 mock.patch.object(vpn_control, "_apply_nft") as nft_mock:
                vpn_control._apply_multi_split(["us:wg_us@1.1.1.1"], 1000, fail_closed=True, block_ipv6=True)
                self.assertTrue(nft_mock.called)
                route_idx = next(i for i, (c, _st) in enumerate(calls) if c[1:3] == ["route", "replace"])
                del_indices = [i for i, (c, st) in enumerate(calls) if "-batch" in c and "rule del prio" in st]
                self.assertTrue(del_indices, "Expected ip -batch rule cleanup after new routes were populated")
                self.assertLess(route_idx, min(del_indices), "Stale ip rules deleted before new routes were populated!")

            # Exception rollback under fail_closed=True must preserve blackhole and NOT delete nft table/rules
            calls.clear()
            with mock.patch.object(vpn_control, "STATE_PATH", state_path), \
                 mock.patch.object(vpn_control, "_require_root"), \
                 mock.patch.object(vpn_control.shutil, "which", side_effect=lambda c: f"/usr/sbin/{c}"), \
                 mock.patch.object(vpn_control, "_run", side_effect=fake_run), \
                 mock.patch.object(vpn_control, "_ensure_slice_cgroups"), \
                 mock.patch.object(vpn_control, "_apply_nft", side_effect=RuntimeError("nft failed")), \
                 mock.patch.object(vpn_control, "_delete_table") as del_tbl_mock, \
                 mock.patch.object(vpn_control, "_clear_ip_rule") as clear_rule_mock:
                with self.assertRaises(RuntimeError):
                    vpn_control._apply_multi_split(["us:wg_us@1.1.1.1"], 1000, fail_closed=True, block_ipv6=True)
                del_tbl_mock.assert_not_called()
                clear_rule_mock.assert_not_called()
                self.assertTrue(any("blackhole" in c for c, _st in calls), "Expected blackhole fallback on fail-closed error")

    def test_s02_p2_resolve_uid_enforces_pkexec_uid_match(self):
        with mock.patch.dict(os.environ, {"PKEXEC_UID": "1000"}, clear=False):
            self.assertEqual(vpn_control.resolve_uid(1000), 1000)
            with self.assertRaises(ValueError):
                vpn_control.resolve_uid(1001)

    def test_s02_p2_vpn_app_sync_checks_symlink_before_unlinking(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = pathlib.Path(tmp) / "victim_dir"
            target.mkdir()
            victim = target / "app-lme_vpn_c_us-foo.desktop"
            victim.write_text(f"{vpn_app_sync.MANAGED_MARKER}\n[Desktop Entry]\n", encoding="utf-8")
            link = pathlib.Path(tmp) / "apps_link"
            os.symlink(target, link)
            res = vpn_app_sync.sync_desktop_wrappers(
                mode="off", app_routes={}, lme_vpn_run="/usr/local/bin/lme-vpn-run", user_apps_dir=link
            )
            self.assertTrue(victim.exists(), "vpn_app_sync unlinked files through symlinked user_dir!")
            self.assertEqual(res.get("removed"), [])

    def test_s03_deploy_niri_rejects_dangling_symlinks_and_handles_symlink_loops(self):
        with tempfile.TemporaryDirectory() as tmp:
            niri_dir = pathlib.Path(tmp) / "niri"
            niri_dir.mkdir()
            cfg = niri_dir / "config.kdl"
            cfg.write_text('binds { Mod+T { spawn "kitty"; } }\n', encoding="utf-8")

            # Dangling symlink for managed deploy file
            managed = niri_dir / "lme-shell-deploy.kdl"
            os.symlink(pathlib.Path(tmp) / "outside-target.kdl", managed)
            with self.assertRaises((ValueError, RuntimeError)):
                deploy_niri.plan(cfg, REPO_ROOT, pathlib.Path(tmp) / "lme-shell", "/usr/local/bin/lme-shell", (26, 4))
            managed.unlink()

            # Dangling symlink for liquid-blur.kdl inside shell config dir
            shell_cfg = pathlib.Path(tmp) / "lme-shell"
            shell_cfg.mkdir()
            liquid = shell_cfg / "liquid-blur.kdl"
            os.symlink(pathlib.Path(tmp) / "outside-blur.kdl", liquid)
            with self.assertRaises((ValueError, RuntimeError)):
                deploy_niri.plan(cfg, REPO_ROOT, shell_cfg, "/usr/local/bin/lme-shell", (26, 4))
            liquid.unlink()

            # Symlink loop on optional=true include must not crash graph()
            loop_a = niri_dir / "loop_a.kdl"
            loop_b = niri_dir / "loop_b.kdl"
            os.symlink(loop_b, loop_a)
            os.symlink(loop_a, loop_b)
            cfg.write_text('include optional=true "loop_a.kdl"\n', encoding="utf-8")
            docs = deploy_niri_tree.graph(cfg)
            self.assertIn(cfg.resolve(), docs)


class TestLaneBQmlFixes(unittest.TestCase):
    def test_q01_liquid_combobox_root_fix_and_call_sites_migrated(self):
        combo_src = _read("qml/components/LiquidComboBox.qml")
        self.assertIn("property int boundIndex:", combo_src)
        self.assertIn('property: "currentIndex"', combo_src)
        self.assertIn("Binding.RestoreNone", combo_src)
        self.assertIn("onModelChanged:", combo_src)
        self.assertIn("onActivated:", combo_src)

        font_src = _read("qml/components/FontPicker.qml")
        self.assertIn("Qt.binding(() => root.showAllVariants)", font_src)

        # No non-Qt.binding LiquidComboBox outside AudioChoice.qml may retain a raw declarative currentIndex:
        leftover = []
        for p in sorted((REPO_ROOT / "qml").rglob("*.qml")):
            rel = str(p.relative_to(REPO_ROOT))
            if rel == "qml/panels/AudioChoice.qml":
                continue
            text = p.read_text(encoding="utf-8")
            for m in re.finditer(r"\bLiquidComboBox\s*\{", text):
                depth = 1
                pos = m.end()
                while pos < len(text) and depth > 0:
                    if text[pos] == "{":
                        depth += 1
                    elif text[pos] == "}":
                        depth -= 1
                    pos += 1
                block = text[m.start():pos]
                if "Qt.binding(" in block:
                    continue
                # Check top-level (depth 1) currentIndex:
                d = 0
                for idx, ch in enumerate(block):
                    if ch == "{":
                        d += 1
                    elif ch == "}":
                        d -= 1
                    elif d == 1 and block.startswith("currentIndex:", idx):
                        leftover.append(rel)
                        break
        self.assertEqual(leftover, [], f"Unmigrated LiquidComboBox currentIndex bindings: {leftover}")

    def test_q02_notifications_closed_guards_against_stale_watcher(self):
        src = _read("qml/services/Notifications.qml")
        self.assertIn("root.closed(watcher, reason)", src)
        self.assertIn("live[id] !== target", src)

    def test_q03_lock_art_quantizer_handles_image_error(self):
        src = _read("qml/features/lock/LockArtQuantizer.qml")
        self.assertIn("isImageError(loadingUrl)", src)
        self.assertIn("root.hasSample = false", src)

    def test_p2_lock_context_and_equalizer_state(self):
        lock_src = _read("qml/services/LockContext.qml")
        self.assertIn("passwordClearTimer.stop()", lock_src)
        eq_src = _read("qml/services/EqualizerState.qml")
        self.assertIn("committed = Object.assign({}, savedEqData, {pending: false})", eq_src)


class TestLaneCPerfHarness(unittest.TestCase):
    def _make_run_dir(self, tmp, frame_lines=None, rss_kb=250000):
        root = pathlib.Path(tmp)
        (root / "meta.json").write_text(json.dumps({"label": "p01", "epoch_ms": 0, "screen": {"refresh_hz": 120.0}}))
        (root / "records.json").write_text(json.dumps({
            "records": [{"scenario": "s1", "variant": "fast", "rep": 1, "ok": True, "duration_ms": 2000.0,
                         "clicks": [{"t": 1000.5, "tab": "monitor"}], "stalls": [], "react_ms": [12.0],
                         "final_settle_ms": 40.0, "close_ms": 30.0, "open_frame_ms": 30.0, "close_frame_ms": 20.0,
                         "ping_ms": 3.0}],
            "problems": [], "meta": {},
        }))
        threads = [
            {"t": 2000, "kind": "threads", "procs": {"shell": {
                "pid": 41, "rss_kb": rss_kb,
                "threads": {"1": ["quickshell", "R", 70, 30, "do_nanosleep"]},
                "proc": {"child_ms": 0, "voluntary": 10, "nonvoluntary": 0, "sched_ns": 0, "starttime": "12"},
                "thread_extras": {},
            }}},
            {"t": 12000, "kind": "threads", "procs": {"shell": {
                "pid": 41, "rss_kb": rss_kb,
                "threads": {"1": ["quickshell", "R", 170, 80, "do_nanosleep"]},
                "proc": {"child_ms": 0, "voluntary": 50, "nonvoluntary": 0, "sched_ns": 0, "starttime": "12"},
                "thread_extras": {},
            }}},
        ]
        (root / "sampler.jsonl").write_text("".join(json.dumps(t) + "\n" for t in threads))
        probe_dir = root / "probe"
        probe_dir.mkdir(exist_ok=True)
        if frame_lines is not None:
            (probe_dir / "probe.shell.log").write_text("".join(frame_lines))
        return root

    def test_p01_20fps_fails_and_empty_probe_or_zero_rss_is_incomplete(self):
        # 20 FPS (50 ms frame gaps on 120 Hz) must FAIL, never PASS
        with tempfile.TemporaryDirectory() as tmp:
            lines = ["@@PROBE sink epoch=1000 clock=0 t0=0 hires=true\n"] + [
                f"@@PROBE F {1000.0 + i * 50.0:.2f} bar\n" for i in range(8)
            ]
            summary = analyze.summarize(self._make_run_dir(tmp, frame_lines=lines))
            self.assertEqual(summary["verdict"]["verdict"], "FAIL", summary["verdict"])
            self.assertGreater(summary["global"]["frames"]["bar"]["over_16.6"], 0)
            self.assertAlmostEqual(summary["global"]["frames"]["bar"]["frame_ms"]["p99"], 50.0, places=1)

        # Empty probe.shell.log must be INCOMPLETE, never PASS, and markdown must print INCOMPLETE
        with tempfile.TemporaryDirectory() as tmp:
            summary = analyze.summarize(self._make_run_dir(tmp, frame_lines=[]))
            self.assertEqual(summary["verdict"]["verdict"], "INCOMPLETE", summary["verdict"])
            md = analyze.to_markdown(summary)
            self.assertIn("| INCOMPLETE |", md)

        # 0 KB RSS baseline must be INCOMPLETE, never PASS
        with tempfile.TemporaryDirectory() as tmp:
            lines = ["@@PROBE sink epoch=1000 clock=0 t0=0 hires=true\n"] + [
                f"@@PROBE F {1000.0 + i * 8.33:.2f} bar\n" for i in range(6)
            ]
            summary = analyze.summarize(self._make_run_dir(tmp, frame_lines=lines, rss_kb=0))
            self.assertEqual(summary["verdict"]["verdict"], "INCOMPLETE", summary["verdict"])

    def test_p02_scenarios_s2_all_checks_already_before_click(self):
        src = _read("scripts/perf/scenarios.py")
        m = re.search(r'if variant == "all":[\s\S]{0,2000}entry\["react_ms"\]', src)
        self.assertIsNotNone(m)
        block = m.group(0)
        self.assertLess(
            block.index("already ="),
            block.index("at = ctx.click_at(*point)"),
            "S2 all must query `already` BEFORE clicking!",
        )

    def test_p03_sampler_survives_60s_hang_and_put_back_always_restores(self):
        with tempfile.TemporaryDirectory() as tmp:
            args = SimpleNamespace(
                pid=os.getpid(), out=pathlib.Path(tmp), settings=None,
                interval=200, niri_every=100, ping_ms=50, stall_ms=10,
                no_gpu=True, no_niri=True,
            )
            s = perf_sampler.Sampler(args)
            s.env = dict(os.environ)

            class HungProc:
                returncode = -9

                def __init__(self):
                    self.killed = False
                    self.calls = 0

                def communicate(self, timeout=None):
                    self.calls += 1
                    if self.calls <= 2:
                        raise subprocess.TimeoutExpired(cmd="qs", timeout=timeout)
                    return ("", "")

                def kill(self):
                    self.killed = True
                    s.stop_event.set()

                def wait(self, timeout=None):
                    return -9

            hung = HungProc()
            with mock.patch.object(perf_sampler.subprocess, "Popen", return_value=hung), \
                 mock.patch.object(s, "take_stack", return_value="stack-1.txt"):
                s.ping_loop()
            s.write.handle.close()
            self.assertTrue(hung.killed, "Hung ping child was not killed after 60s timeout")
            lines = [json.loads(line) for line in (pathlib.Path(tmp) / "sampler.jsonl").read_text().splitlines() if line.strip()]
            ping_recs = [r for r in lines if r.get("kind") == "ping"]
            self.assertEqual(len(ping_recs), 1)
            self.assertTrue(ping_recs[0].get("timed_out"))
            self.assertEqual(ping_recs[0].get("stack"), "stack-1.txt")

        # put_back() must still call standin.restore_state() even if helper.wait & inj.close fail
        class StubHelper:
            def __init__(self):
                self.killed = False
                self.waited_after_kill = False

            def poll(self):
                return None

            def terminate(self):
                pass

            def wait(self, timeout=None):
                if not self.killed:
                    raise subprocess.TimeoutExpired(cmd="helper", timeout=timeout)
                self.waited_after_kill = True

            def kill(self):
                self.killed = True

        class FailingInj:
            def release(self):
                raise RuntimeError("release fail")

            def close(self):
                raise RuntimeError("close fail")

        helper = StubHelper()
        with tempfile.TemporaryDirectory() as tmp, \
             mock.patch.object(perf_run.standin, "restore_state", return_value={"ok": True}) as restore_mock, \
             mock.patch.object(perf_run.idlegate, "stop"):
            code = perf_run.put_back(None, FailingInj(), helper, None, None, pathlib.Path(tmp), {}, pathlib.Path(tmp))
            self.assertTrue(helper.killed)
            self.assertTrue(helper.waited_after_kill)
            restore_mock.assert_called_once()
            self.assertNotEqual(code, 0)

    def test_p2_probe_screen_handles_null_logical(self):
        p = perf_probe.Probe({}, pathlib.Path("."), pathlib.Path("."), pathlib.Path("."))
        outputs = {"DP-1": {"logical": None, "modes": [{"refresh_rate": 60000}], "current_mode": 0}}
        with mock.patch.object(perf_probe, "niri", side_effect=[{"name": "DP-1"}, outputs]):
            info = p.screen()
            self.assertIsNone(info["scale"])
            self.assertEqual(info["refresh_hz"], 60.0)


if __name__ == "__main__":
    unittest.main()
