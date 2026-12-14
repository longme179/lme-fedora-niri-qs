// SPDX-License-Identifier: AGPL-3.0-or-later
// Role: LiquidBlobSurface.qml (shared layer) — reusable 2D SDF liquid-blending surface.
// REL: qml/components/shaders/liquid-blob.frag, qml/panels/ActivityIsland.qml, qml/panels/Bar.qml
// INVARIANT: Unloads ShaderEffect via Loader whenever inactive, reduced-motion, batterySaver, or Software.
pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Window
import "../theme"

Item {
    id: root
    property bool allowed: true
    property real smoothFactor: 18
    property int rectCount: 0
    property vector4d rect0: Qt.vector4d(0, 0, 0, 0)
    property vector4d radii0: Qt.vector4d(0, 0, 0, 0)
    property vector4d rect1: Qt.vector4d(0, 0, 0, 0)
    property vector4d radii1: Qt.vector4d(0, 0, 0, 0)
    property vector4d rect2: Qt.vector4d(0, 0, 0, 0)
    property vector4d radii2: Qt.vector4d(0, 0, 0, 0)
    property vector4d rect3: Qt.vector4d(0, 0, 0, 0)
    property vector4d radii3: Qt.vector4d(0, 0, 0, 0)
    property vector4d rect4: Qt.vector4d(0, 0, 0, 0)
    property vector4d radii4: Qt.vector4d(0, 0, 0, 0)
    property vector4d rect5: Qt.vector4d(0, 0, 0, 0)
    property vector4d radii5: Qt.vector4d(0, 0, 0, 0)
    property color tintColor: Theme.panel
    property real panelOpacity: Theme.panelOpacity
    property color borderColor: Theme.outlineVariant
    property real borderWidth: 1
    property real shadow: 0
    property real nest: 0
    property real bezelReference: Math.min(width, height)
    readonly property bool software: GraphicsInfo.api === GraphicsInfo.Software
    readonly property var hostWindow: Window.window
    readonly property bool active: allowed
        && Theme.liquidBlend
        && Theme.animations
        && !Theme.batterySaver
        && !software
        && visible
        && width > 0 && height > 0
        && rectCount >= 1
        && !!hostWindow && hostWindow.visible
    readonly property real baseRim: 0.45 * (Theme.glass.rim ?? 1)
    readonly property bool ready: active && blobLoader.status === Loader.Ready
    objectName: "liquidBlobSurface"

    Loader {
        id: blobLoader
        anchors.fill: parent
        active: root.active
        visible: active
        sourceComponent: blobShader
    }

    Component {
        id: blobShader
        ShaderEffect {
            property vector2d itemSize: Qt.vector2d(width, height)
            property real smoothFactor: root.smoothFactor
            property real rectCount: Math.max(0, Math.min(6, root.rectCount))
            property color tintColor: Theme.liquidGlass ? Theme.panel : root.tintColor
            property real tintAmount: 0.35 * 0.5 * (1 - 0.5 * root.nest)
            property real panelOpacity: root.panelOpacity
            property real bezel: Math.max(3, Math.min(14, root.bezelReference * 0.28)) * (Theme.glass.edgeWidth ?? 1)
            property real rim: root.baseRim
            property real shadowAmt: root.shadow * (1 - 0.6 * root.nest)
            property real nest: root.nest
            property real grain: Theme.glass.grain ?? 0.004
            property real solidMode: Theme.liquidGlass ? 0 : 1
            property color borderColor: root.borderColor
            property real borderWidth: root.borderWidth
            property vector4d rect0: root.rect0
            property vector4d radii0: root.radii0
            property vector4d rect1: root.rect1
            property vector4d radii1: root.radii1
            property vector4d rect2: root.rect2
            property vector4d radii2: root.radii2
            property vector4d rect3: root.rect3
            property vector4d radii3: root.radii3
            property vector4d rect4: root.rect4
            property vector4d radii4: root.radii4
            property vector4d rect5: root.rect5
            property vector4d radii5: root.radii5
            fragmentShader: Qt.resolvedUrl("shaders/liquid-blob.frag.qsb")
        }
    }
}
