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

QtObject {
    id: root

    readonly property bool inert: Quickshell.env("LME_SHELL_DEMO") === "1"
        || Quickshell.env("LME_SHELL_PREVIEW") === "1"
        || Quickshell.env("LME_SHELL_BACKEND_DEMO") === "1"
    property var runner  // (argv, seconds, done) => void — done(ok, stdout); tests inject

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

    property CommandRunner toolRunner: CommandRunner {}

    function runTool(argv, seconds, done) {
        if (runner) return runner(argv, seconds, done);
        const name = (argv && argv.length) ? String(argv[0]) : "media_ops";
        toolRunner.dispatch(name, argv, Math.max(100, Math.round(seconds * 1000)), 0, (ok, text) => {
            if (done) done(ok, text);
        });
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
