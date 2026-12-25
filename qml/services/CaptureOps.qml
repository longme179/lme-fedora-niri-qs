// SPDX-License-Identifier: AGPL-3.0-or-later
import QtQuick
import Quickshell.Io

QtObject {
    id: root
    property bool demo: false
    property bool authenticationActive: false
    property bool panelOpen: false
    property bool overlayVisible: false
    property real captureDeadline: 0
    property real recordDeadline: 0
    property var recordingRequest: ({})
    property string captureMode: "screen"
    property real captureStartedAt: 0

    signal closePanelsRequested()
    signal clearStatusRequested()
    signal statusReported(string message, bool isError)
    signal recordStartRequested(var request)
    signal captureSaved(real startedAt)

    function startRecording(request) {
        if (demo || authenticationActive)
            return;
        closePanelsRequested();
        captureDelay.stop();
        clearStatusRequested();
        recordingRequest = request;
        recordDeadline = Date.now() + 3000;
        recordDelay.restart();
    }

    function takeScreenshot(mode) {
        if (!['screen', 'area', 'window'].includes(mode) || demo || authenticationActive || shooter.running)
            return;
        closePanelsRequested();
        recordDelay.stop();
        clearStatusRequested();
        captureMode = mode;
        captureDeadline = Date.now() + 3000;
        captureDelay.restart();
    }

    function launchFlameshot() {
        if (LockState.locked || demo || authenticationActive || shooter.running)
            return;
        captureDeadline = Date.now() + 3000;
        captureStartedAt = Date.now();
        if (captureMode === "window") {
            shooter.command = [
                "sh",
                "-c",
                "umask 077; mkdir -p \"$HOME/Pictures/Screenshots\"; exec niri msg action screenshot-window --write-to-disk true --path \"$HOME/Pictures/Screenshots/window-$(date +%Y%m%d-%H%M%S).png\""
            ];
        } else {
            const mode = captureMode === "area" ? "gui" : "full";
            shooter.command = [
                "sh",
                "-c",
                "umask 077; mkdir -p \"$HOME/Pictures/Screenshots\"; exec env XDG_CURRENT_DESKTOP=sway flameshot " + mode + " -p \"$HOME/Pictures/Screenshots\""
            ];
        }
        shooter.running = true;
    }

    property Timer recordDelay: Timer {
        interval: 80
        onTriggered: {
            if (LockState.locked || root.authenticationActive || root.panelOpen)
                return;
            if (root.overlayVisible) {
                if (Date.now() < root.recordDeadline)
                    restart();
                else
                    root.statusReported("Recording cancelled: the overlay did not close", false);
                return;
            }
            root.recordStartRequested(root.recordingRequest);
        }
    }

    property Timer captureDelay: Timer {
        interval: 250
        onTriggered: {
            if (LockState.locked || root.authenticationActive || root.panelOpen)
                return;
            if (root.overlayVisible) {
                if (Date.now() < root.captureDeadline)
                    restart();
                else
                    root.statusReported("Capture cancelled: the overlay did not close", false);
                return;
            }
            root.launchFlameshot();
        }
    }

    property Process shooter: Process {
        onExited: exitCode => {
            root.captureDeadline = 0;
            if (exitCode !== 0) {
                const msg = root.captureMode === "window"
                    ? "Window screenshot failed. Focus a window and try again."
                    : "Screenshot failed. Install Flameshot or check the shell log.";
                root.statusReported(msg, true);
                return;
            }
            root.captureSaved(root.captureStartedAt);
        }
    }
}
