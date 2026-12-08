// Role: RecordingState.qml (Q6 leg 2a) — recording-scoped native supervisor.
// REL: scripts/screen_recording.py (--run JSON supervisor + stdin "stop\n");
//      qml/services/ShellState.qml (native router + ShellState.recorder projection);
//      qml/panels/RecorderWidget.qml + qml/services/ActivityState.qml (consumers).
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
    property var state: ({active: false, owned: false, preparing: false, finishing: false, error: ""})
    property var startDone: null
    property var stopDone: null
    property string lastError: ""

    property Process supervisor: Process {
        id: supervisor
        stdinEnabled: true
        stdout: SplitParser {
            onRead: line => root.handleLine(line)
        }
        stderr: SplitParser {
            onRead: line => {
                const trimmed = String(line || "").trim();
                if (trimmed.length > 0) root.lastError = trimmed;
            }
        }
        onExited: (code, status) => {
            const sDone = root.startDone;
            const eDone = root.stopDone;
            root.startDone = null;
            root.stopDone = null;
            const prevError = (root.state && root.state.error) ? String(root.state.error) : "";
            const err = prevError || root.lastError || (code !== 0 ? "Recording process exited (" + code + ")" : "");
            root.state = {active: false, owned: false, preparing: false, finishing: false, error: err};
            if (sDone) sDone(false, err || "Recording could not start");
            if (eDone) eDone(code === 0 && !err, err || "Recording stopped");
        }
    }

    function extractState(parsed) {
        if (parsed.state && typeof parsed.state === "object") return parsed.state;
        const copy = Object.assign({}, parsed);
        delete copy.event;
        delete copy.ok;
        delete copy.message;
        return copy;
    }

    function handleLine(line) {
        const trimmed = String(line || "").trim();
        if (!trimmed.length) return;
        let parsed = null;
        try { parsed = JSON.parse(trimmed); } catch (_) { return; }
        if (!parsed || typeof parsed !== "object") return;
        const ev = parsed.event;
        if (ev === "state") {
            root.state = Object.assign({active: false, owned: false, preparing: false, finishing: false, error: ""}, extractState(parsed));
            if (root.state.error) root.lastError = String(root.state.error);
            return;
        }
        if (ev === "started") {
            root.state = Object.assign({active: true, owned: true, preparing: false, finishing: false, error: ""}, extractState(parsed));
            const done = root.startDone;
            root.startDone = null;
            if (done) done(true, parsed.message || "Recording started");
            return;
        }
        if (ev === "stopped") {
            const next = Object.assign({active: false, owned: false, preparing: false, finishing: false, error: ""}, extractState(parsed));
            root.state = next;
            const ok = parsed.ok !== false && !next.error;
            const msg = parsed.message || next.error || (ok ? "Recording stopped" : "Recording failed");
            const done = root.stopDone;
            root.stopDone = null;
            if (done) done(ok, msg);
            return;
        }
        if (ev === "error") {
            const msg = parsed.message || parsed.error || "Recording failed";
            root.lastError = msg;
            root.state = Object.assign({}, root.state, {preparing: false, finishing: false, error: msg});
            if (root.startDone) {
                const sDone = root.startDone;
                root.startDone = null;
                sDone(false, msg);
            }
            if (root.stopDone) {
                const eDone = root.stopDone;
                root.stopDone = null;
                eDone(false, msg);
            }
        }
    }

    function handles(action) {
        return action === "recordStart" || action === "recordStop";
    }

    function canRoute(action, payload, context) {
        return !inert && handles(action);
    }

    function perform(action, request, done, context) {
        if (inert) {
            if (done) done(false, "Recording is disabled in demo mode");
            return;
        }
        const req = request || {};
        const ctx = context || {};
        if (action === "recordStop") {
            if (!supervisor.running) {
                if (done) done(false, "No recording owned by this shell is running");
                return;
            }
            if (root.stopDone) {
                if (done) done(false, "Recorder is already finishing");
                return;
            }
            root.stopDone = done;
            root.state = Object.assign({}, root.state, {finishing: true});
            supervisor.write("stop\n");
            return;
        }
        if (action !== "recordStart") {
            if (done) done(false, "Unknown recording action");
            return;
        }
        if (ctx.batterySaverActive) {
            if (done) done(false, "Wait for Battery saver to finish before recording");
            return;
        }
        const prefs = ctx.preferences || {};
        if (prefs.recordingEnabled === false) {
            if (done) done(false, "Screen recording is disabled");
            return;
        }
        const niri = ctx.niri || {};
        const workspaces = Array.isArray(niri.workspaces) ? niri.workspaces : [];
        const outputs = workspaces.map(w => w && w.output).filter(o => typeof o === "string" && o.length > 0);
        const output = req.output;
        if (!niri.available || typeof output !== "string" || outputs.indexOf(output) < 0) {
            if (done) done(false, "Choose a connected niri output");
            return;
        }
        if (supervisor.running) {
            if (done) done(false, "A shell recording is already preparing or running");
            return;
        }
        const payload = {
            folder: prefs.recordingFolder || "",
            mode: req.mode || "output",
            output: output,
            audio: req.audio !== undefined ? req.audio : (prefs.recordingAudio || "system"),
            encoder: prefs.recordingEncoder || "auto",
            format: prefs.recordingFormat || "mkv",
            codec: prefs.recordingCodec || "auto",
            fps: prefs.recordingFps !== undefined ? prefs.recordingFps : 30,
            bitrate: prefs.recordingBitrate !== undefined ? prefs.recordingBitrate : 12000
        };
        root.lastError = "";
        root.startDone = done;
        root.stopDone = null;
        root.state = {active: false, owned: false, preparing: true, finishing: false, error: ""};
        supervisor.command = [
            "python3", "-u", Quickshell.shellPath("scripts/screen_recording.py"),
            "--run", JSON.stringify(payload)
        ];
        supervisor.running = true;
    }
}
