// SPDX-License-Identifier: AGPL-3.0-or-later
// Role: SessionEnv.qml (shared layer) — per-process session environment flags.
pragma Singleton
import QtQuick
import Quickshell

QtObject {
    readonly property bool demo: Quickshell.env("LME_SHELL_DEMO") === "1" || Quickshell.env("LME_SHELL_PREVIEW") === "1"
    readonly property bool preview: Quickshell.env("LME_SHELL_PREVIEW") === "1"
    readonly property bool settingsApp: Quickshell.env("LME_SHELL_SETTINGS") === "1"
    readonly property bool liveSession: !demo && !settingsApp
    readonly property bool wayland: (Quickshell.env("WAYLAND_DISPLAY") || "").length > 0
    readonly property string niriSocket: Quickshell.env("NIRI_SOCKET") || ""
}
