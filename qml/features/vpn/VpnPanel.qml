// Role: VpnPanel.qml (vpn layer) — quick VPN & Tailscale control popup panel.
pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import Quickshell.Io
import "../../components"
import "../../services"
import "../../services/VpnModel.js" as VpnModel
import "../../theme"

GlassPanel {
    id: root
    implicitWidth: 540
    implicitHeight: Math.min(680, Math.max(360, bodyCol.implicitHeight + 48))
    focus: true
    Keys.onEscapePressed: ShellState.closePanels()

    property bool presented: false
    readonly property var vpn: ShellState.vpn || ({})
    readonly property var profiles: vpn.profiles || []
    readonly property var activeTunnels: vpn.activeTunnels || []
    readonly property var ts: vpn.tailscale || ({})
    readonly property var countryPresets: Array.isArray(ShellState.preferences.vpnCountryPresets)
        ? ShellState.preferences.vpnCountryPresets : []
    readonly property var pinnedPresets: countryPresets.filter(p => p && p.pinned !== false)
    readonly property bool inclusiveMode: ShellState.preferences.vpnSplitMode === "inclusive"
        || ShellState.preferences.vpnSplitMode === "vpn-only"
    readonly property var appRoutes: ShellState.preferences.vpnAppRoutes || ({})
    readonly property int includedAppCount: {
        let count = 0;
        const keys = Object.keys(appRoutes);
        for (let i = 0; i < keys.length; i++) {
            if (appRoutes[keys[i]] && appRoutes[keys[i]].enabled) count++;
        }
        return count || (Array.isArray(ShellState.preferences.vpnSplitApps) ? ShellState.preferences.vpnSplitApps.length : 0);
    }
    readonly property var desiredSlots: VpnModel.buildActiveCountrySlots(
        activeTunnels,
        countryPresets,
        ShellState.preferences.vpnDefaultCountry || ""
    )
    readonly property bool needsSlotSync: {
        if (!inclusiveMode || !vpn.helperInstalled || !desiredSlots.length) return false;
        const active = Array.isArray(vpn.activeSlots) ? vpn.activeSlots : [];
        if (active.length !== desiredSlots.length) return true;
        for (let i = 0; i < desiredSlots.length; i++) {
            const want = desiredSlots[i];
            const found = active.find(a => a && a.key === want.key && a.iface === want.iface);
            if (!found) return true;
        }
        return false;
    }
    readonly property bool busy: !!ShellState.pendingActions.vpnConnect
        || !!ShellState.pendingActions.vpnDisconnect
        || !!ShellState.pendingActions.vpnDisconnectAll
        || !!ShellState.pendingActions.vpnCountryConnect
        || !!ShellState.pendingActions.vpnMultiSplitApply
        || !!ShellState.pendingActions.vpnReconcile
        || !!ShellState.pendingActions.vpnInstallHelper
        || !!ShellState.pendingActions.vpnTailscaleToggle
        || !!ShellState.pendingActions.vpnTailscaleExitNode

    function presetAppCount(countryCode) {
        const key = VpnModel.normalizeSlotKey(countryCode);
        let count = 0;
        const keys = Object.keys(appRoutes);
        for (let i = 0; i < keys.length; i++) {
            const entry = appRoutes[keys[i]];
            if (!entry || !entry.enabled) continue;
            if (VpnModel.normalizeSlotKey(entry.country || "default") === key) count++;
        }
        return count;
    }

    function profileForUuid(uuid) {
        if (!uuid) return null;
        return profiles.find(p => p && p.uuid === uuid) || null;
    }

    onPresentedChanged: {
        if (presented && !ShellState.demo) ShellState.run("vpnRefresh");
    }
    Component.onCompleted: {
        if (presented && !ShellState.demo) ShellState.run("vpnRefresh");
    }

    Process {
        id: nmEditorProc
        command: ["nm-connection-editor"]
    }

    function formatBytes(bytes) {
        const n = Number(bytes || 0);
        if (n < 1024) return n + " B";
        if (n < 1024 * 1024) return (n / 1024).toFixed(1) + " KiB";
        if (n < 1024 * 1024 * 1024) return (n / (1024 * 1024)).toFixed(1) + " MiB";
        return (n / (1024 * 1024 * 1024)).toFixed(2) + " GiB";
    }

    ColumnLayout {
        id: bodyCol
        anchors.fill: parent
        anchors.margins: 20
        spacing: 12

        // Header
        RowLayout {
            Layout.fillWidth: true
            spacing: 8
            ShellIcon {
                name: (root.vpn.activeCount || 0) > 0 || root.ts.running ? "shield-check" : "shield"
                Layout.preferredWidth: 22
                Layout.preferredHeight: 22
                color: (root.vpn.activeCount || 0) > 0 || root.ts.running ? Theme.green : Theme.text
            }
            LabelText {
                text: qsTr("VPN")
                font.family: Theme.headingFamily
                font.pixelSize: Theme.panelTitleSize
                font.weight: Theme.headingWeight
            }
            Rectangle {
                radius: 10
                color: (root.vpn.activeCount || 0) > 0 || root.ts.running
                    ? Theme.alpha(Theme.green, 0.18) : Theme.surfaceContainerHigh
                implicitWidth: badgeText.implicitWidth + 14
                implicitHeight: 22
                LabelText {
                    id: badgeText
                    anchors.centerIn: parent
                    font.pixelSize: 11
                    font.weight: Font.Bold
                    color: (root.vpn.activeCount || 0) > 0 || root.ts.running ? Theme.green : Theme.muted
                    text: (root.vpn.activeCount || 0) > 0
                        ? (root.vpn.activeCount + " active")
                        : (root.ts.running ? "Tailscale" : "Disconnected")
                }
            }
            Rectangle {
                visible: root.inclusiveMode
                radius: 10
                color: Theme.alpha(Theme.cyan, 0.16)
                implicitWidth: incBadge.implicitWidth + 14
                implicitHeight: 22
                LabelText {
                    id: incBadge
                    anchors.centerIn: parent
                    font.pixelSize: 11
                    font.weight: Font.Bold
                    color: Theme.cyan
                    text: qsTr("Inclusive · ") + root.includedAppCount + qsTr(" apps")
                }
            }
            Item { Layout.fillWidth: true }
            IconButton {
                iconName: "refresh"
                tooltip: qsTr("Refresh VPN status")
                enabled: !ShellState.pendingActions.vpnRefresh
                onClicked: ShellState.run("vpnRefresh")
            }
            IconButton {
                iconName: "settings"
                tooltip: qsTr("VPN settings")
                onClicked: ShellState.openSettingsPage("vpn")
            }
            IconButton {
                glyph: "×"
                tooltip: qsTr("Close")
                onClicked: ShellState.closePanels()
            }
        }

        Flickable {
            id: scroll
            Layout.fillWidth: true
            Layout.minimumWidth: 0
            Layout.fillHeight: true
            Layout.preferredHeight: Math.min(520, Math.max(240, scrollCol.implicitHeight))
            contentWidth: width
            contentHeight: scrollCol.implicitHeight + 8
            clip: true
            boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: ScrollBar { id: scrollBar }

            ColumnLayout {
                id: scrollCol
                width: Math.max(0, scroll.width - (scrollBar.visible ? 12 : 0))
                spacing: 12

                // Outdated helper banner
                Rectangle {
                    visible: !!root.vpn.helperOutdated
                    Layout.fillWidth: true
                    implicitHeight: outLbl.implicitHeight + 16
                    radius: 12
                    color: Theme.alpha(Theme.yellow, 0.14)
                    border.width: 1
                    border.color: Theme.alpha(Theme.yellow, 0.45)
                    LabelText {
                        id: outLbl
                        anchors.fill: parent
                        anchors.margins: 8
                        text: qsTr("VPN helper update required — open VPN Settings to copy the reinstall command.")
                        color: Theme.yellow
                        font.pixelSize: 12
                        wrapMode: Text.Wrap
                    }
                }

                // Error banner
                Rectangle {
                    visible: !!(root.vpn.error && root.vpn.error.length)
                    Layout.fillWidth: true
                    implicitHeight: errLbl.implicitHeight + 16
                    radius: 12
                    color: Theme.alpha(Theme.red, 0.14)
                    border.width: 1
                    border.color: Theme.alpha(Theme.red, 0.45)
                    LabelText {
                        id: errLbl
                        anchors.fill: parent
                        anchors.margins: 8
                        text: root.vpn.error || ""
                        color: Theme.red
                        font.pixelSize: 12
                        wrapMode: Text.Wrap
                    }
                }

                // Active Tunnels Summary
                Rectangle {
                    visible: root.activeTunnels.length > 0
                    Layout.fillWidth: true
                    implicitHeight: activeCol.implicitHeight + 20
                    radius: 14
                    color: Theme.alpha(Theme.green, 0.08)
                    border.width: 1
                    border.color: Theme.alpha(Theme.green, 0.32)

                    ColumnLayout {
                        id: activeCol
                        anchors.fill: parent
                        anchors.margins: 10
                        spacing: 8

                        RowLayout {
                            Layout.fillWidth: true
                            LabelText {
                                text: qsTr("Active tunnels")
                                font.weight: Font.Bold
                                font.pixelSize: 13
                                Layout.fillWidth: true
                            }
                            LiquidButton {
                                text: qsTr("Disconnect all")
                                enabled: !root.busy
                                onClicked: ShellState.run("vpnDisconnectAll")
                            }
                        }

                        Repeater {
                            model: root.activeTunnels
                            delegate: ColumnLayout {
                                id: tunnelItem
                                required property var modelData
                                Layout.fillWidth: true
                                spacing: 4

                                RowLayout {
                                    Layout.fillWidth: true
                                    LabelText {
                                        text: tunnelItem.modelData.name + (tunnelItem.modelData.interface ? " (" + tunnelItem.modelData.interface + ")" : "")
                                        font.weight: Font.Medium
                                        font.pixelSize: 13
                                        Layout.fillWidth: true
                                        elide: Text.ElideRight
                                    }
                                    LabelText {
                                        text: "↓ " + root.formatBytes(tunnelItem.modelData.rxBytes)
                                            + "  ↑ " + root.formatBytes(tunnelItem.modelData.txBytes)
                                        color: Theme.cyan
                                        font.family: Theme.monoFamily
                                        font.pixelSize: 11
                                    }
                                }

                                LabelText {
                                    visible: (tunnelItem.modelData.ip4 || []).length > 0 || (tunnelItem.modelData.dns || []).length > 0
                                    Layout.fillWidth: true
                                    wrapMode: Text.Wrap
                                    font.pixelSize: 11
                                    color: Theme.muted
                                    text: {
                                        const parts = [];
                                        if ((tunnelItem.modelData.ip4 || []).length)
                                            parts.push("IP: " + tunnelItem.modelData.ip4.join(", "));
                                        if ((tunnelItem.modelData.dns || []).length)
                                            parts.push("DNS: " + tunnelItem.modelData.dns.join(", "));
                                        return parts.join(" · ");
                                    }
                                }

                                Rectangle {
                                    visible: !!tunnelItem.modelData.ipv6Leak
                                    Layout.fillWidth: true
                                    implicitHeight: leakText.implicitHeight + 10
                                    radius: 8
                                    color: Theme.alpha(Theme.yellow, 0.16)
                                    border.width: 1
                                    border.color: Theme.alpha(Theme.yellow, 0.45)
                                    LabelText {
                                        id: leakText
                                        anchors.fill: parent
                                        anchors.margins: 5
                                        text: qsTr("IPv6 leak risk: full-tunnel profile allows host IPv6. Disable IPv6 in VPN Settings.")
                                        color: Theme.yellow
                                        font.pixelSize: 11
                                        wrapMode: Text.Wrap
                                    }
                                }
                            }
                        }
                    }
                }

                // Multi-Country Presets Quick Connect
                ColumnLayout {
                    visible: root.pinnedPresets.length > 0
                    Layout.fillWidth: true
                    spacing: 8

                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 8
                        LabelText {
                            text: qsTr("Country presets")
                            font.weight: Font.Bold
                            font.pixelSize: 13
                            Layout.fillWidth: true
                        }
                        LiquidButton {
                            visible: root.inclusiveMode && root.desiredSlots.length > 0 && !!root.vpn.helperInstalled
                            text: root.needsSlotSync ? qsTr("Sync app routes") : qsTr("Routes synced")
                            selected: root.needsSlotSync
                            selectionColor: Theme.yellow
                            enabled: !root.busy
                            onClicked: ShellState.run("vpnMultiSplitApply", {
                                slots: root.desiredSlots,
                                failClosed: ShellState.preferences.vpnSplitFailClosed === true
                            })
                        }
                    }

                    Repeater {
                        model: root.pinnedPresets
                        delegate: Rectangle {
                            id: presetCard
                            required property var modelData
                            readonly property var prof: root.profileForUuid(presetCard.modelData.profileUuid)
                            readonly property bool isActive: !!(prof && prof.active)
                            readonly property int routedApps: root.presetAppCount(presetCard.modelData.countryCode)
                            Layout.fillWidth: true
                            implicitHeight: presetRow.implicitHeight + 16
                            radius: 12
                            color: presetCard.isActive ? Theme.alpha(Theme.cyan, 0.10) : Theme.surfaceContainerHigh
                            border.width: 1
                            border.color: presetCard.isActive ? Theme.alpha(Theme.cyan, 0.45) : Theme.border

                            RowLayout {
                                id: presetRow
                                anchors.fill: parent
                                anchors.margins: 8
                                spacing: 8

                                LabelText {
                                    text: VpnModel.countryFlag(presetCard.modelData.countryCode)
                                    font.pixelSize: 18
                                }

                                ColumnLayout {
                                    Layout.fillWidth: true
                                    spacing: 2
                                    LabelText {
                                        text: presetCard.modelData.label || presetCard.modelData.countryName || presetCard.modelData.countryCode
                                        font.weight: Font.Medium
                                        font.pixelSize: 13
                                        elide: Text.ElideRight
                                        Layout.fillWidth: true
                                    }
                                    LabelText {
                                        text: String(presetCard.modelData.source || "nm").toUpperCase()
                                            + (presetCard.isActive && presetCard.prof && presetCard.prof.interface ? " · " + presetCard.prof.interface : "")
                                            + (presetCard.isActive ? " · Connected" : " · Idle")
                                            + (presetCard.routedApps > 0 ? (" · " + presetCard.routedApps + " app" + (presetCard.routedApps === 1 ? "" : "s")) : "")
                                        color: presetCard.isActive ? Theme.cyan : Theme.muted
                                        font.pixelSize: 11
                                        elide: Text.ElideRight
                                        Layout.fillWidth: true
                                    }
                                }

                                LiquidButton {
                                    text: presetCard.isActive ? qsTr("Disconnect") : qsTr("Connect")
                                    selected: presetCard.isActive
                                    selectionColor: Theme.cyan
                                    enabled: !root.busy && !!presetCard.modelData.profileUuid
                                    onClicked: {
                                        if (presetCard.isActive && presetCard.prof) {
                                            ShellState.run("vpnDisconnect", {
                                                uuid: presetCard.prof.uuid,
                                                activePath: presetCard.prof.activePath
                                            });
                                        } else {
                                            ShellState.run("vpnCountryConnect", {
                                                uuid: presetCard.modelData.profileUuid,
                                                countryCode: presetCard.modelData.countryCode
                                            });
                                        }
                                    }
                                }
                            }
                        }
                    }
                }

                // NM Profiles Header + Allow Multiple
                RowLayout {
                    Layout.fillWidth: true
                    LabelText {
                        text: qsTr("NetworkManager profiles")
                        font.weight: Font.Bold
                        font.pixelSize: 13
                        Layout.fillWidth: true
                    }
                    LabelText {
                        text: qsTr("Allow multiple")
                        color: Theme.muted
                        font.pixelSize: 12
                    }
                    ExpressiveSwitch {
                        checked: ShellState.preferences.vpnAllowMultiple === true
                        enabled: ShellState.backendReady
                        onToggled: {
                            const req = checked;
                            checked = Qt.binding(() => ShellState.preferences.vpnAllowMultiple === true);
                            ShellState.run("setting", {key: "vpnAllowMultiple", value: req});
                        }
                    }
                }

                LabelText {
                    visible: root.profiles.length === 0
                    text: qsTr("No WireGuard or OpenVPN profiles configured in NetworkManager.")
                    color: Theme.muted
                    font.pixelSize: 12
                    Layout.fillWidth: true
                    wrapMode: Text.Wrap
                }

                Repeater {
                    model: root.profiles
                    delegate: Rectangle {
                        id: profCard
                        required property var modelData
                        Layout.fillWidth: true
                        implicitHeight: profRow.implicitHeight + 16
                        radius: 12
                        color: profCard.modelData.active ? Theme.alpha(Theme.accent, 0.10) : Theme.surfaceContainerHigh
                        border.width: 1
                        border.color: profCard.modelData.active ? Theme.alpha(Theme.accent, 0.4) : Theme.border

                        RowLayout {
                            id: profRow
                            anchors.fill: parent
                            anchors.margins: 8
                            spacing: 8

                            ColumnLayout {
                                Layout.fillWidth: true
                                spacing: 2
                                LabelText {
                                    text: profCard.modelData.name
                                    font.weight: Font.Medium
                                    font.pixelSize: 13
                                    elide: Text.ElideRight
                                    Layout.fillWidth: true
                                }
                                LabelText {
                                    text: profCard.modelData.kind
                                        + (profCard.modelData.split && profCard.modelData.split.mode === "split" ? " · Split" : " · Full")
                                        + (profCard.modelData.active ? " · Connected" : "")
                                    color: profCard.modelData.active ? Theme.green : Theme.muted
                                    font.pixelSize: 11
                                    elide: Text.ElideRight
                                    Layout.fillWidth: true
                                }
                            }

                            LiquidButton {
                                text: profCard.modelData.active ? qsTr("Disconnect") : qsTr("Connect")
                                selected: !!profCard.modelData.active
                                selectionColor: Theme.green
                                enabled: !root.busy
                                onClicked: {
                                    if (profCard.modelData.active) {
                                        ShellState.run("vpnDisconnect", {
                                            uuid: profCard.modelData.uuid,
                                            activePath: profCard.modelData.activePath
                                        });
                                    } else {
                                        ShellState.run("vpnConnect", {
                                            uuid: profCard.modelData.uuid,
                                            allowMulti: ShellState.preferences.vpnAllowMultiple === true
                                        });
                                    }
                                }
                            }
                        }
                    }
                }

                // Tailscale / Headscale Card
                Rectangle {
                    visible: !!root.ts.installed
                    Layout.fillWidth: true
                    implicitHeight: tsCol.implicitHeight + 20
                    radius: 14
                    color: Theme.surfaceContainerHigh
                    border.width: 1
                    border.color: root.ts.running ? Theme.alpha(Theme.cyan, 0.45) : Theme.border

                    ColumnLayout {
                        id: tsCol
                        anchors.fill: parent
                        anchors.margins: 10
                        spacing: 8

                        RowLayout {
                            Layout.fillWidth: true
                            ColumnLayout {
                                Layout.fillWidth: true
                                spacing: 2
                                LabelText {
                                    text: qsTr("Tailscale / Headscale")
                                    font.weight: Font.Bold
                                    font.pixelSize: 13
                                }
                                LabelText {
                                    text: root.ts.running
                                        ? ((root.ts.selfName || "Connected") + ((root.ts.selfIps || []).length ? " · " + root.ts.selfIps[0] : ""))
                                        : (root.ts.backendState || "Stopped")
                                    color: root.ts.running ? Theme.cyan : Theme.muted
                                    font.pixelSize: 11
                                    elide: Text.ElideRight
                                    Layout.fillWidth: true
                                }
                            }
                            LiquidButton {
                                text: root.ts.running ? qsTr("Disconnect") : qsTr("Connect")
                                selected: !!root.ts.running
                                selectionColor: Theme.cyan
                                enabled: !root.busy
                                onClicked: ShellState.run("vpnTailscaleToggle", {up: !root.ts.running})
                            }
                        }

                        RowLayout {
                            Layout.fillWidth: true
                            visible: !!root.ts.running
                            spacing: 8
                            LabelText { text: qsTr("Exit node"); font.pixelSize: 12; color: Theme.muted }
                            LiquidComboBox {
                                id: exitCombo
                                Layout.fillWidth: true
                                enabled: !root.busy
                                readonly property var nodes: [{id: "", name: qsTr("None (direct)")}].concat(root.ts.exitNodes || [])
                                model: nodes.map(n => n.name)
                                currentIndex: {
                                    const cur = root.ts.exitNodeId || "";
                                    for (let i = 0; i < nodes.length; i++) {
                                        if (nodes[i].id === cur) return i;
                                    }
                                    return 0;
                                }
                                onActivated: idx => {
                                    const chosen = nodes[idx];
                                    currentIndex = Qt.binding(() => {
                                        const cur = root.ts.exitNodeId || "";
                                        for (let i = 0; i < nodes.length; i++) {
                                            if (nodes[i].id === cur) return i;
                                        }
                                        return 0;
                                    });
                                    if (!chosen) return;
                                    ShellState.run("vpnTailscaleExitNode", {
                                        nodeId: chosen.id,
                                        allowLan: !!root.ts.allowLan,
                                        acceptRoutes: !!root.ts.acceptRoutes
                                    });
                                }
                            }
                        }

                        RowLayout {
                            Layout.fillWidth: true
                            visible: !!root.ts.running
                            LabelText { text: qsTr("Allow LAN access"); font.pixelSize: 12; color: Theme.muted; Layout.fillWidth: true }
                            ExpressiveSwitch {
                                checked: !!root.ts.allowLan
                                enabled: !root.busy
                                onToggled: {
                                    const requested = checked;
                                    checked = Qt.binding(() => !!root.ts.allowLan);
                                    ShellState.run("vpnTailscaleOptions", {
                                        nodeId: root.ts.exitNodeId || "",
                                        allowLan: requested,
                                        acceptRoutes: !!root.ts.acceptRoutes
                                    });
                                }
                            }
                        }
                    }
                }
            }
        }

        // Footer (Flow prevents wide buttons from pushing ColumnLayout past root.width)
        Flow {
            Layout.fillWidth: true
            spacing: 8

            LiquidButton {
                text: root.vpn.killSwitchActive ? qsTr("Kill switch: ON") : qsTr("Kill switch")
                selected: !!root.vpn.killSwitchActive
                selectionColor: Theme.yellow
                onClicked: {
                    if (!root.vpn.helperInstalled) {
                        ShellState.openSettingsPage("vpn");
                    } else {
                        ShellState.run("vpnKillSwitch", {
                            mode: root.vpn.killSwitchActive ? "off" : "allow-lan",
                            allowTailscale: true
                        });
                    }
                }
            }
            LiquidButton {
                text: qsTr("Import .conf/.ovpn")
                onClicked: ShellState.openSettingsPage("vpn")
            }
            LiquidButton {
                text: qsTr("nm-connection-editor")
                onClicked: nmEditorProc.startDetached()
            }
        }
    }
}
