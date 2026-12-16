"""Unit tests for the perf CPU verdict contract (CPU plan P0).

These exercise analyze.py's pure aggregation and verdict logic on synthetic run
directories: no shell, no /proc, no Quickshell. They are the contract that a run
with missing CPU data can never be a PASS, that a regression makes the A/B exit
non-zero, that a 60 Hz screen is not judged with the 120 Hz budget, and that a
restarted PID never has its samples silently merged.
"""
import json
import pathlib
import sys
import tempfile
import unittest

HERE = pathlib.Path(__file__).resolve().parents[2] / "scripts" / "perf"
sys.path.insert(0, str(HERE))

import analyze  # noqa: E402


def threads_record(t, pid, gui_ms, render_ms, child_ms=0, voluntary=0, settings_pid=None, settings_ms=None):
    procs = {"shell": {"pid": pid, "rss_kb": 250000,
                       "threads": {"1": ["quickshell", "R", round(gui_ms * 0.7), round(gui_ms * 0.3), "do_nanosleep"],
                                   "7": ["QSGRenderThread", "R", round(render_ms * 0.7), round(render_ms * 0.3), "hrtimer_nanosleep"]},
                       "proc": {"child_ms": child_ms, "voluntary": voluntary, "nonvoluntary": 1, "sched_ns": 0,
                                "starttime": "12"},
                       "thread_extras": {}}}
    if settings_pid is not None:
        procs["settings"] = {"pid": settings_pid, "rss_kb": 120000,
                             "threads": {"1": ["quickshell", "R", round(settings_ms * 0.7), round(settings_ms * 0.3), "do_nanosleep"]},
                             "proc": {"child_ms": 0, "voluntary": 0, "nonvoluntary": 0, "sched_ns": 0, "starttime": "34"},
                             "thread_extras": {}}
    return {"t": t, "kind": "threads", "procs": procs}


class RunDir:
    """A minimal run directory: meta.json + empty records.json + sampler.jsonl."""

    def __init__(self, refresh_hz=120.0, threads_lines=(), records=None, label="unit", frame_lines=None):
        self.dir = tempfile.mkdtemp(prefix="lme-perf-unit-")
        root = pathlib.Path(self.dir)
        # epoch_ms 0: the warm boundary falls at 0 so the synthetic threads records
        # (written in small epoch-ms numbers) all count as post-warm-up samples.
        meta = {"label": label, "epoch_ms": 0,
                "screen": {"refresh_hz": refresh_hz} if refresh_hz else {}}
        (root / "meta.json").write_text(json.dumps(meta))
        (root / "records.json").write_text(json.dumps({"records": records or [], "problems": [], "meta": {}}))
        (root / "sampler.jsonl").write_text("".join(json.dumps(line) + "\n" for line in threads_lines))
        if frame_lines is None and isinstance(refresh_hz, (int, float)) and refresh_hz > 0:
            step = 1000.0 / float(refresh_hz)
            frame_lines = ["@@PROBE sink epoch=1000 clock=0 t0=0 hires=true\n"] + [
                f"@@PROBE F {1000.0 + i * step:.2f} bar\n" for i in range(6)
            ]
        if frame_lines is not None:
            probe_dir = root / "probe"
            probe_dir.mkdir(exist_ok=True)
            (probe_dir / "probe.shell.log").write_text("".join(frame_lines))

    def summary(self):
        return analyze.summarize(self.dir)


class TestCpuAggregation(unittest.TestCase):
    def test_delta_of_one_process(self):
        run = RunDir(threads_lines=[
            threads_record(1000, 41, gui_ms=100.0, render_ms=50.0, child_ms=10.0, voluntary=100),
            threads_record(11000, 41, gui_ms=1100.0, render_ms=550.0, child_ms=110.0, voluntary=1100),
        ])
        cpu = run.summary()["global"]["cpu"]
        shell = cpu["processes"]["shell"]
        self.assertTrue(cpu["complete"])
        self.assertEqual(shell["cpu_core_ms"], 1500.0)          # (1100+550) - (100+50)
        self.assertEqual(shell["gui_thread_ms"], 1000.0)
        self.assertEqual(shell["render_thread_ms"], 500.0)
        self.assertEqual(shell["child_cpu_ms"], 100.0)
        self.assertAlmostEqual(shell["cpu_percent_one_core"], 15.0, places=2)   # 1500/10000
        self.assertEqual(shell["wakeups_per_s"], 100.0)          # 1000 switches / 10 s

    def test_pid_restart_is_flagged_not_merged(self):
        run = RunDir(threads_lines=[
            threads_record(1000, 41, 100.0, 50.0),
            threads_record(6000, 41, 600.0, 300.0),
            threads_record(7000, 99, 10.0, 5.0),                 # the shell died and came back
            threads_record(12000, 99, 400.0, 200.0),
        ])
        summary = run.summary()
        cpu = summary["global"]["cpu"]
        self.assertTrue(cpu["processes"]["shell"]["pid_restarts"])
        self.assertEqual(summary["verdict"]["verdict"], "INCOMPLETE")
        self.assertTrue(any("restarted" in reason for reason in summary["verdict"]["incomplete"]))

    def test_no_samples_is_incomplete_never_pass(self):
        run = RunDir(threads_lines=[])
        summary = run.summary()
        self.assertEqual(summary["verdict"]["verdict"], "INCOMPLETE")
        self.assertTrue(any("CPU samples" in reason for reason in summary["verdict"]["incomplete"]))


class TestFrameBudget(unittest.TestCase):
    def test_budget_follows_refresh(self):
        self.assertEqual(analyze.frame_budget({"screen": {"refresh_hz": 120.0}}), 8.33)
        self.assertEqual(analyze.frame_budget({"screen": {"refresh_hz": 60.0}}), 16.67)

    def test_missing_or_bogus_refresh_is_none(self):
        for meta in ({}, {"screen": {}}, {"screen": {"refresh_hz": None}}, {"screen": {"refresh_hz": 0}},
                     {"screen": {"refresh_hz": "fast"}}, None):
            self.assertIsNone(analyze.frame_budget(meta))

    def test_missing_refresh_makes_incomplete(self):
        run = RunDir(refresh_hz=None, threads_lines=[
            threads_record(1000, 41, 100.0, 50.0),
            threads_record(11000, 41, 200.0, 100.0),
        ])
        summary = run.summary()
        self.assertEqual(summary["verdict"]["verdict"], "INCOMPLETE")
        self.assertTrue(any("refresh_hz" in reason for reason in summary["verdict"]["incomplete"]))
        self.assertIn("no usable refresh_hz", json.dumps(summary["criteria"]))


class TestVerdict(unittest.TestCase):
    def healthy_lines(self, gui=100.0, render=50.0):
        # t starts past the warm boundary (the first record's click, t=1000.5): the analyzer
        # only counts CPU samples of the warm shell, like a live run after warm-up.
        return [threads_record(2000, 41, gui, render), threads_record(12000, 41, gui + 500, render + 250)]

    def healthy_records(self):
        # Enough shape for every criterion to have data: one S1 rep that ended fine,
        # with one click whose frame was measured (input -> first visual feedback).
        return [{"scenario": "s1", "variant": "fast", "rep": 1, "ok": True, "duration_ms": 2000.0,
                 "clicks": [{"t": 1000.5, "tab": "monitor"}], "stalls": [], "react_ms": [12.0],
                 "final_settle_ms": 40.0, "close_ms": 30.0, "open_frame_ms": 30.0, "close_frame_ms": 20.0,
                 "ping_ms": 3.0}]

    def test_healthy_run_passes(self):
        summary = RunDir(threads_lines=self.healthy_lines(), records=self.healthy_records()).summary()
        self.assertEqual(summary["verdict"]["verdict"], "PASS", summary["verdict"])

    def test_criterion_failure_fails(self):
        # One freeze in the S1 rep: the stall criterion and the S1 criterion both fail.
        records = self.healthy_records()
        records[0]["stalls"] = [[400.0, "cc.build devices"]]
        records[0]["ok"] = False
        summary = RunDir(threads_lines=self.healthy_lines(), records=records).summary()
        self.assertEqual(summary["verdict"]["verdict"], "FAIL")
        self.assertTrue(summary["verdict"]["failed"])

    def test_exit_codes(self):
        self.assertEqual(analyze.verdict_exit({"verdict": "PASS"}), 0)
        self.assertEqual(analyze.verdict_exit({"verdict": "FAIL"}), 1)
        self.assertEqual(analyze.verdict_exit({"verdict": "INCOMPLETE"}), 2)


class TestABRegressions(unittest.TestCase):
    def metrics_summary(self, cpu_percent, gui_ms):
        # A summary whose metrics dict is what analyze would build.
        return {"metrics": {"global.cpu.shell.cpu_percent_one_core": cpu_percent,
                            "global.cpu.shell.gui_thread_ms": gui_ms,
                            "global.stall_max_ms": 20.0,
                            "global.input_to_frame_p95_ms": 30.0,
                            "s4.cycles": 10},
                "run": {"label": "x"},
                "verdict": {"verdict": "PASS", "failed": [], "incomplete": []}}

    def test_regression_beyond_noise_is_listed(self):
        a = self.metrics_summary(10.0, 1000.0)
        b = self.metrics_summary(13.0, 1200.0)                  # +30% CPU, +20% gui ms
        rows = analyze.ab_regressions(a, b)
        keys = [row[0] for row in rows]
        self.assertIn("global.cpu.shell.cpu_percent_one_core", keys)
        self.assertIn("global.cpu.shell.gui_thread_ms", keys)

    def test_jitter_within_noise_is_not_a_regression(self):
        a = self.metrics_summary(10.0, 1000.0)
        b = self.metrics_summary(10.3, 1001.0)                  # +3% < 5%, +1 ms < 2 ms
        self.assertEqual(analyze.ab_regressions(a, b), [])

    def test_improvement_is_never_a_regression(self):
        a = self.metrics_summary(10.0, 1000.0)
        b = self.metrics_summary(5.0, 500.0)
        self.assertEqual(analyze.ab_regressions(a, b), [])

    def test_freeze_reps_and_failed_steps_are_never_skipped(self):
        a = {"metrics": {"s1.fast.freeze_reps": 0, "s3.failed_steps": 0, "s4.close_ms.p95": 10.0, "s1.fast.reps": 10}}
        b = {"metrics": {"s1.fast.freeze_reps": 1, "s3.failed_steps": 2, "s4.close_ms.p95": 11.0, "s1.fast.reps": 20}}
        rows = analyze.ab_regressions(a, b)
        keys = [row[0] for row in rows]
        self.assertIn("s1.fast.freeze_reps", keys)
        self.assertIn("s3.failed_steps", keys)
        self.assertNotIn("s1.fast.reps", keys)
        self.assertNotIn("s4.close_ms.p95", keys)  # +1.0 ms is below the 2.0 ms floor

    def test_frame_gaps_scales_with_60hz_budget(self):
        from types import SimpleNamespace
        events = [SimpleNamespace(epoch=i * 17.0, kind="F", text="bar") for i in range(1, 8)]
        g60 = analyze.frame_gaps(events, since_ms=0.0, budget_ms=16.67)
        self.assertEqual(g60["bar"]["frames"], 6)
        self.assertEqual(g60["bar"]["over_16.6"], 0)
        g120 = analyze.frame_gaps(events, since_ms=0.0, budget_ms=8.33)
        self.assertEqual(g120["bar"]["over_16.6"], 6)


class TestSamplerRecord(unittest.TestCase):
    def test_sim_shaped_thread_record_aggregates(self):
        # The exact shape sim.py writes: the contract between model, sampler and analyzer.
        run = RunDir(threads_lines=[threads_record(1000, 41111, 0.0, 0.0),
                                    threads_record(41000, 41111, 3000.0, 1000.0, child_ms=500.0, voluntary=600)])
        cpu = run.summary()["global"]["cpu"]
        shell = cpu["processes"]["shell"]
        self.assertEqual(shell["gui_thread_ms"], 3000.0)
        self.assertEqual(shell["render_thread_ms"], 1000.0)
        self.assertEqual(shell["child_cpu_ms"], 500.0)
        self.assertEqual(shell["wakeups_per_s"], 15.0)


if __name__ == "__main__":
    unittest.main()
