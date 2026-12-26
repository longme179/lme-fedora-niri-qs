pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "../services"
import "../services/PeripheralIdentity.js" as Peripheral
import "../theme"

Flickable {
    id: root
    property bool presented: false
    property string forgetPath: ""
    readonly property var bluetooth: ShellState.system.bluetooth || {}
    readonly property bool nativePairing: !ShellState.demo && ShellState.preferences.bluetoothPairing !== false
    readonly property var rawDevices: nativePairing && BluetoothState.state.ready ? BluetoothState.state.devices || [] : bluetooth.devices || []
    readonly property var btGroups: Peripheral.groupBluetoothDevices(rawDevices, ShellState.system.peripheralBatteries || [])
    readonly property var adapters: bluetooth.adapters || []
    readonly property bool btBusy: !!ShellState.pendingActions.bluetoothDevice || !!ShellState.pendingActions.bluetoothForget || !!BluetoothState.state.pairing

    function watch() { BluetoothState.watch(root, presented && nativePairing); }
    Component.onCompleted: watch()
    Component.onDestruction: BluetoothState.watch(root, false)
    onPresentedChanged: {
        watch();
        if (!presented) forgetPath = "";
    }
    onNativePairingChanged: watch()

    contentWidth: width
    contentHeight: columnsGrid.implicitHeight + 20
    clip: true
    boundsBehavior: Flickable.StopAtBounds
    ScrollBar.vertical: ScrollBar {}

    component DeviceCard: Rectangle {
        id: btCard
        required property var modelData
        property bool accentBorder: false
        readonly property bool isConnected: !!modelData.connected
        readonly property bool isPaired: modelData.paired !== false
        readonly property bool isPairing: BluetoothState.state.pairing === modelData.path
        Layout.fillWidth: true
        implicitHeight: Math.max(66, btRow.implicitHeight + 22)
        radius: 14
        color: isConnected ? Theme.alpha(Theme.green, 0.10) : Theme.surfaceContainerHigh
        border.width: 1
        border.color: isConnected ? Theme.alpha(Theme.green, 0.40) : Theme.border

        RowLayout {
            id: btRow
            anchors.fill: parent
            anchors.margins: 11
            spacing: 8

            ColumnLayout {
                Layout.fillWidth: true
                spacing: 4
                RowLayout {
                    Layout.fillWidth: true
                    spacing: 6
                    LabelText {
                        text: btCard.modelData.name
                        font.weight: btCard.isConnected ? Theme.emphasisWeight : Theme.subtleEmphasisWeight
                        elide: Text.ElideRight
                        Layout.fillWidth: true
                    }
                    Rectangle {
                        visible: btCard.modelData.percentage !== null && btCard.modelData.percentage !== undefined
                        radius: 6
                        color: Theme.alpha(btCard.modelData.percentage <= 20 ? Theme.red : Theme.cyan, 0.16)
                        implicitWidth: pctText.implicitWidth + 10
                        implicitHeight: pctText.implicitHeight + 4
                        LabelText {
                            id: pctText
                            anchors.centerIn: parent
                            text: (btCard.modelData.percentage !== null && btCard.modelData.percentage !== undefined) ? btCard.modelData.percentage + "%" : ""
                            color: (btCard.modelData.percentage !== null && btCard.modelData.percentage <= 20) ? Theme.red : Theme.cyan
                            font.family: Theme.monoFamily
                            font.pixelSize: Theme.microSize
                            font.weight: Theme.subtleEmphasisWeight
                        }
                    }
                }
                LabelText {
                    text: btCard.isConnected ? "Connected" : !btCard.isPaired ? "Available to pair" : "Paired"
                    color: btCard.isConnected ? Theme.green : Theme.muted
                    font.pixelSize: Theme.labelSize
                }
            }

            LiquidButton {
                objectName: "bluetoothDevice-" + btCard.modelData.path
                text: btCard.isPairing ? "Pairing…" : btCard.isConnected ? "Disconnect" : !btCard.isPaired ? "Pair" : "Connect"
                selected: btCard.isConnected
                selectionColor: Theme.green
                enabled: !!root.bluetooth.enabled && !root.btBusy
                onClicked: {
                    if (!btCard.isPaired) BluetoothState.pair(btCard.modelData.path);
                    else ShellState.run("bluetoothDevice", {path: btCard.modelData.path, connected: !btCard.isConnected});
                }
            }

            LiquidButton {
                visible: btCard.isPaired
                objectName: "bluetoothForget-" + btCard.modelData.path
                text: root.forgetPath === btCard.modelData.path ? "Confirm" : "Forget"
                enabled: !!root.bluetooth.enabled && !root.btBusy
                onClicked: {
                    if (root.forgetPath === btCard.modelData.path) {
                        ShellState.run("bluetoothForget", {path: btCard.modelData.path});
                        root.forgetPath = "";
                    } else {
                        root.forgetPath = btCard.modelData.path;
                    }
                }
            }
        }
    }

    GridLayout {
        id: columnsGrid
        x: 4
        y: 6
        width: Math.max(0, root.width - 12)
        columns: width >= 760 ? 2 : 1
        columnSpacing: 14
        rowSpacing: 14

        Rectangle {
            Layout.fillWidth: true
            Layout.preferredWidth: 1
            Layout.alignment: Qt.AlignTop
            implicitHeight: wifiCol.implicitHeight + 28
            radius: Theme.cardRadius
            color: Theme.claudeStyle ? Theme.cardFill : Theme.alpha(Theme.cardFill, 0.78)
            border.width: Theme.claudeStyle ? 1 : 0
            border.color: Theme.border
            ColumnLayout {
                id: wifiCol
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.top: parent.top
                anchors.margins: 14
                WifiWidget { presented: root.presented; Layout.fillWidth: true }
            }
        }

        ColumnLayout {
            Layout.fillWidth: true
            Layout.preferredWidth: 1
            Layout.alignment: Qt.AlignTop
            spacing: 14

            Rectangle {
                Layout.fillWidth: true
                implicitHeight: btCol.implicitHeight + 28
                radius: Theme.cardRadius
                color: Theme.claudeStyle ? Theme.cardFill : Theme.alpha(Theme.cardFill, 0.78)
                border.width: Theme.claudeStyle ? 1 : 0
                border.color: Theme.border

                ColumnLayout {
                    id: btCol
                    anchors.left: parent.left
                    anchors.right: parent.right
                    anchors.top: parent.top
                    anchors.margins: 14
                    spacing: 12

                    RowLayout {
                        Layout.fillWidth: true
                        LabelText { text: "Bluetooth"; font.pixelSize: Theme.cardTitleSize; font.weight: Theme.emphasisWeight; Layout.fillWidth: true }
                        LiquidButton {
                            text: ShellState.pendingActions.bluetoothToggle ? "Wait…" : root.bluetooth.enabled ? "Turn off" : "Turn on"
                            enabled: !!root.bluetooth.available && !root.bluetooth.hardBlocked && !ShellState.pendingActions.bluetoothToggle
                            onClicked: ShellState.run("bluetoothToggle")
                        }
                        LiquidButton {
                            visible: root.nativePairing
                            objectName: "bluetoothScan"
                            text: BluetoothState.state.scanPending ? "Starting…" : BluetoothState.state.scanning ? "Stop" : "Scan"
                            enabled: !!root.bluetooth.enabled && BluetoothState.state.ready && !BluetoothState.state.scanPending
                            onClicked: BluetoothState.scan(!BluetoothState.state.scanning)
                        }
                    }

                    LabelText {
                        Layout.fillWidth: true
                        wrapMode: Text.Wrap
                        color: Theme.muted
                        font.pixelSize: Theme.labelSize
                        text: root.bluetooth.hardBlocked ? "Hardware blocked. Disable airplane mode or use the laptop radio switch."
                            : root.bluetooth.softBlocked ? "Software blocked. Enabling will ask BlueZ to unblock the adapter."
                            : !root.bluetooth.available ? "No adapter found. Check bluetooth.service and the installed firmware."
                            : root.bluetooth.enabled ? "Powered on · scan to discover nearby devices"
                            : "Powered off"
                    }

                    LabelText {
                        visible: ShellState.lastResult && !ShellState.lastResult.ok && String(ShellState.lastResult.action).startsWith("bluetooth")
                        text: visible ? ShellState.lastResult.message : ""
                        color: Theme.red
                        wrapMode: Text.Wrap
                        Layout.fillWidth: true
                    }

                    LiquidComboBox {
                        visible: root.adapters.length > 1
                        Layout.fillWidth: true
                        model: root.adapters.map(adapter => adapter.name)
                        boundIndex: Math.max(0, root.adapters.findIndex(adapter => adapter.path === root.bluetooth.adapter))
                        onActivated: ShellState.run("setting", {key: "bluetoothAdapter", value: root.adapters[currentIndex].path})
                        Accessible.name: "Bluetooth adapter"
                    }

                    RowLayout {
                        visible: root.nativePairing && (!BluetoothState.state.ready || !!BluetoothState.error)
                        Layout.fillWidth: true
                        LabelText { text: BluetoothState.error || "Bluetooth agent is starting…"; color: BluetoothState.error ? Theme.red : Theme.muted; wrapMode: Text.Wrap; Layout.fillWidth: true; font.pixelSize: Theme.labelSize }
                        LiquidButton { visible: !BluetoothState.state.ready; text: "Retry"; onClicked: BluetoothState.retry() }
                    }

                    Loader {
                        Layout.fillWidth: true
                        active: !!BluetoothState.request.token
                        visible: active
                        sourceComponent: BluetoothPairing {}
                    }

                    RowLayout {
                        visible: root.nativePairing && !!BluetoothState.state.pairing && !BluetoothState.request.token
                        Layout.fillWidth: true
                        LabelText { text: "Pairing device…"; Layout.fillWidth: true }
                        LiquidButton { text: "Cancel"; onClicked: BluetoothState.cancel() }
                    }

                    LabelText {
                        visible: root.btGroups.connected.length > 0
                        text: "Connected"
                        font.weight: Theme.emphasisWeight
                        font.pixelSize: Theme.subheadingSize
                    }
                    Repeater {
                        model: root.presented ? root.btGroups.connected : []
                        delegate: DeviceCard {}
                    }

                    LabelText {
                        visible: root.btGroups.paired.length > 0
                        text: "Paired devices"
                        font.weight: Theme.emphasisWeight
                        font.pixelSize: Theme.subheadingSize
                    }
                    Repeater {
                        model: root.presented ? root.btGroups.paired : []
                        delegate: DeviceCard {}
                    }

                    LabelText {
                        visible: root.btGroups.available.length > 0
                        text: "Available to pair"
                        font.weight: Theme.emphasisWeight
                        font.pixelSize: Theme.subheadingSize
                    }
                    Repeater {
                        model: root.presented ? root.btGroups.available : []
                        delegate: DeviceCard {}
                    }

                    LabelText {
                        visible: !root.rawDevices.length
                        text: root.nativePairing ? "No devices found. Make your device discoverable, then scan." : "No paired devices. Open external settings to pair a new device."
                        color: Theme.muted
                        wrapMode: Text.Wrap
                        Layout.fillWidth: true
                        font.pixelSize: Theme.labelSize
                    }

                    PeripheralBatteryList { presented: root.presented; Layout.fillWidth: true }

                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 8
                        LiquidButton { text: "External settings"; Layout.fillWidth: true; onClicked: ShellState.run("openSettings", {target: "bluetooth"}) }
                        LiquidButton { text: "Refresh"; onClicked: ShellState.run("refresh") }
                    }
                }
            }

            Rectangle {
                Layout.fillWidth: true
                implicitHeight: mirrorCol.implicitHeight + 28
                radius: Theme.cardRadius
                color: Theme.claudeStyle ? Theme.cardFill : Theme.alpha(Theme.cardFill, 0.78)
                border.width: Theme.claudeStyle ? 1 : 0
                border.color: Theme.border
                ColumnLayout {
                    id: mirrorCol
                    anchors.left: parent.left
                    anchors.right: parent.right
                    anchors.top: parent.top
                    anchors.margins: 14
                    MirrorControls { presented: root.presented; Layout.fillWidth: true }
                }
            }
        }
    }
}
