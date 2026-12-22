// Role: CommandRunner.qml (shared layer) — queued one-shot allowlisted CLI runner (Q3 inventory
// families; the plan §4 Q4 Process machinery, scoped to what these families need).
// REL: scripts/command_runner.py – the argv/error contract this ports (no shell evaluation,
// LC_ALL=C, timeouts, bounded output, TERM→KILL stop, FailedToStart detection). Instantiated
// per service (AudioDeviceState/NetworkInventoryState) so one family never queues behind the
// other; argv arrays are caller-built constants, which is the allowlist by construction.
// INVARIANT: every dispatched request settles exactly once through done(ok, text, error) with
// command_runner.py's exact error strings; requests queue (a second dispatch waits) so no
// pending slot can leak. GOTCHA: onExited also fires after running=false (terminate), so a
// cancellation resolves through the settled flag before the failure path composes; the
// StdioCollector replaces its text per run (waitForEnd), so no manual clearing is needed.
import QtQuick
import Quickshell
import Quickshell.Io

Process {
    id: tool

    property bool coalesce: false
    property var queue: []            // [{name, argv, stdinText, timeout, cap, done}]
    property var current: null
    readonly property bool busy: current !== null
    property bool settled: false
    property bool timedOut: false
    property var cancelled: null      // handler(request) set by the owning service before stopping
    environment: ({LC_ALL: "C"})
    stdinEnabled: false
    stdout: StdioCollector { id: collector }
    stderr: StdioCollector { id: failures }

    property Timer watchdog: Timer {
        onTriggered: { tool.timedOut = true; tool.running = false; tool.killer.restart(); }
    }
    // The backend's stop ladder: SIGTERM, 100 ms, SIGKILL.
    property Timer killer: Timer {
        interval: 100
        onTriggered: if (tool.current && !tool.settled) tool.signal(9)
    }

    onStarted: {
        if (tool.current && tool.current.stdinText !== null) {
            const payload = tool.current.stdinText;
            tool.current.stdinText = null;
            tool.write(payload);
            tool.stdinEnabled = false;
        }
    }
    onExited: code => {
        tool.settled = true; tool.watchdog.stop(); tool.killer.stop();
        const request = tool.current;
        if (!request) return;
        if (tool.cancelled) return finishWith(tool.cancelled, request);
        if (tool.timedOut) return settle(request, false, "", request.name + " timed out");
        if (code === 0) {
            const text = String(collector.text || "");
            if (request.cap && text.length > request.cap)
                return settle(request, false, "", request.name + " output exceeds " + request.cap + " bytes");
            return settle(request, true, text, "");
        }
        const detail = String(failures.text || collector.text || "").trim()
            .replace(/\x1b\[[0-?]*[ -/]*[@-~]/g, "").trim().slice(0, 350);
        settle(request, false, "", request.name + " failed (" + code + ")" + (detail ? ": " + detail : ""));
    }
    onRunningChanged: if (!running && !settled && current) {  // FailedToStart
        tool.settled = true; tool.watchdog.stop(); tool.killer.stop();
        const request = tool.current;
        if (tool.cancelled) finishWith(tool.cancelled, request);
        else settle(request, false, "", "Required command is unavailable: " + request.name);
    }

    function enqueue(request) {
        if (current) {
            if (coalesce && queue.length) {
                const dropped = queue.splice(0, queue.length);
                queue.push(request);
                for (let i = 0; i < dropped.length; i++) {
                    if (dropped[i]) {
                        dropped[i].stdinText = null;
                        if (dropped[i].done) dropped[i].done(true, "", "", true);
                    }
                }
                return;
            }
            queue.push(request);
            return;
        }
        start(request);
    }

    // done(ok, stdout, error[, coalesced]); timeout in milliseconds, cap in characters.
    function dispatch(name, argv, timeout, cap, done) {
        enqueue({name: name, argv: argv, stdinText: null, timeout: timeout, cap: cap, done: done});
    }

    function dispatchStdin(name, argv, stdinText, timeoutMs, maxBytes, done) {
        const text = stdinText === null || stdinText === undefined ? "" : String(stdinText);
        enqueue({name: name, argv: argv, stdinText: text, timeout: timeoutMs, cap: maxBytes, done: done});
    }

    function parseLastJsonLine(text) {
        const lines = String(text || "").split("\n").filter(line => line.trim().length > 0);
        if (!lines.length) return null;
        try { return JSON.parse(lines[lines.length - 1]); } catch (_) { return null; }
    }

    function dispatchJson(name, argv, timeoutMs, maxBytes, done) {
        dispatch(name, argv, timeoutMs, maxBytes, (ok, text, error) => {
            if (done) done(ok, parseLastJsonLine(text), text, error);
        });
    }

    function callShellIpc(method, args, done) {
        if (typeof args === "function") { done = args; args = []; }
        const bin = Quickshell.env("LME_QS_BINARY") || "quickshell";
        const entry = Quickshell.env("LME_SHELL_ENTRY");
        const extra = Array.isArray(args) ? args.map(String) : [];
        const argv = [bin].concat(entry ? ["-p", entry] : ["-c", "lme-shell"], ["ipc", "call", "shell", String(method)], extra);
        dispatch(bin, argv, 3000, 1048576, (ok, text, error) => {
            let parsed = null;
            if (ok && text) {
                try {
                    parsed = JSON.parse(String(text).trim());
                    if (typeof parsed === "string") parsed = JSON.parse(parsed);
                } catch (_) { parsed = null; }
            }
            if (done) done(ok, parsed, text, error);
        });
    }

    function start(request) {
        current = request; settled = false; timedOut = false; cancelled = null;
        stdinEnabled = request.stdinText !== null;
        command = request.argv; watchdog.interval = request.timeout; watchdog.restart();
        running = true;
    }

    // Stop the in-flight command and hand it to handler(request) instead of its done callback
    // (the network activation cancel path).
    function stopCurrent(handler) {
        if (!current || settled) return false;
        cancelled = handler;
        running = false;
        killer.restart();
        return true;
    }

    property Process detachedProc: Process {
        stdinEnabled: false
    }

    function spawnDetached(argv) {
        detachedProc.command = argv;
        detachedProc.startDetached();
    }

    function settle(request, ok, text, error) {
        if (request) request.stdinText = null;
        current = null; timedOut = false; cancelled = null; stdinEnabled = false;
        watchdog.stop(); killer.stop();
        try {
            if (request && request.done) request.done(ok, text, error);
        } finally {
            if (!current && queue.length) start(queue.shift());
        }
    }
    function finishWith(handler, request) {
        if (request) request.stdinText = null;
        current = null; timedOut = false; cancelled = null; stdinEnabled = false;
        watchdog.stop(); killer.stop();
        try {
            handler(request);
        } finally {
            if (!current && queue.length) start(queue.shift());
        }
    }
}
