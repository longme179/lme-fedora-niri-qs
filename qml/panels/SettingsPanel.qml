// Role: SettingsPanel.qml (host layer, fan-in 3).
// Panel/feature UI; dispatches backend actions via ShellState.run(action,payload) where applicable.
import QtQuick
import "../services"
import "../settings"
SettingsView {
    id: root
    property bool presented: false
    active: presented
    page: ShellState.settingsPage
    implicitWidth: 1060
    implicitHeight: 780
    onPresentedChanged: if (presented) root.navigate(ShellState.settingsPage)
    Connections {
        target: ShellState
        function onSettingsPageChanged() {
            if (root.presented) root.navigate(ShellState.settingsPage);
        }
    }
    onCloseRequested: ShellState.closePanels()
}
