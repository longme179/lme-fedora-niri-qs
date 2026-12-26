// REL: scripts/clipboard.py, scripts/clipboard_watch.py, qml/panels/ClipboardPanel.qml
pragma Singleton
pragma ComponentBehavior: Bound
import QtQuick
import Quickshell
import Quickshell.Io

QtObject {
    id: root
    property bool started: false
    property bool ready: ShellState.demo
    property int restartAttempts: 0
    property var state: ({entries: [], available: false, capturing: false, paused: false, total: 0, error: ""})
    property var demoEntries: [
        {id: "demo-note", kind: "text", preview: "One thing at a time.\nA little more space for your next idea.", pinned: true, bytes: 70, image: ""},
        {id: "demo-link", kind: "text", preview: "https://github.com/longme179/lme-fedora-niri-qs", pinned: false, bytes: 51, image: ""},
        {id: "demo-image", kind: "image", preview: "PNG image · Dracula", pinned: false, bytes: 8240, image: "file://" + Quickshell.shellPath("assets/wallpapers/liquid-dracula.png")},
        {id: "demo-command", kind: "text", preview: "qs -c lme-shell", pinned: false, bytes: 14, image: ""}
    ]
    property string query: ""
    property string filter: "all"
    property string message: ""
    property bool messageError: false
    property bool copyPending: false
    property bool searching: false
    property int pendingSearches: 0
    property bool demoPaused: false
    property var lastResult: null
    property bool monitoring: ShellState.catalogPanelOpen && ShellState.panelKind === "clipboard"
    property int lastRevision: -1
    property int resultSequence: 0
    signal copied()
    signal searched(bool success)
    readonly property var entries: ShellState.demo ? demoEntries.filter(item => (filter === "all" || item.kind === filter) && item.preview.toLowerCase().includes(query.toLowerCase())) : state.entries || []
    readonly property bool paused: ShellState.demo ? demoPaused : state.paused === true
    readonly property bool available: ShellState.demo || state.available === true
    readonly property bool capturing: ShellState.demo ? !demoPaused : state.capturing === true
    readonly property int total: ShellState.demo ? demoEntries.length : state.total || 0
    readonly property string directory: (Quickshell.env("XDG_STATE_HOME")
        || (Quickshell.env("HOME") + "/.local/state")) + "/lme-shell/clipboard"
    readonly property var baseArgs: ["python3", "-u", Quickshell.shellPath("scripts/clipboard.py"), "--directory", directory]

    property CommandRunner toolRunner: CommandRunner {}
    property Connections captureLink: Connections {
        target: ShellState
        function onCaptureSaved(startedAt, path) { root.copyCapture(startedAt, path) }
        function onPreferencesChanged() { if (root.started && root.ready) root.syncWatchers(); }
    }
    function copyCapture(startedAtMs, verifiedPath) {
        if (verifiedPath) {
            toolRunner.dispatch(
                "wl-copy",
                ["sh", "-c", "wl-copy -t image/png < \"$1\" >/dev/null 2>&1", "_", String(verifiedPath)],
                15000,
                0,
                ok => {
                    ShellState.statusMessage = ok
                        ? "Screenshot saved and copied to the clipboard."
                        : "Screenshot saved, but the clipboard copy failed.";
                    ShellState.statusError = !ok;
                    ShellState.statusTimer.restart();
                }
            );
            return;
        }
        const since = Math.floor((startedAtMs - 250) / 1000);
        toolRunner.dispatch("sh", ["sh", "-c", "f=$(find \"$HOME/Pictures/Screenshots\" -maxdepth 1 -name \"*.png\" -newermt @" + since + " -printf \"%T@ %p\\n\" 2>/dev/null | sort -n | tail -1 | cut -d\" \" -f2-); if [ -n \"$f\" ]; then wl-copy -t image/png < \"$f\" >/dev/null 2>&1 && printf \"copied\\n\" || printf \"failed\\n\"; else printf \"none\\n\"; fi"], 15000, 0, (ok, text) => {
            if (!ok) { ShellState.statusMessage = "Screenshot saved, but the clipboard copy failed."; ShellState.statusError = true; ShellState.statusTimer.restart(); return; }
            const outcome = String(text || "").split("\n").filter(line => line.length > 0).pop() || "";
            if (outcome === "copied") { ShellState.statusMessage = "Screenshot saved and copied to the clipboard."; ShellState.statusError = false; ShellState.statusTimer.restart(); }
        });
    }

    property bool stoppingWatcher: false
    property string activeWatcherKind: ""
    property var pendingUndoBatches: []
    function watcherCommand(kind) {
        return ["python3", Quickshell.shellPath("scripts/clipboard_watch.py"),
                "--parent", String(Quickshell.processId), "--kind", kind, "--directory", directory];
    }
    property Process watcher: Process {
        stdinEnabled: false
        stdout: SplitParser { onRead: line => root.noteWatcherOutput(line) }
        onExited: (code, status) => root.watcherDied(root.stoppingWatcher)
    }
    property bool captureDirty: false
    function noteWatcherOutput(line) {
        const text = String(line || "").trim();
        if (!text) return;
        const parsed = text.startsWith("{") ? toolRunner.parseLastJsonLine(text) : null;
        if (parsed && parsed.revision !== undefined) {
            if (monitoring) eventDebounce.restart();
            else captureDirty = true;
            return;
        }
        state = Object.assign({}, state, {error: text});
    }
    function wantedKinds() {
        if (!started || !SessionEnv.liveSession) return [];
        if (ShellState.preferences.clipboardEnabled === false || state.paused === true) return [];
        return ShellState.preferences.clipboardImages === false ? ["text"] : ["text", "image"];
    }
    function wantedWatcherKind() {
        const wanted = wantedKinds();
        if (!wanted.length) return "";
        return wanted.includes("text") && wanted.includes("image") ? "both" : wanted[0];
    }
    function syncWatchers() {
        const targetKind = wantedWatcherKind();
        if (watcher.running && targetKind !== activeWatcherKind) {
            stoppingWatcher = true;
            watcher.running = false;
        } else if (targetKind && !watcher.running) {
            stoppingWatcher = false;
            activeWatcherKind = targetKind;
            watcher.command = watcherCommand(targetKind);
            watcher.running = true;
        }
        const capturing = !!targetKind && watcher.running && !stoppingWatcher && activeWatcherKind === targetKind;
        if (state.capturing !== capturing) state = Object.assign({}, state, {capturing: capturing});
    }
    function watcherDied(stopping) {
        stoppingWatcher = false;
        activeWatcherKind = "";
        if (stopping) {
            if (started && SessionEnv.liveSession && wantedWatcherKind()) {
                Qt.callLater(root.syncWatchers);
            }
            return;
        }
        if (!started || !SessionEnv.liveSession) return;
        state = Object.assign({}, state, {capturing: false,
            error: "Clipboard capture stopped. Check Wayland data-control support and the session."});
        if (restartAttempts < 3) { restartAttempts++; retryTimer.restart(); }
    }
    property Timer retryTimer: Timer { interval: 5000; onTriggered: root.syncWatchers() }
    property Timer poll: Timer {
        interval: 30000
        repeat: true
        running: root.monitoring && root.ready && SessionEnv.liveSession
        onTriggered: root.refreshState()
    }

    // wl-paste --watch forwards capture stdout without needing Wayland focus or FileView change events.
    property Timer eventDebounce: Timer {
        interval: 250
        onTriggered: if (root.monitoring && root.ready && SessionEnv.liveSession) root.runSearch()
    }
    onMonitoringChanged: {
        if (!monitoring) { eventDebounce.stop(); return; }
        if (ready && SessionEnv.liveSession) {
            if (captureDirty) { captureDirty = false; runSearch(); }
            else refreshState();
        }
    }

    function refreshState() {
        toolRunner.dispatchJson("clipboard", baseArgs.concat("--state"), 8000, 0, (ok, parsed) => {
            if (!ok || !parsed || parsed.ok !== true) {
                if (!ready) { message = "Clipboard state could not be read."; messageError = true; }
                return;
            }
            const fresh = !ready;
            state = Object.assign({}, state, {available: parsed.available === true, paused: parsed.paused === true,
                                              total: parsed.total || 0});
            restartAttempts = 0;
            if (fresh) { ready = true; message = ""; messageError = false; }
            if (parsed.revision !== lastRevision) {
                const changed = lastRevision >= 0;
                lastRevision = parsed.revision;
                if (changed || fresh) runSearch();
            }
            syncWatchers();
        });
    }
    function runSearch() {
        pendingSearches++; searching = true;
        toolRunner.dispatchJson("clipboard", baseArgs.concat(["--search", query, filter]), 8000, 0, (ok, parsed) => {
            pendingSearches = Math.max(0, pendingSearches - 1);
            const good = ok && parsed && parsed.ok === true;
            if (good) {
                let entries = parsed.entries || [];
                if (JSON.stringify(entries) === JSON.stringify(state.entries)) entries = state.entries;
                state = Object.assign({}, state, {entries: entries, total: parsed.total || 0});
                if (parsed.revision !== undefined) lastRevision = parsed.revision;
            } else {
                query = ""; filter = "all";
            }
            searching = pendingSearches > 0;
            if (!searching) searched(good);
        });
    }

    function start() {
        if (SessionEnv.liveSession) { started = true; refreshState(); }
    }
    function search(value, kind) {
        query = value; filter = kind;
        if (ShellState.demo) searched(true);
        else if (ready) runSearch();
    }
    function send(action, payload) {
        if (ShellState.demo) {
            if (action === "copy") { message = "Demo · clipboard unchanged"; copied(); }
            else if (action === "pin") demoEntries = demoEntries.map(item => item.id === payload.id ? Object.assign({}, item, {pinned: !item.pinned}) : item).sort((a, b) => Number(b.pinned) - Number(a.pinned));
            else if (action === "delete") {
                const gone = demoEntries.find(item => item.id === payload.id) || null;
                demoEntries = demoEntries.filter(item => item.id !== payload.id);
                if (gone) UndoState.offer("Removed from clipboard history",
                    () => { demoEntries = [gone, ...demoEntries.filter(item => item.id !== gone.id)].sort((a, b) => Number(b.pinned) - Number(a.pinned)); });
            }
            else if (action === "clear") {
                const gone = demoEntries.filter(item => payload.includePinned ? true : !item.pinned);
                const kept = demoEntries.filter(item => !gone.includes(item));
                demoEntries = kept;
                if (gone.length) UndoState.offer("Cleared clipboard history",
                    () => { demoEntries = [...gone, ...kept].sort((a, b) => Number(b.pinned) - Number(a.pinned)); });
            }
            else if (action === "pause") demoPaused = payload.value;
            return;
        }
        if (!ready) { message = "Clipboard service is unavailable."; messageError = true; return; }
        let argv = baseArgs;
        if (action === "copy") { copyPending = true; argv = baseArgs.concat(["--copy", payload.id]); }
        else if (action === "pin") argv = baseArgs.concat(["--pin", payload.id]);
        else if (action === "delete") argv = baseArgs.concat(["--delete", payload.id]);
        else if (action === "clear") argv = baseArgs.concat(["--clear", payload.includePinned ? "true" : "false"]);
        else if (action === "pause") argv = baseArgs.concat(["--pause", payload.value ? "true" : "false"]);
        else { message = "Clipboard service is unavailable."; messageError = true; return; }
        toolRunner.dispatchJson("clipboard", argv, 8000, 0, (ok, parsed) => {
            const good = ok && parsed && parsed.ok === true;
            const note = (parsed && parsed.message) || (good ? "" : "Clipboard operation failed. Check the Wayland session and local storage.");
            resultSequence++;
            lastResult = {action: action, ok: good, message: note, sequence: resultSequence};
            message = note; messageError = !good;
            if (good) {
                state = Object.assign({}, state, {paused: parsed.paused === true, total: parsed.total || 0});
                if (action === "pause") syncWatchers();
                if (parsed.revision !== undefined && parsed.revision !== lastRevision) { lastRevision = parsed.revision; runSearch(); }
                if ((action === "delete" || action === "clear") && parsed.batch !== undefined) {
                    const batch = parsed.batch;
                    if (!pendingUndoBatches.includes(batch)) pendingUndoBatches = pendingUndoBatches.concat([batch]);
                    UndoState.offer(action === "delete" ? "Removed from clipboard history" : "Cleared clipboard history",
                        () => restoreBatch(batch), () => settleBatch(batch));
                }
            }
            if (action === "copy") { copyPending = false; if (good) copied(); }
        });
    }

    function restoreBatch(batch) {
        pendingUndoBatches = pendingUndoBatches.filter(id => id !== batch);
        toolRunner.dispatchJson("clipboard", baseArgs.concat(["--restore", String(batch)]), 8000, 0, (ok, parsed) => {
            if (ok && parsed && parsed.ok === true && parsed.revision !== undefined && parsed.revision !== lastRevision) {
                lastRevision = parsed.revision;
                runSearch();
            }
        });
    }
    function settleBatch(batch) {
        pendingUndoBatches = pendingUndoBatches.filter(id => id !== batch);
        toolRunner.dispatch("clipboard", baseArgs.concat(["--settle", String(batch)]), 8000, 0, null);
    }
    Component.onDestruction: {
        const pending = pendingUndoBatches.slice();
        pendingUndoBatches = [];
        for (let i = 0; i < pending.length; i++) {
            toolRunner.dispatch("clipboard", baseArgs.concat(["--settle", String(pending[i])]), 4000, 0, null);
        }
    }
}
