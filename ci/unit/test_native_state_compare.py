"""Unit contract for NativeState.compareSections, the Q1-Q4 A/B drift counter.

#211 passed --no-system-probes to the backend of every real session (ShellState.qml):
the snapshot keeps the section keys but carries null for audio / microphone / network /
powerProfile. The compare read `left[field]` on that null, so it threw a TypeError on
every 2 s snapshot and ShellState.accept() never reached `backendReady = true`
(same-boot stand-in A/B, 2026-12-02). The function is plain JS inside the QML
singleton: this contract runs its real source text in node against fixture payloads,
without QML. Where node is not installed the cases SKIP - reported as skipped, never
as passed.
"""
import json
import os
import pathlib
import shutil
import subprocess
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
QML = ROOT / "qml" / "services" / "NativeState.qml"

# The singleton members the function closes over become parameters; each case gets a
# fresh singleton and `calls` is the sequence of snapshots fed to it.
HARNESS = r"""
const cases = JSON.parse(process.env.CASES);
process.stdout.write(JSON.stringify(cases.map(test => {
    const abMismatches = {}, abLastWarn = {}, warnings = [];
    const compare = new Function("abMismatches", "abLastWarn", "console",
        process.env.SRC + "\nreturn compareSections;")(
        abMismatches, abLastWarn, {warn: text => warnings.push(text)});
    const frames = test.calls.map(args => {
        try { return {ok: true, mismatches: compare(...args)}; }
        catch (error) { return {ok: false, error: String(error)}; }
    });
    return {name: test.name, frames, abMismatches, warnings};
})));
"""

# The merged (native) view: the native side owns these sections, the compare is the A/B
# copy that used to be checked against the backend's probes.
NATIVE = {
    "audio": {"available": True, "volume": 0.45, "muted": False},
    "microphone": {"available": True, "volume": 0.6, "muted": True},
    "battery": {"available": True, "percent": 81, "charging": False, "acOnline": False},
    "powerProfile": "balanced",
    "bluetooth": {"available": True, "enabled": True, "adapter": "hci0"},
    "network": {"available": True, "enabled": True, "connected": True, "wifiConnected": True, "ssid": "Lab",
                "strength": 65},
    "peripheralBatteries": [], "memoryTotalGiB": 15.4,
}
# What the backend used to send for the same fields (the probes still on without the flag).
PROBED = {key: (dict(value) if isinstance(value, dict) else value) for key, value in NATIVE.items()}
# The same snapshot with --no-system-probes: keys kept, values null (ci/unit/test_no_system_probes.py).
GATED = dict(PROBED, network=None, audio=None, microphone=None, powerProfile=None, powerProfiles=[])
NIRI = {"available": True, "windows": [], "workspaces": []}


def snapshot(system):
    """A backend message: compareSections reads .system, .apps and .niri of the whole object."""
    return [dict(system=system, apps=[], niri=NIRI), NATIVE, [], NIRI, False]


def compare(cases):
    """Runs [{name, calls}] through the real function text; one result per case."""
    lines = QML.read_text(encoding="utf-8").splitlines()
    start = next((i for i, line in enumerate(lines) if line.startswith("    function compareSections(")), None)
    end = next((i for i in range(start + 1, len(lines)) if lines[i] == "    }"), None) if start is not None else None
    if end is None:
        raise AssertionError("function compareSections not found in qml/services/NativeState.qml - update the extractor")
    env = dict(os.environ, SRC="\n".join(lines[start:end + 1]), CASES=json.dumps(cases))
    run = subprocess.run(["node", "-e", HARNESS], env=env, capture_output=True, text=True, timeout=60)
    if run.returncode != 0:
        raise AssertionError(f"node failed: {run.stderr.strip()[-400:]}")
    return {result["name"]: result for result in json.loads(run.stdout)}


@unittest.skipUnless(shutil.which("node"), "node is not installed: the compareSections source needs a JS engine")
class CompareSectionsTests(unittest.TestCase):
    def assert_clean(self, result):
        for frame in result["frames"]:
            self.assertTrue(frame["ok"], f"{result['name']}: {frame.get('error')}")

    def test_gated_sections_are_skipped(self):
        """--no-system-probes sends null: no throw, no drift counted, nothing warned."""
        gated = compare([{"name": "gated", "calls": [snapshot(GATED), snapshot(GATED)]}])["gated"]
        self.assert_clean(gated)
        self.assertEqual([frame["mismatches"] for frame in gated["frames"]], [{}, {}])
        self.assertEqual(gated["abMismatches"], {})
        self.assertEqual(gated["warnings"], [])

    def test_native_side_not_ready_is_skipped(self):
        """A native model that is still null compares against nothing (the mirror case)."""
        backend = dict(PROBED, powerProfile=None)
        native = dict(NATIVE, audio=None, powerProfile=None)
        calls = [[dict(system=backend, apps=[], niri=NIRI), native, [], NIRI, False]]
        not_ready = compare([{"name": "not ready", "calls": calls}])["not ready"]
        self.assert_clean(not_ready)
        self.assertEqual(not_ready["frames"][0]["mismatches"], {})
        self.assertEqual(not_ready["warnings"], [])

    def test_equal_sections_do_not_count(self):
        """Probes on and in agreement: the counters stay empty."""
        same = compare([{"name": "same", "calls": [snapshot(PROBED), snapshot(PROBED)]}])["same"]
        self.assert_clean(same)
        self.assertEqual(same["abMismatches"], {})
        self.assertEqual(same["warnings"], [])

    def test_real_drift_is_still_counted(self):
        """Skipping null must not skip values: a volume drift counts per snapshot, warns once per 30 s."""
        drifted = dict(PROBED, audio=dict(NATIVE["audio"], volume=0.4))
        drift = compare([{"name": "drift", "calls": [snapshot(drifted), snapshot(drifted)]}])["drift"]
        self.assert_clean(drift)
        self.assertEqual([frame["mismatches"] for frame in drift["frames"]], [{"audio": 1}, {"audio": 1}])
        self.assertEqual(drift["abMismatches"], {"audio": 2})
        self.assertEqual(len(drift["warnings"]), 1)
        self.assertIn("audio drift", drift["warnings"][0])


if __name__ == "__main__":
    unittest.main()
