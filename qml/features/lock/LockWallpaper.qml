// SPDX-License-Identifier: AGPL-3.0-or-later
// Role: LockWallpaper.qml (lock layer, fan-in 1 — LockSurface's backdrop).
// Ported from the wallpaper half of iNiR's LockSurface.qml @ edca6cc (GPL-3.0):
// the current session wallpaper, blurred and dimmed behind the lock UI.
// Phase 1 policy (plan decision D2): static image + MultiEffect blur only — the
// shell has no gif/video wallpapers, so iNiR's second pipeline is unnecessary.
// GOTCHA (iNiR #163/#164): cache stays false; a cached lock wallpaper pins the
// source image in QPixmapCache for the whole session.
pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Effects
import "../../services"
import "../../theme"

Item {
    id: root
    anchors.fill: parent

    // WallpaperState.current() is the live wallpaper path; the bundled Dracula
    // asset is the same fallback the desktop preview uses when none is set.
    readonly property string source: WallpaperState.current("") || "../../../assets/wallpapers/liquid-dracula.png"
    readonly property color tint: Theme.background
    // The blur preference (Phase 3 PR2, config/lock.json) with the battery-saver
    // override; without blur the wallpaper renders dim-only.
    readonly property bool blurEnabled: ShellState.preferences.lockBlur !== false && !Theme.batterySaver

    Image {
        id: wallpaper
        anchors.fill: parent
        source: root.source
        // Decode at half resolution when blurred (4x less VRAM & GPU blur work) and cap to display size otherwise.
        sourceSize: root.width > 0 && root.height > 0
            ? Qt.size(Math.max(1, Math.round(root.width * (root.blurEnabled ? 0.5 : 1))),
                      Math.max(1, Math.round(root.height * (root.blurEnabled ? 0.5 : 1))))
            : Qt.size(960, 540)
        fillMode: Image.PreserveAspectCrop
        cache: false
        visible: !root.blurEnabled
        asynchronous: true
    }

    Loader {
        id: blurLoader
        anchors.fill: wallpaper
        active: root.blurEnabled
        visible: active
        sourceComponent: MultiEffect {
            id: blur
            anchors.fill: parent
            source: wallpaper
            // D2 policy: MultiEffect blur, user-toggleable, automatically off while
            // battery saver is active (Theme.batterySaver mirrors the saver state).
            blurEnabled: true
            blur: 0.8
            blurMax: 32
            blurMultiplier: 1.0
            autoPaddingEnabled: false
            // Omit layer.enabled so WlSessionLockSurface does not pin an extra GPU FBO texture across DRM/EGL suspend/resume cycles on hybrid/NVIDIA/AMD/Intel drivers.
            // Slight zoom hides the blurred edge sampling at the screen border.
            scale: 1.1
        }
    }

    // A dark tint plus a flat dim keep text readable over any wallpaper.
    Rectangle {
        anchors.fill: parent
        color: Qt.rgba(root.tint.r, root.tint.g, root.tint.b, 0.35)
    }
    Rectangle {
        anchors.fill: parent
        color: "#59000000"
    }
}
