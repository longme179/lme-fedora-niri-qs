// REL: scripts/prefs_store.py, qml/services/ShellState.qml
pragma Singleton
pragma ComponentBehavior: Bound
import QtQuick
import Quickshell
import Quickshell.Io

QtObject {
    id: root
    readonly property bool inert: SessionEnv.demo
    property var defaults: null
    property string lastValuesJson: ""
    property bool documentSeen: false
    property int selfWriteInFlight: 0
    property double lastSelfWriteMs: 0
    property var values: null
    signal applied(var values)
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

    property CommandRunner toolRunner: CommandRunner {}

    function refresh(done) {
        toolRunner.dispatchJson("prefs_store", baseArgs.concat(["--read"]), 8000, 0, (ok, parsed) => {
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

    function writeSettings(argv, fallbackMessage, delta, done) {
        selfWriteInFlight++;
        lastSelfWriteMs = Date.now();
        toolRunner.dispatchJson("prefs_store", argv, 8000, 0, (ok, parsed) => {
            selfWriteInFlight = Math.max(0, selfWriteInFlight - 1);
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
            if (done) done(true, parsed.message || fallbackMessage);
            applied(delta);
        });
    }

    function apply(values, done) {
        writeSettings(baseArgs.concat(["--set", JSON.stringify(values || {})]), "Settings updated", values, done);
    }

    function set(key, value, token, done) {
        let argv = baseArgs.concat(["--key", String(key), "--value", JSON.stringify(value === undefined ? null : value)]);
        if (token !== undefined) {
            argv = argv.concat(["--token", String(token)]);
        }
        const delta = {};
        delta[String(key)] = value;
        writeSettings(argv, "Preferences saved", delta, done);
    }

    function handles(action) {
        return action === "setting";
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
