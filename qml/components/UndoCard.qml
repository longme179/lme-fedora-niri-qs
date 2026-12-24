// REL: qml/services/UndoState.qml, qml/panels/UndoToast.qml, qml/settings/SettingsApplication.qml
pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts
import "../services"
import "../theme"

GlassPanel {
    id: root
    implicitWidth: 380
    implicitHeight: content.implicitHeight + 24

    ColumnLayout {
        id: content
        anchors.fill: parent
        anchors.margins: 12
        spacing: 8
        RowLayout {
            Layout.fillWidth: true
            spacing: 12
            LabelText {
                Layout.fillWidth: true
                text: UndoState.label
                wrapMode: Text.Wrap
                font.pixelSize: Theme.smallSize
            }
            LiquidButton {
                objectName: "undoToastAction"
                text: "Undo"
                Accessible.name: "Undo " + UndoState.label
                onClicked: UndoState.undo()
            }
        }
    }

    Timer {
        id: expiry
        interval: 7000
        onTriggered: if (UndoState.pending) UndoState.settle()
    }
    Component.onCompleted: if (UndoState.pending) expiry.restart()
    Connections {
        target: UndoState
        function onOffered(text) { expiry.restart() }
    }
    HoverHandler {
        onHoveredChanged: {
            if (hovered) expiry.stop();
            else if (UndoState.pending) expiry.restart();
        }
    }
}
