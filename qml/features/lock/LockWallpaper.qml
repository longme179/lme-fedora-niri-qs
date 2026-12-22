// SPDX-License-Identifier: AGPL-3.0-or-later
// Adapted from iNiR LockSurface.qml @ edca6cc (GPL-3.0).
pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Effects
import "../../services"
import "../../theme"

Item {
    id: root
    anchors.fill: parent

    readonly property string source: WallpaperState.current("") || "../../../assets/wallpapers/liquid-dracula.png"
    readonly property color tint: Theme.background
    readonly property bool blurEnabled: ShellState.preferences.lockBlur !== false && !Theme.batterySaver

    Image {
        id: wallpaper
        anchors.fill: parent
        source: root.source
        sourceSize: root.width > 0 && root.height > 0
            ? Qt.size(Math.max(1, Math.round(root.width * (root.blurEnabled ? 0.5 : 1))),
                      Math.max(1, Math.round(root.height * (root.blurEnabled ? 0.5 : 1))))
            : Qt.size(960, 540)
        fillMode: Image.PreserveAspectCrop
        // cache: false avoids pinning the decoded wallpaper in QPixmapCache for the session.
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
            blurEnabled: true
            blur: 0.8
            blurMax: 32
            blurMultiplier: 1.0
            autoPaddingEnabled: false
            // Omit layer.enabled so WlSessionLockSurface does not pin an extra GPU FBO across DRM/EGL suspend.
            scale: 1.1
        }
    }

    Rectangle {
        anchors.fill: parent
        color: Qt.rgba(root.tint.r, root.tint.g, root.tint.b, 0.35)
    }
    Rectangle {
        anchors.fill: parent
        color: "#59000000"
    }
}
