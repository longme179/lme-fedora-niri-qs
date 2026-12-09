// Role: WifiPanel.qml (wifi layer, fan-in 5).
// Panel/feature UI; dispatches backend actions via ShellState.run(action,payload) where applicable.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "../services"
import "../theme"
GlassPanel {
    id: root
    property bool presented: false
    property alias connectionPopup: wifi.connectionPopup
    implicitWidth: 560; implicitHeight: 760
    focus: true
    Keys.onEscapePressed: ShellState.closePanels()
    ColumnLayout {
        anchors.fill: parent; anchors.margins: 24; spacing: 16
        RowLayout {
            Layout.fillWidth: true
            LabelText { text: "Network connections"; font.family: Theme.headingFamily; font.pixelSize: Theme.panelTitleSize; font.weight: Theme.headingWeight; Layout.fillWidth: true }
            IconButton { glyph: "×"; tooltip: "Close networks"; onClicked: ShellState.closePanels() }
        }
        Flickable {
            id: scroll; Layout.fillWidth: true; Layout.fillHeight: true
            contentWidth: width; contentHeight: wifi.implicitHeight + 16; clip: true
            boundsBehavior: Flickable.StopAtBounds; ScrollBar.vertical: ScrollBar {}
            WifiWidget { id: wifi; presented: root.presented; width: scroll.width - 8 }
        }
    }
}
