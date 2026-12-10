// Role: VpnSettingsPage.qml (vpn layer) — full VPN, split-tunneling, Tailscale, and kernel controls settings page.
pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import QtQuick.Layouts
import Quickshell
import Quickshell.Io
import "../../components"
import "../../services"
import "../../services/VpnModel.js" as VpnModel
import "../../services/VpnPlans.js" as VpnPlans
import "../../settings"
import "../../theme"

ColumnLayout {
    id: root
    spacing: 20

    readonly property var vpn: ShellState.vpn || ({})
    readonly property var profiles: vpn.profiles || []
    readonly property var ts: vpn.tailscale || ({})
    readonly property var opt: vpn.optionalProviders || ({})
    readonly property bool busy: !!ShellState.pendingActions.vpnImport
        || !!ShellState.pendingActions.vpnDelete
        || !!ShellState.pendingActions.vpnApplySplit
        || !!ShellState.pendingActions.vpnKillSwitch
        || !!ShellState.pendingActions.vpnAppSplitApply
        || !!ShellState.pendingActions.vpnAppSplitClear

    // Import preview state
    property string importPath: ""
    property var importPreview: null

    // Split tunneling editor state
    property string selectedProfileUuid: ""
    property string splitMode: "full"
    property var splitCidrs: []
    property var splitDomains: []
    property bool splitBlockIpv6: true
    property bool splitDirty: false
    property string splitValidationError: ""

    // Kill switch & app split editor state
    property string ksMode: vpn.killSwitchMode || "off"
    property bool ksAllowTailscale: vpn.allowTailscale !== false
    property string appSearchQuery: ""

    readonly property string helperInstallCmd: VpnPlans.helperInstallCommand(Quickshell.shellPath("scripts/install-vpn-helper.sh"))

    Component.onCompleted: {
        if (!ShellState.demo) ShellState.run("vpnRefresh");
        syncSelectedProfile();
    }

    onProfilesChanged: {
        if (!splitDirty) {
            syncSelectedProfile();
        } else if (selectedProfileUuid && !profiles.find(p => p.uuid === selectedProfileUuid)) {
            splitDirty = false;
            syncSelectedProfile();
        }
    }

    function syncSelectedProfile() {
        if (!profiles.length) {
            selectedProfileUuid = "";
            splitDirty = false;
            return;
        }
        let found = profiles.find(p => p.uuid === selectedProfileUuid);
        if (!found) {
            found = profiles[0];
            selectedProfileUuid = found.uuid;
            splitDirty = false;
        }
        const sp = found.split || {mode: "full", cidrs: [], domains: [], blockIpv6: true};
        splitMode = sp.mode || "full";
        splitCidrs = (sp.cidrs || []).slice();
        splitDomains = (sp.domains || []).slice();
        splitBlockIpv6 = !!sp.blockIpv6;
        splitValidationError = "";
    }

    function addCidr(raw) {
        const res = VpnModel.validateCidr(raw);
        if (!res.valid) { splitValidationError = res.error; return false; }
        if (res.family !== "ipv4") { splitValidationError = "Only IPv4 CIDRs are supported for NM split routes"; return false; }
        splitValidationError = "";
        if (splitCidrs.indexOf(res.value) < 0) {
            splitCidrs = splitCidrs.concat([res.value]);
            splitDirty = true;
        }
        return true;
    }

    function removeCidr(cidr) {
        splitCidrs = splitCidrs.filter(c => c !== cidr);
        splitDirty = true;
    }

    function addDomain(raw) {
        const res = VpnModel.validateDomain(raw);
        if (!res.valid) { splitValidationError = res.error; return false; }
        if (res.value === ".") { splitValidationError = "Root domain '.' is for full tunnel mode"; return false; }
        splitValidationError = "";
        if (splitDomains.indexOf(res.value) < 0) {
            splitDomains = splitDomains.concat([res.value]);
            splitDirty = true;
        }
        return true;
    }

    function removeDomain(dom) {
        splitDomains = splitDomains.filter(d => d !== dom);
        splitDirty = true;
    }

    function toggleSplitApp(appId) {
        const current = Array.isArray(ShellState.preferences.vpnSplitApps)
            ? ShellState.preferences.vpnSplitApps.slice() : [];
        const idx = current.indexOf(appId);
        if (idx >= 0) current.splice(idx, 1);
        else current.push(appId);
        ShellState.run("setting", {key: "vpnSplitApps", value: current});
    }

    FileDialog {
        id: importDialog
        title: qsTr("Select WireGuard (.conf) or OpenVPN (.ovpn) config")
        nameFilters: [qsTr("VPN configs (*.conf *.ovpn)"), qsTr("WireGuard (*.conf)"), qsTr("OpenVPN (*.ovpn)")]
        onAccepted: {
            const urlStr = String(selectedFile || "");
            const path = urlStr.replace(/^file:\/\//, "");
            root.importPath = path;
            root.importPreview = null;
            importFileView.path = "";
            importFileView.path = path;
        }
    }

    FileView {
        id: importFileView
        path: ""
        printErrors: false
        onLoaded: {
            root.importPreview = VpnModel.inspectConfigText(root.importPath, text());
        }
        onLoadFailed: {
            root.importPreview = {valid: false, kind: "", name: root.importPath, error: qsTr("Could not read selected file")};
        }
    }

    Process {
        id: copyProc
        command: []
    }

    // Card 1: Profiles & Import
    SettingsCard {
        title: qsTr("VPN profiles & config import")
        description: qsTr("Import WireGuard (.conf) or OpenVPN (.ovpn) files into NetworkManager, manage autoconnect, and toggle bar behavior.")

        RowLayout {
            Layout.fillWidth: true
            spacing: 10
            LiquidButton {
                text: qsTr("Choose .conf / .ovpn…")
                enabled: !root.busy
                onClicked: importDialog.open()
            }
            LiquidButton {
                text: qsTr("Refresh")
                enabled: !ShellState.pendingActions.vpnRefresh
                onClicked: ShellState.run("vpnRefresh")
            }
            Item { Layout.fillWidth: true }
            LabelText {
                visible: (root.vpn.plugins || []).length > 0
                text: qsTr("Plugins: ") + (root.vpn.plugins || []).join(", ")
                color: Theme.muted
                font.pixelSize: 12
            }
        }

        // Non-secret config preview
        Rectangle {
            visible: root.importPreview !== null
            Layout.fillWidth: true
            implicitHeight: previewCol.implicitHeight + 16
            radius: 12
            color: root.importPreview && root.importPreview.valid
                ? Theme.alpha(Theme.cyan, 0.08) : Theme.alpha(Theme.red, 0.10)
            border.width: 1
            border.color: root.importPreview && root.importPreview.valid
                ? Theme.alpha(Theme.cyan, 0.35) : Theme.alpha(Theme.red, 0.4)

            ColumnLayout {
                id: previewCol
                anchors.fill: parent
                anchors.margins: 8
                spacing: 6

                LabelText {
                    text: root.importPreview
                        ? (root.importPreview.valid
                            ? (root.importPreview.kind.toUpperCase() + " · " + root.importPreview.name)
                            : root.importPreview.error)
                        : ""
                    color: root.importPreview && root.importPreview.valid ? Theme.text : Theme.red
                    font.weight: Font.Bold
                    font.pixelSize: 13
                    wrapMode: Text.Wrap
                    Layout.fillWidth: true
                }

                LabelText {
                    visible: !!(root.importPreview && root.importPreview.valid)
                    Layout.fillWidth: true
                    wrapMode: Text.Wrap
                    font.pixelSize: 12
                    color: Theme.muted
                    text: {
                        const p = root.importPreview;
                        if (!p || !p.valid) return "";
                        const parts = [];
                        if (p.endpoint) parts.push("Endpoint: " + p.endpoint);
                        if (p.remote && p.remote.length) parts.push("Remote: " + p.remote.join(", "));
                        if (p.allowedIps && p.allowedIps.length) parts.push("AllowedIPs: " + p.allowedIps.join(", "));
                        if (p.dns && p.dns.length) parts.push("DNS: " + p.dns.join(", "));
                        return parts.join(" · ") || "Ready to import (keys redacted)";
                    }
                }

                RowLayout {
                    Layout.fillWidth: true
                    LiquidButton {
                        visible: !!(root.importPreview && root.importPreview.valid)
                        text: qsTr("Import profile")
                        selected: true
                        selectionColor: Theme.green
                        enabled: !root.busy
                        onClicked: {
                            ShellState.run("vpnImport", {
                                kind: root.importPreview.kind,
                                filePath: root.importPath
                            });
                            root.importPreview = null;
                            root.importPath = "";
                        }
                    }
                    LiquidButton {
                        text: qsTr("Dismiss")
                        onClicked: { root.importPreview = null; root.importPath = ""; }
                    }
                }
            }
        }

        PreferenceSwitch {
            title: qsTr("Show active VPN name in bar")
            detail: qsTr("Display the connected tunnel name next to the shield icon in the top bar.")
            preference: "vpnBarShowName"
        }

        RowLayout {
            Layout.fillWidth: true
            spacing: 20
            ColumnLayout {
                Layout.fillWidth: true
                spacing: 5
                LabelText { text: qsTr("Allow multiple simultaneous VPNs"); font.weight: Font.Medium; Layout.fillWidth: true; wrapMode: Text.Wrap }
                LabelText { text: qsTr("Keep existing full-tunnel connections active when connecting a new VPN profile."); color: Theme.muted; font.pixelSize: Theme.smallSize; Layout.fillWidth: true; wrapMode: Text.Wrap }
            }
            ExpressiveSwitch {
                checked: ShellState.preferences.vpnAllowMultiple === true
                enabled: ShellState.backendReady && !ShellState.pendingActions.setting
                Accessible.name: qsTr("Allow multiple simultaneous VPNs")
                onToggled: ShellState.run("setting", {key: "vpnAllowMultiple", value: checked})
            }
        }

        LabelText {
            visible: root.profiles.length === 0
            text: qsTr("No WireGuard or OpenVPN profiles found in NetworkManager.")
            color: Theme.muted
            font.pixelSize: 13
            Layout.fillWidth: true
            wrapMode: Text.Wrap
        }

        Repeater {
            model: root.profiles
            delegate: Rectangle {
                id: sProf
                required property var modelData
                Layout.fillWidth: true
                implicitHeight: sProfRow.implicitHeight + 16
                radius: 12
                color: Theme.surfaceContainerHigh
                border.width: 1
                border.color: sProf.modelData.active ? Theme.alpha(Theme.green, 0.45) : Theme.border

                RowLayout {
                    id: sProfRow
                    anchors.fill: parent
                    anchors.margins: 8
                    spacing: 10

                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 2
                        LabelText {
                            text: sProf.modelData.name
                            font.weight: Font.Medium
                            elide: Text.ElideRight
                            Layout.fillWidth: true
                        }
                        LabelText {
                            text: sProf.modelData.kind
                                + (sProf.modelData.interface ? " · " + sProf.modelData.interface : "")
                                + (sProf.modelData.active ? " · Connected" : "")
                            color: sProf.modelData.active ? Theme.green : Theme.muted
                            font.pixelSize: 12
                            Layout.fillWidth: true
                        }
                    }

                    LabelText { text: qsTr("Auto"); color: Theme.muted; font.pixelSize: 12 }
                    ExpressiveSwitch {
                        checked: !!sProf.modelData.autoconnect
                        enabled: !root.busy
                        onToggled: ShellState.run("vpnSetAutoconnect", {uuid: sProf.modelData.uuid, enabled: checked})
                    }

                    LiquidButton {
                        text: sProf.modelData.active ? qsTr("Disconnect") : qsTr("Connect")
                        selected: !!sProf.modelData.active
                        selectionColor: Theme.green
                        enabled: !root.busy
                        onClicked: {
                            if (sProf.modelData.active) {
                                ShellState.run("vpnDisconnect", {uuid: sProf.modelData.uuid, activePath: sProf.modelData.activePath});
                            } else {
                                ShellState.run("vpnConnect", {uuid: sProf.modelData.uuid, allowMulti: ShellState.preferences.vpnAllowMultiple === true});
                            }
                        }
                    }

                    LiquidButton {
                        text: qsTr("Delete")
                        enabled: !root.busy
                        onClicked: ShellState.run("vpnDelete", {uuid: sProf.modelData.uuid})
                    }
                }
            }
        }
    }

    // Card 2: Split Tunneling (NM Native)
    SettingsCard {
        title: qsTr("Split tunneling (NetworkManager)")
        description: qsTr("Configure Full Strict tunneling or Split Network/DNS routing per profile without root privileges.")

        LabelText {
            visible: root.profiles.length === 0
            text: qsTr("Import or create a NetworkManager VPN profile above to configure split tunneling.")
            color: Theme.muted
            font.pixelSize: 13
            Layout.fillWidth: true
            wrapMode: Text.Wrap
        }

        ColumnLayout {
            visible: root.profiles.length > 0
            Layout.fillWidth: true
            spacing: 12

            RowLayout {
                Layout.fillWidth: true
                spacing: 10
                LabelText { text: qsTr("Profile"); font.weight: Font.Medium }
                LiquidComboBox {
                    Layout.fillWidth: true
                    model: root.profiles.map(p => p.name)
                    currentIndex: Math.max(0, root.profiles.findIndex(p => p.uuid === root.selectedProfileUuid))
                    onActivated: idx => {
                        const chosen = root.profiles[idx];
                        if (chosen) {
                            root.selectedProfileUuid = chosen.uuid;
                            root.splitDirty = false;
                            root.syncSelectedProfile();
                        }
                    }
                }
            }

            SegmentSwitch {
                options: [qsTr("Full strict"), qsTr("Split network / DNS")]
                currentIndex: root.splitMode === "split" ? 1 : 0
                onActivated: idx => {
                    root.splitMode = idx === 1 ? "split" : "full";
                    root.splitDirty = true;
                }
            }

            // Split CIDRs + LAN Presets
            ColumnLayout {
                visible: root.splitMode === "split"
                Layout.fillWidth: true
                spacing: 8

                LabelText { text: qsTr("Routed IPv4 CIDRs (ipv4.routes)"); font.weight: Font.Medium; font.pixelSize: 13 }

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 6
                    LiquidButton { text: "+ 10.0.0.0/8"; onClicked: root.addCidr("10.0.0.0/8") }
                    LiquidButton { text: "+ 172.16.0.0/12"; onClicked: root.addCidr("172.16.0.0/12") }
                    LiquidButton { text: "+ 192.168.0.0/16"; onClicked: root.addCidr("192.168.0.0/16") }
                }

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 8
                    ExpressiveField {
                        id: cidrInput
                        Layout.fillWidth: true
                        placeholderText: qsTr("e.g. 10.20.0.0/16")
                        onAccepted: {
                            if (root.addCidr(text)) text = "";
                        }
                    }
                    LiquidButton {
                        text: qsTr("Add CIDR")
                        onClicked: {
                            if (root.addCidr(cidrInput.text)) cidrInput.text = "";
                        }
                    }
                }

                Flow {
                    Layout.fillWidth: true
                    spacing: 6
                    Repeater {
                        model: root.splitCidrs
                        delegate: LiquidButton {
                            id: cidrChip
                            required property string modelData
                            text: cidrChip.modelData + " ×"
                            onClicked: root.removeCidr(cidrChip.modelData)
                        }
                    }
                }

                LabelText { text: qsTr("Split DNS domains (~domain)"); font.weight: Font.Medium; font.pixelSize: 13; Layout.topMargin: 4 }

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 8
                    ExpressiveField {
                        id: domainInput
                        Layout.fillWidth: true
                        placeholderText: qsTr("e.g. corp.internal")
                        onAccepted: {
                            if (root.addDomain(text)) text = "";
                        }
                    }
                    LiquidButton {
                        text: qsTr("Add domain")
                        onClicked: {
                            if (root.addDomain(domainInput.text)) domainInput.text = "";
                        }
                    }
                }

                Flow {
                    Layout.fillWidth: true
                    spacing: 6
                    Repeater {
                        model: root.splitDomains
                        delegate: LiquidButton {
                            id: domChip
                            required property string modelData
                            text: "~" + domChip.modelData + " ×"
                            onClicked: root.removeDomain(domChip.modelData)
                        }
                    }
                }
            }

            LabelText {
                visible: root.splitValidationError.length > 0
                text: root.splitValidationError
                color: Theme.red
                font.pixelSize: 12
                Layout.fillWidth: true
            }

            RowLayout {
                Layout.fillWidth: true
                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 2
                    LabelText { text: qsTr("Block IPv6 on profile (leak protection)"); font.weight: Font.Medium }
                    LabelText {
                        text: qsTr("Sets ipv6.method=disabled to prevent host IPv6 traffic bypassing an IPv4-only tunnel.")
                        color: Theme.muted
                        font.pixelSize: 12
                        wrapMode: Text.Wrap
                        Layout.fillWidth: true
                    }
                }
                ExpressiveSwitch {
                    checked: root.splitBlockIpv6
                    onToggled: {
                        root.splitBlockIpv6 = checked;
                        root.splitDirty = true;
                    }
                }
            }

            LiquidButton {
                text: qsTr("Apply split configuration")
                selected: true
                selectionColor: Theme.accent
                enabled: !root.busy && root.selectedProfileUuid.length > 0
                onClicked: {
                    const prof = root.profiles.find(p => p.uuid === root.selectedProfileUuid);
                    root.splitDirty = false;
                    ShellState.run("vpnApplySplit", {
                        uuid: root.selectedProfileUuid,
                        kind: prof ? prof.kind : "vpn",
                        config: {
                            mode: root.splitMode,
                            cidrs: root.splitCidrs,
                            domains: root.splitDomains,
                            blockIpv6: root.splitBlockIpv6
                        }
                    });
                }
            }
        }
    }

    // Card 3: Tailscale / Headscale + Optional CLIs
    SettingsCard {
        title: qsTr("Tailscale / Headscale & provider CLIs")
        description: qsTr("Control Tailscale exit nodes and LAN access, plus read-only status for optional Mullvad or OpenVPN3 CLIs.")

        RowLayout {
            Layout.fillWidth: true
            ColumnLayout {
                Layout.fillWidth: true
                spacing: 2
                LabelText { text: qsTr("Tailscale"); font.weight: Font.Medium }
                LabelText {
                    text: root.ts.installed
                        ? (root.ts.running
                            ? ((root.ts.selfName || "Running") + (root.ts.magicDns ? " · MagicDNS: " + root.ts.magicDns : ""))
                            : ("Installed (" + (root.ts.backendState || "Stopped") + ")"))
                        : qsTr("tailscale binary not found on PATH")
                    color: root.ts.running ? Theme.cyan : Theme.muted
                    font.pixelSize: 12
                    wrapMode: Text.Wrap
                    Layout.fillWidth: true
                }
            }
            LiquidButton {
                visible: !!root.ts.installed
                text: root.ts.running ? qsTr("Disconnect") : qsTr("Connect")
                selected: !!root.ts.running
                selectionColor: Theme.cyan
                onClicked: ShellState.run("vpnTailscaleToggle", {up: !root.ts.running})
            }
        }

        RowLayout {
            visible: !!root.ts.installed && !!root.ts.running
            Layout.fillWidth: true
            spacing: 8
            LabelText { text: qsTr("Exit node"); color: Theme.muted; font.pixelSize: 13 }
            LiquidComboBox {
                Layout.fillWidth: true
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
            visible: !!root.ts.installed && !!root.ts.running
            Layout.fillWidth: true
            LabelText { text: qsTr("Allow LAN access while using exit node"); Layout.fillWidth: true }
            ExpressiveSwitch {
                checked: !!root.ts.allowLan
                onToggled: ShellState.run("vpnTailscaleOptions", {
                    nodeId: root.ts.exitNodeId || "",
                    allowLan: checked,
                    acceptRoutes: !!root.ts.acceptRoutes
                })
            }
        }

        RowLayout {
            visible: !!root.ts.installed && !!root.ts.running
            Layout.fillWidth: true
            LabelText { text: qsTr("Accept advertised subnet routes"); Layout.fillWidth: true }
            ExpressiveSwitch {
                checked: !!root.ts.acceptRoutes
                onToggled: ShellState.run("vpnTailscaleOptions", {
                    nodeId: root.ts.exitNodeId || "",
                    allowLan: !!root.ts.allowLan,
                    acceptRoutes: checked
                })
            }
        }

        // Optional Mullvad & OpenVPN3 status
        RowLayout {
            Layout.fillWidth: true
            spacing: 12
            LabelText {
                Layout.fillWidth: true
                font.pixelSize: 12
                color: Theme.muted
                text: "Mullvad CLI: " + (root.opt.mullvad && root.opt.mullvad.installed
                    ? (root.opt.mullvad.state + (root.opt.mullvad.detail ? " — " + root.opt.mullvad.detail : ""))
                    : "Not installed")
                wrapMode: Text.Wrap
            }
            LabelText {
                Layout.fillWidth: true
                font.pixelSize: 12
                color: Theme.muted
                text: "OpenVPN3 CLI: " + (root.opt.openvpn3 && root.opt.openvpn3.installed
                    ? (root.opt.openvpn3.state + (root.opt.openvpn3.detail ? " — " + root.opt.openvpn3.detail : ""))
                    : "Not installed")
                wrapMode: Text.Wrap
            }
        }
    }

    // Card 4: Advanced Kernel Controls
    SettingsCard {
        title: qsTr("Advanced kernel controls (Polkit helper)")
        description: qsTr("Firewall kill switch, WireGuard peer handshake stats, and cgroup v2 per-app split tunneling.")

        // Helper status + copyable install cmd
        Rectangle {
            Layout.fillWidth: true
            implicitHeight: helperCol.implicitHeight + 16
            radius: 12
            color: root.vpn.helperInstalled ? Theme.alpha(Theme.green, 0.08) : Theme.surfaceContainerHigh
            border.width: 1
            border.color: root.vpn.helperInstalled ? Theme.alpha(Theme.green, 0.35) : Theme.border

            ColumnLayout {
                id: helperCol
                anchors.fill: parent
                anchors.margins: 8
                spacing: 6

                RowLayout {
                    Layout.fillWidth: true
                    LabelText {
                        text: root.vpn.helperInstalled
                            ? qsTr("Privileged helper installed (/usr/local/libexec/lme-shell-vpn)")
                            : qsTr("Privileged helper not installed")
                        color: root.vpn.helperInstalled ? Theme.green : Theme.yellow
                        font.weight: Font.Medium
                        Layout.fillWidth: true
                        wrapMode: Text.Wrap
                    }
                    LiquidButton {
                        text: qsTr("Read wg stats")
                        enabled: !!root.vpn.helperInstalled && !root.busy
                        onClicked: ShellState.run("vpnWgStats")
                    }
                }

                RowLayout {
                    visible: !root.vpn.helperInstalled
                    Layout.fillWidth: true
                    spacing: 8
                    ExpressiveField {
                        Layout.fillWidth: true
                        readOnly: true
                        text: root.helperInstallCmd
                        font.family: Theme.monoFamily
                        font.pixelSize: 11
                    }
                    LiquidButton {
                        text: qsTr("Copy")
                        onClicked: {
                            copyProc.command = ["wl-copy", root.helperInstallCmd];
                            copyProc.startDetached();
                        }
                    }
                }
            }
        }

        // Firewall Kill Switch
        LabelText { text: qsTr("Firewall kill switch (nftables)"); font.weight: Font.Medium }
        SegmentSwitch {
            options: [qsTr("Off"), qsTr("Allow LAN"), qsTr("Strict")]
            currentIndex: root.ksMode === "strict" ? 2 : (root.ksMode === "allow-lan" ? 1 : 0)
            onActivated: idx => { root.ksMode = idx === 2 ? "strict" : (idx === 1 ? "allow-lan" : "off"); }
        }

        RowLayout {
            Layout.fillWidth: true
            LabelText { text: qsTr("Allow Tailscale interface in kill switch"); Layout.fillWidth: true }
            ExpressiveSwitch {
                checked: root.ksAllowTailscale
                onToggled: root.ksAllowTailscale = checked
            }
        }

        LiquidButton {
            text: qsTr("Apply kill switch")
            selected: root.ksMode !== "off"
            selectionColor: Theme.yellow
            enabled: !!root.vpn.helperInstalled && !root.busy
            onClicked: ShellState.run("vpnKillSwitch", {
                mode: root.ksMode,
                allowTailscale: root.ksAllowTailscale
            })
        }

        LabelText {
            visible: Object.keys(root.vpn.wgStats || {}).length > 0
            Layout.fillWidth: true
            font.family: Theme.monoFamily
            font.pixelSize: 11
            color: Theme.cyan
            wrapMode: Text.Wrap
            text: JSON.stringify(root.vpn.wgStats || {}, null, 2)
        }

        // Per-App Launch-in-Slice
        LabelText { text: qsTr("Per-app split tunneling (systemd cgroup v2 slice)"); font.weight: Font.Medium; Layout.topMargin: 6 }
        SegmentSwitch {
            options: [qsTr("Off"), qsTr("VPN-only selected"), qsTr("Bypass selected")]
            currentIndex: {
                const m = ShellState.preferences.vpnSplitMode || "off";
                return m === "vpn-only" ? 1 : (m === "bypass" ? 2 : 0);
            }
            onActivated: idx => {
                const m = idx === 1 ? "vpn-only" : (idx === 2 ? "bypass" : "off");
                ShellState.run("setting", {key: "vpnSplitMode", value: m});
            }
        }

        ExpressiveField {
            Layout.fillWidth: true
            placeholderText: qsTr("Filter launcher apps…")
            text: root.appSearchQuery
            onTextChanged: root.appSearchQuery = text
        }

        Flickable {
            Layout.fillWidth: true
            Layout.preferredHeight: 180
            contentWidth: width
            contentHeight: appListCol.implicitHeight
            clip: true
            boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: ScrollBar {}

            ColumnLayout {
                id: appListCol
                width: parent.width - 10
                spacing: 4

                Repeater {
                    model: {
                        const all = LauncherState.apps || [];
                        const q = root.appSearchQuery.trim().toLowerCase();
                        const filtered = q ? all.filter(a => a.name.toLowerCase().indexOf(q) >= 0 || a.id.toLowerCase().indexOf(q) >= 0) : all;
                        return filtered.slice(0, 40);
                    }
                    delegate: RowLayout {
                        id: appRow
                        required property var modelData
                        Layout.fillWidth: true
                        spacing: 8
                        LabelText {
                            text: appRow.modelData.name
                            Layout.fillWidth: true
                            elide: Text.ElideRight
                            font.pixelSize: 12
                        }
                        ExpressiveSwitch {
                            checked: (ShellState.preferences.vpnSplitApps || []).indexOf(appRow.modelData.id) >= 0
                            onToggled: root.toggleSplitApp(appRow.modelData.id)
                        }
                    }
                }
            }
        }

        RowLayout {
            Layout.fillWidth: true
            spacing: 8
            LiquidButton {
                text: qsTr("Apply kernel app rules")
                enabled: !!root.vpn.helperInstalled && !root.busy && (ShellState.preferences.vpnSplitMode || "off") !== "off"
                onClicked: ShellState.run("vpnAppSplitApply", {mode: ShellState.preferences.vpnSplitMode || "bypass"})
            }
            LiquidButton {
                text: qsTr("Clear kernel app rules")
                enabled: !!root.vpn.helperInstalled && !root.busy
                onClicked: ShellState.run("vpnAppSplitClear")
            }
        }

        // Honest amber caveats box
        Rectangle {
            Layout.fillWidth: true
            implicitHeight: caveatText.implicitHeight + 16
            radius: 12
            color: Theme.alpha(Theme.yellow, 0.12)
            border.width: 1
            border.color: Theme.alpha(Theme.yellow, 0.45)

            LabelText {
                id: caveatText
                anchors.fill: parent
                anchors.margins: 8
                color: Theme.yellow
                font.pixelSize: 12
                wrapMode: Text.Wrap
                text: qsTr("Caveats: Per-app split tunneling tags newly launched apps via systemd-run --user --scope into app-lme_vpn_<mode>.slice. Already-running apps keep their original cgroup and must be restarted to take effect. Flatpak or portal-spawned apps may move into their own cgroup scopes. Kernel nftables/fwmark rules require the Polkit helper.")
            }
        }
    }
}
