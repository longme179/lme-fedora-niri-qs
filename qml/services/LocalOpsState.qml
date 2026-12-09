// SPDX-License-Identifier: AGPL-3.0-or-later
// Role: LocalOpsState.qml (Q6 leg 2b) — one-shot owner for calculator, clipboard copy, notes, notifications, and launchpad.
// REL: scripts/local_ops.py (--op <op> --payload <json>);
//      qml/services/ShellState.qml (routes local/launchpad actions here).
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
    readonly property bool settingsApp: Quickshell.env("LME_SHELL_SETTINGS") === "1"
    property var runner  // (argv, seconds, done) => void — done(ok, stdout); tests inject
    property var toolQueue: []
    property bool toolBusy: false

    property var launchpadJobs: ({})
    property var notificationHistory: ([])
    property bool historyLoaded: false

    readonly property string scriptPath: Quickshell.shellPath("scripts/local_ops.py")
    readonly property var handledActions: [
        "calculate", "copyText", "notesInit", "notificationSave", "notifyTest", "launchpadRun", "launcherHistoryClear", "launch"
    ]

    Component.onCompleted: if (!inert && !settingsApp) loadNotifications()

    property Process tool: Process {
        id: localTool
        stdinEnabled: false
        property var reply: null
        property string collected: ""
        property bool startedOnce: false
        property bool timedOut: false
        stdout: SplitParser { onRead: line => { localTool.collected += line + "\n"; } }
        stderr: SplitParser { onRead: line => { } }
        onStarted: startedOnce = true
        onExited: (code, status) => {
            toolWatchdog.stop();
            const done = localTool.reply;
            localTool.reply = null;
            const ok = code === 0 && localTool.startedOnce && !localTool.timedOut;
            root.toolBusy = false;
            if (done) done(ok, localTool.collected);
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

    function loadNotifications() {
        runTool(["python3", "-u", scriptPath, "--op", "notificationLoad", "--payload", "{}"], 10, (ok, text) => {
            const parsed = parseReply(text);
            if (ok && parsed && parsed.ok === true && Array.isArray(parsed.notificationHistory)) {
                root.notificationHistory = parsed.notificationHistory;
            }
            root.historyLoaded = true;
        });
    }

    function handles(action) {
        return handledActions.includes(action);
    }

    function canRoute(action, payload, context) {
        return !inert && handles(action) && (!settingsApp || action === "launchpadRun" || action === "launcherHistoryClear" || action === "notifyTest");
    }

    function perform(action, request, done, context) {
        const payload = Object.assign({}, request || {});
        if (action === "launchpadRun" && payload.id !== undefined) {
            const nextJobs = Object.assign({}, root.launchpadJobs || {});
            nextJobs[String(payload.id)] = {running: true, log: ""};
            root.launchpadJobs = nextJobs;
        }
        runTool(["python3", "-u", scriptPath, "--op", action, "--payload", JSON.stringify(payload)], 15, (ok, text) => {
            const parsed = parseReply(text);
            if (parsed && typeof parsed === "object") {
                if (parsed.notificationHistory !== undefined) root.notificationHistory = parsed.notificationHistory;
                if (parsed.job !== undefined && payload.id !== undefined) {
                    const nextJobs = Object.assign({}, root.launchpadJobs || {});
                    nextJobs[String(payload.id)] = parsed.job;
                    root.launchpadJobs = nextJobs;
                }
            }
            if (!ok || !parsed || parsed.ok !== true) {
                if (action === "launchpadRun" && payload.id !== undefined && (!parsed || parsed.job === undefined)) {
                    const nextJobs = Object.assign({}, root.launchpadJobs || {});
                    nextJobs[String(payload.id)] = {running: false, exitCode: 1, log: (parsed && parsed.message) || ""};
                    root.launchpadJobs = nextJobs;
                }
                if (done) done(false, (parsed && parsed.message) ? parsed.message : "Local operation failed.");
                return;
            }
            const extra = (action === "calculate" && parsed.query !== undefined) ? {query: parsed.query} : undefined;
            if (done) done(true, parsed.message || "", extra);
        });
    }
}
