// Role: AudioMixer.qml (audio layer, fan-in 3).
// Panel/feature UI; dispatches backend actions via ShellState.run(action,payload) where applicable.
pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import Quickshell.Services.Pipewire
import "../components"
import "../services"
import "../theme"

Flickable {
    id: root
    contentWidth: width
    contentHeight: content.implicitHeight + 16
    clip: true
    boundsBehavior: Flickable.StopAtBounds
    property bool presented: false
    readonly property var nodes: !presented || ShellState.demo ? [] : Pipewire.nodes.values.filter(node => node.audio)
    readonly property var rawOutputs: nodes.filter(node => !node.isStream && node.isSink)
    readonly property var rawInputs: nodes.filter(node => !node.isStream && !node.isSink)
    readonly property var outputs: prioritizeDefault(rawOutputs, Pipewire.defaultAudioSink)
    readonly property var inputs: prioritizeDefault(rawInputs, Pipewire.defaultAudioSource)
    readonly property var streams: nodes.filter(node => node.isStream)
    readonly property bool deviceTools: FeatureCatalog.ready && !FeatureCatalog.error && FeatureCatalog.records.some(record => record.id === "audio" && record.enabled)
    readonly property var devices: deviceTools ? ShellState.audioDevices || {} : {}
    readonly property bool audioBusy: ["audioDevicesRefresh", "audioPort", "audioProfile", "audioRoute", "bluetoothDevice"].some(action => ShellState.pendingActions[action])
    readonly property var extraStreams: (devices.streams || []).filter(entry => !streams.some(node => node.ready && String(node.properties["object.serial"]) === entry.serial))
    readonly property int streamCount: streams.length + extraStreams.length
    property bool initialized: false

    function prioritizeDefault(list, defaultNode) {
        if (!defaultNode || list.length <= 1) return list;
        const idx = list.findIndex(item => item.id === defaultNode.id);
        if (idx <= 0) return list;
        return [list[idx], ...list.slice(0, idx), ...list.slice(idx + 1)];
    }
    function refreshDevices() { if (initialized && presented && deviceTools && ShellState.backendReady && !audioBusy) ShellState.run("audioDevicesRefresh"); }
    function label(node) { return node.description || node.nickname || node.name; }

    Component.onCompleted: { initialized = true; if (presented) refreshDevices(); }
    onDeviceToolsChanged: if (deviceTools) refreshDevices()
    onPresentedChanged: if (presented) refreshDevices()
    Connections { target: ShellState; function onBackendReadyChanged() { if (ShellState.backendReady) root.refreshDevices(); } }
    PwObjectTracker { objects: root.nodes }
    ScrollBar.vertical: ScrollBar {
        id: scrollBar
        policy: root.contentHeight > root.height ? ScrollBar.AlwaysOn : ScrollBar.AlwaysOff
    }

    component SectionCard: Rectangle {
        id: card
        property string title: ""
        property string iconName: "audio"
        property color accentColor: Theme.accent
        property string badge: ""
        default property alias body: cardBody.data
        Layout.fillWidth: true
        implicitHeight: cardCol.implicitHeight + 24
        radius: 18
        color: Theme.cardFill
        border.width: 1
        border.color: Theme.outlineVariant
        GlassMaterial { anchors.fill: parent; radius: parent.radius }

        ColumnLayout {
            id: cardCol
            anchors.fill: parent
            anchors.margins: 12
            spacing: 10

            RowLayout {
                Layout.fillWidth: true
                spacing: 8
                ShellIcon {
                    name: card.iconName
                    Layout.preferredWidth: 16
                    Layout.preferredHeight: 16
                    color: card.accentColor
                }
                LabelText {
                    text: card.title
                    font.family: Theme.headingFamily
                    font.pixelSize: Theme.bodySize
                    font.weight: Font.Bold
                    Layout.fillWidth: true
                    Layout.minimumWidth: 0
                    elide: Text.ElideRight
                }
                Rectangle {
                    visible: card.badge.length > 0
                    implicitWidth: badgeText.implicitWidth + 12
                    implicitHeight: 20
                    radius: 10
                    color: Theme.alpha(card.accentColor, 0.16)
                    LabelText {
                        id: badgeText
                        anchors.centerIn: parent
                        text: card.badge
                        color: card.accentColor
                        font.family: Theme.monoFamily
                        font.pixelSize: 11
                        font.weight: Font.Bold
                    }
                }
            }

            ColumnLayout {
                id: cardBody
                Layout.fillWidth: true
                spacing: 8
            }
        }
    }

    component MuteToggle: IconButton {
        id: toggle
        property bool muted: false
        property bool isInput: false
        implicitWidth: 32
        implicitHeight: 32
        iconSize: 15
        iconName: isInput ? "microphone" : "audio"
        active: muted
        accentColor: Theme.red
        tooltip: muted ? "Unmute" : "Mute"
        Rectangle {
            z: -1
            anchors.fill: parent
            radius: height / 2
            color: toggle.muted ? Theme.alpha(Theme.red, 0.18) : Theme.buttonFill
            border.width: 1
            border.color: toggle.muted ? Theme.alpha(Theme.red, 0.45) : Theme.alpha(Theme.border, 0.55)
        }
        Rectangle {
            visible: toggle.muted
            anchors.centerIn: parent
            width: 18
            height: 2
            radius: 1
            rotation: -45
            color: Theme.red
        }
    }

    component MixerRow: Rectangle {
        id: row
        required property var node
        property color accentColor: Theme.accent
        property bool isInput: false
        property bool isDefault: false
        // Compact inline bar (no nested card or duplicate device label) when only 1 hardware device exists.
        property bool compactSingle: false
        readonly property bool nodeReady: !!(node && node.ready && node.audio)
        readonly property bool muted: nodeReady && node.audio.muted === true
        readonly property real volume: nodeReady ? node.audio.volume : 0
        readonly property var routeEntry: root.deviceTools && node && node.isStream && node.ready
            ? (root.devices.streams || []).find(item => item.serial === String(node.properties["object.serial"])) || null
            : null
        Layout.fillWidth: true
        implicitHeight: rowCol.implicitHeight + (compactSingle ? 4 : 18)
        radius: compactSingle ? 0 : 12
        color: compactSingle ? "transparent" : Theme.surface
        border.width: !compactSingle && isDefault ? 1 : 0
        border.color: Theme.alpha(accentColor, 0.45)

        ColumnLayout {
            id: rowCol
            anchors.fill: parent
            anchors.margins: row.compactSingle ? 2 : 9
            spacing: 4

            // Compact 1-line layout for single Output/Input (avoids repeating the dropdown's device name).
            RowLayout {
                visible: row.compactSingle
                Layout.fillWidth: true
                spacing: 8

                MuteToggle {
                    muted: row.muted
                    isInput: row.isInput
                    enabled: row.nodeReady
                    onClicked: row.node.audio.muted = !row.node.audio.muted
                }

                LiquidSlider {
                    id: compactLevel
                    Layout.fillWidth: true
                    implicitHeight: 30
                    from: 0; to: 1; stepSize: 0.01
                    enabled: row.nodeReady
                    opacity: row.muted ? 0.5 : 1
                    palette.highlight: row.muted ? Theme.muted : row.accentColor
                    Accessible.name: root.label(row.node) + " volume"
                    onMoved: row.node.audio.volume = value
                }
                Binding { target: compactLevel; property: "value"; value: row.volume; when: !compactLevel.pressed; restoreMode: Binding.RestoreNone }

                LabelText {
                    Layout.preferredWidth: 38
                    horizontalAlignment: Text.AlignRight
                    text: !row.nodeReady ? "…" : row.muted ? "Off" : Math.round(row.volume * 100) + "%"
                    color: row.muted ? Theme.red : Theme.text
                    font.family: Theme.monoFamily
                    font.pixelSize: 12
                    font.weight: Font.DemiBold
                }
            }

            // Full labeled card for App streams and multi-device lists.
            ColumnLayout {
                visible: !row.compactSingle
                Layout.fillWidth: true
                spacing: 4

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 8

                    MuteToggle {
                        implicitWidth: 28
                        implicitHeight: 28
                        iconSize: 14
                        muted: row.muted
                        isInput: row.isInput
                        enabled: row.nodeReady
                        onClicked: row.node.audio.muted = !row.node.audio.muted
                    }

                    LabelText {
                        Layout.fillWidth: true
                        Layout.minimumWidth: 0
                        text: row.node.ready && row.node.properties["application.name"] || root.label(row.node)
                        font.pixelSize: Theme.smallSize
                        font.weight: row.isDefault ? Font.DemiBold : Font.Medium
                        opacity: row.muted ? 0.6 : 1
                        elide: Text.ElideRight
                    }

                    LabelText {
                        text: !row.nodeReady ? "…" : row.muted ? "Off" : Math.round(row.volume * 100) + "%"
                        color: row.muted ? Theme.red : Theme.muted
                        font.family: Theme.monoFamily
                        font.pixelSize: 11
                        font.weight: Font.Medium
                    }
                }

                LiquidSlider {
                    id: level
                    Layout.fillWidth: true
                    implicitHeight: 28
                    from: 0; to: 1; stepSize: 0.01
                    enabled: row.nodeReady
                    opacity: row.muted ? 0.5 : 1
                    palette.highlight: row.muted ? Theme.muted : row.accentColor
                    Accessible.name: root.label(row.node) + " volume"
                    onMoved: row.node.audio.volume = value
                }
                Binding { target: level; property: "value"; value: row.volume; when: !level.pressed; restoreMode: Binding.RestoreNone }

                Loader {
                    Layout.fillWidth: true
                    active: !!row.routeEntry
                    visible: active
                    sourceComponent: Component { AudioRoute { inventory: root.devices; busy: root.audioBusy; entry: row.routeEntry } }
                }
            }
        }
    }

    ColumnLayout {
        id: content
        x: 4
        y: 4
        width: Math.max(0, root.width - (scrollBar.visible ? 16 : 8))
        spacing: 12

        RowLayout {
            Layout.fillWidth: true
            spacing: 6

            LabelText {
                text: "Audio"
                font.family: Theme.headingFamily
                font.pixelSize: Theme.subheadingSize
                font.weight: Theme.headingWeight
            }
            LabelText {
                visible: root.audioBusy
                text: "Refreshing…"
                color: Theme.muted
                font.pixelSize: 11
            }
            Item { Layout.fillWidth: true }
            LiquidButton {
                implicitHeight: 32
                text: "Equalizer"
                onClicked: ShellState.togglePanel("equalizer")
            }
            IconButton {
                objectName: "audioRefresh"
                visible: root.deviceTools
                implicitWidth: 32; implicitHeight: 32; iconSize: 15
                iconName: "refresh"
                enabled: ShellState.backendReady && !root.audioBusy
                tooltip: root.audioBusy ? "Refreshing…" : "Refresh audio devices"
                onClicked: root.refreshDevices()
            }
            IconButton {
                implicitWidth: 32; implicitHeight: 32; iconSize: 15
                iconName: "settings"
                tooltip: "Advanced audio settings"
                onClicked: ShellState.run("openSettings", {target: "audio"})
            }
        }

        GridLayout {
            Layout.fillWidth: true
            columns: root.width >= 500 ? 2 : 1
            columnSpacing: 12
            rowSpacing: 12

            // Column 1: Output & Input devices
            ColumnLayout {
                Layout.fillWidth: true
                Layout.preferredWidth: 1
                Layout.alignment: Qt.AlignTop
                spacing: 12

                SectionCard {
                    title: "Output"
                    iconName: "audio"
                    accentColor: Theme.cyan
                    badge: root.outputs.length > 1 ? String(root.outputs.length) : ""

                    LiquidComboBox {
                        Layout.fillWidth: true
                        enabled: root.outputs.length > 0
                        model: root.outputs.length ? root.outputs.map(node => root.label(node)) : [ShellState.demo ? "Live session only" : "No output"]
                        currentIndex: Math.max(0, root.outputs.findIndex(node => Pipewire.defaultAudioSink && node.id === Pipewire.defaultAudioSink.id))
                        onActivated: Pipewire.preferredDefaultAudioSink = root.outputs[currentIndex]
                        Accessible.name: "Default audio output"
                    }

                    Repeater {
                        model: root.outputs
                        delegate: MixerRow {
                            required property var modelData
                            node: modelData
                            accentColor: Theme.cyan
                            compactSingle: root.outputs.length === 1
                            isDefault: !!(Pipewire.defaultAudioSink && modelData.id === Pipewire.defaultAudioSink.id)
                        }
                    }
                }

                SectionCard {
                    title: "Input"
                    iconName: "microphone"
                    accentColor: Theme.pink
                    badge: root.inputs.length > 1 ? String(root.inputs.length) : ""

                    LiquidComboBox {
                        Layout.fillWidth: true
                        enabled: root.inputs.length > 0
                        model: root.inputs.length ? root.inputs.map(node => root.label(node)) : [ShellState.demo ? "Live session only" : "No microphone"]
                        currentIndex: Math.max(0, root.inputs.findIndex(node => Pipewire.defaultAudioSource && node.id === Pipewire.defaultAudioSource.id))
                        onActivated: Pipewire.preferredDefaultAudioSource = root.inputs[currentIndex]
                        Accessible.name: "Default microphone"
                    }

                    Repeater {
                        model: root.inputs
                        delegate: MixerRow {
                            required property var modelData
                            node: modelData
                            accentColor: Theme.pink
                            isInput: true
                            compactSingle: root.inputs.length === 1
                            isDefault: !!(Pipewire.defaultAudioSource && modelData.id === Pipewire.defaultAudioSource.id)
                        }
                    }
                }
            }

            // Column 2: Per-app volume mixer & stream output routing
            ColumnLayout {
                Layout.fillWidth: true
                Layout.preferredWidth: 1
                Layout.alignment: Qt.AlignTop
                spacing: 12

                SectionCard {
                    title: "Apps"
                    iconName: "media"
                    accentColor: Theme.accent
                    badge: root.streamCount > 0 ? String(root.streamCount) : ""

                    Repeater {
                        model: root.streams
                        delegate: MixerRow {
                            required property var modelData
                            node: modelData
                            accentColor: Theme.accent
                        }
                    }

                    Repeater {
                        model: root.extraStreams
                        delegate: Rectangle {
                            id: extra
                            required property var modelData
                            Layout.fillWidth: true
                            implicitHeight: extraCol.implicitHeight + 18
                            radius: 12
                            color: Theme.surface

                            ColumnLayout {
                                id: extraCol
                                anchors.fill: parent
                                anchors.margins: 9
                                spacing: 6
                                LabelText {
                                    text: extra.modelData.title + (extra.modelData.detail && extra.modelData.detail !== extra.modelData.title ? " · " + extra.modelData.detail : "")
                                    font.pixelSize: Theme.smallSize
                                    font.weight: Font.Medium
                                    Layout.fillWidth: true
                                    Layout.minimumWidth: 0
                                    elide: Text.ElideRight
                                }
                                AudioRoute {
                                    Layout.fillWidth: true
                                    entry: extra.modelData
                                    inventory: root.devices
                                    busy: root.audioBusy
                                }
                            }
                        }
                    }

                    Item {
                        visible: root.streamCount === 0
                        Layout.fillWidth: true
                        implicitHeight: 112

                        Column {
                            anchors.centerIn: parent
                            spacing: 8
                            ShellIcon {
                                name: "media"
                                anchors.horizontalCenter: parent.horizontalCenter
                                width: 24
                                height: 24
                                color: Theme.alpha(Theme.muted, 0.55)
                            }
                            LabelText {
                                anchors.horizontalCenter: parent.horizontalCenter
                                text: "No active apps"
                                color: Theme.muted
                                font.pixelSize: Theme.smallSize
                            }
                        }
                    }
                }
            }
        }

        // Full-width collapsible Hardware card below the 2-column grid (2 columns inside when expanded).
        Loader {
            Layout.fillWidth: true
            active: root.deviceTools
            visible: active
            sourceComponent: Component {
                AudioHardware {
                    inventory: root.devices
                    busy: root.audioBusy
                    onRefreshRequested: root.refreshDevices()
                }
            }
        }
    }
}
