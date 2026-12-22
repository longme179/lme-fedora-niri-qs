// REL: qml/services/KeybindsModel.js
pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Io
import "KeybindsModel.js" as KeybindsModel

QtObject {
    id: root

    property var section: ({path: "", bindings: [], errors: []})
    property var traversal: null
    property var pendingCallbacks: []
    property string reading: ""

    readonly property var handledActions: ["keybindRefresh"]
    function handles(action) { return handledActions.includes(action); }

    property FileView reader: FileView {
        watchChanges: false
        printErrors: false
        onLoaded: root.ingest(text())
        onLoadFailed: error => root.ingestError()
    }

    function perform(action, request, done, context) {
        if (traversal) {
            if (done) pendingCallbacks.push(done);
            return;
        }
        const preferences = context && context.preferences ? context.preferences : {};
        const configured = String(preferences.niriConfigPath || "");
        const home = Quickshell.env("HOME") || "";
        const raw = configured || Quickshell.env("NIRI_CONFIG") || "";
        const fallback = (Quickshell.env("XDG_CONFIG_HOME") || (home ? home + "/.config" : "")) + "/niri/config.kdl";
        traversal = KeybindsModel.start(raw || fallback, home);
        pendingCallbacks = done ? [done] : [];
        step();
    }

    function step() {
        if (!traversal) return;
        const path = KeybindsModel.nextRead(traversal);
        if (path === null) {
            section = KeybindsModel.finish(traversal);
            traversal = null;
            const callbacks = pendingCallbacks;
            pendingCallbacks = [];
            reading = "";
            for (let i = 0; i < callbacks.length; i++) callbacks[i](true, "Keybindings refreshed");
            return;
        }
        reading = path;
        if (reader.path === path) reader.reload();
        else reader.path = path;
    }

    function ingest(text) {
        if (!traversal) return;
        traversal = KeybindsModel.ingest(traversal, text);
        step();
    }

    function ingestError() {
        if (!traversal) return;
        traversal = KeybindsModel.ingestError(traversal, "FileNotFound");
        step();
    }
}
