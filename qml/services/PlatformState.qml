// SPDX-License-Identifier: AGPL-3.0-or-later
// Role: PlatformState.qml (Q6 leg 2b) — one-shot owner for platform probe, displays, battery saver, and glass blur.
// REL: scripts/platform_ops.py (--op <op> --payload <json>);
//      qml/services/ShellState.qml (routes platform/display/saver/glassBlur actions here).
// INVARIANT: ZERO ShellState import (composition stays acyclic); demo/preview/backendDemo are inert.
pragma Singleton
pragma ComponentBehavior: Bound
import QtQuick
import Quickshell
import Quickshell.Io

QtObject {
    id: root

    readonly property bool inert: Quickshell.env("LME_SHELL_DEMO") === "1"
        || Quickshell.env("LME_SHELL_PREVIEW") === "1"
        || Quickshell.env("LME_SHELL_BACKEND_DEMO") === "1"
    property var runner  // (argv, seconds, done) => void — done(ok, stdout); tests inject
    property var toolQueue: []
    property bool toolBusy: false

    property var platform: ({niriVersion: "Checking…", popupBlurSupported: false})
    property var batterySaver: ({active: false, busy: false, error: "", warnings: []})
    property var displays: ({outputs: [], preview: {}})
    property var tempC: null
    property var brightness: ({available: false, percent: null})
    property var charging: null
    property var rfkill: ({softBlocked: false, hardBlocked: false})
    property var processes: []
    property int processCount: 0
    property var recording: ({active: false, owned: false, preparing: false, finishing: false, elapsed: 0, error: ""})
    property bool ready: false

    readonly property string scriptPath: Quickshell.shellPath("scripts/platform_ops.py")
    readonly property string recordingScriptPath: Quickshell.shellPath("scripts/screen_recording.py")
    readonly property var handledActions: [
        "platformRefresh", "displayApply", "displayConfirm", "displayRevert",
        "batterySaver", "glassBlurApply", "powerProfile",
        "poweroff", "reboot", "suspend", "logout", "openSettings", "desktopEdit",
        "recordStart", "recordStop"
    ]

    Component.onCompleted: refresh()

    function refresh() {
        if (!inert) perform("platformRefresh", {}, null, null);
    }

    function probeSystem() {
        if (!inert) perform("systemProbe", {}, null, null);
    }

    function probeProcesses() {
        if (!inert) perform("processTable", {}, null, null);
    }

    property Process tool: Process {
        id: platformTool
        stdinEnabled: false
        property var reply: null
        property string collected: ""
        property bool startedOnce: false
        property bool timedOut: false
        stdout: SplitParser { onRead: line => { platformTool.collected += line + "\n"; } }
        stderr: SplitParser { onRead: line => { } }
        onStarted: startedOnce = true
        onExited: (code, status) => {
            toolWatchdog.stop();
            const done = platformTool.reply;
            platformTool.reply = null;
            const ok = code === 0 && platformTool.startedOnce && !platformTool.timedOut;
            root.toolBusy = false;
            if (done) done(ok, platformTool.collected);
            root.pumpTool();
        }
    }

    property Timer toolWatchdog: Timer {
        onTriggered: {
            const done = tool.reply;
            tool.timedOut = true;
            tool.reply = null;
            tool.running = false;
            root.toolBusy = false;
            if (done) done(false, "");
            root.pumpTool();
        }
    }

    function runTool(argv, seconds, done) {
        if (runner) return runner(argv, seconds, done);
        if (toolBusy) { toolQueue.push([argv, seconds, done]); return; }
        toolBusy = true;
        tool.reply = done;
        tool.collected = "";
        tool.startedOnce = false;
        tool.timedOut = false;
        tool.command = argv;
        tool.running = true;
        toolWatchdog.interval = seconds * 1000;
        toolWatchdog.restart();
    }

    function pumpTool() {
        if (toolBusy || !toolQueue.length) return;
        const next = toolQueue.shift();
        runTool(next[0], next[1], next[2]);
    }

    function parseReply(text) {
        const lines = String(text || "").split("\n").filter(line => line.length > 0);
        if (!lines.length) return null;
        try { return JSON.parse(lines[lines.length - 1]); } catch (_) { return null; }
    }

    property Process recordProcess: Process {
        id: recordProc
        stdinEnabled: true
        property var startDone: null
        property var stopDone: null
        property bool stopRequested: false
        property string lastMessage: ""
        stdout: SplitParser {
            onRead: line => {
                const text = String(line || "").trim();
                if (!text) return;
                let parsed = null;
                try { parsed = JSON.parse(text); } catch (_) { return; }
                if (!parsed || typeof parsed !== "object") return;
                if (parsed.message) recordProc.lastMessage = String(parsed.message);
                const snap = (parsed.recording && typeof parsed.recording === "object") ? parsed.recording : parsed;
                if (snap.active !== undefined || snap.preparing !== undefined || snap.finishing !== undefined || snap.error !== undefined) {
                    root.recording = Object.assign({active: false, owned: false, preparing: false, finishing: false, elapsed: 0, error: ""}, snap);
                }
                if (recordProc.startDone && (root.recording.active || parsed.ok === false)) {
                    const cb = recordProc.startDone;
                    recordProc.startDone = null;
                    const ok = parsed.ok !== false && !!root.recording.active;
                    cb(ok, ok ? (recordProc.lastMessage || "") : (root.recording.error || recordProc.lastMessage || "Recording failed."));
                }
            }
        }
        stderr: SplitParser { onRead: line => { } }
        onExited: (code, status) => {
            const sDone = recordProc.startDone;
            const eDone = recordProc.stopDone;
            recordProc.startDone = null;
            recordProc.stopDone = null;
            recordProc.stopRequested = false;
            if (root.recording && (root.recording.active || root.recording.preparing || root.recording.finishing)) {
                root.recording = Object.assign({}, root.recording, {active: false, owned: false, preparing: false, finishing: false});
            }
            if (sDone) sDone(false, (root.recording && root.recording.error) || recordProc.lastMessage || "Recording failed.");
            if (eDone) {
                const ok = code === 0 && !(root.recording && root.recording.error);
                eDone(ok, ok ? (recordProc.lastMessage || "Recording saved.") : ((root.recording && root.recording.error) || recordProc.lastMessage || "Failed to stop recording."));
            }
        }
    }

    function handles(action) {
        return handledActions.includes(action);
    }

    function canRoute(action, payload, context) {
        return !inert && handles(action);
    }

    function perform(action, request, done, context) {
        const payload = Object.assign({}, request || {});
        if (action === "recordStart") {
            if (recordProcess.running) {
                if (done) done(false, "A shell recording is already preparing or running.");
                return;
            }
            recordProcess.startDone = done || null;
            recordProcess.stopDone = null;
            recordProcess.stopRequested = false;
            recordProcess.lastMessage = "";
            root.recording = {active: false, owned: false, preparing: true, finishing: false, elapsed: 0, error: ""};
            recordProcess.command = ["python3", "-u", recordingScriptPath, "--run-session", "--payload", JSON.stringify(payload)];
            recordProcess.running = true;
            return;
        }
        if (action === "recordStop") {
            if (!recordProcess.running) {
                if (done) done(false, "No recording owned by this shell is running.");
                return;
            }
            recordProcess.stopRequested = true;
            recordProcess.stopDone = done || null;
            root.recording = Object.assign({}, root.recording || {}, {finishing: true});
            recordProcess.write("stop\n");
            return;
        }
        if (action === "batterySaver") {
            root.batterySaver = Object.assign({}, root.batterySaver || {}, {busy: true, error: ""});
        }
        runTool(["python3", "-u", scriptPath, "--op", action, "--payload", JSON.stringify(payload)], 20, (ok, text) => {
            const parsed = parseReply(text);
            if (parsed && typeof parsed === "object") {
                if (parsed.platform !== undefined) root.platform = parsed.platform;
                if (parsed.batterySaver !== undefined) root.batterySaver = parsed.batterySaver;
                if (parsed.displays !== undefined) root.displays = parsed.displays;
                if (parsed.tempC !== undefined) root.tempC = parsed.tempC;
                if (parsed.brightness !== undefined) root.brightness = parsed.brightness;
                if (parsed.charging !== undefined) root.charging = parsed.charging;
                if (parsed.rfkill !== undefined) root.rfkill = parsed.rfkill;
                if (parsed.processes !== undefined) root.processes = parsed.processes;
                if (parsed.processCount !== undefined) root.processCount = parsed.processCount;
            }
            if (!ok || !parsed || parsed.ok !== true) {
                if (action === "batterySaver" && (!parsed || parsed.batterySaver === undefined)) {
                    root.batterySaver = Object.assign({}, root.batterySaver || {}, {
                        busy: false,
                        error: (parsed && parsed.message) ? parsed.message : "Battery saver operation failed."
                    });
                }
                if (done) done(false, (parsed && parsed.message) ? parsed.message : "Platform operation failed.");
                return;
            }
            if (action === "platformRefresh") root.ready = true;
            if (done) done(true, parsed.message || "");
        });
    }
}
