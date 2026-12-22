// Role: WifiWidget.qml (wifi layer, fan-in 4).
// Panel/feature UI; dispatches backend actions via ShellState.run(action,payload) where applicable.
pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "../services"
import "../theme"
ColumnLayout {
    id: root
    property bool presented: false
    Component.onCompleted: ShellState.watchWifi(root, presented)
    onPresentedChanged: { ShellState.watchWifi(root, presented); if (!presented) { forgetUuid = ""; networkDetailsActive = false; if (connectionDialog) connectionDialog.close(); } }
    Component.onDestruction: ShellState.watchWifi(root, false)
    spacing: 12
    readonly property var network: ShellState.system.network || {}
    readonly property bool connected: network.wifiConnected === undefined ? !!network.connected : !!network.wifiConnected
    readonly property var result: ShellState.wifiResult || {}
    readonly property bool busy: ["wifiScan", "wifiConnect", "wifiSaved", "wifiDisconnect", "wifiForget", "wifiToggle", "networkConnect", "networkDisconnect", "networkHotspotStart", "networkEdit"].some(a => ShellState.pendingActions[a])
    readonly property bool connectionsEnabled: FeatureCatalog.ready && !FeatureCatalog.error && FeatureCatalog.records.some(record => record.id === "wifi" && record.enabled)
    property bool networkDetailsActive: false
    onConnectionsEnabledChanged: if (!connectionsEnabled) networkDetailsActive = false
    property var selectedNetwork: null
    property string selectedDevice: ""
    property string connectAction: ""
    property bool awaitingConnection: false
    property string connectionError: ""
    readonly property bool adapterChanged: !ShellState.demo && !!selectedNetwork && selectedDevice !== String(network.device || "")
    property string forgetUuid: ""
    property alias connectionPopup: connectionDialog
    signal focusPasswordRequested()
    Connections {
        target: ShellState
        function onWifiResultChanged() {
            const value = ShellState.wifiResult || {};
            if (!root.awaitingConnection || !connectionDialog.visible || value.action !== root.connectAction || value.pending) return;
            root.awaitingConnection = false;
            if (value.ok) connectionDialog.close();
            else { root.connectionError = value.message || "Connection failed. Try again."; Qt.callLater(() => root.focusPasswordRequested()); }
        }
        function onBackendReadyChanged() {
            if (!ShellState.backendReady && root.awaitingConnection) {
                root.awaitingConnection = false;
                root.connectionError = "The desktop backend restarted. Try again after it reconnects.";
            }
        }
    }
    RowLayout {
        Layout.fillWidth: true
        LabelText { text: "Wi-Fi"; font.pixelSize: 20; font.weight: Font.Bold; Layout.fillWidth: true }
        LiquidButton { text: root.network.enabled ? "Turn off" : "Turn on"; enabled: !!root.network.available && !root.busy; onClicked: ShellState.run("wifiToggle") }
        LiquidButton { text: ShellState.pendingActions.wifiScan ? "Scanning…" : "Scan"; enabled: !!root.network.enabled && !root.busy; onClicked: ShellState.run("wifiScan") }
    }
    LabelText { text: !root.network.available ? "NetworkManager or nmcli is unavailable." : !root.network.device && !ShellState.demo ? "No Wi-Fi adapter found." : root.connected ? "Connected to " + root.network.ssid : root.network.enabled ? "Choose a network to connect." : "Wi-Fi is turned off."; color: root.connected ? Theme.cyan : Theme.muted; Layout.fillWidth: true; wrapMode: Text.Wrap }
    LabelText {
        visible: !!root.result.message && !connectionDialog.visible
        text: root.result.pending ? "Connecting or updating networks…" : root.result.message || ""
        color: root.result.ok === false ? Theme.red : Theme.muted
        Layout.fillWidth: true; wrapMode: Text.Wrap
    }
    LiquidButton {
        objectName: "networkDetails"; text: "VPN, Ethernet & hotspot"; Layout.fillWidth: true
        visible: root.connectionsEnabled; onClicked: root.networkDetailsActive = true
    }
    Loader {
        active: root.networkDetailsActive && root.connectionsEnabled
        sourceComponent: Component {
            NetworkConnectionsPopup {
                Component.onCompleted: open()
                onClosed: root.networkDetailsActive = false
            }
        }
    }
    Repeater {
        model: root.presented && root.network.enabled ? root.network.networks || [] : []
        delegate: Rectangle {
            id: ap; required property var modelData
            Layout.fillWidth: true; implicitHeight: Math.max(74, apRow.implicitHeight + 24); radius: 16; color: Theme.surfaceContainerHigh
            RowLayout {
                id: apRow; anchors.fill: parent; anchors.margins: 12; spacing: 12
                ShellIcon { name: "wifi"; Layout.preferredWidth: 20; Layout.preferredHeight: 20; color: ap.modelData.connected ? Theme.cyan : Theme.muted }
                ColumnLayout {
                    Layout.fillWidth: true; spacing: 5
                    LabelText { text: ap.modelData.ssid; Layout.fillWidth: true; elide: Text.ElideRight; font.weight: Font.Bold }
                    LabelText { text: ap.modelData.strength + "% · " + (ap.modelData.enterprise ? "Enterprise" : ap.modelData.secured ? ap.modelData.security || "Protected" : "Open network"); color: Theme.muted; font.pixelSize: 12; Layout.fillWidth: true; elide: Text.ElideRight }
                }
                LiquidButton {
                    objectName: "wifiConnect-" + ap.modelData.ssid
                    text: ap.modelData.connected ? "Disconnect" : "Connect"; enabled: !root.busy && !!root.network.enabled
                    onClicked: {
                        if (ap.modelData.connected) ShellState.run("wifiDisconnect");
                        else if (ap.modelData.enterprise) ShellState.run("openSettings", {target: "network"});
                        else { root.selectedNetwork = ap.modelData; root.selectedDevice = String(root.network.device || ""); connectionDialog.open(); }
                    }
                }
            }
        }
    }
    LabelText { visible: !!root.network.enabled && !(root.network.networks || []).length; text: "No visible networks. Run a scan or check airplane mode."; color: Theme.muted; Layout.fillWidth: true; wrapMode: Text.Wrap }
    LabelText { text: "Saved networks"; font.weight: Font.Bold; font.pixelSize: 16; Layout.topMargin: 8 }
    Repeater {
        model: root.presented ? root.network.saved || [] : []
        delegate: RowLayout {
            id: saved; required property var modelData
            Layout.fillWidth: true; spacing: 8
            LabelText { text: saved.modelData.name; Layout.fillWidth: true; elide: Text.ElideRight }
            LiquidButton { objectName: "wifiSaved-" + saved.modelData.uuid; text: "Connect"; enabled: !root.busy && !!root.network.enabled; onClicked: { root.selectedNetwork = {ssid: saved.modelData.name, savedUuid: saved.modelData.uuid, secured: true}; root.selectedDevice = String(root.network.device || ""); connectionDialog.open(); } }
            LiquidButton { text: root.forgetUuid === saved.modelData.uuid ? "Confirm forget" : "Forget"; enabled: !root.busy; onClicked: { if (root.forgetUuid === saved.modelData.uuid) { ShellState.run("wifiForget", {uuid: saved.modelData.uuid}); root.forgetUuid = ""; } else root.forgetUuid = saved.modelData.uuid; } }
        }
    }
    LabelText { visible: !(root.network.saved || []).length; text: "No saved Wi-Fi networks"; color: Theme.muted; font.pixelSize: 12 }
    LiquidButton { text: "Advanced network settings"; onClicked: ShellState.run("openSettings", {target: "network"}) }
    QtObject {
        property MotionPopup connectionPopup: MotionPopup {
            id: connectionDialog; objectName: "wifiPasswordDialog"
            parent: root.Overlay.overlay; anchors.centerIn: parent
            width: Math.min(440, parent ? parent.width - 32 : 440)
            padding: 24; modal: true; focus: true; popupType: Popup.Item
            closePolicy: Popup.CloseOnEscape
            onAboutToShow: { root.connectionError = ""; }
            onOpened: { if (!root.awaitingConnection) Qt.callLater(() => root.focusPasswordRequested()); }
            onClosed: { root.selectedNetwork = null; root.awaitingConnection = false; root.connectionError = ""; }
            background: Rectangle {
                radius: 24; color: Theme.liquidGlass ? Theme.alpha(Theme.solid(Theme.panel), 0.94) : Theme.panel; border.width: Theme.liquidGlass ? 0 : 1; border.color: Theme.border
                GlassMaterial { anchors.fill: parent; radius: parent.radius; visible: connectionDialog.visible }
            }
            contentItem: Loader {
                active: connectionDialog.visible
                sourceComponent: ColumnLayout {
                    spacing: 16
                    Connections {
                        target: root
                        function onFocusPasswordRequested() { if (password.visible) password.forceActiveFocus(); }
                    }
                    LabelText { text: "Connect to " + (root.selectedNetwork ? root.selectedNetwork.ssid : "Wi-Fi"); font.weight: Font.Bold; font.pixelSize: 20; Layout.fillWidth: true; wrapMode: Text.Wrap }
                    LabelText { text: root.selectedNetwork && root.selectedNetwork.secured ? "Enter the Wi-Fi password, or leave blank to use a saved password." : "This network does not require a password."; color: Theme.muted; Layout.fillWidth: true; wrapMode: Text.Wrap }
                    ExpressiveField { id: password; objectName: "wifiPassword"; visible: !!root.selectedNetwork && !!root.selectedNetwork.secured; enabled: !root.busy; Layout.fillWidth: true; placeholderText: "Wi-Fi password"; maximumLength: 128; echoMode: reveal.checked ? TextInput.Normal : TextInput.Password; inputMethodHints: Qt.ImhSensitiveData | Qt.ImhNoPredictiveText; Accessible.name: "Wi-Fi password"; onAccepted: connectButton.clicked(); Component.onCompleted: if (visible) Qt.callLater(() => forceActiveFocus()) }
                    RowLayout {
                        visible: password.visible
                        ExpressiveSwitch { id: reveal; enabled: !root.busy; Accessible.name: "Show Wi-Fi password" }
                        LabelText { text: "Show password" }
                    }
                    LabelText {
                        objectName: "wifiConnectionStatus"
                        Layout.fillWidth: true; wrapMode: Text.Wrap
                        visible: text.length > 0
                        text: !ShellState.backendReady ? "Desktop backend is reconnecting…" : root.adapterChanged ? "The Wi-Fi adapter changed. Close this dialog and choose the network again." : root.awaitingConnection ? "Connecting… You can close this dialog while the connection continues." : root.connectionError
                        color: root.awaitingConnection ? Theme.muted : Theme.red
                    }
                    RowLayout {
                        Layout.fillWidth: true
                        LiquidButton { text: root.awaitingConnection ? "Close" : "Cancel"; onClicked: connectionDialog.close() }
                        Item { Layout.fillWidth: true }
                        LiquidButton {
                            id: connectButton; objectName: "wifiConnectSubmit"; text: root.awaitingConnection ? "Connecting…" : "Connect"
                            enabled: !root.busy && !!root.selectedNetwork && ShellState.backendReady && !root.adapterChanged
                            onClicked: {
                                if (!enabled) return;
                                root.connectAction = root.selectedNetwork.savedUuid ? "wifiSaved" : "wifiConnect";
                                root.connectionError = ""; root.awaitingConnection = true;
                                const secret = password.text; password.text = ""; reveal.checked = false;
                                ShellState.run(root.connectAction, {device: root.selectedDevice, uuid: root.selectedNetwork.savedUuid || "", bssid: root.selectedNetwork.bssid || "", ssid: root.selectedNetwork.ssid, password: secret});
                            }
                        }
                    }
                }
            }
        }
    }
}
