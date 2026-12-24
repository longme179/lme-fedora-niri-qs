// SPDX-License-Identifier: MIT
// Copyright (c) 2025-2026 Avenge Media LLC
// Adapted from DTabBar.qml at bd90e4b; local controls, vertical/grid support.
// Glass lens treatment inspired by Serpantinum; timing (leading fast / trailing slow,
// lifted magnify) derived from Serpantinum GlassLens.qml (AGPL-3.0-or-later,
// Illia Miroshnichenko); see third_party/Serpantinum-NOTICE.
import QtQuick
import "../theme"
Rectangle {
    id: root
    property LiquidButton targetItem
    property bool vertical: false
    property bool initialized: false
    property bool placed: false
    property bool forward: true
    property color fill: Theme.primaryContainer
    readonly property bool moving: visible && Theme.animations && (Math.abs(x - geometry.x) > .5 || Math.abs(y - geometry.y) > .5
        || Math.abs(width - geometry.width) > .5 || Math.abs(height - geometry.height) > .5)
    readonly property var geometry: {
        if (!targetItem || !parent) return {x: 0, y: 0, width: 0, height: 0};
        // Read x/y explicitly so layout repositioning invalidates this binding (mapToItem is non-notifying).
        targetItem.x; targetItem.y;
        const p = targetItem.mapToItem(parent, 0, 0);
        return {x: p.x, y: p.y, width: targetItem.width, height: targetItem.height};
    }
    property real leftEdge: geometry.x
    property real rightEdge: geometry.x + geometry.width
    property real topEdge: geometry.y
    property real bottomEdge: geometry.y + geometry.height
    onGeometryChanged: {
        forward = vertical ? geometry.y >= y : geometry.x >= x;
        if (!initialized) Qt.callLater(() => initialized = true);
        if (!placed && targetItem) Qt.callLater(() => placed = true);
    }
    visible: !!targetItem && Theme.animatedTabs && placed
    opacity: placed && targetItem ? 1 : 0
    Behavior on opacity { enabled: Theme.animations; NumberAnimation { duration: Motion.scaled(250); easing.type: Easing.OutExpo } }
    x: Math.max(0, leftEdge); y: Math.max(0, topEdge)
    width: Math.max(0, Math.min(rightEdge - leftEdge, parent ? parent.width - x : rightEdge - leftEdge))
    height: Math.max(0, Math.min(bottomEdge - topEdge, parent ? parent.height - y : bottomEdge - topEdge))
    property real liftMagnify: !Theme.calmControls && root.moving ? 1.16 : 1
    transform: Scale {
        origin.x: root.width / 2
        origin.y: root.height / 2
        xScale: root.vertical ? 1.0 : root.liftMagnify
        yScale: root.liftMagnify
    }
    scale: targetItem ? targetItem.scaleTarget : 1
    Behavior on scale {
        enabled: Theme.animations
        ScaleAnimator {
            duration: Motion.durationFor("spatial", false, 0)
            easing.type: Easing.BezierSpline
            easing.bezierCurve: Theme.spatialCurve
        }
    }
    Behavior on liftMagnify { enabled: Theme.animations; NumberAnimation { duration: Motion.scaled(200); easing.type: Easing.OutExpo } }
    transformOrigin: targetItem ? targetItem.transformOrigin : Item.Center
    color: fill; radius: targetItem && targetItem.plate ? targetItem.plate.radius : Math.min(width,height)/2
    border.width: Theme.claudeStyle ? 1 : 0
    border.color: Theme.border
    GlassMaterial {
        anchors.fill: parent; radius: root.radius
        visible: Theme.glassSelection
        enabled: !!root.targetItem && root.targetItem.enabled
    }
    Behavior on leftEdge { enabled: root.initialized && Theme.animations; NumberAnimation { duration: Motion.scaled(root.vertical ? 200 : root.forward ? 350 : 200); easing.type: Easing.OutExpo } }
    Behavior on rightEdge { enabled: root.initialized && Theme.animations; NumberAnimation { duration: Motion.scaled(root.vertical ? 200 : root.forward ? 200 : 350); easing.type: Easing.OutExpo } }
    Behavior on topEdge { enabled: root.initialized && Theme.animations; NumberAnimation { duration: Motion.scaled(!root.vertical ? 200 : root.forward ? 350 : 200); easing.type: Easing.OutExpo } }
    Behavior on bottomEdge { enabled: root.initialized && Theme.animations; NumberAnimation { duration: Motion.scaled(!root.vertical ? 200 : root.forward ? 200 : 350); easing.type: Easing.OutExpo } }
}
