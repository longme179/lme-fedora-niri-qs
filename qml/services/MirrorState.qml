pragma Singleton
import QtQuick
import Quickshell.Io
import "DisplayModel.js" as DisplayModel

QtObject {
    id: root
    readonly property bool settingsApp: SessionEnv.settingsApp

    property var section: ({active: false, source: "", target: "", error: "", available: true})
    property string source: ""
    property string target: ""
    property string error: ""
    property bool available: true
    property bool processActive: false
    property bool stopping: false
    property bool starting: false
    property var tail: ""
    property var preferences: ({})

    property CommandRunner tools: CommandRunner { id: runner }

    property Process child: Process {
        id: mirror
        command: []
        stdinEnabled: false
        stderr: SplitParser { onRead: line => root.childStderr(line) }
        onExited: code => root.childExited(code)
        // Quickshell Process FailedToStart clears running without emitting onExited.
        onRunningChanged: if (!running && !root.stopping && root.processActive)
            root.childFailedToStart()
    }

    readonly property var handledActions: ["mirrorRefresh", "mirrorStart", "mirrorStop"]
    function handles(action) { return handledActions.includes(action); }

    function perform(action, request, done, context) {
        try {
            if (context && context.preferences) preferences = context.preferences;
            if (settingsApp) return forwardSettingsIpc(action, request, done);
            if (action === "mirrorStop") return stopMirror(done);
            if (action === "mirrorRefresh") return recheck(preferences, () => done(true, "Mirror refreshed"));
            return start(request, done);
        } catch (error) { done(false, String(error)); }
    }

    function forwardSettingsIpc(action, request, done) {
        const fetchStatus = (message, failOnError) => {
            runner.callShellIpc("mirrorStatus", [], (_ok, parsed, _text, err) => {
                if (parsed && typeof parsed === "object" && !Array.isArray(parsed)) {
                    root.section = parsed;
                    return done(true, message);
                }
                root.section = Object.assign({}, root.section, {
                    active: false,
                    error: err || "Shell mirror status is unavailable"
                });
                return failOnError
                    ? done(false, err || "Failed to reach running shell for display mirror")
                    : done(true, "");
            });
        };
        if (action === "mirrorRefresh") return fetchStatus("Mirror refreshed", false);
        if (action === "mirrorStop") {
            runner.callShellIpc("mirrorStop", [], (ok, _parsed, _text, err) => {
                if (!ok) return done(false, err || "Failed to stop mirror in running shell");
                fetchStatus("Mirror stopped", true);
            });
            return;
        }
        const source = request && request.source;
        const target = request && request.target;
        if (typeof source !== "string" || typeof target !== "string" || !source || !target || source === target)
            return done(false, "Choose two different, active niri displays.");
        runner.callShellIpc("mirrorStart", [source, target], (ok, _parsed, _text, err) => {
            if (!ok) return done(false, err || "Failed to start mirror in running shell");
            fetchStatus("Mirror started on " + target, true);
        });
    }

    function start(request, done) {
        if (processActive || starting) return done(false, "Stop the current mirror before starting another.");
        if (!preferences || preferences.mirroringEnabled === false)
            return done(false, "Display mirroring is disabled");
        starting = true;
        runner.dispatch("niri", ["niri", "msg", "--json", "outputs"], 3000, 16777216, (ok, text, error) => {
            starting = false;
            if (!ok) return done(false, error);
            let outputs = [];
            try {
                const normalized = DisplayModel.normalizedOutputs(JSON.parse(text));
                if (normalized) outputs = normalized;
            } catch (parseError) {}
            const names = {};
            for (const output of outputs)
                if (output.enabled) names[output.name] = true;
            const source = request && request.source, target = request && request.target;
            if (typeof source !== "string" || typeof target !== "string" || source === target
                    || !names[source] || !names[target]
                    || [source, target].some(name => name.startsWith("-") || name.length > 128
                        || Array.from(name).some(character => character.charCodeAt(0) < 32)))
                return done(false, "Choose two different, active niri displays.");
            root.source = source; root.target = target; root.tail = ""; root.error = "";
            mirror.command = ["wl-mirror", "--fullscreen-output", target, "--scaling", "fit",
                              "--title", "LME Display Mirror", source];
            processActive = true;
            stopping = false;
            mirror.running = true;
            publish(true);
            grace.restart();
            done(true, "Mirror started on " + target);
        });
    }

    property Timer grace: Timer {
        interval: 150
        onTriggered: if (mirror.running) {
            available = true;
            publish(true);
        }
    }
    function stopMirror(done) {
        grace.stop();
        processActive = false;
        if (mirror.running) { stopping = true; mirror.running = false; }
        root.source = ""; root.target = ""; root.error = "";
        publish(false);
        if (done) done(true, "Mirror stopped");
    }

    function recheck(preferencesValue, done) {
        if (preferencesValue) preferences = preferencesValue;
        if (!mirror.running) { publish(false); if (done) done(true, "Mirror refreshed"); return; }
        if (!preferences || preferences.mirroringEnabled === false) {
            stopMirror(null);
            if (done) done(true, "Mirror refreshed");
            return;
        }
        runner.dispatch("niri", ["niri", "msg", "--json", "outputs"], 3000, 16777216, (ok, text, error) => {
            if (ok) {
                let outputs = [];
                try {
                    const normalized = DisplayModel.normalizedOutputs(JSON.parse(text));
                    if (normalized) outputs = normalized;
                } catch (parseError) {}
                const names = {};
                for (const output of outputs)
                    if (output.enabled) names[output.name] = true;
                if (!names[source] || !names[target]) {
                    stopMirror(null);
                    root.error = "A mirrored display was disconnected or disabled.";
                    publish(false);
                    if (done) done(true, "Mirror refreshed");
                    return;
                }
            }
            publish(mirror.running);
            if (done) done(true, "Mirror refreshed");
        });
    }

    function childStderr(line) {
        tail = (tail + line + "\n").slice(-2000);
    }

    function childExited(code) {
        grace.stop();
        processActive = false;
        root.stopping = false;
        const died = root.source !== "" || root.target !== "";
        root.source = ""; root.target = "";
        if (died) error = "Mirror stopped: " + (tail.trim() || String(code));
        publish(false);
    }
    function childFailedToStart() {
        grace.stop();
        processActive = false;
        available = false;
        error = "Install wl-mirror to mirror onto a connected display.";
        publish(false);
    }

    property Timer activeWatch: Timer {
        interval: 5000; repeat: true
        running: mirror.running
        onTriggered: root.recheck(root.preferences)
    }

    function publish(active) {
        const nextSource = active ? root.source : "";
        const nextTarget = active ? root.target : "";
        if (section && section.active === active && section.source === nextSource
                && section.target === nextTarget && section.error === error && section.available === available)
            return;
        section = {active: active, source: nextSource, target: nextTarget,
                   error: error, available: available};
    }
}
