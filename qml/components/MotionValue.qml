// SPDX-License-Identifier: AGPL-3.0-or-later
import QtQuick
import "../theme"

SpringMotion {
    id: root
    property bool large: false
    property real response: 1
    property int morphMs: 0
    property var morphCurve: [0.16, 1, 0.3, 1, 1, 1]
    property bool _destroying: false
    enabled: morphMs > 0 ? Theme.animations : Theme.springMotion
    stiffness: Theme.springStiffness(large) * response * response
    damping: Theme.springDamping(large) * response
    positionEpsilon: .02
    velocityEpsilon: .02
    property NumberAnimation morphAnimator: NumberAnimation {
        target: root; property: "value"; duration: Math.max(0, root.morphMs)
        easing.type: Easing.BezierSpline
        easing.bezierCurve: root.morphCurve
    }
    onTargetChanged: {
        if (_destroying) return;
        morphMs > 0 ? morphRetarget(target) : retarget(target);
    }
    onEnabledChanged: if (!_destroying && morphMs > 0) {
        if (!enabled) snapTo(target);
        else { _running = false; morphRetarget(target); }
    }
    function morphRetarget(v) {
        if (_destroying) return;
        if (morphAnimator) morphAnimator.stop();
        if (target !== v) target = v;
        if (!enabled || effectiveReducedMotion) { snapTo(v); return; }
        if (Math.abs(value - v) <= positionEpsilon) { snapTo(v); return; }
        if (morphAnimator) {
            morphAnimator.from = value;
            morphAnimator.to = v;
            morphAnimator.restart();
        }
    }
    function snapTo(v) {
        if (_destroying) return;
        if (morphAnimator) morphAnimator.stop();
        value = v; velocity = 0; _running = false
    }
    Component.onCompleted: snapTo(target)
    Component.onDestruction: _destroying = true
}
