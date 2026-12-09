// SPDX-License-Identifier: AGPL-3.0-or-later
// Role: MediaOpsState.qml (Q6 leg 2b) — one-shot owner for wallpaper, palette, and gowall ops.
// REL: scripts/media_ops.py (--op <op> --payload <json>);
//      qml/services/StorageState.qml (publishValues for live preferences updates);
//      qml/services/ShellState.qml (routes media/palette/gowall actions here).
// INVARIANT: ZERO ShellState import (composition stays acyclic); demo/preview/backendDemo are inert.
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

    property var wallpaperLibrary: ({entries: []})
    property var palettePreview: ({colors: {}, path: ""})
    property var paletteSinks: ({})
    property var imageUtilities: ({themes: [], images: [], colors: []})
    readonly property var wallpaperTransitions: [
        "fade", "simple", "left", "right", "top", "bottom",
        "wipe", "wave", "grow", "center", "any", "outer", "random"
    ]

    readonly property string scriptPath: Quickshell.shellPath("scripts/media_ops.py")
    readonly property var handledActions: [
        "wallpaper", "wallpaperNext", "wallpaperResetOutput", "wallpaperScan",
        "palettePreview", "paletteApply", "paletteSync", "paletteSinkSync", "paletteSinkUndo",
        "palettePreset", "paletteReset",
        "appearanceSave", "appearanceApply", "appearanceDelete",
        "settingsExport", "settingsImport",
        "gowallThemes", "gowallGenerate", "gowallSave", "gowallApply", "gowallSetup", "imageOpen"
    ]

    property Process tool: Process {
        id: mediaTool
        stdinEnabled: false
        property var reply: null
        property string collected: ""
        property bool startedOnce: false
        property bool timedOut: false
        stdout: SplitParser { onRead: line => { mediaTool.collected += line + "\n"; } }
        stderr: SplitParser { onRead: line => { } }
        onStarted: startedOnce = true
        onExited: (code, status) => {
            toolWatchdog.stop();
            const done = mediaTool.reply;
            mediaTool.reply = null;
            const ok = code === 0 && mediaTool.startedOnce && !mediaTool.timedOut;
            root.toolBusy = false;
            if (done) done(ok, mediaTool.collected);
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

    function applyParsed(parsed) {
        if (!parsed || typeof parsed !== "object") return;
        if (parsed.library !== undefined) root.wallpaperLibrary = parsed.library;
        if (parsed.preferences !== undefined) StorageState.publishValues(parsed.preferences);
        if (parsed.palettePreview !== undefined) root.palettePreview = parsed.palettePreview;
        if (parsed.paletteSinks !== undefined) root.paletteSinks = parsed.paletteSinks;
        if (parsed.imageUtilities !== undefined) {
            root.imageUtilities = Object.assign({}, root.imageUtilities || {}, parsed.imageUtilities);
        }
        if (parsed.themes !== undefined) {
            root.imageUtilities = Object.assign({}, root.imageUtilities || {}, {themes: parsed.themes});
        }
    }

    function refreshSinks() {
        if (inert) return;
        runTool(["python3", "-u", scriptPath, "--op", "paletteSinkStatus", "--payload", "{}"], 10, (ok, text) => {
            const parsed = parseReply(text);
            if (ok && parsed && parsed.ok === true) applyParsed(parsed);
        });
    }

    function handles(action) {
        return handledActions.includes(action);
    }

    function canRoute(action, payload, context) {
        return !inert && handles(action);
    }

    function perform(action, request, done, context) {
        const payload = Object.assign({}, request || {});
        if (action === "paletteApply" && payload.preview === undefined) {
            payload.preview = root.palettePreview;
        }
        const timeout = action === "gowallGenerate" ? 600 : (action.startsWith("gowall") || action === "wallpaperScan") ? 30 : 15;
        runTool(["python3", "-u", scriptPath, "--op", action, "--payload", JSON.stringify(payload)], timeout, (ok, text) => {
            const parsed = parseReply(text);
            applyParsed(parsed);
            if (!ok || !parsed || parsed.ok !== true) {
                if (done) done(false, (parsed && parsed.message) ? parsed.message : "Media operation failed.");
                return;
            }
            if (done) done(true, parsed.message || "");
        });
    }
}
