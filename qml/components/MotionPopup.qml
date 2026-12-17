// SPDX-License-Identifier: AGPL-3.0-or-later
// Animated popup shell used by panels/menus; coordinates open/close motion with Theme durations.
// REL: qml/theme/Theme.qml – motion tokens; popup consumers rely on stable Popup API/visibility lifecycle.
pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import Quickshell
import "../services"
import "../theme"

Popup {
    id: root
    property bool mounted: false
    property bool positioned: false
    property bool opening: false
    property real requested: 0
    property real curveProgress: 0
    property real travelX: 0
    property real travelY: 0
    property bool originFromBottom: false
    readonly property real progress: Theme.springMotion ? spring.value : curveProgress
    readonly property real fadeWindow: Math.max(.05, Number(Theme.activeMotionPreset.fadeWindow) || .35)
    readonly property Item surface: background ? background.parent : contentItem ? contentItem.parent : null
    readonly property var hostWindow: surface ? surface.QsWindow.window : (parent ? parent.QsWindow.window : null)
    readonly property Region glassBlurRegion: SurfaceBlurRegion { surface: root.positioned ? root.background : null; sourceOpacity: root.opacity; popup: true }
    function syncModal() { GlassState.watchModal(root, hostWindow, root.modal && root.mounted); }
    onMountedChanged: syncModal()
    onModalChanged: syncModal()
    onHostWindowChanged: syncModal()
    Component.onDestruction: GlassState.watchModal(root, null, false)
    opacity: !positioned ? 0 : Theme.animations ? Math.max(0, Math.min(1, progress / fadeWindow)) : 1
    popupType: Popup.Item
    MotionValue {
        id: spring; large: true; target: root.requested; enabled: root.mounted; positionEpsilon: .001
        damping: root.requested ? Math.max(Theme.springDamping(true), 1.6 * Math.sqrt(stiffness)) : 2 * Math.sqrt(stiffness)
        driver.running: spring.enabled && Theme.springMotion && spring.running && !spring.effectiveReducedMotion
    }
    property Translate shift: Translate {
        x: root.travelX * (1 - root.progress)
        y: root.travelY * (1 - root.progress)
    }
    property Scale unfurl: Scale {
        origin.x: root.surface ? root.surface.width / 2 : 0
        origin.y: root.surface ? (root.originFromBottom ? root.surface.height : 0) : 0
        xScale: Theme.animations ? Math.max(.5, .95 + .05 * root.progress) : 1
        yScale: Theme.animations ? Math.max(.5, .95 + .05 * root.progress) : 1
    }
    function attach() {
        if (!surface) return;
        if (shift && !surface.transform.includes(shift)) surface.transform.push(shift);
        if (unfurl && !surface.transform.includes(unfurl)) surface.transform.push(unfurl);
    }
    onSurfaceChanged: attach()
    Component.onCompleted: attach()
    PopupElasticity {
        objectName: "popupElasticity"
        parent: root.surface
        surface: root.surface; mounted: root.mounted
        horizontal: root.travelX !== 0
        velocity: -(horizontal ? root.travelX : root.travelY) * spring.velocity
    }
    function move(to) {
        curve.stop(); requested = to;
        if (!Theme.animations) { spring.snapTo(to); curveProgress = to; }
        else if (!Theme.springMotion) { curve.to = to; curve.start(); }
    }
    onAboutToShow: {
        opening = true;
        if (!mounted) {
            spring.snapTo(0); curveProgress = 0; mounted = true; positioned = false;
            // Qt resolves popup placement after aboutToShow; hide until its anchor unfurl is seeded.
            Qt.callLater(() => {
                if (!root.mounted || !root.visible || !root.opening) return;
                root.originFromBottom = root.y < 0;
                root.travelX = 0;
                root.travelY = root.originFromBottom ? 12 : -12;
                root.positioned = true;
                root.move(1);
            });
        } else move(1);
    }
    onAboutToHide: { opening = false; move(0); }
    onClosed: { mounted = false; positioned = false; curve.stop(); spring.snapTo(0); curveProgress = 0; }
    enter: Transition { PauseAnimation { duration: Motion.scaled(160) } }
    exit: Transition { PauseAnimation { duration: root.positioned ? Theme.exitDuration : 0 } }
    NumberAnimation {
        id: curve; target: root; property: "curveProgress"
        duration: root.requested ? Theme.slideDuration : Theme.exitDuration
        easing.type: Easing.BezierSpline; easing.bezierCurve: root.requested ? Theme.effectsCurve : Theme.exitCurve
    }
    Connections {
        target: root.parent
        function onEnabledChanged() { if (root.parent && !root.parent.enabled && root.visible) root.close(); }
        function onVisibleChanged() { if (root.parent && !root.parent.visible && root.visible) root.close(); }
    }
    Connections {
        target: Theme
        function onSpringMotionChanged() {
            if (!root.mounted || !root.positioned) return;
            if (Theme.springMotion) { spring.value = root.curveProgress; spring.velocity = 0; spring.retarget(root.requested); }
            else { root.curveProgress = spring.value; root.move(root.requested); }
        }
        function onAnimationsChanged() { if (!Theme.animations) { curve.stop(); spring.snapTo(root.requested); root.curveProgress = root.requested; } }
    }
}
