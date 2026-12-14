// Role: AudioHardware.qml (audio layer, fan-in 2).
// Panel/feature UI; dispatches backend actions via ShellState.run(action,payload) where applicable.
pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts
import "../components"
import "../services"
import "../theme"

ColumnLayout {
    id: root
    required property var inventory
    required property bool busy
    property bool expanded: false
    signal refreshRequested()
    readonly property var cards: inventory.cards || []
    readonly property var portDevices: [...(inventory.sinks || []), ...(inventory.sources || [])].filter(item => item.ports.length > 0)
    readonly property bool hasControls: cards.length > 0 || portDevices.length > 0
    readonly property string summaryText: {
        const parts = [];
        if (cards.length > 0) parts.push(cards.length + (cards.length === 1 ? " profile" : " profiles"));
        if (portDevices.length > 0) parts.push(portDevices.length + (portDevices.length === 1 ? " port" : " ports"));
        return parts.join(" · ");
    }
    visible: !!inventory.error || hasControls
    spacing: 8

    Rectangle {
        visible: !!root.inventory.error
        Layout.fillWidth: true
        implicitHeight: errText.implicitHeight + 16
        radius: 12
        color: Theme.alpha(Theme.red, 0.14)
        border.width: 1
        border.color: Theme.alpha(Theme.red, 0.35)
        LabelText {
            id: errText
            objectName: "audioDeviceError"
            anchors.fill: parent
            anchors.margins: 8
            wrapMode: Text.Wrap
            color: Theme.red
            font.pixelSize: 12
            text: root.inventory.error || ""
        }
    }

    Rectangle {
        visible: root.hasControls
        Layout.fillWidth: true
        implicitHeight: hwCol.implicitHeight + 22
        radius: 16
        color: Theme.cardFill
        border.width: 1
        border.color: Theme.outlineVariant
        GlassMaterial { anchors.fill: parent; radius: parent.radius }

        ColumnLayout {
            id: hwCol
            anchors.fill: parent
            anchors.margins: 11
            spacing: 10

            Item {
                Layout.fillWidth: true
                implicitHeight: 30
                MouseArea {
                    anchors.fill: parent
                    cursorShape: Qt.PointingHandCursor
                    onClicked: root.expanded = !root.expanded
                }
                RowLayout {
                    anchors.fill: parent
                    spacing: 8
                    ShellIcon { name: "settings"; Layout.preferredWidth: 15; Layout.preferredHeight: 15; color: Theme.muted }
                    LabelText { text: "Hardware"; font.family: Theme.headingFamily; font.weight: Font.Bold; font.pixelSize: Theme.smallSize }
                    LabelText {
                        Layout.fillWidth: true
                        Layout.minimumWidth: 0
                        text: root.summaryText
                        color: Theme.muted
                        font.pixelSize: 11
                        elide: Text.ElideRight
                    }
                    IconButton {
                        implicitWidth: 28; implicitHeight: 28; iconSize: 14
                        iconName: root.expanded ? "chevron-down" : "chevron-right"
                        tooltip: root.expanded ? "Hide profiles and ports" : "Show profiles and ports"
                        onClicked: root.expanded = !root.expanded
                    }
                }
            }

            GridLayout {
                visible: root.expanded
                Layout.fillWidth: true
                columns: root.width >= 480 && root.cards.length > 0 && root.portDevices.length > 0 ? 2 : 1
                columnSpacing: 12
                rowSpacing: 10

                ColumnLayout {
                    visible: root.cards.length > 0
                    Layout.fillWidth: true
                    Layout.preferredWidth: 1
                    Layout.alignment: Qt.AlignTop
                    spacing: 8

                    LabelText {
                        text: "Profiles"
                        color: Theme.cyan
                        font.pixelSize: 11
                        font.weight: Font.Bold
                    }
                    Repeater {
                        model: root.cards
                        delegate: ColumnLayout {
                            id: card
                            required property var modelData
                            Layout.fillWidth: true
                            spacing: 4
                            LabelText {
                                text: card.modelData.title
                                color: Theme.muted
                                font.pixelSize: 11
                                Layout.fillWidth: true
                                Layout.minimumWidth: 0
                                elide: Text.ElideRight
                            }
                            AudioChoice {
                                objectName: "audioProfile-" + card.modelData.id
                                Layout.fillWidth: true
                                choices: card.modelData.profiles
                                actual: card.modelData.activeProfile
                                enabled: ShellState.backendReady && !root.busy && !!root.inventory.available && choices.some(item => item.available)
                                Accessible.name: card.modelData.title + " audio profile"
                                onChosen: name => ShellState.run("audioProfile", {serverId: root.inventory.serverId, cardId: card.modelData.id, profile: name})
                            }
                        }
                    }
                }

                ColumnLayout {
                    visible: root.portDevices.length > 0
                    Layout.fillWidth: true
                    Layout.preferredWidth: 1
                    Layout.alignment: Qt.AlignTop
                    spacing: 8

                    LabelText {
                        text: "Ports"
                        color: Theme.pink
                        font.pixelSize: 11
                        font.weight: Font.Bold
                    }
                    Repeater {
                        model: root.portDevices
                        delegate: ColumnLayout {
                            id: port
                            required property var modelData
                            Layout.fillWidth: true
                            spacing: 4
                            LabelText {
                                text: port.modelData.title + (port.modelData.kind === "source" ? " · In" : " · Out")
                                color: Theme.muted
                                font.pixelSize: 11
                                Layout.fillWidth: true
                                Layout.minimumWidth: 0
                                elide: Text.ElideRight
                            }
                            AudioChoice {
                                objectName: "audioPort-" + port.modelData.id
                                Layout.fillWidth: true
                                choices: port.modelData.ports
                                actual: port.modelData.activePort
                                enabled: ShellState.backendReady && !root.busy && !!root.inventory.available && choices.some(item => item.available)
                                Accessible.name: port.modelData.title + " physical port"
                                onChosen: name => ShellState.run("audioPort", {serverId: root.inventory.serverId, deviceId: port.modelData.id, port: name})
                            }
                        }
                    }
                }
            }
        }
    }
}
