"""Unit tests for the --no-system-probes idle gate (CPU plan P3).

The backend's snapshot() used to fork+exec 4x nmcli + 2x wpctl + busctl on
every poll for sections that NativeState/SystemMerge replace natively (the
native side wins the merge), measured at 2.2-3.2% of one core while idle
plus a stretched poll cadence (P1 session, 2026-12-01). These tests pin the
gate: with the flag the probes never run and the sections are absent/None;
without it the behavior is unchanged; the Wi-Fi panel path (wifi_watching)
still probes; the file-gap sections (tempC/brightness/charging/battery) and
privacy always stay. No real tools are called — the probe methods are
counted through stubs.
"""
import pathlib
import sys
import types
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "scripts"))

import desktop_backend  # noqa: E402


class FakePrefs:
    def __init__(self):
        self.values = {key: False for key in ("surfaceStyle", "mirroringEnabled", "wallpaperPlaylistOutput",
                                              "batterySaverBrightness", "liquidGlass", "niriConfigPath",
                                              "terminal", "wallpaper", "privacyIndicators", "dndWhileSharing",
                                              "weatherAutoLocation", "weatherLocation", "bluetoothAdapter",
                                              "launcherRanking")}
        self.path = pathlib.Path("/tmp/lme-test-prefs/") / "preferences.json"   # never read or written here

    def reload(self):
        pass

    revision = 0


class FakeRunner:
    """A runner that answers availability but never spawns: a probe call is counted, not run."""

    def __init__(self):
        self.calls = []

    def available(self, name):
        return True

    def executable(self, name):
        return f"/usr/bin/{name}"

    def run(self, name, *args, **kwargs):
        self.calls.append(name)
        return ""


def make_backend(**kwargs):
    runner = FakeRunner()
    backend = desktop_backend.DesktopBackend(runner=runner, preferences=FakePrefs(),
                                             apps=types.SimpleNamespace(scan=lambda: []),
                                             proc=pathlib.Path("/proc"), sysfs=pathlib.Path("/sys"),
                                             demo=False, settings_only=False, **kwargs)
    return backend, runner


class NoSystemProbesTests(unittest.TestCase):
    def test_flag_stops_the_idle_probes(self):
        """With --no-system-probes: no nmcli/wpctl/busctl forks; sections absent or None."""
        backend, runner = make_backend(no_system_probes=True)
        with mock.patch.object(backend, "bluetooth", return_value={"available": False, "enabled": False, "adapter": "", "batteries": []}), \
             mock.patch.object(backend, "audio", side_effect=lambda *a, **k: (_ for _ in ()).throw(AssertionError("audio probed"))), \
             mock.patch.object(backend, "network", side_effect=lambda *a, **k: (_ for _ in ()).throw(AssertionError("network probed"))), \
             mock.patch.object(backend, "power_profile", side_effect=lambda: (_ for _ in ()).throw(AssertionError("power_profile probed"))), \
             mock.patch.object(backend, "power_profiles", side_effect=lambda: (_ for _ in ()).throw(AssertionError("power_profiles probed"))):
            backend.wifi_watching = False
            snap = backend.snapshot()
        system = snap["system"]
        self.assertIsNone(system["network"])          # gated off (the merge takes the native side)
        self.assertIsNone(system["audio"])
        self.assertIsNone(system["microphone"])
        self.assertIsNone(system["powerProfile"])    # cache writes explicit nulls
        self.assertEqual(system["powerProfiles"], [])
        # The sections with no native source stay.
        for key in ("tempC", "brightness", "charging", "battery", "recording", "privacy"):
            self.assertIn(key, system, f"{key} must stay with --no-system-probes")

    def test_without_flag_behavior_unchanged(self):
        """Default: the probes still run (one pass of each, sections present)."""
        backend, runner = make_backend()
        with mock.patch.object(backend, "bluetooth", return_value={"available": False, "enabled": False, "adapter": "", "batteries": []}), \
             mock.patch.object(backend, "audio", return_value={"available": False, "volume": None, "muted": False}) as audio, \
             mock.patch.object(backend, "network", return_value={"available": True, "enabled": True}) as network, \
             mock.patch.object(backend, "power_profile", return_value="balanced"), \
             mock.patch.object(backend, "power_profiles", return_value=["power-saver", "balanced", "performance"]):
            snap = backend.snapshot()
        system = snap["system"]
        self.assertIn("network", system)
        self.assertIn("audio", system)
        self.assertEqual(system["powerProfile"], "balanced")
        self.assertEqual(audio.call_count, 2)        # sink + source
        network.assert_called_once_with(details=False)

    def test_wifi_watching_still_probes_with_the_flag(self):
        """The Wi-Fi panel path keeps the backend network section even with the flag."""
        backend, runner = make_backend(no_system_probes=True)
        with mock.patch.object(backend, "bluetooth", return_value={"available": False, "enabled": False, "adapter": "", "batteries": []}), \
             mock.patch.object(backend, "audio", side_effect=lambda *a, **k: (_ for _ in ()).throw(AssertionError("audio probed"))), \
             mock.patch.object(backend, "network", return_value={"available": True, "enabled": True, "saved": []}) as network:
            backend.wifi_watching = True
            snap = backend.snapshot()
        system = snap["system"]
        self.assertIn("network", system)
        network.assert_called_once_with(details=True)

    def test_refresh_action_reprobes_power_once(self):
        """An explicit refresh (power_cache = None) bypasses the 5 s cache but the gate still holds."""
        backend, runner = make_backend(no_system_probes=True)
        with mock.patch.object(backend, "bluetooth", return_value={"available": False, "enabled": False, "adapter": "", "batteries": []}), \
             mock.patch.object(backend, "audio", side_effect=lambda *a, **k: (_ for _ in ()).throw(AssertionError("audio probed"))), \
             mock.patch.object(backend, "network", side_effect=lambda *a, **k: (_ for _ in ()).throw(AssertionError("network probed"))):
            backend.power_cache = None                 # what the refresh action does
            snap = backend.snapshot()
        self.assertIsNone(snap["system"]["powerProfile"])


if __name__ == "__main__":
    unittest.main()
