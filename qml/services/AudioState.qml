// Role: AudioState.qml (audio layer, fan-in 2) — native default sink/source state and the
// audio/backlight control writes (QML-first plan Q1/Q3).
// REL: Quickshell.Services.Pipewire::Pipewire – defaultAudioSink/defaultAudioSource;
// PwNode.audio.muted/.volume (setAverageVolume writes the same scale wpctl prints).
// Quickshell.Io::Process – brightnessctl: quickshell 0.3.2 has no backlight service, so
// writes use brightnessctl while reads come from PlatformState.probeSystem().
// INVARIANT: section shapes and control writes (volume/mute bounds and wpctl --limit 1.0
// clamp) are frozen by tests/test_native_state.py and tests/test_native_controls.py.
// Demo fixtures live in DemoSnapshot.js; this singleton is pure native state + writes.
// Known native edge: an unbound default node cannot be served here.
pragma Singleton
import QtQuick
import Quickshell.Services.Pipewire

QtObject {
    id: root

    // Bind the default nodes: PwNode.audio volume/muted are invalid on unbound nodes.
    property PwObjectTracker tracker: PwObjectTracker {
        objects: [Pipewire.defaultAudioSink, Pipewire.defaultAudioSource]
    }

    readonly property var state: section(Pipewire.defaultAudioSink)
    readonly property var microphone: section(Pipewire.defaultAudioSource)

    // Fired on real volume/mute changes (native, event-driven) so the shell OSD no
    // longer waits for the backend poll; ShellState connects to this signal.
    signal osd(int volume, bool muted)
    signal brightnessWritten(int percent)
    property var previous: null
    onStateChanged: {
        if (previous && previous.available && state.available
                && (previous.volume !== state.volume || previous.muted !== state.muted))
            osd(state.volume, state.muted);
        previous = state;
    }

    function section(node) {
        if (!node || !node.audio || !node.ready) return {available: false, volume: null, muted: false};
        return {available: true, volume: Math.round(node.audio.volume * 100), muted: node.audio.muted};
    }

    // ---- Q3 write path: the router's audio leg. ----

    readonly property var handledActions: ["volume", "mute", "micVolume", "micMute", "brightness"]
    function handles(action) { return handledActions.includes(action); }

    // Percentage bounds + round, or the canonical error.
    // round() is Python's ties-to-even (50.5 -> 50), not Math.round's half-up.
    function percent(value, minimum) {
        if (typeof value !== "number" || !isFinite(value) || value < minimum || value > 100)
            return "Value must be between " + minimum + " and 100";
        return round(value);
    }

    function round(value) {
        const floor = Math.floor(value);
        const diff = value - floor;
        if (diff > 0.5) return floor + 1;
        if (diff < 0.5) return floor;
        return floor % 2 === 0 ? floor : floor + 1;
    }

    function perform(action, request, done, context) {
        if (action === "brightness") {
            const value = percent(request.value, 1);
            if (typeof value !== "number") return done(false, value);
            brightnessTool.dispatch("brightnessctl", ["brightnessctl", "--class=backlight", "set", value + "%"],
                3000, 0, (ok, _text, error, coalesced) => {
                    if (coalesced) return done(true, "");
                    if (!ok) return done(false, error);
                    root.brightnessWritten(value);
                    done(true, "Brightness " + value + "%");
                });
            return;
        }
        const microphone = action.indexOf("mic") === 0;
        const node = microphone ? Pipewire.defaultAudioSource : Pipewire.defaultAudioSink;
        if (!node || !node.audio) return done(false, "No audio device is available");
        if (action === "mute" || action === "micMute") {
            node.audio.muted = !node.audio.muted;
            return done(true, microphone ? "Microphone mute toggled" : "Mute toggled");
        }
        if ("delta" in request) {  // volume only — no microphone delta
            const delta = percent(request.delta, -100);
            if (typeof delta !== "number") return done(false, delta);
            node.audio.volume = clampVolume(node.audio.volume + delta / 100);
            return done(true, "Volume adjusted");
        }
        const value = percent(request.value, 0);
        if (typeof value !== "number") return done(false, value);
        node.audio.volume = clampVolume(value / 100);
        done(true, (microphone ? "Microphone " : "Volume ") + value + "%");
    }

    // wpctl's --limit 1.0: writes clamp at 100%.
    function clampVolume(volume) { return Math.min(1, Math.max(0, volume)); }

    property CommandRunner brightnessTool: CommandRunner { coalesce: true }
}
