import QtQuick
import "../theme"

Rectangle {
    id: root
    property bool shown: false
    property real strength: .13
    color: Theme.background
    opacity: shown ? strength : 0
    visible: shown || opacity > 0
    Behavior on opacity {
        enabled: Theme.animations
        NumberAnimation { duration: root.shown ? Motion.scaled(220) : Motion.scaled(150); easing.type: Easing.OutCubic }
    }
}
