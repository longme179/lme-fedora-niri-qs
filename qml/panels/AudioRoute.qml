// Role: AudioRoute.qml (audio layer, fan-in 2).
// Panel/feature UI; dispatches backend actions via ShellState.run(action,payload) where applicable.
pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts
import "../components"
import "../services"
import "../theme"

RowLayout {
    id: root
    required property var entry
    required property var inventory
    required property bool busy
    readonly property bool ready: !!entry && !!inventory.available
    visible: ready
    spacing: 6

    ShellIcon {
        name: "audio"
        Layout.preferredWidth: 14
        Layout.preferredHeight: 14
        color: Theme.muted
    }
    AudioChoice {
        objectName: "audioRoute-" + (root.entry ? root.entry.id : "")
        Layout.fillWidth: true
        Layout.minimumWidth: 0
        choices: (root.inventory.sinks || []).map(item => ({name: item.id, title: item.title, available: true}))
        actual: root.entry ? root.entry.sinkId : ""
        unknownText: "Default"
        enabled: ShellState.backendReady && !root.busy && root.ready && choices.length > 0
        Accessible.name: (root.entry ? root.entry.title : "Application") + " playback output"
        onChosen: name => ShellState.run("audioRoute", {serverId: root.inventory.serverId, streamId: root.entry.id, sinkId: name})
    }
}
