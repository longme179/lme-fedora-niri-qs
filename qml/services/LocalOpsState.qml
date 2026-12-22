// SPDX-License-Identifier: AGPL-3.0-or-later
// Role: LocalOpsState.qml (Q6 leg 2b) — one-shot owner for calculator, clipboard copy, notes, notifications, and launchpad.
// REL: scripts/local_ops.py (--op <op> --payload <json>);
//      qml/services/ShellState.qml (routes local/launchpad actions here).
// INVARIANT: ZERO ShellState import (composition stays acyclic); demo/preview are inert.
pragma Singleton
pragma ComponentBehavior: Bound
import QtQuick
import Quickshell
import "Calculator.js" as Calculator

QtObject {
    id: root

    readonly property bool inert: SessionEnv.demo
    readonly property bool settingsApp: SessionEnv.settingsApp

    property var launchpadJobs: ({})
    property var notificationHistory: ([])
    property bool historyLoaded: false

    readonly property string scriptPath: Quickshell.shellPath("scripts/local_ops.py")
    readonly property var handledActions: [
        "calculate", "copyText", "notesInit", "notificationSave", "notifyTest", "launchpadRun", "launcherHistoryClear", "launch"
    ]

    Component.onCompleted: if (SessionEnv.liveSession) loadNotifications()

    property CommandRunner toolRunner: CommandRunner {}

    function loadNotifications() {
        toolRunner.dispatchJson("local_ops", ["python3", "-u", scriptPath, "--op", "notificationLoad", "--payload", "{}"], 10000, 0, (ok, parsed) => {
            if (ok && parsed && parsed.ok === true && Array.isArray(parsed.notificationHistory)) {
                root.notificationHistory = parsed.notificationHistory;
            }
            root.historyLoaded = true;
        });
    }

    function handles(action) {
        return handledActions.includes(action);
    }

    function perform(action, request, done, context) {
        const payload = Object.assign({}, request || {});
        if (action === "calculate") {
            const query = payload.query;
            const evaluated = Calculator.evaluate(query);
            if (evaluated.ok) {
                if (done) done(true, evaluated.value, {query: query});
                return;
            }
            if (done) done(false, evaluated.error || "Invalid expression", {query: query});
            return;
        }
        if (action === "launchpadRun" && payload.id !== undefined) {
            const nextJobs = Object.assign({}, root.launchpadJobs || {});
            nextJobs[String(payload.id)] = {running: true, log: ""};
            root.launchpadJobs = nextJobs;
        }
        toolRunner.dispatchJson("local_ops", ["python3", "-u", scriptPath, "--op", action, "--payload", JSON.stringify(payload)], 15000, 0, (ok, parsed) => {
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
