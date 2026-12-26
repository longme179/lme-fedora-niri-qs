// SPDX-License-Identifier: AGPL-3.0-or-later
import QtQuick
import Quickshell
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
    property string expectedCapturePath: ""
    property string lastHandledPath: ""
    property int captureGeneration: 0
    property int retryAttempt: 0
    property var lastCapture: null

    signal closePanelsRequested()
    signal clearStatusRequested()
    signal statusReported(string message, bool isError)
    signal recordStartRequested(var request)
    signal captureSaved(real startedAt, string path)
    signal capturePreviewReady()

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
        windowRetry.stop();
        clearStatusRequested();
        captureGeneration++;
        captureMode = mode;
        expectedCapturePath = "";
        lastCapture = null;
        captureDeadline = Date.now() + 3000;
        captureDelay.restart();
    }

    function launchFlameshot() {
        if (LockState.locked || demo || authenticationActive || shooter.running)
            return;
        captureDeadline = Date.now() + 3000;
        captureStartedAt = Date.now();
        if (captureMode === "window") {
            const home = Quickshell.env("HOME") || "";
            const stamp = Qt.formatDateTime(new Date(), "yyyyMMdd-hhmmss");
            expectedCapturePath = home ? (home + "/Pictures/Screenshots/window-" + stamp + ".png") : "";
            shooter.command = expectedCapturePath
                ? [
                    "sh",
                    "-c",
                    "umask 077; mkdir -p \"$HOME/Pictures/Screenshots\"; exec niri msg action screenshot-window --write-to-disk true --path \"$1\"",
                    "_",
                    expectedCapturePath
                ]
                : [
                    "sh",
                    "-c",
                    "umask 077; mkdir -p \"$HOME/Pictures/Screenshots\"; exec niri msg action screenshot-window --write-to-disk true --path \"$HOME/Pictures/Screenshots/window-$(date +%Y%m%d-%H%M%S).png\""
                ];
        } else {
            expectedCapturePath = "";
            const mode = captureMode === "area" ? "gui" : "full";
            shooter.command = [
                "sh",
                "-c",
                "umask 077; mkdir -p \"$HOME/Pictures/Screenshots\"; exec env XDG_CURRENT_DESKTOP=sway flameshot " + mode + " -p \"$HOME/Pictures/Screenshots\""
            ];
        }
        shooter.running = true;
    }

    function probeLatestCapture(attempt, generation) {
        if (demo || authenticationActive || generation !== captureGeneration)
            return;
        const payload = {sinceMs: captureStartedAt};
        if (expectedCapturePath)
            payload.path = expectedCapturePath;
        if (lastHandledPath)
            payload.excludePath = lastHandledPath;
        helper.dispatchJson(
            "local_ops.py",
            [
                "python3",
                "-u",
                Quickshell.shellPath("scripts/local_ops.py"),
                "--op",
                "latestScreenshot",
                "--payload",
                JSON.stringify(payload)
            ],
            4000,
            65536,
            (ok, data) => {
                if (generation !== root.captureGeneration)
                    return;
                if (ok && data && data.ok && data.found && data.path) {
                    const verifiedPath = String(data.path);
                    root.lastHandledPath = verifiedPath;
                    root.lastCapture = {
                        path: verifiedPath,
                        url: String(data.url || ("file://" + verifiedPath)),
                        name: String(data.name || ""),
                        width: Number(data.width || 0),
                        height: Number(data.height || 0),
                        timestamp: Date.now()
                    };
                    root.captureSaved(root.captureStartedAt, verifiedPath);
                    root.capturePreviewReady();
                    return;
                }
                if (attempt < 3 && root.captureMode === "window") {
                    root.retryAttempt = attempt + 1;
                    windowRetry.restart();
                    return;
                }
                root.lastCapture = null;
            }
        );
    }

    function dismissCapture() {
        captureGeneration++;
        windowRetry.stop();
        lastCapture = null;
    }

    function copyCapture() {
        const cap = lastCapture;
        if (!cap || !cap.path)
            return;
        if (demo) {
            statusReported("Screenshot copied to clipboard", false);
            return;
        }
        helper.dispatch(
            "wl-copy",
            ["sh", "-c", "wl-copy --type image/png < \"$1\" >/dev/null 2>&1", "_", cap.path],
            4000,
            4096,
            (ok, _text, error) => {
                statusReported(
                    ok ? "Screenshot copied to clipboard" : (error || "Failed to copy screenshot"),
                    !ok
                );
            }
        );
    }

    function openCapture() {
        const cap = lastCapture;
        if (!cap || !cap.path)
            return;
        dismissCapture();
        if (demo) {
            statusReported("Opened " + (cap.name || "screenshot"), false);
            return;
        }
        helper.dispatch(
            "gio",
            ["gio", "open", cap.path],
            4000,
            4096,
            (ok, _text, error) => {
                if (!ok)
                    statusReported(error || "Could not open screenshot", true);
            }
        );
    }

    function openCaptureFolder() {
        const cap = lastCapture;
        if (!cap || !cap.path)
            return;
        const slash = cap.path.lastIndexOf("/");
        const dir = slash > 0 ? cap.path.slice(0, slash) : "";
        if (!dir)
            return;
        dismissCapture();
        if (demo) {
            statusReported("Opened screenshots folder", false);
            return;
        }
        helper.dispatch(
            "gio",
            ["gio", "open", dir],
            4000,
            4096,
            (ok, _text, error) => {
                if (!ok)
                    statusReported(error || "Could not open screenshots folder", true);
            }
        );
    }

    function trashCapture() {
        const cap = lastCapture;
        if (!cap || !cap.path)
            return;
        if (demo) {
            dismissCapture();
            statusReported("Screenshot moved to Trash", false);
            return;
        }
        helper.dispatch(
            "gio",
            ["gio", "trash", cap.path],
            4000,
            4096,
            (ok, _text, error) => {
                if (ok) {
                    if (root.lastCapture && root.lastCapture.path === cap.path)
                        root.lastCapture = null;
                    statusReported("Screenshot moved to Trash", false);
                } else {
                    statusReported(error || "Could not move screenshot to Trash", true);
                }
            }
        );
    }

    property CommandRunner helper: CommandRunner {}

    property Timer windowRetry: Timer {
        interval: 250
        repeat: false
        onTriggered: root.probeLatestCapture(root.retryAttempt, root.captureGeneration)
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
            root.probeLatestCapture(0, root.captureGeneration);
        }
    }
}
