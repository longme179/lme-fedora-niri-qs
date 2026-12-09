import QtQuick
import QtQuick.Controls
import "../theme"

// Animated pill segment control (Serpantinum Switch port); drives tabs and modes.
Rectangle {
    id: root
    property var options: []
    property int currentIndex: 0
    property real pillHeight: 30
    property color accentColor: Theme.accent
    signal activated(int index)
    implicitWidth: row.implicitWidth + 8
    implicitHeight: pillHeight + 8
    radius: height / 2
    color: Theme.alpha(Theme.surfaceContainerHigh, 0.5)
    border.width: 1
    border.color: Theme.outlineVariant

    Row {
        id: row
        anchors.centerIn: parent
        spacing: 4

        Repeater {
            model: root.options
            delegate: AbstractButton {
                id: segment
                required property string modelData
                required property int index
                readonly property bool active: root.currentIndex === index
                width: label.implicitWidth + 22
                height: root.pillHeight
                hoverEnabled: true
                Accessible.name: modelData
                Accessible.role: Accessible.PageTab
                Accessible.selected: active
                onClicked: {
                    if (root.currentIndex === segment.index)
                        return;
                    root.currentIndex = segment.index;
                    root.activated(segment.index);
                }

                background: Rectangle {
                    radius: height / 2
                    color: segment.active ? root.accentColor : segment.hovered ? Theme.buttonHover : "transparent"
                    border.width: segment.visualFocus ? 2 : 0
                    border.color: Theme.text
                    Behavior on color { enabled: Theme.animations; ColorMotion {} }
                }

                contentItem: LabelText {
                    id: label
                    horizontalAlignment: Text.AlignHCenter
                    verticalAlignment: Text.AlignVCenter
                    text: segment.modelData
                    color: segment.active ? Theme.onPrimary : Theme.muted
                    font.family: Theme.buttonFamily
                    font.pixelSize: Theme.labelSize
                    font.weight: segment.active ? Font.DemiBold : Font.Medium
                    Behavior on color { enabled: Theme.animations; ColorMotion {} }
                }
            }
        }
    }
}
