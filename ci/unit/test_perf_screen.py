"""Unit tests for the probe's screen read (the @ None Hz fix).

niri's `niri msg --json outputs` carries "current_mode" as an INDEX into the
"modes" list (0 on the owner's machine), and the mode's refresh field is
"refresh_rate" in mHz. The old read expected a dict with a "refresh" key, so
refresh_hz came out None on every live run and the frame criteria never
evaluated. These tests pin the three shapes niri has been observed to emit:
the index form (live), the inline-dict form (defensive) and the missing/empty
forms (must stay None, never a silent 0 Hz or an index error).
"""
import pathlib
import sys
import unittest
from unittest import mock

HERE = pathlib.Path(__file__).resolve().parents[2] / "scripts" / "perf"
sys.path.insert(0, str(HERE))

import probe  # noqa: E402

OUTPUTS_INDEX_FORM = {                       # what the owner's niri emits (live, 2026-12-01)
    "eDP-1": {"name": "eDP-1", "logical": {"x": 0, "y": 0, "width": 1920, "height": 1080, "scale": 1.0},
              "current_mode": 0,
              "modes": [{"width": 1920, "height": 1080, "refresh_rate": 120002, "is_preferred": True},
                        {"width": 1920, "height": 1080, "refresh_rate": 60003, "is_preferred": False}]}}

OUTPUTS_INLINE_DICT = {                      # a niri that inlines the mode object
    "X": {"name": "X", "logical": {"x": 0, "y": 0, "width": 800, "height": 600, "scale": 2.0},
          "current_mode": {"width": 800, "height": 600, "refresh_rate": 59995},
          "modes": []}}

OUTPUTS_NO_MODE = {                          # no mode info at all: refresh must stay None
    "Y": {"name": "Y", "logical": {"x": 0, "y": 0, "width": 640, "height": 480, "scale": 1.0},
          "current_mode": None, "modes": []}}

OUTPUTS_INDEX_OUT_OF_RANGE = {               # a stale index must not raise out of the read
    "Z": {"name": "Z", "logical": {"x": 0, "y": 0, "width": 640, "height": 480, "scale": 1.0},
          "current_mode": 9, "modes": [{"width": 640, "height": 480, "refresh_rate": 60000}]}}


class ProbeStub:
    """A Probe with the niri calls stubbed out; screen() runs for real."""

    def __init__(self, outputs, focused):
        self.env = {}
        self._outputs = outputs
        self._focused = focused

    screen = probe.Probe.screen


def stub_niri(outputs, focused):
    def fake(args, env, timeout=5.0):
        if args == ["focused-output"]:
            return focused
        if args == ["outputs"]:
            return outputs
        raise AssertionError(f"unexpected niri call: {args}")

    return fake


class ScreenRefreshTests(unittest.TestCase):
    def test_index_form_reads_refresh_from_modes(self):
        """The live shape: current_mode is an int index; refresh_rate is mHz."""
        with mock.patch.object(probe, "niri", stub_niri(OUTPUTS_INDEX_FORM, {"name": "eDP-1"})):
            screen = ProbeStub(OUTPUTS_INDEX_FORM, {"name": "eDP-1"}).screen()
        self.assertEqual(screen["refresh_hz"], 120.0)
        self.assertEqual((screen["width"], screen["height"]), (1920, 1080))
        self.assertEqual(screen["name"], "eDP-1")

    def test_inline_dict_form(self):
        """A niri that inlines the mode: the dict path still reads refresh_rate."""
        with mock.patch.object(probe, "niri", stub_niri(OUTPUTS_INLINE_DICT, {"name": "X"})):
            screen = ProbeStub(OUTPUTS_INLINE_DICT, {"name": "X"}).screen()
        self.assertEqual(screen["refresh_hz"], 59.99)   # 59995 mHz, rounded to 2 places
        self.assertEqual(screen["scale"], 2.0)

    def test_no_mode_stays_none(self):
        """No mode info: None, never a silent 0 Hz (0 Hz would poison the budget)."""
        with mock.patch.object(probe, "niri", stub_niri(OUTPUTS_NO_MODE, {"name": "Y"})):
            screen = ProbeStub(OUTPUTS_NO_MODE, {"name": "Y"}).screen()
        self.assertIsNone(screen["refresh_hz"])

    def test_stale_index_stays_none_without_raising(self):
        """An out-of-range index (a hotplug race): None, not an IndexError."""
        with mock.patch.object(probe, "niri", stub_niri(OUTPUTS_INDEX_OUT_OF_RANGE, {"name": "Z"})):
            screen = ProbeStub(OUTPUTS_INDEX_OUT_OF_RANGE, {"name": "Z"}).screen()
        self.assertIsNone(screen["refresh_hz"])

    def test_fallback_refresh_key_still_read(self):
        """A mode dict carrying the old 'refresh' key (other compositors) still reads."""
        outputs = {"W": {"name": "W", "logical": {"width": 800, "height": 600},
                         "current_mode": {"refresh": 143985}, "modes": []}}
        with mock.patch.object(probe, "niri", stub_niri(outputs, {"name": "W"})):
            screen = ProbeStub(outputs, {"name": "W"}).screen()
        self.assertEqual(screen["refresh_hz"], 143.99)


if __name__ == "__main__":
    unittest.main()
