import QtQuick
import QtQuick.Controls
import "../theme"

Switch {
    id: root
    implicitWidth: Theme.claudeStyle ? 48 : 58
    implicitHeight: Theme.claudeStyle ? 32 : 40
    padding: 2
    hoverEnabled: true
    indicator: Rectangle {
        x: root.leftPadding; y: (root.height - height) / 2
        width: Theme.claudeStyle ? 44 : 54
        height: Theme.claudeStyle ? 24 : 32
        radius: height / 2
        color: root.checked ? Theme.switchTrack : (Theme.claudeStyle ? Theme.primaryContainer : Theme.surfaceContainerHigh)
        border.width: root.visualFocus ? 2 : (!root.checked ? (Theme.claudeStyle ? 1 : 2) : 0)
        border.color: root.visualFocus ? Theme.accent : (Theme.claudeStyle ? Theme.border : Theme.muted)
        opacity: root.enabled ? 1 : 0.4
        LiquidFeedback { hovered: root.hovered; pressed: root.down; radius: parent.radius }
        Rectangle {
            id: thumb
            readonly property real targetWidth: Theme.claudeStyle ? 18 : (root.checked || root.down ? 24 : 16)
            readonly property real targetX: root.checked ? parent.width - targetWidth - (Theme.claudeStyle ? 3 : 4) : (Theme.claudeStyle ? 3 : 8)
            width: targetWidth; height: width; radius: width / 2
            x: Math.max(Theme.claudeStyle ? 3 : 4, Math.min(parent.width - targetWidth - (Theme.claudeStyle ? 3 : 4), targetX))
            y: (parent.height - height) / 2
            color: root.checked ? Theme.switchThumb : (Theme.claudeStyle ? Theme.panel : Theme.muted)
            ShellText { anchors.centerIn: parent; text: "✓"; visible: root.checked && !Theme.claudeStyle; color: Theme.accent; font.pixelSize: Math.round(parent.height * 0.62); font.family: Theme.fontFamily; font.weight: Theme.emphasisWeight }
            Behavior on x { enabled: Theme.animations; MotionAnimation {} }
            Behavior on width { enabled: Theme.animations; MotionAnimation {} }
        }
        Behavior on color { ColorMotion {} }
    }
}
