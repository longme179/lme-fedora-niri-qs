// Adapted from Serpantinum MusicEqualizerState (THIRD_PARTY.md).
// REL: qml/services/EqualizerModel.js, scripts/json_store.py
pragma Singleton

import QtQuick
import Quickshell
import Quickshell.Io
import "EqualizerModel.js" as Equalizer

Singleton {
    id: root

    property var eqData: defaultState()
    property var savedEqData: defaultState()
    property string loadStatus: ""
    property bool audioTestRunning: false
    property real lastLocalUpdate: 0

    readonly property var presets: Equalizer.PRESETS

    function validState(value) { return Equalizer.normalize(value); }
    function defaultState() { return Equalizer.defaultState(); }

    function hydrate(message) {
        let parsed = null;
        try { parsed = validState(JSON.parse(String(message || ""))); }
        catch (error) { parsed = null; }
        if (!parsed)
            return;
        eqData = parsed;
        if (!parsed.pending)
            savedEqData = Object.assign({}, parsed);
        loadStatus = "";
    }

    property bool backendReady: false
    property bool animationsEnabled: true
    signal actionRequested(string action, var payload)

    function send(action, payload) {
        if (backendReady)
            actionRequested(action, payload || ({}));
    }

    function refresh() {
        send("eqGet");
    }

    function applyPreset(name) {
        const values = presets[name];
        if (!values)
            return;
        const next = Object.assign({}, eqData);
        for (let index = 0; index < 10; index++)
            next["b" + (index + 1)] = values[index];
        next.preset = name;
        next.pending = false;
        eqData = next;
        savedEqData = Object.assign({}, next);
        lastLocalUpdate = Date.now();
        triggerLightning();
        send("eqPreset", {name: name});
    }

    function setBand(band, value) {
        const next = Object.assign({}, eqData);
        next["b" + band] = value;
        next.preset = "Custom";
        next.pending = true;
        eqData = next;
        lastLocalUpdate = Date.now();
        send("eqSetBand", {band: band, value: value});
    }

    function commit() {
        if (!eqData.pending || eqData.dyneq === true)
            return;
        const next = Object.assign({}, eqData);
        next.pending = false;
        eqData = next;
        savedEqData = Object.assign({}, next);
        lastLocalUpdate = Date.now();
        triggerLightning();
        send("eqApply");
    }

    function revertPending() {
        if (!eqData.pending)
            return;
        eqData = Object.assign({}, savedEqData);
        lastLocalUpdate = Date.now();
        send("eqRevert");
    }

    property real pendingBalanceValue: 0
    property Timer balanceSendTimer: Timer {
        interval: 60
        onTriggered: root.send("eqBalance", {value: root.pendingBalanceValue})
    }

    function setBalance(value) {
        const clamped = Math.max(-1, Math.min(1, Number(value)));
        if (!Number.isFinite(clamped))
            return;
        const next = Object.assign({}, eqData);
        next.balance = Math.round(clamped * 100) / 100;
        eqData = next;
        savedEqData = Object.assign({}, savedEqData, {balance: next.balance});
        lastLocalUpdate = Date.now();
        pendingBalanceValue = next.balance;
        balanceSendTimer.restart();
    }

    function setFlag(name, value) {
        if (!["mono", "swap", "dyneq"].includes(name))
            return;
        const next = Object.assign({}, eqData);
        next[name] = value === true;
        eqData = next;
        const savedPatch = {};
        savedPatch[name] = next[name];
        savedEqData = Object.assign({}, savedEqData, savedPatch);
        lastLocalUpdate = Date.now();
        send(name === "mono" ? "eqMono" : name === "swap" ? "eqSwap" : "eqDyneq", {value: next[name]});
    }

    function setDynamics(value) {
        if (!["off", "balanced", "night"].includes(value))
            return;
        const next = Object.assign({}, eqData);
        next.dynamics = value;
        eqData = next;
        savedEqData = Object.assign({}, savedEqData, {dynamics: value});
        lastLocalUpdate = Date.now();
        send("eqDynamics", {value: value});
    }

    function resetAudio() {
        balanceSendTimer.stop();
        const next = Object.assign({}, eqData);
        next.balance = 0;
        next.mono = false;
        next.swap = false;
        next.dynamics = "off";
        eqData = next;
        savedEqData = Object.assign({}, savedEqData, {balance: 0, mono: false, swap: false, dynamics: "off"});
        lastLocalUpdate = Date.now();
        send("eqReset");
    }

    Timer {
        id: testTimer
        interval: 3200
        onTriggered: root.audioTestRunning = false
    }

    function toggleTest() {
        if (audioTestRunning) {
            send("eqTestStop");
            audioTestRunning = false;
            testTimer.stop();
        } else {
            send("eqTest");
            audioTestRunning = true;
            testTimer.restart();
        }
    }

    property real eqLightningProgress: 0.0
    property real eqLightningFade: 1.0

    SequentialAnimation {
        id: lightningAnim
        running: false
        ScriptAction { script: { root.eqLightningFade = 0.0; root.eqLightningProgress = 0.0; } }
        NumberAnimation {
            target: root; property: "eqLightningProgress"
            from: 0.0; to: 10.0; duration: 650; easing.type: Easing.OutSine
        }
        PauseAnimation { duration: 150 }
        NumberAnimation {
            target: root; property: "eqLightningFade"
            from: 0.0; to: 1.0; duration: 800; easing.type: Easing.OutQuad
        }
        ScriptAction { script: root.eqLightningProgress = 0.0 }
    }

    function triggerLightning() {
        if (animationsEnabled)
            lightningAnim.restart();
    }

    function handleResult(result) {
        if (!result)
            return;
        if (result.action === "eqGet") {
            if (!result.ok) {
                loadStatus = String(result.message || "Equalizer is unavailable");
                return;
            }
            if (Date.now() - lastLocalUpdate < 2000)
                return;
            hydrate(result.message);
            return;
        }
        if (!["eqApply", "eqRevert", "eqPreset", "eqSetBand", "eqBalance", "eqMono",
              "eqSwap", "eqDyneq", "eqDynamics", "eqReset", "eqStart"].includes(result.action))
            return;
        if (!result.ok) {
            loadStatus = String(result.message || "Equalizer change failed");
            lastLocalUpdate = 0;
            refresh();
        } else {
            loadStatus = "";
        }
    }

    readonly property var dynamicsModes: Equalizer.DYNAMICS
    readonly property var handledActions: ["eqStart", "eqStop", "eqStatus", "eqGet", "eqSetBand", "eqApply",
        "eqRevert", "eqPreset", "eqBalance", "eqMono", "eqSwap", "eqDyneq", "eqDynamics",
        "eqReset", "eqTest", "eqTestStop"]
    function handles(action) { return handledActions.includes(action); }

    property var stateDocument: null
    property bool documentSeen: false
    property var committed: null
    readonly property string documentPath: (Quickshell.env("XDG_STATE_HOME")
        || (Quickshell.env("HOME") + "/.local/state")) + "/lme-shell/equalizer.json"

    property FileView documentReader: FileView {
        path: root.documentPath
        printErrors: false
        onLoaded: {
            let parsed = null;
            try { parsed = root.validState(JSON.parse(text())); } catch (error) { parsed = null; }
            root.stateDocument = parsed || root.defaultState();
            root.documentSeen = true;
        }
    }

    property CommandRunner toolRunner: CommandRunner {}
    function runTool(argv, seconds, done) {
        const name = (argv && argv.length) ? String(argv[0]) : "serpantinum-audio";
        toolRunner.dispatch(name, argv, Math.max(100, Math.round(seconds * 1000)), 0, (ok, text, err) => {
            if (done) done(ok, text, /timed out$/.test(String(err || "")));
        });
    }

    property CommandRunner storeRunner: CommandRunner {}
    property var pendingPersistState: null
    property var pendingPersistCallbacks: []
    property Timer persistDebounce: Timer {
        interval: 200
        onTriggered: root.flushPersist()
    }
    // scripts/json_store.py creates parent directories and writes atomically.
    function flushPersist() {
        if (!pendingPersistState) return;
        const state = pendingPersistState;
        const callbacks = pendingPersistCallbacks;
        pendingPersistState = null;
        pendingPersistCallbacks = [];
        storeRunner.dispatchStdin("json_store",
            ["python3", "-u", Quickshell.shellPath("scripts/json_store.py"), "--path", root.documentPath],
            JSON.stringify(state) + "\n", 5000, 0, (ok, _text, error) => {
                if (!ok && error) console.warn("[eq-store]", error);
                for (let i = 0; i < callbacks.length; i++) callbacks[i](ok);
            });
    }
    function persist(state, done, immediate) {
        stateDocument = state;
        documentSeen = true;
        if (immediate) {
            persistDebounce.stop();
            pendingPersistState = state;
            if (done) pendingPersistCallbacks.push(done);
            flushPersist();
            return;
        }
        pendingPersistState = state;
        if (done) pendingPersistCallbacks.push(done);
        persistDebounce.restart();
    }

    function ensureDocument(done) {
        if (documentSeen) return done(stateDocument);
        runTool(["serpantinum-audio", "ctl", "get"], 10, (ok, text) => {
            const seeded = ok ? Equalizer.stateFromDaemonLine(text) : null;
            const state = seeded || Equalizer.defaultState();
            persist(state, () => done(state));
        });
    }

    function daemonSet(state, done) {
        const args = Equalizer.daemonSetArgs(state);
        runTool(args, 10, ok => {
            if (ok) return done(true);
            runTool(["serpantinum-audio", "start"], 10, () => runTool(args, 10, ok2 => done(ok2)));
        });
    }

    function push(state, commitBands, then) {
        daemonSet(state, ok => {
            if (!ok) return then(false);
            persist(state, () => {
                if (commitBands) {
                    committed = Object.assign({}, state, {pending: false});
                } else {
                    if (committed === null)
                        committed = Object.assign({}, savedEqData, {pending: false});
                    for (const key of ["balance", "mono", "swap", "dynamics", "dyneq"])
                        committed[key] = state[key];
                }
                then(true);
            }, true);
        });
    }

    property int toneSeq: 0
    function toneStop() { toneSeq++; if (tone.running) tone.running = false; }
    property Process tone: Process {
        stdinEnabled: false
        onExited: (code, status) => { root.audioTestRunning = false; }
    }
    readonly property string toneProperties: JSON.stringify(
        {"application.id": "lme-shell-audio-test", "application.name": "LME Shell audio test", "media.role": "music"})
    function startTone(done) {
        const seq = ++toneSeq;
        runTool(["serpantinum-audio", "start"], 10, () => {
            if (seq !== root.toneSeq) return done(false);
            runTool(["pw-dump", "-n", "Node"], 4, (ok, text) => {
                if (seq !== root.toneSeq) return done(false);
                const target = ok && String(text).indexOf("serpantinum_sink") >= 0 ? ["--target=serpantinum_sink"] : [];
                tone.command = ["pw-play"].concat(target)
                    .concat(["-P", toneProperties, Quickshell.shellPath("assets/equalizer-test.wav")]);
                tone.running = true;
                done(true);
            });
        });
    }

    function perform(action, request, done, context) {
        request = request || {};
        if (action === "eqGet")
            return ensureDocument(state => done(true, JSON.stringify(state)));
        if (action === "eqStart")
            return runTool(["serpantinum-audio", "start"], 10, (ok, text) =>
                ok ? done(true, String(text).trim()) : done(false, "serpantinum-audio is unavailable"));
        if (action === "eqStop") {
            toneStop();
            return runTool(["serpantinum-audio", "ctl", "quit"], 10, (ok, text, timedOut) => {
                if (ok) return done(true, String(text).trim());
                if (timedOut) return done(false, "serpantinum-audio ctl quit timed out");
                return done(true, "Equalizer stopped");
            });
        }
        if (action === "eqStatus")
            return runTool(["serpantinum-audio", "ctl", "ping"], 10, (ok, ping) =>
                runTool(["serpantinum-audio", "ctl", "status"], 10, (ok2, status) =>
                    ok && ok2 ? done(true, String(ping).trim() + "\n" + String(status).trim())
                              : done(false, "serpantinum-audio is unavailable")));
        if (action === "eqSetBand") {
            const band = Equalizer.bandError(request.band), gain = Equalizer.gainError(request.value);
            if (band) return done(false, band);
            if (gain) return done(false, gain);
            return ensureDocument(state => {
                const next = Object.assign({}, state);
                next["b" + request.band] = request.value;
                next.preset = "Custom";
                next.pending = true;
                persist(next, () => done(true, ""));
            });
        }
        if (action === "eqApply")
            return ensureDocument(state => {
                const next = Object.assign({}, state, {pending: false});
                push(next, true, ok => done(ok, ""));
            });
        if (action === "eqRevert")
            return ensureDocument(state => {
                push(Equalizer.savedView(committed, state), true, ok => done(ok, ""));
            });
        if (action === "eqPreset") {
            const values = presets[request.name];
            if (!values) return done(false, "Unknown equalizer preset");
            return ensureDocument(state => {
                const next = Object.assign({}, state);
                for (let index = 0; index < 10; index++) next["b" + (index + 1)] = values[index];
                next.preset = request.name;
                next.pending = false;
                push(next, true, ok => done(ok, ""));
            });
        }
        if (action === "eqBalance") {
            const message = Equalizer.balanceError(request.value);
            if (message) return done(false, message);
            return ensureDocument(state => {
                const next = Object.assign({}, state, {balance: Math.round(request.value * 100) / 100});
                push(next, false, ok => done(ok, ""));
            });
        }
        if (action === "eqMono" || action === "eqSwap" || action === "eqDyneq") {
            const message = Equalizer.flagError(request.value);
            if (message) return done(false, message);
            const key = action.slice(2).toLowerCase();
            return ensureDocument(state => {
                const next = Object.assign({}, state);
                next[key] = request.value;
                push(next, false, ok => done(ok, ""));
            });
        }
        if (action === "eqDynamics") {
            const message = Equalizer.dynamicsError(request.value);
            if (message) return done(false, message);
            return ensureDocument(state => {
                const next = Object.assign({}, state, {dynamics: request.value});
                push(next, false, ok => done(ok, ""));
            });
        }
        if (action === "eqReset") {
            toneStop();
            return ensureDocument(state => {
                const next = Object.assign({}, state, {balance: 0, mono: false, swap: false, dynamics: "off"});
                push(next, false, ok => done(ok, ""));
            });
        }
        if (action === "eqTest")
            return startTone(() => done(true, "Channel test playing"));
        if (action === "eqTestStop") {
            toneStop();
            return done(true, "Channel test stopped");
        }
        return done(false, "Unknown equalizer action: " + action);
    }
}
