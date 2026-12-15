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
    property var defaults: null
    property string lastValuesJson: ""
    property bool documentSeen: false
    property int selfWriteInFlight: 0
    property double lastSelfWriteMs: 0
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
        if (!inert && !documentSeen) {
            documentReader.path = "";
            documentReader.path = root.settingsPath;
        }
    }

    property Timer deferredReloadTimer: Timer {
        interval: 800
        repeat: false
        onTriggered: if (!root.inert && root.selfWriteInFlight === 0) root.documentReader.reload()
    }

    property FileView documentReader: FileView {
        path: root.inert ? "" : root.settingsPath
        watchChanges: !root.inert
        printErrors: false
        onFileChanged: {
            if (root.inert) return;
            if (root.selfWriteInFlight > 0 || (Date.now() - root.lastSelfWriteMs) < 750) {
                root.deferredReloadTimer.restart();
                return;
            }
            root.deferredReloadTimer.stop();
            reload();
        }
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

    // ---- the writer tool (delegated to CommandRunner) ----------------------------------
    property CommandRunner toolRunner: CommandRunner {}
    function runTool(argv, seconds, done) {
        if (runner) return runner(argv, seconds, done);
        const name = (argv && argv.length) ? String(argv[0]) : "prefs_store";
        toolRunner.dispatch(name, argv, Math.max(100, Math.round(seconds * 1000)), 0, (ok, text) => {
            if (done) done(ok, text);
        });
    }
    function parseReply(text) {
        const lines = String(text || "").split("\n").filter(line => line.length > 0);
        if (!lines.length) return null;
        try { return JSON.parse(lines[lines.length - 1]); } catch (_) { return null; }
    }

    function refresh(done) {
        runTool(baseArgs.concat(["--read"]), 8, (ok, text) => {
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
            if (done) done(true, parsed.message || "");
        });
    }

    function apply(values, done) {
        selfWriteInFlight++;
        lastSelfWriteMs = Date.now();
        runTool(baseArgs.concat(["--set", JSON.stringify(values || {})]), 8, (ok, text) => {
            selfWriteInFlight = Math.max(0, selfWriteInFlight - 1);
            const parsed = parseReply(text);
            if (!ok || !parsed || parsed.ok !== true) {
                if (selfWriteInFlight === 0) lastSelfWriteMs = 0;
                if (done) done(false, parsed && parsed.message
                    ? parsed.message : "Settings could not be written. Check the session and local storage.");
                return;
            }
            lastSelfWriteMs = Date.now();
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
        selfWriteInFlight++;
        lastSelfWriteMs = Date.now();
        runTool(argv, 8, (ok, text) => {
            selfWriteInFlight = Math.max(0, selfWriteInFlight - 1);
            const parsed = parseReply(text);
            if (!ok || !parsed || parsed.ok !== true) {
                if (selfWriteInFlight === 0) lastSelfWriteMs = 0;
                if (done) done(false, parsed && parsed.message
                    ? parsed.message : "Settings could not be written. Check the session and local storage.");
                return;
            }
            lastSelfWriteMs = Date.now();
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

    function handles(action) {
        return action === "setting";
    }

    function canRoute(action, payload, context) {
        return !inert && action === "setting";
    }

    function perform(action, request, done, context) {
        const req = request || {};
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
