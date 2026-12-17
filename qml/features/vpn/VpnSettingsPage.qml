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
    readonly property var activeTunnels: vpn.activeTunnels || []
    readonly property var ts: vpn.tailscale || ({})
    readonly property var opt: vpn.optionalProviders || ({})
    readonly property var catalog: vpn.catalog || ({vpngate: [], riseup: [], folderFiles: [], folderDir: "", loading: false, error: ""})
    readonly property var countryPresets: Array.isArray(ShellState.preferences.vpnCountryPresets)
        ? ShellState.preferences.vpnCountryPresets : []
    readonly property var appRoutes: ShellState.preferences.vpnAppRoutes || ({})
    readonly property var availableApps: {
        if (ShellState.demo) {
            const snapApps = ShellState.snapshot && Array.isArray(ShellState.snapshot.apps) ? ShellState.snapshot.apps : [];
            if (snapApps.length) return snapApps;
            return [
                {id: "firefox.desktop", name: "Firefox"},
                {id: "chromium.desktop", name: "Chromium"},
                {id: "vlc.desktop", name: "VLC media player"},
                {id: "code.desktop", name: "Visual Studio Code"}
            ];
        }
        if (Array.isArray(LauncherState.apps) && LauncherState.apps.length) return LauncherState.apps;
        return LauncherState.mapApplications(DesktopEntries.applications.values);
    }
    readonly property var filteredApps: {
        const all = availableApps || [];
        const q = appSearchQuery.trim().toLowerCase();
        const filtered = q
            ? all.filter(a => String(a.name || "").toLowerCase().indexOf(q) >= 0 || String(a.id || "").toLowerCase().indexOf(q) >= 0)
            : all.slice();
        const inclusive = (ShellState.preferences.vpnSplitMode || "off") === "inclusive"
            || (ShellState.preferences.vpnSplitMode || "off") === "vpn-only";
        filtered.sort((a, b) => {
            const aOn = inclusive ? isAppIncluded(a.id) : ((ShellState.preferences.vpnSplitApps || []).indexOf(a.id) >= 0);
            const bOn = inclusive ? isAppIncluded(b.id) : ((ShellState.preferences.vpnSplitApps || []).indexOf(b.id) >= 0);
            if (aOn !== bOn) return aOn ? -1 : 1;
            return String(a.name || "").localeCompare(String(b.name || ""));
        });
        return filtered.slice(0, 60);
    }
    readonly property var desiredSlots: VpnModel.buildActiveCountrySlots(
        activeTunnels,
        countryPresets,
        ShellState.preferences.vpnDefaultCountry || ""
    )
    readonly property var countryChoices: {
        const list = [{key: "default", label: qsTr("Default VPN")}];
        const seen = {"default": true};
        for (let i = 0; i < countryPresets.length; i++) {
            const p = countryPresets[i];
            if (!p || !p.countryCode) continue;
            const k = VpnModel.normalizeSlotKey(p.countryCode);
            if (seen[k]) continue;
            seen[k] = true;
            list.push({key: k, label: VpnModel.countryFlag(p.countryCode) + " " + p.countryCode + " · " + (p.countryName || VpnModel.countryName(p.countryCode))});
        }
        for (let i = 0; i < profiles.length; i++) {
            const cc = VpnModel.inferCountryCode(profiles[i].name);
            if (!cc) continue;
            const k = VpnModel.normalizeSlotKey(cc);
            if (seen[k]) continue;
            seen[k] = true;
            list.push({key: k, label: VpnModel.countryFlag(cc) + " " + cc + " · " + VpnModel.countryName(cc)});
        }
        return list;
    }
    readonly property bool busy: !!ShellState.pendingActions.vpnImport
        || !!ShellState.pendingActions.vpnDelete
        || !!ShellState.pendingActions.vpnApplySplit
        || !!ShellState.pendingActions.vpnKillSwitch
        || !!ShellState.pendingActions.vpnAppSplitApply
        || !!ShellState.pendingActions.vpnMultiSplitApply
        || !!ShellState.pendingActions.vpnAppSplitClear
        || !!ShellState.pendingActions.vpnPresetImport
        || !!ShellState.pendingActions.vpnPresetRefresh
        || !!ShellState.pendingActions.vpnFolderImport
        || !!ShellState.pendingActions.vpnCountryConnect
        || !!ShellState.pendingActions.vpnSyncApps
        || !!ShellState.pendingActions.vpnReconcile
        || !!ShellState.pendingActions.vpnInstallHelper

    // Multi-country presets UI state
    property int presetTab: 0
    property string tagCountryInput: ""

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
    property bool presented: false
    property string ksMode: vpn.killSwitchMode || "off"
    property bool ksAllowTailscale: vpn.allowTailscale !== false
    property bool ksDirty: false
    property string appSearchQuery: ""

    readonly property string helperInstallCmd: VpnPlans.helperInstallCommand(Quickshell.shellPath("scripts/install-vpn-helper.sh"))

    function syncKillSwitch() {
        ksMode = vpn.killSwitchMode || "off";
        ksAllowTailscale = vpn.allowTailscale !== false;
    }

    onPresentedChanged: {
        if (presented && !ShellState.demo) ShellState.run("vpnRefresh");
    }

    Component.onCompleted: {
        if (presented && !ShellState.demo) ShellState.run("vpnRefresh");
        syncSelectedProfile();
        syncKillSwitch();
    }

    onVpnChanged: {
        if (!ksDirty) syncKillSwitch();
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

    function isAppIncluded(appId) {
        const entry = appRoutes[appId];
        if (entry && entry.enabled !== undefined) return !!entry.enabled;
        const legacy = ShellState.preferences.vpnSplitApps || [];
        return legacy.indexOf(appId) >= 0;
    }

    function appRouteCountry(appId) {
        const entry = appRoutes[appId];
        return entry && entry.country ? VpnModel.normalizeSlotKey(entry.country) : "default";
    }

    function countryIndexFor(countryKey) {
        const key = VpnModel.normalizeSlotKey(countryKey || "default");
        for (let i = 0; i < countryChoices.length; i++) {
            if (countryChoices[i].key === key) return i;
        }
        return 0;
    }

    function setAppRoute(appId, enabled, country) {
        const next = Object.assign({}, appRoutes);
        next[appId] = {
            enabled: !!enabled,
            country: VpnModel.normalizeSlotKey(country || "default")
        };
        ShellState.run("setting", {key: "vpnAppRoutes", value: next});
    }

    function removePreset(presetId) {
        const next = countryPresets.filter(p => p && p.id !== presetId);
        ShellState.run("setting", {key: "vpnCountryPresets", value: next});
    }

    function togglePresetPinned(presetId, pinned) {
        const next = countryPresets.map(p => p && p.id === presetId ? Object.assign({}, p, {pinned: !!pinned}) : p);
        ShellState.run("setting", {key: "vpnCountryPresets", value: next});
    }

    function tagProfileAsPreset(prof, ccRaw) {
        const cc = String(ccRaw || "").trim().toUpperCase();
        if (!prof || !prof.uuid || !/^[A-Z]{2}$/.test(cc)) return;
        const entry = {
            id: "nm-" + cc.toLowerCase() + "-" + prof.uuid.slice(0, 8),
            countryCode: cc,
            countryName: VpnModel.countryName(cc),
            label: VpnModel.countryName(cc) + " · " + prof.name,
            source: "nm",
            profileUuid: prof.uuid,
            pinned: true
        };
        const next = countryPresets.filter(p => p && p.profileUuid !== prof.uuid && p.id !== entry.id);
        next.push(entry);
        ShellState.run("setting", {key: "vpnCountryPresets", value: next});
    }

    function profileForUuid(uuid) {
        if (!uuid) return null;
        return profiles.find(p => p && p.uuid === uuid) || null;
    }

    function activeSlotForCountry(countryKey) {
        const key = VpnModel.normalizeSlotKey(countryKey || "default");
        const slots = Array.isArray(vpn.activeSlots) ? vpn.activeSlots : [];
        return slots.find(s => s && s.key === key) || null;
    }

    FolderDialog {
        id: folderDialog
        title: qsTr("Select folder with WireGuard (.conf) or OpenVPN (.ovpn) files")
        onAccepted: {
            const urlStr = String(selectedFolder || "");
            const dir = decodeURIComponent(urlStr.replace(/^file:\/\//, ""));
            if (dir) ShellState.run("vpnFolderScan", {dir: dir});
        }
    }

    FileDialog {
        id: importDialog
        title: qsTr("Select WireGuard (.conf) or OpenVPN (.ovpn) config")
        nameFilters: [qsTr("VPN configs (*.conf *.ovpn)"), qsTr("WireGuard (*.conf)"), qsTr("OpenVPN (*.ovpn)")]
        onAccepted: {
            const urlStr = String(selectedFile || "");
            const path = decodeURIComponent(urlStr.replace(/^file:\/\//, ""));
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
                Layout.maximumWidth: 260
                elide: Text.ElideRight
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
                onToggled: {
                    const requested = checked;
                    checked = Qt.binding(() => ShellState.preferences.vpnAllowMultiple === true);
                    ShellState.run("setting", {key: "vpnAllowMultiple", value: requested});
                }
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
                            elide: Text.ElideRight
                            Layout.fillWidth: true
                        }
                    }

                    LabelText { text: qsTr("Auto"); color: Theme.muted; font.pixelSize: 12 }
                    ExpressiveSwitch {
                        checked: !!sProf.modelData.autoconnect
                        enabled: !root.busy
                        onToggled: {
                            const requested = checked;
                            checked = Qt.binding(() => !!sProf.modelData.autoconnect);
                            ShellState.run("vpnSetAutoconnect", {uuid: sProf.modelData.uuid, enabled: requested});
                        }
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

    // Card 2: Multi-Country Presets (BYO Folder + RiseupVPN + VPNGate)
    SettingsCard {
        title: qsTr("Multi-country presets")
        description: qsTr("Connect to multiple countries concurrently without hijacking host traffic (ipv4.never-default=yes). Supports BYO config folders, RiseupVPN (LEAP), and VPNGate public relays.")

        SegmentSwitch {
            options: [qsTr("Saved"), qsTr("BYO folder"), qsTr("RiseupVPN"), qsTr("VPNGate")]
            currentIndex: root.presetTab
            onActivated: idx => { root.presetTab = idx; }
        }

        // Tab 0: Saved country presets + quick tag existing NM profile
        ColumnLayout {
            visible: root.presetTab === 0
            Layout.fillWidth: true
            spacing: 10

            LabelText {
                visible: root.countryPresets.length === 0
                text: qsTr("No country presets saved yet. Import from BYO folder, RiseupVPN, or VPNGate tabs, or tag an existing NetworkManager profile below.")
                color: Theme.muted
                font.pixelSize: 12
                wrapMode: Text.Wrap
                Layout.fillWidth: true
            }

            Repeater {
                model: root.countryPresets
                delegate: Rectangle {
                    id: savedPreset
                    required property var modelData
                    readonly property var prof: root.profileForUuid(savedPreset.modelData.profileUuid)
                    readonly property bool isActive: !!(prof && prof.active)
                    readonly property bool isDefault: VpnModel.normalizeSlotKey(ShellState.preferences.vpnDefaultCountry || "") === VpnModel.normalizeSlotKey(savedPreset.modelData.countryCode)
                    Layout.fillWidth: true
                    implicitHeight: spRow.implicitHeight + 16
                    radius: 12
                    color: savedPreset.isActive ? Theme.alpha(Theme.cyan, 0.10) : Theme.surfaceContainerHigh
                    border.width: 1
                    border.color: savedPreset.isActive ? Theme.alpha(Theme.cyan, 0.45) : Theme.border

                    ColumnLayout {
                        id: spRow
                        anchors.fill: parent
                        anchors.margins: 8
                        spacing: 8

                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 8

                            LabelText {
                                text: VpnModel.countryFlag(savedPreset.modelData.countryCode)
                                font.pixelSize: 18
                            }

                            ColumnLayout {
                                Layout.fillWidth: true
                                spacing: 2
                                LabelText {
                                    text: savedPreset.modelData.label || savedPreset.modelData.countryName
                                    font.weight: Font.Medium
                                    elide: Text.ElideRight
                                    Layout.fillWidth: true
                                }
                                LabelText {
                                    text: (savedPreset.modelData.countryCode || "??")
                                        + " · " + String(savedPreset.modelData.source || "nm").toUpperCase()
                                        + (savedPreset.isDefault ? " · Default" : "")
                                        + (savedPreset.isActive ? " · Connected" : "")
                                    color: savedPreset.isActive ? Theme.cyan : Theme.muted
                                    font.pixelSize: 11
                                    elide: Text.ElideRight
                                    Layout.fillWidth: true
                                }
                            }

                            LabelText { text: qsTr("Pin"); color: Theme.muted; font.pixelSize: 11 }
                            ExpressiveSwitch {
                                checked: savedPreset.modelData.pinned !== false
                                onToggled: {
                                    const requested = checked;
                                    checked = Qt.binding(() => savedPreset.modelData.pinned !== false);
                                    root.togglePresetPinned(savedPreset.modelData.id, requested);
                                }
                            }
                        }

                        Flow {
                            Layout.fillWidth: true
                            spacing: 6

                            LiquidButton {
                                text: savedPreset.isDefault ? qsTr("Default") : qsTr("Set default")
                                selected: savedPreset.isDefault
                                selectionColor: Theme.accent
                                enabled: !!savedPreset.modelData.countryCode
                                onClicked: ShellState.run("setting", {
                                    key: "vpnDefaultCountry",
                                    value: VpnModel.normalizeSlotKey(savedPreset.modelData.countryCode)
                                })
                            }

                            LiquidButton {
                                text: savedPreset.isActive ? qsTr("Disconnect") : qsTr("Connect")
                                selected: savedPreset.isActive
                                selectionColor: Theme.green
                                enabled: !root.busy && !!savedPreset.modelData.profileUuid
                                onClicked: {
                                    if (savedPreset.isActive && savedPreset.prof) {
                                        ShellState.run("vpnDisconnect", {uuid: savedPreset.prof.uuid, activePath: savedPreset.prof.activePath});
                                    } else {
                                        ShellState.run("vpnCountryConnect", {
                                            uuid: savedPreset.modelData.profileUuid,
                                            countryCode: savedPreset.modelData.countryCode
                                        });
                                    }
                                }
                            }

                            LiquidButton {
                                visible: savedPreset.modelData.source === "vpngate"
                                text: qsTr("Refresh")
                                enabled: !root.busy && !!savedPreset.modelData.countryCode
                                onClicked: ShellState.run("vpnPresetRefresh", {
                                    provider: "vpngate",
                                    country: savedPreset.modelData.countryCode,
                                    oldUuid: savedPreset.modelData.profileUuid,
                                    id: savedPreset.modelData.id,
                                    pinned: savedPreset.modelData.pinned !== false
                                })
                            }

                            LiquidButton {
                                text: qsTr("Remove")
                                onClicked: root.removePreset(savedPreset.modelData.id)
                            }
                        }
                    }
                }
            }

            // Quick-tag existing NM profile with an ISO2 country code
            RowLayout {
                visible: root.profiles.length > 0
                Layout.fillWidth: true
                spacing: 8
                LiquidComboBox {
                    id: tagProfCombo
                    Layout.fillWidth: true
                    model: root.profiles.map(p => p.name)
                }
                ExpressiveField {
                    id: tagCcField
                    Layout.preferredWidth: 92
                    placeholderText: qsTr("ISO2 (JP)")
                    text: root.tagCountryInput
                    onTextChanged: root.tagCountryInput = text
                }
                LiquidButton {
                    text: qsTr("Tag country")
                    enabled: /^[A-Za-z]{2}$/.test(root.tagCountryInput.trim()) && tagProfCombo.currentIndex >= 0
                    onClicked: {
                        const prof = root.profiles[tagProfCombo.currentIndex];
                        if (prof) {
                            root.tagProfileAsPreset(prof, root.tagCountryInput);
                            root.tagCountryInput = "";
                        }
                    }
                }
            }
        }

        // Tab 1: BYO Country Pack (bulk folder import)
        ColumnLayout {
            visible: root.presetTab === 1
            Layout.fillWidth: true
            spacing: 10

            RowLayout {
                Layout.fillWidth: true
                spacing: 8
                LiquidButton {
                    text: qsTr("Choose config folder…")
                    enabled: !root.busy
                    onClicked: folderDialog.open()
                }
                LiquidButton {
                    text: qsTr("Import all valid (host-safe)")
                    selected: true
                    selectionColor: Theme.green
                    enabled: !root.busy && (root.catalog.folderFiles || []).length > 0 && !!root.catalog.folderDir
                    onClicked: ShellState.run("vpnFolderImport", {dir: root.catalog.folderDir})
                }
                Item { Layout.fillWidth: true }
            }

            LabelText {
                visible: !!(root.catalog.folderDir && root.catalog.folderDir.length)
                text: qsTr("Folder: ") + (root.catalog.folderDir || "") + " (" + (root.catalog.folderFiles || []).length + qsTr(" files)")
                color: Theme.muted
                font.pixelSize: 12
                elide: Text.ElideMiddle
                Layout.fillWidth: true
            }

            Repeater {
                model: (root.catalog.folderFiles || []).slice(0, 20)
                delegate: RowLayout {
                    id: fRow
                    required property var modelData
                    Layout.fillWidth: true
                    spacing: 8
                    LabelText { text: VpnModel.countryFlag(fRow.modelData.countryCode); font.pixelSize: 15 }
                    LabelText {
                        text: fRow.modelData.file + (fRow.modelData.countryCode ? (" (" + fRow.modelData.countryCode + ")") : "")
                        Layout.fillWidth: true
                        elide: Text.ElideRight
                        font.pixelSize: 12
                    }
                    LabelText {
                        text: fRow.modelData.kind + (fRow.modelData.valid ? "" : " · invalid")
                        color: fRow.modelData.valid ? Theme.muted : Theme.red
                        font.pixelSize: 11
                    }
                }
            }
        }

        // Tab 2: RiseupVPN (LEAP — free, non-profit, zero-account)
        ColumnLayout {
            visible: root.presetTab === 2
            Layout.fillWidth: true
            spacing: 10

            Rectangle {
                Layout.fillWidth: true
                implicitHeight: riseInfo.implicitHeight + 14
                radius: 10
                color: Theme.alpha(Theme.cyan, 0.10)
                border.width: 1
                border.color: Theme.alpha(Theme.cyan, 0.35)
                LabelText {
                    id: riseInfo
                    anchors.fill: parent
                    anchors.margins: 7
                    color: Theme.text
                    font.pixelSize: 12
                    wrapMode: Text.Wrap
                    text: qsTr("RiseupVPN (LEAP): Free non-profit OpenVPN gateways with anonymous ephemeral certificates (AES-256-GCM, SHA512). Imported with ipv4.never-default=yes so host traffic is never hijacked.")
                }
            }

            LiquidButton {
                text: root.catalog.loading ? qsTr("Fetching Riseup gateways…") : qsTr("Fetch Riseup gateways")
                enabled: !root.catalog.loading && !root.busy
                onClicked: ShellState.run("vpnPresetsFetch", {provider: "riseup"})
            }

            Repeater {
                model: root.catalog.riseup || []
                delegate: Rectangle {
                    id: rCard
                    required property var modelData
                    Layout.fillWidth: true
                    implicitHeight: rRow.implicitHeight + 14
                    radius: 10
                    color: Theme.surfaceContainerHigh
                    border.width: 1
                    border.color: Theme.border
                    RowLayout {
                        id: rRow
                        anchors.fill: parent
                        anchors.margins: 7
                        spacing: 8
                        LabelText { text: VpnModel.countryFlag(rCard.modelData.countryCode); font.pixelSize: 18 }
                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: 2
                            LabelText { text: rCard.modelData.city + ", " + rCard.modelData.countryName; Layout.fillWidth: true; elide: Text.ElideRight; font.weight: Font.Medium; font.pixelSize: 13 }
                            LabelText {
                                text: rCard.modelData.proto.toUpperCase() + " :" + rCard.modelData.port + " · " + rCard.modelData.gatewayCount + " gateway(s)"
                                color: Theme.muted
                                font.pixelSize: 11
                                Layout.fillWidth: true
                                elide: Text.ElideRight
                            }
                        }
                        LiquidButton {
                            text: qsTr("Add preset")
                            selected: true
                            selectionColor: Theme.cyan
                            enabled: !root.busy
                            onClicked: ShellState.run("vpnPresetImport", {
                                provider: "riseup",
                                country: rCard.modelData.countryCode,
                                location: rCard.modelData.location
                            })
                        }
                    }
                }
            }
        }

        // Tab 3: VPNGate (Public academic relays — free, zero-account, amber privacy warning)
        ColumnLayout {
            visible: root.presetTab === 3
            Layout.fillWidth: true
            spacing: 10

            Rectangle {
                Layout.fillWidth: true
                implicitHeight: vgWarn.implicitHeight + 14
                radius: 10
                color: Theme.alpha(Theme.yellow, 0.14)
                border.width: 1
                border.color: Theme.alpha(Theme.yellow, 0.45)
                LabelText {
                    id: vgWarn
                    anchors.fill: parent
                    anchors.margins: 7
                    color: Theme.yellow
                    font.pixelSize: 12
                    wrapMode: Text.Wrap
                    text: qsTr("Privacy notice: VPNGate relays are volunteer academic servers (University of Tsukuba) that may log connection metadata and use legacy ciphers. Use only for non-sensitive / geo-access traffic — not banking or credentials. Imported configs are strictly sanitized (scripts stripped, route-nopull enforced).")
                }
            }

            LiquidButton {
                text: root.catalog.loading ? qsTr("Fetching VPNGate countries…") : qsTr("Fetch live countries")
                enabled: !root.catalog.loading && !root.busy
                onClicked: ShellState.run("vpnPresetsFetch", {provider: "vpngate", limit: 40})
            }

            Repeater {
                model: (root.catalog.vpngate || []).slice(0, 24)
                delegate: Rectangle {
                    id: vgCard
                    required property var modelData
                    Layout.fillWidth: true
                    implicitHeight: vgRow.implicitHeight + 14
                    radius: 10
                    color: Theme.surfaceContainerHigh
                    border.width: 1
                    border.color: Theme.border
                    RowLayout {
                        id: vgRow
                        anchors.fill: parent
                        anchors.margins: 7
                        spacing: 8
                        LabelText { text: VpnModel.countryFlag(vgCard.modelData.countryCode); font.pixelSize: 18 }
                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: 2
                            LabelText { text: vgCard.modelData.countryName + " (" + vgCard.modelData.countryCode + ")"; Layout.fillWidth: true; elide: Text.ElideRight; font.weight: Font.Medium; font.pixelSize: 13 }
                            LabelText {
                                text: vgCard.modelData.relayCount + " relay(s) · " + vgCard.modelData.bestPingMs + " ms · " + vgCard.modelData.bestSpeedMbps + " Mbps"
                                color: Theme.muted
                                font.pixelSize: 11
                                Layout.fillWidth: true
                                elide: Text.ElideRight
                            }
                        }
                        LiquidButton {
                            text: qsTr("Add country")
                            selected: true
                            selectionColor: Theme.green
                            enabled: !root.busy
                            onClicked: ShellState.run("vpnPresetImport", {
                                provider: "vpngate",
                                country: vgCard.modelData.countryCode,
                                host: vgCard.modelData.bestHost
                            })
                        }
                    }
                }
            }
        }

        LabelText {
            visible: !!(root.catalog.error && root.catalog.error.length)
            text: root.catalog.error || ""
            color: Theme.red
            font.pixelSize: 12
            wrapMode: Text.Wrap
            Layout.fillWidth: true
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
                        currentIndex = Qt.binding(() => Math.max(0, root.profiles.findIndex(p => p.uuid === root.selectedProfileUuid)));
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
                wrapMode: Text.Wrap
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
                        const requested = checked;
                        checked = Qt.binding(() => root.splitBlockIpv6);
                        root.splitBlockIpv6 = requested;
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
            visible: !!root.ts.installed && !!root.ts.running
            Layout.fillWidth: true
            LabelText { text: qsTr("Allow LAN access while using exit node"); Layout.fillWidth: true }
            ExpressiveSwitch {
                checked: !!root.ts.allowLan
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

        RowLayout {
            visible: !!root.ts.installed && !!root.ts.running
            Layout.fillWidth: true
            LabelText { text: qsTr("Accept advertised subnet routes"); Layout.fillWidth: true }
            ExpressiveSwitch {
                checked: !!root.ts.acceptRoutes
                onToggled: {
                    const requested = checked;
                    checked = Qt.binding(() => !!root.ts.acceptRoutes);
                    ShellState.run("vpnTailscaleOptions", {
                        nodeId: root.ts.exitNodeId || "",
                        allowLan: !!root.ts.allowLan,
                        acceptRoutes: requested
                    });
                }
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

        // Helper status + copyable install/update cmd
        Rectangle {
            Layout.fillWidth: true
            implicitHeight: helperCol.implicitHeight + 16
            radius: 12
            color: (root.vpn.helperInstalled && !root.vpn.helperOutdated) ? Theme.alpha(Theme.green, 0.08) : Theme.alpha(Theme.yellow, 0.12)
            border.width: 1
            border.color: (root.vpn.helperInstalled && !root.vpn.helperOutdated) ? Theme.alpha(Theme.green, 0.35) : Theme.alpha(Theme.yellow, 0.45)

            ColumnLayout {
                id: helperCol
                anchors.fill: parent
                anchors.margins: 8
                spacing: 6

                RowLayout {
                    Layout.fillWidth: true
                    LabelText {
                        text: root.vpn.helperOutdated
                            ? (qsTr("Privileged helper outdated (v") + (root.vpn.helperVersion || 0) + " → v" + (root.vpn.expectedHelperVersion || 5) + qsTr(") — update for automatic self-healing sync"))
                            : (root.vpn.helperInstalled
                                ? (qsTr("Privileged helper installed (v") + (root.vpn.helperVersion || 5) + ", auto-sync enabled)")
                                : qsTr("Privileged helper not installed"))
                        color: (root.vpn.helperInstalled && !root.vpn.helperOutdated) ? Theme.green : Theme.yellow
                        font.weight: Font.Medium
                        Layout.fillWidth: true
                        wrapMode: Text.Wrap
                    }
                    LiquidButton {
                        visible: !root.vpn.helperInstalled || !!root.vpn.helperOutdated
                        text: root.vpn.helperInstalled ? qsTr("Update helper") : qsTr("Install helper")
                        selected: true
                        selectionColor: Theme.yellow
                        enabled: !root.busy
                        onClicked: ShellState.run("vpnInstallHelper")
                    }
                    LiquidButton {
                        text: qsTr("Read wg stats")
                        enabled: !!root.vpn.helperInstalled && !root.busy
                        onClicked: ShellState.run("vpnWgStats")
                    }
                }

                RowLayout {
                    visible: !root.vpn.helperInstalled || !!root.vpn.helperOutdated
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
            onActivated: idx => {
                root.ksMode = idx === 2 ? "strict" : (idx === 1 ? "allow-lan" : "off");
                root.ksDirty = true;
            }
        }

        RowLayout {
            Layout.fillWidth: true
            LabelText { text: qsTr("Allow Tailscale interface in kill switch"); Layout.fillWidth: true }
            ExpressiveSwitch {
                checked: root.ksAllowTailscale
                onToggled: {
                    const requested = checked;
                    checked = Qt.binding(() => root.ksAllowTailscale);
                    root.ksAllowTailscale = requested;
                    root.ksDirty = true;
                }
            }
        }

        LiquidButton {
            text: qsTr("Apply kill switch")
            selected: root.ksMode !== "off"
            selectionColor: Theme.yellow
            enabled: !!root.vpn.helperInstalled && !root.busy
            onClicked: {
                root.ksDirty = false;
                ShellState.run("vpnKillSwitch", {
                    mode: root.ksMode,
                    allowTailscale: root.ksAllowTailscale
                });
            }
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

        // Per-App VPN Inclusive Mode & Multi-Country Routing
        LabelText { text: qsTr("Per-app VPN Inclusive Mode & country routing (cgroup v2)"); font.weight: Font.Medium; Layout.topMargin: 6 }
        SegmentSwitch {
            options: [qsTr("Off"), qsTr("VPN Inclusive"), qsTr("Bypass selected")]
            currentIndex: {
                const m = ShellState.preferences.vpnSplitMode || "off";
                return (m === "inclusive" || m === "vpn-only") ? 1 : (m === "bypass" ? 2 : 0);
            }
            onActivated: idx => {
                const m = idx === 1 ? "inclusive" : (idx === 2 ? "bypass" : "off");
                ShellState.run("setting", {key: "vpnSplitMode", value: m});
            }
        }

        RowLayout {
            visible: (ShellState.preferences.vpnSplitMode || "off") === "inclusive" || (ShellState.preferences.vpnSplitMode || "off") === "vpn-only"
            Layout.fillWidth: true
            ColumnLayout {
                Layout.fillWidth: true
                spacing: 2
                LabelText { text: qsTr("Fail-closed per country slice"); font.weight: Font.Medium; font.pixelSize: 13 }
                LabelText {
                    text: qsTr("Adds a blackhole fallback route inside each country's isolated routing table if its tunnel drops. Host traffic is never blocked.")
                    color: Theme.muted
                    font.pixelSize: 11
                    wrapMode: Text.Wrap
                    Layout.fillWidth: true
                }
            }
            ExpressiveSwitch {
                checked: ShellState.preferences.vpnSplitFailClosed === true
                onToggled: {
                    const requested = checked;
                    checked = Qt.binding(() => ShellState.preferences.vpnSplitFailClosed === true);
                    ShellState.run("setting", {key: "vpnSplitFailClosed", value: requested});
                }
            }
        }

        // Active kernel country slots summary
        LabelText {
            visible: (root.vpn.activeSlots || []).length > 0
            Layout.fillWidth: true
            wrapMode: Text.Wrap
            font.family: Theme.monoFamily
            font.pixelSize: 11
            color: Theme.cyan
            text: qsTr("Active kernel country slices: ") + (root.vpn.activeSlots || []).map(s => s.key + " → " + s.iface).join(", ")
        }

        ExpressiveField {
            Layout.fillWidth: true
            placeholderText: qsTr("Filter launcher apps…")
            text: root.appSearchQuery
            onTextChanged: root.appSearchQuery = text
        }

        LabelText {
            visible: root.filteredApps.length === 0
            text: qsTr("No matching applications found.")
            color: Theme.muted
            font.pixelSize: 12
            Layout.fillWidth: true
        }

        ListView {
            id: appListView
            visible: root.filteredApps.length > 0
            Layout.fillWidth: true
            Layout.preferredHeight: Math.min(260, Math.max(48, contentHeight + 8))
            clip: true
            spacing: 6
            reuseItems: true
            cacheBuffer: 180
            boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: ScrollBar { id: appScrollBar }
            model: root.filteredApps
            delegate: RowLayout {
                id: appRow
                required property var modelData
                readonly property bool inclusiveActive: (ShellState.preferences.vpnSplitMode || "off") === "inclusive"
                    || (ShellState.preferences.vpnSplitMode || "off") === "vpn-only"
                readonly property bool included: appRow.inclusiveActive
                    ? root.isAppIncluded(appRow.modelData.id)
                    : ((ShellState.preferences.vpnSplitApps || []).indexOf(appRow.modelData.id) >= 0)
                readonly property string assignedCountry: root.appRouteCountry(appRow.modelData.id)
                readonly property var liveSlot: appRow.inclusiveActive && appRow.included ? root.activeSlotForCountry(appRow.assignedCountry) : null
                width: Math.max(0, appListView.width - (appScrollBar.visible ? 12 : 0))
                spacing: 8
                ListView.onReused: countryCombo.currentIndex = Qt.binding(() => root.countryIndexFor(appRow.assignedCountry))
                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 1
                    LabelText {
                        text: appRow.modelData.name
                        Layout.fillWidth: true
                        elide: Text.ElideRight
                        font.pixelSize: 12
                    }
                    LabelText {
                        visible: appRow.inclusiveActive && appRow.included
                        text: (root.vpn.appSplitActive && appRow.liveSlot)
                            ? (qsTr("Active · ") + appRow.liveSlot.key.toUpperCase() + " (" + appRow.liveSlot.iface + ")")
                            : (qsTr("Waiting for ") + appRow.assignedCountry.toUpperCase() + qsTr(" tunnel"))
                        color: (root.vpn.appSplitActive && appRow.liveSlot) ? Theme.cyan : Theme.yellow
                        font.pixelSize: 10
                        Layout.fillWidth: true
                        elide: Text.ElideRight
                    }
                }
                LiquidComboBox {
                    id: countryCombo
                    visible: appRow.inclusiveActive
                    enabled: appRow.included
                    Layout.preferredWidth: 168
                    model: root.countryChoices.map(c => c.label)
                    currentIndex: root.countryIndexFor(appRow.assignedCountry)
                    onActivated: idx => {
                        const chosen = root.countryChoices[idx];
                        currentIndex = Qt.binding(() => root.countryIndexFor(appRow.assignedCountry));
                        if (chosen) root.setAppRoute(appRow.modelData.id, true, chosen.key);
                    }
                }
                ExpressiveSwitch {
                    checked: appRow.included
                    onToggled: {
                        const next = checked;
                        checked = Qt.binding(() => appRow.included);
                        if (appRow.inclusiveActive) {
                            root.setAppRoute(appRow.modelData.id, next, appRow.assignedCountry);
                        } else {
                            root.toggleSplitApp(appRow.modelData.id);
                        }
                    }
                }
            }
        }

        Flow {
            Layout.fillWidth: true
            spacing: 8
            LiquidButton {
                readonly property bool isInclusive: (ShellState.preferences.vpnSplitMode || "off") === "inclusive"
                    || (ShellState.preferences.vpnSplitMode || "off") === "vpn-only"
                text: isInclusive
                    ? (qsTr("Apply multi-country rules (") + root.desiredSlots.length + qsTr(" slots)"))
                    : qsTr("Apply bypass kernel rules")
                selected: isInclusive && root.desiredSlots.length > 0
                selectionColor: Theme.cyan
                enabled: !!root.vpn.helperInstalled && !root.vpn.helperOutdated && !root.busy
                    && (ShellState.preferences.vpnSplitMode || "off") !== "off"
                    && (!isInclusive || root.desiredSlots.length > 0)
                onClicked: {
                    if (isInclusive) {
                        ShellState.run("vpnMultiSplitApply", {
                            slots: root.desiredSlots,
                            failClosed: ShellState.preferences.vpnSplitFailClosed === true
                        });
                    } else {
                        ShellState.run("vpnAppSplitApply", {mode: "bypass"});
                    }
                }
            }
            LiquidButton {
                text: qsTr("Sync running apps & launchers")
                enabled: !root.busy
                onClicked: ShellState.run("vpnSyncApps")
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
                text: qsTr("How it works & caveats: VPN Inclusive Mode routes included apps via app-lme_vpn_c_<country>.slice, redirects stub DNS (127.0.0.53) through each country tunnel to prevent ISP DNS poisoning, syncs managed launchers in ~/.local/share/applications (for fuzzel/rofi/niri), and adopts already-running user processes immediately. Host traffic and unselected apps stay untouched. Flatpak apps may move into their own portal scopes; apps using glibc nss-resolve directly bypass 127.0.0.53 unless launched with DoH.")
            }
        }
    }
}
