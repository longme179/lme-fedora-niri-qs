"""Contract & UX regression tests for the 2-column Control Center Audio tab."""
import pathlib
import unittest

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]


class AudioMixerRedesignTests(unittest.TestCase):
    def test_two_column_layout_and_minimal_copy(self):
        mixer = (REPO_ROOT / "qml/panels/AudioMixer.qml").read_text(encoding="utf-8")
        hw = (REPO_ROOT / "qml/panels/AudioHardware.qml").read_text(encoding="utf-8")
        route = (REPO_ROOT / "qml/panels/AudioRoute.qml").read_text(encoding="utf-8")

        # Must use a responsive 2-column GridLayout for Devices vs Applications.
        self.assertIn("GridLayout {", mixer)
        self.assertIn("columns: root.width >= 500 ? 2 : 1", mixer)

        # Must eliminate verbose prose / PipeWire internals walls of text.
        for noisy_phrase in (
            "Choose default devices and adjust each app independently.",
            "Output routing is available for reported PipeWire Pulse playback streams.",
            "App sliders appear while audio streams are active.",
        ):
            self.assertNotIn(noisy_phrase, mixer)
        for noisy_hw in (
            "Profile changes can briefly interrupt audio",
            "Read on demand; no background audio polling.",
            "These devices expose no switchable hardware profiles or ports.",
        ):
            self.assertNotIn(noisy_hw, hw)
        self.assertNotIn("Not linked to a reported output", route)

    def test_all_existing_audio_capabilities_and_object_names_preserved(self):
        mixer = (REPO_ROOT / "qml/panels/AudioMixer.qml").read_text(encoding="utf-8")
        hw = (REPO_ROOT / "qml/panels/AudioHardware.qml").read_text(encoding="utf-8")
        route = (REPO_ROOT / "qml/panels/AudioRoute.qml").read_text(encoding="utf-8")

        # Core PipeWire live node bindings & actions remain intact.
        for token in (
            "PwObjectTracker",
            "Pipewire.preferredDefaultAudioSink",
            "Pipewire.preferredDefaultAudioSource",
            "node.audio.volume",
            "node.audio.muted",
            "audioDevicesRefresh",
            'openSettings", {target: "audio"}',
            'togglePanel("equalizer")',
            "AudioHardware",
            "AudioRoute",
            'objectName: "audioRefresh"',
        ):
            self.assertIn(token, mixer, f"Missing capability token {token!r} in AudioMixer.qml")

        # Hardware profiles/ports and error banner contracts preserved.
        for token in (
            'objectName: "audioDeviceError"',
            'objectName: "audioProfile-"',
            'objectName: "audioPort-"',
            'ShellState.run("audioProfile"',
            'ShellState.run("audioPort"',
            "property bool expanded:",
        ):
            self.assertIn(token, hw, f"Missing hardware token {token!r} in AudioHardware.qml")

        # App output routing contract preserved.
        self.assertIn('objectName: "audioRoute-"', route)
        self.assertIn('ShellState.run("audioRoute"', route)


if __name__ == "__main__":
    unittest.main()
