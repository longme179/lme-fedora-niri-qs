// SPDX-License-Identifier: GPL-3.0-only
// Decode-size policy adapted from iNiR Hub families/iris/components/IrisImage.qml
// (MIT © 2026 snowarch and the iNiR Hub contributors); modified for LME conventions.
pragma ComponentBehavior: Bound
import QtQuick
import Quickshell

Image {
    id: root

    property real decodeWidth: root.width
    property real decodeHeight: root.height
    readonly property real pixelRatio: root.QsWindow.window?.devicePixelRatio ?? 1

    function step(value: real): int {
        return Math.max(32, Math.ceil(value * root.pixelRatio / 32) * 32)
    }

    // Qt 6 QSGPlainTexture shares textures by exact sourceSize and flips mipmaps across twins; offset +2/+1 px.
    readonly property int apart: root.mipmap ? 2 : 1
    sourceSize: Qt.size(root.step(root.decodeWidth) + root.apart, root.step(root.decodeHeight) + root.apart)
    fillMode: Image.PreserveAspectCrop
    asynchronous: true
    smooth: true
    mipmap: true
    retainWhileLoading: true
}
