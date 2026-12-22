// SPDX-License-Identifier: AGPL-3.0-or-later
// Role: MediaOpsState.qml (Q6 leg 2b) — one-shot owner for wallpaper, palette, and gowall ops.
// REL: scripts/media_ops.py (--op <op> --payload <json>);
//      qml/services/StorageState.qml (publishValues for live preferences updates);
//      qml/services/ShellState.qml (routes media/palette/gowall actions here).
// INVARIANT: ZERO ShellState import (composition stays acyclic); demo/preview are inert.
pragma Singleton
pragma ComponentBehavior: Bound
import QtQuick
import Quickshell
import "WallpaperModel.js" as WallpaperModel

QtObject {
    id: root

    readonly property bool inert: SessionEnv.demo

    property var wallpaperLibrary: ({entries: []})
    property var palettePreview: ({colors: {}, path: ""})
    property var paletteSinks: ({})
    property var imageUtilities: ({themes: [], images: [], colors: []})
    readonly property var wallpaperTransitions: WallpaperModel.TRANSITIONS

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

    function applyParsed(parsed) {
        if (!parsed || typeof parsed !== "object") return;
        if (parsed.library !== undefined) root.wallpaperLibrary = parsed.library;
        if (parsed.preferences !== undefined) {
            if (StorageState.defaults !== null) StorageState.publishValues(parsed.preferences);
            else StorageState.refresh();
        }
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
        toolRunner.dispatchJson("media_ops", ["python3", "-u", scriptPath, "--op", "paletteSinkStatus", "--payload", "{}"], 10000, 0, (ok, parsed) => {
            if (ok && parsed && parsed.ok === true) applyParsed(parsed);
        });
    }

    function handles(action) {
        return handledActions.includes(action);
    }

    function perform(action, request, done, context) {
        const payload = Object.assign({}, request || {});
        if (action === "paletteApply" && payload.preview === undefined) {
            payload.preview = root.palettePreview;
        }
        const timeoutMs = (action === "gowallGenerate" ? 600 : (action.startsWith("gowall") || action === "wallpaperScan") ? 30 : 15) * 1000;
        toolRunner.dispatchJson("media_ops", ["python3", "-u", scriptPath, "--op", action, "--payload", JSON.stringify(payload)], timeoutMs, 0, (ok, parsed) => {
            applyParsed(parsed);
            if (!ok || !parsed || parsed.ok !== true) {
                if (done) done(false, (parsed && parsed.message) ? parsed.message : "Media operation failed.");
                return;
            }
            if (done) done(true, parsed.message || "");
        });
    }
}
