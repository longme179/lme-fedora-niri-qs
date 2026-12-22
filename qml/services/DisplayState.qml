// REL: scripts/display_control.py, qml/services/DisplayModel.js
pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Io
import "DisplayModel.js" as DisplayModel

QtObject {
    id: root

    readonly property bool settingsApp: SessionEnv.settingsApp
    readonly property bool demo: SessionEnv.demo
    readonly property bool live: !SessionEnv.demo

    readonly property string journalDirectory: {
        const runtime = Quickshell.env("XDG_RUNTIME_DIR"), state = Quickshell.env("XDG_STATE_HOME");
        return (runtime || state || (Quickshell.env("HOME") || "") + "/.local/state") + "/lme-shell";
    }

    property var section: ({outputs: [], preview: {}})
    property var outputs: []

    property CommandRunner tools: CommandRunner { id: runner }

    property FileView journal: FileView {
        path: root.live ? root.journalDirectory + "/display-preview.json" : ""
        watchChanges: true; blockLoading: true; blockWrites: true; printErrors: false
        onFileChanged: reload()
        onLoaded: root.publish(root.outputs)
    }

    readonly property var handledActions: ["displayRefresh"]
    function handles(action) { return handledActions.includes(action); }

    function perform(action, request, done, context) {
        runner.dispatch("niri", ["niri", "msg", "--json", "outputs"], 3000, 16777216, (ok, text, error) => {
            let outputs = [];
            if (ok) {
                try {
                    const normalized = DisplayModel.normalizedOutputs(JSON.parse(text));
                    if (normalized) outputs = normalized;
                } catch (parseError) {}
            }
            root.outputs = outputs;
            publish(outputs);
            done(true, "Displays refreshed");
        });
    }

    function previewFrom(text) {
        let state = null;
        try { state = JSON.parse(text); } catch (error) { state = null; }
        if (!state || typeof state !== "object" || state.socket !== SessionEnv.niriSocket) return {};
        const preview = {};
        for (const key of ["token", "status", "deadline", "error"])
            if (key in state) preview[key] = state[key];
        return preview;
    }

    function publish(outputs) {
        section = {outputs: outputs, preview: previewFrom(journal.text())};
    }
}
