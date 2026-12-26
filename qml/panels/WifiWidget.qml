pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "../services"
import "../services/WifiModel.js" as WifiModel
import "../theme"

ColumnLayout {
    id: root
    property bool presented: false
    Component.onCompleted: ShellState.watchWifi(root, presented)
    onPresentedChanged: {
        ShellState.watchWifi(root, presented);
        if (!presented) {
            forgetUuid = "";
            filterQuery = "";
            showOtherSaved = false;
            networkDetailsActive = false;
            quickConnectTarget = null;
            if (connectionDialog) connectionDialog.close();
        }
    }
    Component.onDestruction: ShellState.watchWifi(root, false)
    spacing: 12

    readonly property var network: ShellState.system.network || {}
    readonly property bool connected: network.wifiConnected === undefined ? !!network.connected : !!network.wifiConnected
    readonly property var result: ShellState.wifiResult || {}
    readonly property bool busy: ["wifiScan", "wifiConnect", "wifiSaved", "wifiDisconnect", "wifiForget", "wifiToggle", "networkConnect", "networkDisconnect", "networkHotspotStart", "networkEdit"].some(a => ShellState.pendingActions[a])
    readonly property bool connectionsEnabled: FeatureCatalog.ready && !FeatureCatalog.error && FeatureCatalog.records.some(record => record.id === "wifi" && record.enabled)
    readonly property var visibleNetworks: presented && network.enabled ? (network.networks || []) : []
    readonly property var allSavedList: presented ? (network.allSaved || network.saved || []) : []
    readonly property var groups: WifiModel.partitionNetworks(visibleNetworks, allSavedList, filterQuery)

    property bool networkDetailsActive: false
    onConnectionsEnabledChanged: if (!connectionsEnabled) networkDetailsActive = false
    property var selectedNetwork: null
    property var quickConnectTarget: null
    property string selectedDevice: ""
    property string connectAction: ""
    property bool awaitingConnection: false
    property string connectionError: ""
    property string filterQuery: ""
    property bool showOtherSaved: false
    readonly property bool adapterChanged: !ShellState.demo && !!selectedNetwork && selectedDevice !== String(network.device || "")
    property string forgetUuid: ""
    property alias connectionPopup: connectionDialog
    signal focusPasswordRequested()

    function openPasswordPrompt(ap, initialError) {
        selectedNetwork = ap;
        selectedDevice = String(network.device || "");
        connectionDialog.open();
        if (initialError) connectionError = initialError;
    }

    function connectDirectly(ap, action) {
        quickConnectTarget = ap;
        connectAction = action;
        ShellState.run(action, {
            device: String(network.device || ""),
            uuid: ap.savedUuid || "",
            bssid: ap.bssid || "",
            ssid: ap.ssid,
            password: ""
        });
    }

    Connections {
        target: ShellState
        function onWifiResultChanged() {
            const value = ShellState.wifiResult || {};
            if (value.pending) return;
            if (root.awaitingConnection && connectionDialog.visible && value.action === root.connectAction) {
                root.awaitingConnection = false;
                if (value.ok) connectionDialog.close();
                else {
                    root.connectionError = value.message || "Connection failed. Try again.";
                    Qt.callLater(() => root.focusPasswordRequested());
                }
                return;
            }
            if (root.quickConnectTarget && value.action === root.connectAction) {
                const target = root.quickConnectTarget;
                root.quickConnectTarget = null;
                if (!value.ok && value.needsPassword && target.secured !== false)
                    root.openPasswordPrompt(target, value.message || "Saved password was rejected. Enter the new password.");
            }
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
        LabelText { text: "Wi-Fi"; font.pixelSize: Theme.cardTitleSize; font.weight: Theme.emphasisWeight; Layout.fillWidth: true }
        LiquidButton { text: root.network.enabled ? "Turn off" : "Turn on"; enabled: !!root.network.available && !root.busy; onClicked: ShellState.run("wifiToggle") }
        LiquidButton { text: ShellState.pendingActions.wifiScan ? "Scanning…" : "Scan"; enabled: !!root.network.enabled && !root.busy; onClicked: ShellState.run("wifiScan") }
    }

    LabelText {
        visible: !root.groups.connected
        text: !root.network.available ? "NetworkManager or nmcli is unavailable."
            : !root.network.device && !ShellState.demo ? "No Wi-Fi adapter found."
            : root.connected ? "Connected to " + root.network.ssid
            : root.network.enabled ? "Choose a network to connect."
            : "Wi-Fi is turned off."
        color: root.connected ? Theme.cyan : Theme.muted
        Layout.fillWidth: true
        wrapMode: Text.Wrap
    }

    LabelText {
        visible: !!root.result.message && !connectionDialog.visible
        text: root.result.pending ? "Connecting or updating networks…" : root.result.message || ""
        color: root.result.ok === false ? Theme.red : Theme.muted
        Layout.fillWidth: true
        wrapMode: Text.Wrap
    }

    Rectangle {
        visible: !!root.groups.connected
        Layout.fillWidth: true
        implicitHeight: Math.max(76, activeRow.implicitHeight + 24)
        radius: 16
        color: Theme.alpha(Theme.cyan, 0.12)
        border.width: 1
        border.color: Theme.alpha(Theme.cyan, 0.45)
        RowLayout {
            id: activeRow
            anchors.fill: parent
            anchors.margins: 12
            spacing: 12
            ShellIcon { name: "wifi"; Layout.preferredWidth: 20; Layout.preferredHeight: 20; color: Theme.cyan }
            ColumnLayout {
                Layout.fillWidth: true
                spacing: 4
                RowLayout {
                    Layout.fillWidth: true
                    spacing: 6
                    LabelText { text: root.groups.connected ? root.groups.connected.ssid : ""; Layout.fillWidth: true; elide: Text.ElideRight; font.weight: Theme.emphasisWeight }
                    Rectangle {
                        radius: 6
                        color: Theme.alpha(Theme.cyan, 0.20)
                        implicitWidth: connBadge.implicitWidth + 12
                        implicitHeight: connBadge.implicitHeight + 4
                        LabelText { id: connBadge; anchors.centerIn: parent; text: "Connected"; color: Theme.cyan; font.pixelSize: Theme.microSize; font.weight: Theme.subtleEmphasisWeight }
                    }
                }
                LabelText {
                    text: {
                        const ap = root.groups.connected;
                        if (!ap) return "";
                        const parts = [ap.strength + "%", ap.enterprise ? "Enterprise" : ap.secured ? (ap.security || "Protected") : "Open"];
                        if (root.network.activeIp4) parts.push(root.network.activeIp4);
                        return parts.join(" · ");
                    }
                    color: Theme.muted
                    font.pixelSize: Theme.labelSize
                    Layout.fillWidth: true
                    elide: Text.ElideRight
                }
            }
            LiquidButton {
                objectName: "wifiConnect-" + (root.groups.connected ? root.groups.connected.ssid : "active")
                text: "Disconnect"
                enabled: !root.busy && !!root.network.enabled
                onClicked: ShellState.run("wifiDisconnect")
            }
        }
    }

    ExpressiveField {
        visible: root.network.enabled && (root.visibleNetworks.length > 6 || root.filterQuery.length > 0)
        Layout.fillWidth: true
        placeholderText: "Filter Wi-Fi networks…"
        text: root.filterQuery
        onTextChanged: root.filterQuery = text
        Accessible.name: "Filter Wi-Fi networks"
    }

    LabelText {
        visible: root.groups.savedNearby.length > 0
        text: "Saved nearby"
        font.weight: Theme.emphasisWeight
        font.pixelSize: Theme.subheadingSize
        Layout.topMargin: 2
    }

    Repeater {
        model: root.groups.savedNearby
        delegate: Rectangle {
            id: savedAp
            required property var modelData
            Layout.fillWidth: true
            implicitHeight: Math.max(74, savedApRow.implicitHeight + 24)
            radius: 16
            color: Theme.surfaceContainerHigh
            border.width: 1
            border.color: Theme.alpha(Theme.accent, 0.28)
            RowLayout {
                id: savedApRow
                anchors.fill: parent
                anchors.margins: 12
                spacing: 10
                ShellIcon { name: "wifi"; Layout.preferredWidth: 20; Layout.preferredHeight: 20; color: Theme.accent }
                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 4
                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 6
                        LabelText { text: savedAp.modelData.ssid; Layout.fillWidth: true; elide: Text.ElideRight; font.weight: Theme.emphasisWeight }
                        Rectangle {
                            radius: 6
                            color: Theme.alpha(Theme.accent, 0.16)
                            implicitWidth: savedBadge.implicitWidth + 10
                            implicitHeight: savedBadge.implicitHeight + 4
                            LabelText { id: savedBadge; anchors.centerIn: parent; text: "Saved"; color: Theme.accent; font.pixelSize: Theme.microSize; font.weight: Theme.subtleEmphasisWeight }
                        }
                    }
                    LabelText {
                        text: savedAp.modelData.strength + "% · " + (savedAp.modelData.enterprise ? "Enterprise" : savedAp.modelData.secured ? savedAp.modelData.security || "Protected" : "Open network")
                        color: Theme.muted
                        font.pixelSize: Theme.labelSize
                        Layout.fillWidth: true
                        elide: Text.ElideRight
                    }
                }
                LiquidButton {
                    objectName: "wifiConnect-" + savedAp.modelData.ssid
                    text: "Connect"
                    selected: true
                    enabled: !root.busy && !!root.network.enabled
                    onClicked: {
                        if (savedAp.modelData.enterprise) ShellState.run("openSettings", {target: "network"});
                        else root.connectDirectly(savedAp.modelData, savedAp.modelData.savedUuid ? "wifiSaved" : "wifiConnect");
                    }
                }
                LiquidButton {
                    visible: !!savedAp.modelData.savedUuid
                    text: root.forgetUuid === savedAp.modelData.savedUuid ? "Confirm" : "Forget"
                    enabled: !root.busy
                    onClicked: {
                        if (root.forgetUuid === savedAp.modelData.savedUuid) {
                            ShellState.run("wifiForget", {uuid: savedAp.modelData.savedUuid});
                            root.forgetUuid = "";
                        } else {
                            root.forgetUuid = savedAp.modelData.savedUuid;
                        }
                    }
                }
            }
        }
    }

    LabelText {
        visible: root.groups.available.length > 0
        text: "Available networks"
        font.weight: Theme.emphasisWeight
        font.pixelSize: Theme.subheadingSize
        Layout.topMargin: 4
    }

    Repeater {
        model: root.groups.available
        delegate: Rectangle {
            id: ap
            required property var modelData
            Layout.fillWidth: true
            implicitHeight: Math.max(74, apRow.implicitHeight + 24)
            radius: 16
            color: Theme.surfaceContainerHigh
            RowLayout {
                id: apRow
                anchors.fill: parent
                anchors.margins: 12
                spacing: 12
                ShellIcon { name: "wifi"; Layout.preferredWidth: 20; Layout.preferredHeight: 20; color: Theme.muted }
                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 4
                    LabelText { text: ap.modelData.ssid; Layout.fillWidth: true; elide: Text.ElideRight; font.weight: Theme.emphasisWeight }
                    LabelText {
                        text: ap.modelData.strength + "% · " + (ap.modelData.enterprise ? "Enterprise" : ap.modelData.secured ? ap.modelData.security || "Protected" : "Open network")
                        color: Theme.muted
                        font.pixelSize: Theme.labelSize
                        Layout.fillWidth: true
                        elide: Text.ElideRight
                    }
                }
                LiquidButton {
                    objectName: "wifiConnect-" + ap.modelData.ssid
                    text: "Connect"
                    enabled: !root.busy && !!root.network.enabled
                    onClicked: {
                        if (ap.modelData.enterprise) ShellState.run("openSettings", {target: "network"});
                        else if (!ap.modelData.secured) root.connectDirectly(ap.modelData, "wifiConnect");
                        else root.openPasswordPrompt(ap.modelData, "");
                    }
                }
            }
        }
    }

    LabelText {
        visible: !!root.network.enabled && !root.groups.connected && !root.groups.savedNearby.length && !root.groups.available.length
        text: root.filterQuery.trim() ? "No networks match \"" + root.filterQuery.trim() + "\"." : "No visible networks. Run a scan or check airplane mode."
        color: Theme.muted
        Layout.fillWidth: true
        wrapMode: Text.Wrap
    }

    LiquidButton {
        visible: root.groups.otherSaved.length > 0
        Layout.fillWidth: true
        Layout.topMargin: 4
        text: (root.showOtherSaved ? "▾ " : "▸ ") + "Other saved networks (" + root.groups.otherSaved.length + ")"
        onClicked: root.showOtherSaved = !root.showOtherSaved
    }

    Repeater {
        model: root.showOtherSaved ? root.groups.otherSaved : []
        delegate: RowLayout {
            id: saved
            required property var modelData
            Layout.fillWidth: true
            spacing: 8
            LabelText { text: saved.modelData.name; Layout.fillWidth: true; elide: Text.ElideRight; color: Theme.muted }
            LiquidButton {
                objectName: "wifiSaved-" + saved.modelData.uuid
                text: root.forgetUuid === saved.modelData.uuid ? "Confirm forget" : "Forget"
                enabled: !root.busy
                onClicked: {
                    if (root.forgetUuid === saved.modelData.uuid) {
                        ShellState.run("wifiForget", {uuid: saved.modelData.uuid});
                        root.forgetUuid = "";
                    } else {
                        root.forgetUuid = saved.modelData.uuid;
                    }
                }
            }
        }
    }

    RowLayout {
        Layout.fillWidth: true
        Layout.topMargin: 4
        spacing: 8
        LiquidButton {
            objectName: "networkDetails"
            text: "VPN, Ethernet & hotspot"
            Layout.fillWidth: true
            visible: root.connectionsEnabled
            onClicked: root.networkDetailsActive = true
        }
        LiquidButton {
            text: "Advanced"
            onClicked: ShellState.run("openSettings", {target: "network"})
        }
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

    QtObject {
        property MotionPopup connectionPopup: MotionPopup {
            id: connectionDialog
            objectName: "wifiPasswordDialog"
            parent: root.Overlay.overlay
            anchors.centerIn: parent
            width: Math.min(440, parent ? parent.width - 32 : 440)
            padding: 24
            modal: true
            focus: true
            popupType: Popup.Item
            closePolicy: Popup.CloseOnEscape
            onAboutToShow: { root.connectionError = ""; }
            onOpened: { if (!root.awaitingConnection) Qt.callLater(() => root.focusPasswordRequested()); }
            onClosed: { root.selectedNetwork = null; root.awaitingConnection = false; root.connectionError = ""; }
            background: Rectangle {
                radius: 24
                color: Theme.liquidGlass ? Theme.alpha(Theme.solid(Theme.panel), 0.94) : Theme.panel
                border.width: Theme.liquidGlass ? 0 : 1
                border.color: Theme.border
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
                    LabelText { text: "Connect to " + (root.selectedNetwork ? root.selectedNetwork.ssid : "Wi-Fi"); font.weight: Theme.emphasisWeight; font.pixelSize: Theme.cardTitleSize; Layout.fillWidth: true; wrapMode: Text.Wrap }
                    LabelText { text: root.selectedNetwork && root.selectedNetwork.secured ? "Enter the Wi-Fi password to connect." : "This network does not require a password."; color: Theme.muted; Layout.fillWidth: true; wrapMode: Text.Wrap }
                    ExpressiveField { id: password; objectName: "wifiPassword"; visible: !!root.selectedNetwork && !!root.selectedNetwork.secured; enabled: !root.busy; Layout.fillWidth: true; placeholderText: "Wi-Fi password"; maximumLength: 128; echoMode: reveal.checked ? TextInput.Normal : TextInput.Password; inputMethodHints: Qt.ImhSensitiveData | Qt.ImhNoPredictiveText; Accessible.name: "Wi-Fi password"; onAccepted: connectButton.clicked(); Component.onCompleted: if (visible) Qt.callLater(() => forceActiveFocus()) }
                    RowLayout {
                        visible: password.visible
                        ExpressiveSwitch { id: reveal; enabled: !root.busy; Accessible.name: "Show Wi-Fi password" }
                        LabelText { text: "Show password" }
                    }
                    LabelText {
                        objectName: "wifiConnectionStatus"
                        Layout.fillWidth: true
                        wrapMode: Text.Wrap
                        visible: text.length > 0
                        text: !ShellState.backendReady ? "Desktop backend is reconnecting…" : root.adapterChanged ? "The Wi-Fi adapter changed. Close this dialog and choose the network again." : root.awaitingConnection ? "Connecting… You can close this dialog while the connection continues." : root.connectionError
                        color: root.awaitingConnection ? Theme.muted : Theme.red
                    }
                    RowLayout {
                        Layout.fillWidth: true
                        LiquidButton { text: root.awaitingConnection ? "Close" : "Cancel"; onClicked: connectionDialog.close() }
                        Item { Layout.fillWidth: true }
                        LiquidButton {
                            id: connectButton
                            objectName: "wifiConnectSubmit"
                            text: root.awaitingConnection ? "Connecting…" : "Connect"
                            enabled: !root.busy && !!root.selectedNetwork && ShellState.backendReady && !root.adapterChanged
                            onClicked: {
                                if (!enabled) return;
                                root.connectAction = "wifiConnect";
                                root.connectionError = "";
                                root.awaitingConnection = true;
                                const secret = password.text;
                                password.text = "";
                                reveal.checked = false;
                                ShellState.run(root.connectAction, {device: root.selectedDevice, uuid: root.selectedNetwork.savedUuid || "", bssid: root.selectedNetwork.bssid || "", ssid: root.selectedNetwork.ssid, password: secret});
                            }
                        }
                    }
                }
            }
        }
    }
}
