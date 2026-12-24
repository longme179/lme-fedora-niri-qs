// REL: qml/theme/Theme.qml – slider tokens.
import QtQuick
import QtQuick.Controls
import "../theme"

Slider {
    id: root
    implicitHeight: 36
    implicitWidth: 180
    leftPadding: 7
    rightPadding: 7
    hoverEnabled: true
    opacity: enabled ? 1 : 0.35
    palette.highlight: Theme.sliderFill
    background: Rectangle {
        x: root.leftPadding
        y: root.topPadding + root.availableHeight / 2 - height / 2
        width: root.availableWidth
        height: Theme.claudeStyle ? 4 : 10
        radius: height / 2
        color: Theme.sliderTrack
        Rectangle {
            width: root.visualPosition * parent.width
            height: parent.height
            radius: parent.radius
            color: root.palette.highlight
        }
    }
    handle: Rectangle {
        id: thumb
        readonly property real targetWidth: Theme.claudeStyle ? 14 : (root.pressed ? 4 : 6)
        readonly property real targetHeight: Theme.claudeStyle ? 14 : (root.hovered && Theme.animations ? 32 : 28)
        x: root.leftPadding + root.visualPosition * (root.availableWidth - width)
        y: root.topPadding + root.availableHeight / 2 - height / 2
        width: targetWidth
        height: targetHeight
        radius: Theme.claudeStyle ? width / 2 : 3
        color: Theme.claudeStyle ? Theme.panel : root.palette.highlight
        border.width: Theme.claudeStyle ? 2 : (root.visualFocus ? 2 : 0)
        border.color: Theme.claudeStyle ? root.palette.highlight : Theme.text
        Behavior on width { enabled: Theme.animations && !Theme.calmControls; MotionAnimation {} }
        Behavior on height { enabled: Theme.animations && !Theme.calmControls; MotionAnimation {} }
    }
}
