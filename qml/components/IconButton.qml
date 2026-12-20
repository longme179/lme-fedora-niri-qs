// Clickable icon control used across bar/panels/settings; composes ShellIcon with shared feedback.
// Depends on Theme and shared motion/feedback patterns; keep interaction states consistent with LiquidButton.
pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import "../theme"

AbstractButton {
    id: root
    property string glyph: ""
    property string iconName: ""
    property int iconSize: 18
    property int glyphSize: 17
    property real cornerRadius: height / 2
    property string tooltip: text
    property bool showTooltip: true
    property bool active: false
    readonly property Rectangle plate: background as Rectangle
    property color accentColor: Theme.accent
    implicitWidth: 36
    implicitHeight: 36
    padding: 0
    hoverEnabled: true
    Accessible.name: tooltip || text || glyph
    Accessible.role: Accessible.Button
    z: hovered || down ? 1 : 0
    readonly property real scaleTarget: !Theme.animations ? 1 : down ? .96 - Theme.deformation * .3 : hovered ? 1.045 + Theme.deformation * .2 : 1
    readonly property real radiusTarget: down ? Math.max(8, cornerRadius - 6) : hovered && Theme.animations ? Math.max(10, cornerRadius - 3) : cornerRadius
    scale: scaleTarget
    Behavior on scale {
        enabled: Theme.animations
        ScaleAnimator {
            duration: Motion.durationFor("spatial", false, 0)
            easing.type: Easing.BezierSpline
            easing.bezierCurve: Theme.spatialCurve
        }
    }
    opacity: enabled ? 1 : 0.4
    background: Rectangle {
        id: bgPlate
        radius: root.radiusTarget
        property color stateFill: root.active ? Theme.primaryContainer
                           : root.hovered ? Theme.iconHover : Theme.alpha(Theme.iconHover, 0)
        readonly property bool morphWanted: root.hovered || root.down || root.active || root.visualFocus
        property bool morphRetiring: false
        onMorphWantedChanged: {
            if (morphWanted) { morphRetireTimer.stop(); morphRetiring = false; }
            else if (Theme.shapeMorph && Theme.animations) { morphRetiring = true; morphRetireTimer.restart(); }
            else { morphRetireTimer.stop(); morphRetiring = false; }
        }
        Timer {
            id: morphRetireTimer
            interval: Motion.durationFor("spatial", false, 0) + 32
            repeat: false
            onTriggered: bgPlate.morphRetiring = false
        }
        Behavior on stateFill { enabled: Theme.animations; ColorMotion {} }
        color: Theme.shapeMorph ? "transparent" : stateFill
        Loader {
            anchors.fill: parent
            active: Theme.shapeMorph && (bgPlate.morphWanted || bgPlate.morphRetiring)
            visible: active
            sourceComponent: MorphShape {
                initialShape: "circle"
                shape: root.down && Theme.animations ? "flower" : root.hovered && Theme.animations ? "square" : "circle"
                color: bgPlate.stateFill
                strokeColor: root.visualFocus ? Theme.accent : "transparent"
                strokeWidth: root.visualFocus ? 2 : 0
            }
        }
        border.width: root.visualFocus && !Theme.shapeMorph ? 2 : 0
        border.color: Theme.accent
        Behavior on radius { enabled: Theme.animations; MotionAnimation {} }
    }
    LiquidFeedback { z: -.5; hovered: root.hovered; pressed: root.down; originX: root.pressX; originY: root.pressY; radius: root.plate ? root.plate.radius : root.cornerRadius }
    contentItem: Item {
        Loader {
            anchors.centerIn: parent
            width: root.iconSize; height: root.iconSize
            active: root.iconName.length > 0
            visible: active
            sourceComponent: ShellIcon {
                name: root.iconName
                color: root.active ? root.accentColor : Theme.iconColor
                Behavior on color { ColorMotion {} }
            }
        }
        Loader {
            anchors.fill: parent
            active: root.iconName.length === 0
            visible: active
            sourceComponent: LabelText {
                text: root.glyph || root.text
                color: root.active ? root.accentColor : Theme.iconColor
                Behavior on color { ColorMotion {} }
                font.pixelSize: root.glyphSize
                horizontalAlignment: Text.AlignHCenter
                verticalAlignment: Text.AlignVCenter
            }
        }
    }
    ToolTip.visible: showTooltip && hovered && tooltip.length > 0
    ToolTip.text: tooltip
    ToolTip.delay: 550
}
