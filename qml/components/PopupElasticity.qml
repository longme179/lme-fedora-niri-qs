// SPDX-License-Identifier: AGPL-3.0-or-later
// Role: PopupElasticity.qml (shared layer, fan-in 2).
// Shared component/helper; keep API stable for wide QML reuse.
pragma ComponentBehavior: Bound
import QtQuick
import "../theme"

Item {
    id: root
    property Item surface: null
    property bool allowed: true
    property bool mounted: false
    property bool warmup: false
    property bool horizontal: false
    property real velocity: 0
    property real resizeVelocityX: 0
    property real resizeVelocityY: 0
    property bool bounded: false
    readonly property bool engaged: allowed && Theme.activeMotionPreset.elasticity === "jelly-mesh" && Theme.springMotion && Theme.animations && !Theme.batterySaver && mounted && !!surface
    readonly property bool resizeElasticity: engaged && Theme.panelSwapMode === "morph"
    readonly property bool software: GraphicsInfo.api === GraphicsInfo.Software
    readonly property real maxResizeStrain: 0.055
    readonly property real primaryStrain: engaged ? Math.max(-.42, Math.min(.42, shape.value)) : 0
    readonly property real resizeStrain: resizeElasticity ? Math.max(-maxResizeStrain, Math.min(maxResizeStrain, resizeShape.value)) : 0
    readonly property bool usingResizeStrain: resizeElasticity && !shape.running && Math.abs(primaryStrain) <= .0005 && (resizeShape.running || Math.abs(resizeStrain) > .0005)
    readonly property real strain: usingResizeStrain ? resizeStrain : primaryStrain
    // FBO jelly-mesh layer only engages for slide flight (primaryStrain); resize inertia uses zero-FBO Scale.
    readonly property bool rendering: engaged && (warmup || shape.running || Math.abs(primaryStrain) > .0005)
    readonly property real stretch: 1 + .7 * Math.abs(strain)
    readonly property real fitScale: bounded ? 1 / (1 + .94 * Math.abs(strain)) : 1
    // Latch dominant resize axis at morph start so 2D resizes never flip 90 deg mid-flight.
    property bool resizeHorizontal: true
    readonly property real resizeScaleFactor: usingResizeStrain && !rendering ? 1 + .45 * resizeStrain : 1
    onResizeVelocityXChanged: if (resizeElasticity && !resizeShape.running && Math.abs(resizeShape.value) <= .0005 && (Math.abs(resizeVelocityX) > 1 || Math.abs(resizeVelocityY) > 1)) resizeHorizontal = Math.abs(resizeVelocityX) >= Math.abs(resizeVelocityY)
    onResizeVelocityYChanged: if (resizeElasticity && !resizeShape.running && Math.abs(resizeShape.value) <= .0005 && (Math.abs(resizeVelocityX) > 1 || Math.abs(resizeVelocityY) > 1)) resizeHorizontal = Math.abs(resizeVelocityX) >= Math.abs(resizeVelocityY)
    visible: false
    function attach() { if (surface && !surface.transform.includes(squeeze)) surface.transform.push(squeeze); }
    onSurfaceChanged: attach()
    Component.onCompleted: attach()
    SpringMotion {
        id: shape
        enabled: root.engaged
        readonly property real speed: root.surface ? root.velocity / Math.max(120, root.horizontal ? root.surface.width : root.surface.height) / Theme.motionSpeed : 0
        target: root.engaged ? speed / (3 + Math.abs(speed)) * (.28 + .18 * Theme.motionBounce) : 0
        stiffness: 760 * Theme.motionSpeed * Theme.motionSpeed
        damping: 2 * Math.sqrt(stiffness) * (.62 - .12 * Theme.motionBounce)
        positionEpsilon: .0005; velocityEpsilon: .005
        onTargetChanged: retarget(target)
    }
    // Subtle capped resize inertia for fluid container morphs (applied via zero-FBO Scale).
    SpringMotion {
        id: resizeShape
        enabled: root.resizeElasticity
        readonly property real dominantVelocity: root.resizeHorizontal ? root.resizeVelocityX : root.resizeVelocityY
        readonly property real axisSize: root.surface ? Math.max(180, root.resizeHorizontal ? root.surface.width : root.surface.height) : 180
        readonly property real speed: root.resizeElasticity ? dominantVelocity / axisSize / Theme.motionSpeed : 0
        target: root.resizeElasticity
            ? Math.max(-root.maxResizeStrain, Math.min(root.maxResizeStrain, speed / (4 + Math.abs(speed)) * (.04 + .02 * Theme.motionBounce)))
            : 0
        stiffness: 680 * Theme.motionSpeed * Theme.motionSpeed
        damping: 2 * Math.sqrt(stiffness) * (.72 - .10 * Theme.motionBounce)
        positionEpsilon: .0005; velocityEpsilon: .005
        onTargetChanged: retarget(target)
    }
    Scale {
        id: squeeze
        origin.x: root.surface ? root.surface.width / 2 : 0
        origin.y: root.surface ? root.surface.height / 2 : 0
        xScale: root.usingResizeStrain && !root.rendering
            ? (root.resizeHorizontal ? root.resizeScaleFactor : 1 / root.resizeScaleFactor)
            : (root.software ? (root.horizontal ? root.stretch : 1 / root.stretch) * root.fitScale : 1)
        yScale: root.usingResizeStrain && !root.rendering
            ? (root.resizeHorizontal ? 1 / root.resizeScaleFactor : root.resizeScaleFactor)
            : (root.software ? (root.horizontal ? 1 / root.stretch : root.stretch) * root.fitScale : 1)
    }
    Component {
        id: effect
        ShaderEffect {
            property var source
            property real strain: root.strain
            property real horizontal: root.horizontal ? 1 : 0
            property real fit: root.bounded ? 1 : 0
            property vector2d sizePx: Qt.vector2d(width, height)
            mesh: Qt.size(16, 16)
            vertexShader: Qt.resolvedUrl("shaders/popup-jelly.vert.qsb")
            fragmentShader: Qt.resolvedUrl("shaders/popup-jelly.frag.qsb")
        }
    }
    Binding { target: root.surface ? root.surface.layer : null; property: "effect"; value: effect; when: root.engaged && !root.software; restoreMode: Binding.RestoreBindingOrValue }
    Binding { target: root.surface ? root.surface.layer : null; property: "smooth"; value: true; when: root.engaged && !root.software; restoreMode: Binding.RestoreBindingOrValue }
    Binding { target: root.surface ? root.surface.layer : null; property: "enabled"; value: root.rendering; when: root.engaged && !root.software; restoreMode: Binding.RestoreBindingOrValue }
}
