// Role: ActivityButton.qml (activity layer, fan-in 2).
// Bar surface item; opens/toggles panels or islands via ShellState/registries.
import QtQuick
import "../components"
import "../services"
import "../theme"

LiquidButton {
    id: root
    property var screenInfo: null
    function primaryAction() { return false; }
    property var windowInfo: null
    property real budget: 360
    readonly property real maxAllowedWidth: Math.max(0, Math.min(Theme.activityCompactMaxWidth, budget))
    readonly property real rawContentWidth: Math.ceil(measure.implicitWidth) + 54
    readonly property real targetWidth: Math.min(rawContentWidth, maxAllowedWidth)
    readonly property bool textCapped: rawContentWidth > maxAllowedWidth
    readonly property bool isCounterKind: root.counterKind(ActivityState.kind)
    readonly property string liveTitle: ActivityState.title
    property bool ready: false
    property string lastKind: ""
    property int activeSlot: 0
    property string slot0Text: ""
    property string slot1Text: ""
    property bool swapAnimated: false

    function counterKind(kind) {
        return kind === "timer" || kind === "stopwatch" || kind === "recording";
    }

    Component.onCompleted: {
        root.lastKind = ActivityState.kind;
        root.slot0Text = root.liveTitle;
        root.ready = true;
        widthMotion.snapTo(root.targetWidth);
    }
    onLiveTitleChanged: {
        const curKind = ActivityState.kind;
        const sameCounter = root.lastKind === curKind && root.counterKind(curKind);
        root.lastKind = curKind;
        if (!root.ready || !Theme.animations || !root.visible || sameCounter) {
            root.swapAnimated = false;
            if (root.activeSlot === 0) root.slot0Text = root.liveTitle;
            else root.slot1Text = root.liveTitle;
            return;
        }
        root.swapAnimated = true;
        if (root.activeSlot === 0) { root.slot1Text = root.liveTitle; root.activeSlot = 1; }
        else { root.slot0Text = root.liveTitle; root.activeSlot = 0; }
    }

    implicitHeight: 30
    implicitWidth: widthMotion.value
    leftPadding: 0; rightPadding: 0; topPadding: 0; bottomPadding: 0; hoverEnabled: true
    visible: !(ShellState.activityOpen && (!ShellState.activePanelScreen || ShellState.activePanelScreen === screenInfo))
    Accessible.name: "Activity: " + ActivityState.title + ". Expand media and timers."

    LabelText {
        id: measure
        visible: false
        text: root.liveTitle
        font.family: Theme.barFamily; font.pixelSize: Theme.barFontSize; font.weight: Theme.barFontWeight
        font.features: root.isCounterKind ? ({ "tnum": 1 }) : ({})
    }

    MotionValue {
        id: widthMotion
        large: true
        response: 0.50
        morphMs: Theme.springMotion ? 0 : Motion.morph
        morphCurve: [0.32, 0.0, 0.2, 1.0, 1, 1]
        enabled: Theme.animations && root.visible
        damping: Math.max(Theme.springDamping(true) * widthMotion.response, 2 * Math.sqrt(Math.max(1, widthMotion.stiffness)) * 0.84)
        positionEpsilon: 0.35
        velocityEpsilon: 1.5
        value: root.targetWidth
        target: root.targetWidth
    }

    background: Rectangle { radius: height / 2; color: root.hovered || ShellState.activityOpen ? Theme.barHover : "transparent"; border.width: root.visualFocus ? 2 : 0; border.color: Theme.accent }
    contentItem: Item {
        Row {
            anchors.centerIn: parent; spacing: 8
            ShellIcon { name: ActivityState.icon; width: 18; height: 18; color: ActivityState.kind === "recording" ? Theme.red : Theme.accent; anchors.verticalCenter: parent.verticalCenter }
            Item {
                id: titleClip
                clip: true
                width: Math.max(0, root.width - 54)
                height: root.height
                anchors.verticalCenter: parent.verticalCenter
                LabelText {
                    id: slot0
                    readonly property bool current: root.activeSlot === 0
                    text: root.slot0Text
                    width: slot0.current && root.textCapped ? titleClip.width : slot0.implicitWidth
                    elide: slot0.current && root.textCapped ? Text.ElideRight : Text.ElideNone
                    opacity: slot0.current ? 1 : 0
                    visible: slot0.opacity > 0.005
                    font.family: Theme.barFamily; font.pixelSize: Theme.barFontSize; font.weight: Theme.barFontWeight
                    font.features: root.isCounterKind ? ({ "tnum": 1 }) : ({})
                    anchors.verticalCenter: parent.verticalCenter
                    Behavior on opacity { enabled: Theme.animations && root.visible && root.swapAnimated; MotionAnimation { role: "effects"; ms: 200 } }
                }
                LabelText {
                    id: slot1
                    readonly property bool current: root.activeSlot === 1
                    text: root.slot1Text
                    width: slot1.current && root.textCapped ? titleClip.width : slot1.implicitWidth
                    elide: slot1.current && root.textCapped ? Text.ElideRight : Text.ElideNone
                    opacity: slot1.current ? 1 : 0
                    visible: slot1.opacity > 0.005
                    font.family: Theme.barFamily; font.pixelSize: Theme.barFontSize; font.weight: Theme.barFontWeight
                    font.features: root.isCounterKind ? ({ "tnum": 1 }) : ({})
                    anchors.verticalCenter: parent.verticalCenter
                    Behavior on opacity { enabled: Theme.animations && root.visible && root.swapAnimated; MotionAnimation { role: "effects"; ms: 200 } }
                }
            }
        }
    }
    onClicked: {
        if (root.primaryAction()) return;
        const point = root.mapToItem(null, root.width / 2, 0);
        ShellState.activityAnchorX = point.x + (windowInfo ? Theme.barWindowSideMargin : 0);
        ShellState.activityAnchorWidth = width;
        ShellState.togglePanel("activity", screenInfo);
    }
}
