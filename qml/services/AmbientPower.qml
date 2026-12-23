pragma Singleton
import QtQuick
import Quickshell

QtObject {
    id: root

    property bool ambientSuppressed: false

    readonly property bool overlayActive: !ShellState.batterySaverActive
                                        && !LockState.screenLocked
                                        && !root.ambientSuppressed

    readonly property bool ambientActive: root.overlayActive && !root.outputCovered

    readonly property string state: root.ambientActive ? "active"
        : root.ambientSuppressed ? "suppressed"
        : LockState.screenLocked ? "locked"
        : ShellState.batterySaverActive ? "battery"
        : "covered"

    // Niri windows[].layout varies across versions: [w, h] in window_size, or {width, height} directly or under size.
    function _windowSize(win) {
        const l = win && win.layout;
        if (!l) return null;
        if (l.width && l.height) return { width: l.width, height: l.height };
        const ws = l.window_size || l.size;
        if (Array.isArray(ws) && ws.length >= 2) return { width: ws[0], height: ws[1] };
        if (ws && ws.width && ws.height) return { width: ws.width, height: ws.height };
        return null;
    }

    // Niri exposes no is_fullscreen flag; infer covered outputs from fullscreen (>=98%) or tiled (>=94%x90%) layout geometry.
    readonly property bool outputCovered: {
        const section = NiriState.section || {};
        const wins = section.windows || [];
        const workspaces = section.workspaces || [];
        const screens = Quickshell.screens;
        if (!screens || !screens.length || !wins.length) return false;
        const barReserve = (ShellState.preferences.barHeight || 42) + (ShellState.preferences.barEdgeMargin ?? 6) + 18;
        const activeWsByOutput = {};
        for (let i = 0; i < workspaces.length; i++) {
            const ws = workspaces[i];
            if (ws && (ws.is_active || ws.is_focused)) activeWsByOutput[String(ws.output || "")] = ws.id;
        }
        const displayOutputs = (DisplayState.section && DisplayState.section.outputs) || [];
        let coveredCount = 0;
        let validScreens = 0;
        for (let s = 0; s < screens.length; s++) {
            const scr = screens[s];
            const outName = String(scr.name || "");
            const disp = displayOutputs.find(o => o && o.name === outName);
            const w = (disp && disp.logical && disp.logical.width) || scr.width || 0;
            const h = (disp && disp.logical && disp.logical.height) || scr.height || 0;
            if (w <= 0 || h <= 0) continue;
            validScreens++;
            const usableH = Math.max(1, h - barReserve);
            const activeWsId = outName in activeWsByOutput ? activeWsByOutput[outName] : ("" in activeWsByOutput ? activeWsByOutput[""] : undefined);
            let screenCovered = false;
            let tiledWidth = 0;
            for (let i = 0; i < wins.length; i++) {
                const win = wins[i];
                const size = root._windowSize(win);
                if (!size) continue;
                if (activeWsId !== undefined && win.workspace_id !== activeWsId) continue;
                if (size.width >= w * 0.98 && size.height >= h * 0.98) { screenCovered = true; break; }
                if (win.is_floating === true) continue;
                if (size.height >= usableH * 0.90) tiledWidth += size.width;
            }
            if (!screenCovered && tiledWidth >= w * 0.94) screenCovered = true;
            if (screenCovered) coveredCount++;
        }
        return validScreens > 0 && coveredCount === validScreens;
    }
}