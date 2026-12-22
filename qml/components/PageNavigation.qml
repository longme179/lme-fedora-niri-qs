pragma ComponentBehavior: Bound
import QtQuick
import "../services"

// REL: qml/settings/SettingsView.qml, qml/settings/SettingsApplication.qml – host handles page IDs.
QtObject {
    id: navigation
    property var target: null
    signal requested(string pageId)
    property Connections connection: Connections {
        target: navigation.target
        ignoreUnknownSignals: true
        function onNavigateRequested(pageId) {
            if (ShellState.settingsPageAvailable(pageId)) navigation.requested(pageId);
        }
    }
}
