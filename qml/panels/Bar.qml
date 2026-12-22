// Role: Bar.qml (host layer, fan-in 3).
// Panel/feature UI; dispatches backend actions via ShellState.run(action,payload) where applicable.
import QtQuick
import Quickshell
import "../bar"
import "../components"
import "../services"
import "../theme"

Item {
    id: root
    property var screenInfo: null
    property var windowInfo: null
    readonly property var layout: ShellState.preferences.barLayout || BarRegistry.defaults
    readonly property bool islands: ShellState.preferences.barStyle === "islands"
    readonly property Region blurRegion: Region { regions: [surface.blurRegion, leftGroup.blurRegion, centerGroup.blurRegion, rightGroup.blurRegion] }
    readonly property Region inputMask: Region { regions: root.islands ? [leftMask, centerMask, rightMask] : [fullMask] }
    Region { id: fullMask; item: root }
    Region { id: leftMask; item: root.hasLeft ? leftGroup : null }
    Region { id: centerMask; item: root.hasCenter ? centerGroup : null }
    Region { id: rightMask; item: root.hasRight ? rightGroup : null }
    readonly property real liquidSmoothFactor: 20
    readonly property bool hasLeft: leftGroup.visible && leftGroup.width > 0
    readonly property bool hasCenter: centerGroup.visible && centerGroup.width > 0
    readonly property bool hasRight: rightGroup.visible && rightGroup.width > 0
    readonly property real minIslandGap: {
        let gap = 1e6;
        if (hasLeft && hasCenter) gap = Math.min(gap, centerGroup.x - (leftGroup.x + leftGroup.width));
        if (hasCenter && hasRight) gap = Math.min(gap, rightGroup.x - (centerGroup.x + centerGroup.width));
        if (hasLeft && !hasCenter && hasRight) gap = Math.min(gap, rightGroup.x - (leftGroup.x + leftGroup.width));
        return gap;
    }
    // Hysteresis prevents rapid shader oscillation when dynamic bar titles jitter near the bridge threshold.
    property bool _bridgeLatched: false
    function updateBridgeLatch() {
        const eligible = islands && Theme.liquidBlend && GraphicsInfo.api !== GraphicsInfo.Software;
        if (!eligible) { if (_bridgeLatched) _bridgeLatched = false; return; }
        if (!_bridgeLatched && minIslandGap <= liquidSmoothFactor * 2.2) _bridgeLatched = true;
        else if (_bridgeLatched && minIslandGap > liquidSmoothFactor * 2.8) _bridgeLatched = false;
    }
    onMinIslandGapChanged: updateBridgeLatch()
    onIslandsChanged: updateBridgeLatch()
    Component.onCompleted: updateBridgeLatch()
    Connections { target: Theme; function onLiquidBlendChanged() { root.updateBridgeLatch(); } }
    readonly property bool liquidBridgeActive: _bridgeLatched && islands && Theme.liquidBlend && GraphicsInfo.api !== GraphicsInfo.Software
    // Ramp smoothFactor from 0 at the engage boundary so handoff is optically continuous (smin(k=0) === min).
    readonly property real activeSmoothFactor: Math.max(0, Math.min(1, (liquidSmoothFactor * 2.2 - minIslandGap) / Math.max(1, liquidSmoothFactor))) * liquidSmoothFactor
    implicitHeight: Theme.barHeight
    BarSurface { id: surface; anchors.fill: parent; visible: !root.islands; allowed: !root.islands }
    LiquidBlobSurface {
        id: barBlob
        z: -1
        readonly property real pad: Theme.barShadowPad
        x: -pad; y: -pad
        width: root.width + pad * 2
        height: root.height + pad * 2
        allowed: root.liquidBridgeActive
        smoothFactor: root.activeSmoothFactor
        shadow: Theme.glassPillShadow
        bezelReference: root.height
        tintColor: Theme.barFill
        borderColor: Theme.barBorder
        borderWidth: Theme.barBorderWidth
        rectCount: 3
        rect0: root.liquidBridgeActive && root.hasLeft ? Qt.vector4d(pad + leftGroup.x + leftGroup.width / 2, pad + leftGroup.y + leftGroup.height / 2, leftGroup.width / 2, leftGroup.height / 2) : Qt.vector4d(0, 0, 0, 0)
        radii0: root.liquidBridgeActive ? Qt.vector4d(Theme.barCornerRadius("topLeft", leftGroup.height, "left"), Theme.barCornerRadius("topRight", leftGroup.height, "left"), Theme.barCornerRadius("bottomRight", leftGroup.height, "left"), Theme.barCornerRadius("bottomLeft", leftGroup.height, "left")) : Qt.vector4d(0, 0, 0, 0)
        rect1: root.liquidBridgeActive && root.hasCenter ? Qt.vector4d(pad + centerGroup.x + centerGroup.width / 2, pad + centerGroup.y + centerGroup.height / 2, centerGroup.width / 2, centerGroup.height / 2) : Qt.vector4d(0, 0, 0, 0)
        radii1: root.liquidBridgeActive ? Qt.vector4d(Theme.barCornerRadius("topLeft", centerGroup.height, "center"), Theme.barCornerRadius("topRight", centerGroup.height, "center"), Theme.barCornerRadius("bottomRight", centerGroup.height, "center"), Theme.barCornerRadius("bottomLeft", centerGroup.height, "center")) : Qt.vector4d(0, 0, 0, 0)
        rect2: root.liquidBridgeActive && root.hasRight ? Qt.vector4d(pad + rightGroup.x + rightGroup.width / 2, pad + rightGroup.y + rightGroup.height / 2, rightGroup.width / 2, rightGroup.height / 2) : Qt.vector4d(0, 0, 0, 0)
        radii2: root.liquidBridgeActive ? Qt.vector4d(Theme.barCornerRadius("topLeft", rightGroup.height, "right"), Theme.barCornerRadius("topRight", rightGroup.height, "right"), Theme.barCornerRadius("bottomRight", rightGroup.height, "right"), Theme.barCornerRadius("bottomLeft", rightGroup.height, "right")) : Qt.vector4d(0, 0, 0, 0)
    }
    BarGroup {
        id: leftGroup; zone: "left"
        anchors.left: parent.left; anchors.verticalCenter: parent.verticalCenter
        width: implicitWidth; height: parent.height
        modules: root.layout.left; screenInfo: root.screenInfo; windowInfo: root.windowInfo
        budget: root.width * 0.39; compact: root.width < 1200; island: root.islands
        suppressSurface: barBlob.ready
    }
    BarGroup {
        id: rightGroup; zone: "right"
        anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter
        width: implicitWidth; height: parent.height
        modules: root.layout.right; screenInfo: root.screenInfo; windowInfo: root.windowInfo
        budget: root.width * 0.58; compact: root.width < 1200; island: root.islands
        suppressSurface: barBlob.ready
    }
    BarGroup {
        id: centerGroup
        zone: "center"
        readonly property real freeWidth: Math.max(0, root.width - leftGroup.width - rightGroup.width - 24)
        width: implicitWidth; height: parent.height
        x: Math.max(leftGroup.width + 12, Math.min((root.width - width) / 2, rightGroup.x - width - 12))
        modules: root.layout.center; screenInfo: root.screenInfo; windowInfo: root.windowInfo
        budget: freeWidth; compact: root.width < 1200; island: root.islands
        suppressSurface: barBlob.ready
    }
}
