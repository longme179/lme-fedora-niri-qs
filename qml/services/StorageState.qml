// Role: StorageState.qml (Q6 leg 1) — the shell's single-writer preferences surface.
// REL: scripts/prefs_store.py::Preferences (the standalone locked, validated one-shot store);
//      qml/services/WeatherState.qml (native consumer: weatherSelect);
//      qml/services/ShellState.qml (native "setting" routing + preferences projection);
//      qml/services/EqualizerState.qml + ClipboardState.qml (the FileView + queued-tool
//      pattern this mirrors).
// Both shell.qml and standalone settings.qml read settings.json through a FileView with
// watchChanges (merged over defaults from the initial --read) and write via one-shot
// prefs_store.py runs, so settings.lock flock, reload-under-lock merge, and atomic fsync
// are shared across both processes.
// INVARIANT: demo/preview and Settings-in-demo never persist (inert gates --read and routing).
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
    property var defaults: null
    property string lastValuesJson: ""
    property bool documentSeen: false
    property var values: null  // the watched document; null until the first successful load
    signal applied(var values)  // the applied payload (not the whole document)
    readonly property string settingsPath: (Quickshell.env("XDG_CONFIG_HOME")
        || (Quickshell.env("HOME") + "/.config")) + "/lme-shell/settings.json"
    readonly property var baseArgs: ["python3", "-u", Quickshell.shellPath("scripts/prefs_store.py"),
                                     "--path", settingsPath]

    Component.onCompleted: if (!inert) refresh()

    function publishValues(next) {
        if (!next || typeof next !== "object") return;
        const json = JSON.stringify(next);
        if (json === lastValuesJson) return;
        lastValuesJson = json;
        root.values = next;
    }

    function ensureWatched() {
        if (!documentSeen) {
            documentReader.path = "";
            documentReader.path = root.settingsPath;
        }
    }

    property FileView documentReader: FileView {
        path: root.settingsPath
        watchChanges: true
        printErrors: false
        onFileChanged: reload()
        onLoadFailed: error => {
            if (error === FileViewError.FileNotFound) root.documentSeen = false;
        }
        onLoaded: {
            root.documentSeen = true;
            if (root.defaults === null) return;
            let parsed = null;
            try { parsed = JSON.parse(text()); } catch (error) { parsed = null; }
            if (parsed && typeof parsed === "object") {
                root.publishValues(Object.assign({}, root.defaults, parsed));
            }
        }
    }

    // ---- the writer tool (one-shot Process + watchdog + queue — the eq/clipboard pattern) ----
    property Process tool: Process {
        id: store
        stdinEnabled: false
        property var reply: null
        property string collected: ""
        property bool startedOnce: false
        property bool timedOut: false
        stdout: SplitParser { onRead: line => { store.collected += line + "\n"; } }
        stderr: SplitParser { onRead: line => { } }
        onStarted: startedOnce = true
        onExited: (code, status) => {
            toolWatchdog.stop();
            const done = store.reply;
            store.reply = null;
            const ok = code === 0 && store.startedOnce && !store.timedOut;
            root.toolBusy = false;
            if (done) done(ok, store.collected);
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

    readonly property var handledActions: [
        "setting", "appearanceSave", "appearanceApply", "appearanceDelete",
        "palettePreset", "paletteReset", "settingsExport", "settingsImport"
    ]

    function refresh(done) {
        runTool(baseArgs.concat(["--read", "--ensure"]), 8, (ok, text) => {
            const parsed = parseReply(text);
            if (!ok || !parsed || parsed.ok !== true) {
                if (done) done(false, parsed && parsed.message
                    ? parsed.message : "Settings could not be read. Check the session and local storage.");
                return;
            }
            if (parsed.defaults && typeof parsed.defaults === "object") {
                root.defaults = parsed.defaults;
            }
            if (parsed.preferences && typeof parsed.preferences === "object") {
                publishValues(parsed.preferences);
            }
            ensureWatched();
            if (done) done(true, parsed.message || "");
        });
    }

    function apply(values, done) {
        runTool(baseArgs.concat(["--set", JSON.stringify(values || {})]), 8, (ok, text) => {
            const parsed = parseReply(text);
            if (!ok || !parsed || parsed.ok !== true) {
                if (done) done(false, parsed && parsed.message
                    ? parsed.message : "Settings could not be written. Check the session and local storage.");
                return;
            }
            if (parsed.preferences && typeof parsed.preferences === "object") {
                publishValues(parsed.preferences);
            }
            ensureWatched();
            if (done) done(true, parsed.message || "Settings updated");
            applied(values);
        });
    }

    function set(key, value, token, done) {
        let argv = baseArgs.concat(["--key", String(key), "--value", JSON.stringify(value === undefined ? null : value)]);
        if (token !== undefined) {
            argv = argv.concat(["--token", String(token)]);
        }
        runTool(argv, 8, (ok, text) => {
            const parsed = parseReply(text);
            if (!ok || !parsed || parsed.ok !== true) {
                if (done) done(false, parsed && parsed.message
                    ? parsed.message : "Settings could not be written. Check the session and local storage.");
                return;
            }
            if (parsed.preferences && typeof parsed.preferences === "object") {
                publishValues(parsed.preferences);
            }
            ensureWatched();
            if (done) done(true, parsed.message || "Preferences saved");
            const delta = {};
            delta[String(key)] = value;
            applied(delta);
        });
    }

    function op(action, payload, done) {
        runTool(baseArgs.concat(["--op", String(action), "--payload", JSON.stringify(payload || {})]), 8, (ok, text) => {
            const parsed = parseReply(text);
            if (!ok || !parsed || parsed.ok !== true) {
                if (done) done(false, parsed && parsed.message
                    ? parsed.message : "Settings operation failed. Check the session and local storage.");
                return;
            }
            if (parsed.preferences && typeof parsed.preferences === "object") {
                publishValues(parsed.preferences);
            }
            ensureWatched();
            if (done) done(true, parsed.message || "");
        });
    }

    function handles(action) {
        return handledActions.indexOf(action) >= 0;
    }

    function canRoute(action, payload, context) {
        return !inert && handles(action);
    }

    function perform(action, request, done, context) {
        const req = request || {};
        if (action !== "setting") {
            if (!handles(action)) {
                if (done) done(false, "Unknown settings action");
                return;
            }
            op(action, req, done);
            return;
        }
        const key = req.key;
        if (typeof key !== "string" || key === "wallpaper") {
            if (done) done(false, "Use the wallpaper action to change wallpaper");
            return;
        }
        if ("token" in req && req.token !== undefined && typeof req.token !== "string") {
            if (done) done(false, "Invalid theme token");
            return;
        }
        set(key, req.value, ("token" in req) ? req.token : undefined, done);
    }
}
