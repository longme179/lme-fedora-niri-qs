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
    property int retries: 0
    readonly property bool wanted: refs > 0 && !failed && !ShellState.demo && !ShellState.settingsApp
        && AmbientPower.overlayActive && ShellState.preferences.audioVisualizer === true

    function resetBars() {
        bars = Array(16).fill(0);
    }
    function addRef() {
        if (!refs) {
            failed = false;
            error = "";
            retries = 0;
        }
        refs++;
    }
    function removeRef() {
        refs = Math.max(0, refs - 1);
        if (!refs) resetBars();
    }
    function sync() {
        if (!bridge) return;
        if (!wanted) {
            retryTimer.stop();
            resetBars();
            if (bridge.running) {
                stopping = true;
                bridge.running = false;
            }
            return;
        }
        if (!bridge.running && !stopping && !retryTimer.running) bridge.running = true;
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

    Timer {
        id: retryTimer
        interval: 1000
        repeat: false
        onTriggered: root.sync()
    }

    Process {
        id: bridge
        command: ["cava", "-p", Quickshell.shellPath("config/cava-visualizer.config")]
        property bool everStarted: false
        onStarted: everStarted = true
        stdout: SplitParser {
            onRead: line => {
                const values = root.frame(line);
                if (values) {
                    root.retries = 0;
                    root.bars = values;
                }
            }
        }
        onExited: {
            const expected = root.stopping;
            root.stopping = false;
            if (expected) {
                Qt.callLater(root.sync);
                return;
            }
            if (!everStarted) {
                root.error = "Install cava to enable the audio visualizer";
                root.failed = true;
                return;
            }
            if (root.wanted) {
                root.resetBars();
                if (root.retries < 2) {
                    root.retries++;
                    retryTimer.restart();
                } else {
                    root.error = "Audio visualizer stopped";
                    root.failed = true;
                }
            }
        }
        onRunningChanged: {
            if (!running && !everStarted && !root.stopping && !root.failed && root.wanted) {
                root.error = "Install cava to enable the audio visualizer";
                root.failed = true;
            }
        }
    }
}
