pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Io
Singleton {
    id: root
    property int refs: 0
    property var bars: Array(16).fill(0)
    property string error: ""
    property bool failed: false
    property bool stopping: false
    readonly property bool wanted: refs > 0 && !failed && !ShellState.demo && !ShellState.settingsApp
        && !ShellState.batterySaverActive && ShellState.preferences.audioVisualizer === true
    function addRef() { if (!refs) { failed=false; error=""; } refs++; }
    function removeRef() { refs=Math.max(0,refs-1); if(!refs) bars=Array(16).fill(0); }
    function sync() {
        if (!bridge) return;
        if (!wanted && bridge.running) { stopping = true; bridge.running = false; }
        else if (wanted && !bridge.running && !stopping) bridge.running = true;
    }
    onWantedChanged: sync()
    Component.onCompleted: sync()
    function frame(line) {
        const parts = String(line).trim().replace(/^;+|;+$/g, "").split(";");
        if (parts.length !== 16) return null;
        const values = [];
        for (let i = 0; i < 16; i++) {
            const value = Number(parts[i]);
            if (!isFinite(value)) return null;
            values.push(Math.max(0, Math.min(100, value)) / 100);
        }
        return values;
    }
    Process {
        id: bridge
        command: ["cava", "-p", Quickshell.shellPath("config/cava-visualizer.config")]
        property bool everStarted: false
        onStarted: everStarted = true
        stdout: SplitParser { onRead: line => { const values = root.frame(line); if (values) root.bars = values; } }
        onExited: {
            const expected = root.stopping;
            root.stopping = false;
            if (!everStarted) { root.error = "Install cava to enable the audio visualizer"; root.failed = true; }
            else if (expected) Qt.callLater(root.sync);
            else if (root.wanted) { root.error = "Audio visualizer stopped"; root.failed = true; }
        }
        onRunningChanged: {
            if (!running && !everStarted && !root.stopping && !root.failed && root.wanted) {
                root.error = "Install cava to enable the audio visualizer";
                root.failed = true;
            }
        }
    }
}
