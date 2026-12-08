// Role: SessionState.qml (Q6 leg 2a) — native session/power/settings helpers.
// REL: scripts/idle_control.py (suspend [--no-lock]);
//      qml/services/ShellState.qml (native router for shell + settingsApp desktopEdit).
// INVARIANT: demo/preview/backendDemo stay inert; zero ShellState import.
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
    readonly property var handledActions: ["suspend", "reboot", "poweroff", "logout", "openSettings", "desktopEdit"]
    property var runner  // (argv, seconds, done) => void — done(ok, stdout, stderr); tests inject
    property var toolQueue: []
    property bool toolBusy: false

    property Process tool: Process {
        id: proc
        stdinEnabled: false
        property var reply: null
        property string collectedOut: ""
        property string collectedErr: ""
        property bool startedOnce: false
        property bool timedOut: false
        stdout: SplitParser { onRead: line => { proc.collectedOut += line + "\n"; } }
        stderr: SplitParser { onRead: line => { proc.collectedErr += line + "\n"; } }
        onStarted: startedOnce = true
        onExited: (code, status) => {
            toolWatchdog.stop();
            const done = proc.reply;
            proc.reply = null;
            const ok = code === 0 && proc.startedOnce && !proc.timedOut;
            root.toolBusy = false;
            if (done) done(ok, proc.collectedOut, proc.collectedErr);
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
            if (done) done(false, "", "Session command timed out");
            root.pumpTool();
        }
    }

    function runTool(argv, seconds, done) {
        if (runner) return runner(argv, seconds, done);
        if (toolBusy) { toolQueue.push([argv, seconds, done]); return; }
        toolBusy = true;
        tool.reply = done;
        tool.collectedOut = "";
        tool.collectedErr = "";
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

    function handles(action) {
        return handledActions.indexOf(action) >= 0;
    }

    function canRoute(action, payload, context) {
        return !inert && handles(action);
    }

    function perform(action, request, done, context) {
        if (inert) {
            if (done) done(false, "Session action is disabled in demo mode");
            return;
        }
        const req = request || {};
        const ctx = context || {};
        if (action === "openSettings") {
            const commands = {
                network: "nm-connection-editor",
                bluetooth: "blueman-manager",
                audio: "pavucontrol"
            };
            const target = req.target;
            if (typeof target !== "string" || !commands[target]) {
                if (done) done(false, "Unknown settings panel");
                return;
            }
            Quickshell.execDetached([commands[target]]);
            if (done) done(true, "Opened " + target + " settings");
            return;
        }
        if (action === "desktopEdit") {
            if (!ctx.settingsApp) {
                if (done) done(true, "Desktop edit requested");
                return;
            }
            runTool(["quickshell", "-p", Quickshell.shellPath("shell.qml"), "ipc", "call", "shell", "desktopEdit"], 5, (ok, out, err) => {
                if (!ok || String(out || "").trim() !== "true") {
                    if (done) done(false, "Enable desktop widgets and start the main shell first");
                    return;
                }
                if (done) done(true, "Desktop edit requested");
            });
            return;
        }
        if (action === "logout") {
            runTool(["niri", "msg", "action", "quit", "--skip-confirmation"], 8, (ok, out, err) => {
                if (done) done(ok, ok ? "Logout requested" : (String(err || "").trim() || "Logout failed"));
            });
            return;
        }
        if (action === "reboot" || action === "poweroff") {
            const label = action === "reboot" ? "Reboot" : "Poweroff";
            runTool(["systemctl", action], 8, (ok, out, err) => {
                if (done) done(ok, ok ? (label + " requested") : (String(err || "").trim() || (label + " failed")));
            });
            return;
        }
        if (action === "suspend") {
            const prefs = ctx.preferences || {};
            const noLock = prefs.idleLockBeforeSleep === false;
            const argv = ["python3", "-u", Quickshell.shellPath("scripts/idle_control.py"), "suspend"];
            if (noLock) argv.push("--no-lock");
            runTool(argv, 40, (ok, out, err) => {
                const okMsg = noLock ? "Suspend requested" : "Suspend requested after locking";
                if (done) done(ok, ok ? okMsg : (String(err || "").trim() || "Suspend failed"));
            });
            return;
        }
        if (done) done(false, "Unknown session action");
    }
}
