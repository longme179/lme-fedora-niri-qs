import QtQuick
import QtQuick.Controls
import "../theme"

TextField {
    id: root
    implicitHeight: Math.max(48, Theme.buttonSize + 24)
    opacity: enabled ? 1 : 0.4
    leftPadding: 16; rightPadding: 16
    color: Theme.fieldText
    placeholderTextColor: Theme.muted
    selectionColor: Theme.accent
    selectedTextColor: Theme.onPrimary
    font.family: Theme.buttonFamily
    font.pixelSize: Theme.buttonSize
    font.weight: Theme.bodyWeight
    selectByMouse: true
    background: Rectangle {
        radius: root.activeFocus && Theme.animations && !Theme.calmControls ? 12 : Theme.smallRadius
        color: Theme.fieldFill
        border.width: root.activeFocus ? 2 : 1
        border.color: root.activeFocus ? Theme.accent : Theme.outlineVariant
        Behavior on radius { MotionAnimation {} }
        Behavior on border.color { ColorMotion {} }
    }
}
