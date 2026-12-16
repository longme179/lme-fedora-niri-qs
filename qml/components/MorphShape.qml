// SPDX-License-Identifier: AGPL-3.0-or-later
// Role: MorphShape.qml (shared layer, fan-in 3) — GPU SDF morphing for circle/square/flower.
// Shared component/helper; keep API stable for wide QML reuse.
// REL: qml/components/shaders/morph-shape.frag(.qsb) – 2D SDF shader; falls back to plain
//      Rectangle when resting as a circle or running under software rendering.
pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Window
import "../theme"

Item {
    id: root
    property string shape: "circle"
    property string initialShape: ""
    property color color: Theme.accent
    property color strokeColor: "transparent"
    property real strokeWidth: 0

    function shapeIdFor(name): real {
        if (name === "square") return 1;
        if (name === "flower") return 2;
        return 0;
    }

    property real fromShape: 0
    property real toShape: 0
    property real morphT: 1
    property bool _ready: false

    readonly property bool software: GraphicsInfo.api === GraphicsInfo.Software
    readonly property bool animating: morphAnim.running
    readonly property bool useShader: !software && (toShape > 0.5 || fromShape > 0.5 || morphAnim.running)

    Component.onCompleted: {
        morphAnim.stop();
        const targetId = shapeIdFor(shape);
        const startId = initialShape.length > 0 ? shapeIdFor(initialShape) : targetId;
        if (Theme.animations && !software && Math.abs(targetId - startId) >= 0.01) {
            fromShape = startId;
            toShape = targetId;
            morphT = 0;
            _ready = true;
            morphAnim.restart();
            return;
        }
        fromShape = toShape = targetId;
        morphT = 1;
        _ready = true;
    }

    onShapeChanged: {
        if (!_ready) return;
        const nextId = shapeIdFor(shape);
        if (Math.abs(nextId - toShape) < 0.01) return;
        if (!Theme.animations || software) {
            morphAnim.stop();
            fromShape = nextId;
            toShape = nextId;
            morphT = 1;
            return;
        }
        fromShape = morphT >= 0.5 ? toShape : fromShape;
        toShape = nextId;
        morphT = 0;
        morphAnim.restart();
    }

    NumberAnimation {
        id: morphAnim
        target: root
        property: "morphT"
        from: 0
        to: 1
        duration: Motion.durationFor("spatial", false, 0)
        easing.type: Easing.BezierSpline
        easing.bezierCurve: Theme.spatialCurve
        onFinished: root.fromShape = root.toShape
    }

    Rectangle {
        anchors.fill: parent
        visible: !root.useShader
        radius: root.shape === "square" ? Math.min(width, height) * 0.24 : Math.min(width, height) * 0.5
        color: root.color
        border.color: root.strokeColor
        border.width: root.strokeWidth
    }

    Loader {
        anchors.fill: parent
        active: root.useShader && root.width > 0 && root.height > 0
        visible: active
        sourceComponent: ShaderEffect {
            property vector2d itemSize: Qt.vector2d(width, height)
            property color fillColor: root.color
            property color strokeColor: root.strokeColor
            property real strokeWidth: root.strokeWidth
            property real fromShape: root.fromShape
            property real toShape: root.toShape
            property real morphT: root.morphT
            fragmentShader: Qt.resolvedUrl("shaders/morph-shape.frag.qsb")
        }
    }
}
