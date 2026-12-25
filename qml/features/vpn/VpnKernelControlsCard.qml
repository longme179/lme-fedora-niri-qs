pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import Quickshell
import Quickshell.Io
import "../../components"
import "../../services"
import "../../services/VpnModel.js" as VpnModel
import "../../services/VpnPlans.js" as VpnPlans
import "../../settings"
import "../../theme"

SettingsCard {
    id: root
    required property var vpn
    required property var profiles
    required property var activeTunnels
    required property var countryPresets
    required property var appRoutes
    required property bool busy

    property string ksMode: vpn.killSwitchMode || "off"
    property bool ksAllowTailscale: vpn.allowTailscale !== false
    property bool ksDirty: false
    property string appSearchQuery: ""

    readonly property string helperInstallCmd: VpnPlans.helperInstallCommand(Quickshell.shellPath("scripts/install-vpn-helper.sh"))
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

    title: qsTr("Advanced kernel controls (Polkit helper)")
    description: qsTr("Firewall kill switch, WireGuard peer handshake stats, and cgroup v2 per-app split tunneling.")

    function syncKillSwitch() {
        ksMode = vpn.killSwitchMode || "off";
        ksAllowTailscale = vpn.allowTailscale !== false;
    }

    Component.onCompleted: syncKillSwitch()
    onVpnChanged: {
        if (!ksDirty) syncKillSwitch();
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

    Process {
        id: copyProc
        command: []
    }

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
                    font.weight: Theme.subtleEmphasisWeight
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
                    font.pixelSize: Theme.microSize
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

    LabelText { text: qsTr("Firewall kill switch (nftables)"); font.weight: Theme.subtleEmphasisWeight }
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
        font.pixelSize: Theme.microSize
        color: Theme.cyan
        wrapMode: Text.Wrap
        text: JSON.stringify(root.vpn.wgStats || {}, null, 2)
    }

    LabelText { text: qsTr("Per-app VPN Inclusive Mode & country routing (cgroup v2)"); font.weight: Theme.subtleEmphasisWeight; Layout.topMargin: 6 }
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
            LabelText { text: qsTr("Fail-closed per country slice"); font.weight: Theme.subtleEmphasisWeight; font.pixelSize: Theme.smallSize }
            LabelText {
                text: qsTr("Adds a blackhole fallback route inside each country's isolated routing table if its tunnel drops. Host traffic is never blocked.")
                color: Theme.muted
                font.pixelSize: Theme.microSize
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

    LabelText {
        visible: (root.vpn.activeSlots || []).length > 0
        Layout.fillWidth: true
        wrapMode: Text.Wrap
        font.family: Theme.monoFamily
        font.pixelSize: Theme.microSize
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
        font.pixelSize: Theme.labelSize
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
            readonly property var liveSlot: appRow.inclusiveActive && appRow.included
                ? VpnModel.activeSlotForCountry(root.vpn.activeSlots, appRow.assignedCountry)
                : null
            width: Math.max(0, appListView.width - (appScrollBar.visible ? 12 : 0))
            spacing: 8
            ListView.onReused: countryCombo.boundIndex = Qt.binding(() => root.countryIndexFor(appRow.assignedCountry))
            ColumnLayout {
                Layout.fillWidth: true
                spacing: 1
                LabelText {
                    text: appRow.modelData.name
                    Layout.fillWidth: true
                    elide: Text.ElideRight
                    font.pixelSize: Theme.labelSize
                }
                LabelText {
                    visible: appRow.inclusiveActive && appRow.included
                    text: (root.vpn.appSplitActive && appRow.liveSlot)
                        ? (qsTr("Active · ") + appRow.liveSlot.key.toUpperCase() + " (" + appRow.liveSlot.iface + ")")
                        : (qsTr("Waiting for ") + appRow.assignedCountry.toUpperCase() + qsTr(" tunnel"))
                    color: (root.vpn.appSplitActive && appRow.liveSlot) ? Theme.cyan : Theme.yellow
                    font.pixelSize: Theme.microSize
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
                boundIndex: root.countryIndexFor(appRow.assignedCountry)
                onActivated: idx => {
                    const chosen = root.countryChoices[idx];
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
            font.pixelSize: Theme.labelSize
            wrapMode: Text.Wrap
            text: qsTr("How it works & caveats: VPN Inclusive Mode routes included apps via app-lme_vpn_c_<country>.slice, redirects stub DNS (127.0.0.53) through each country tunnel to prevent ISP DNS poisoning, syncs managed launchers in ~/.local/share/applications (for fuzzel/rofi/niri), and adopts already-running user processes immediately. Host traffic and unselected apps stay untouched. Flatpak apps may move into their own portal scopes; apps using glibc nss-resolve directly bypass 127.0.0.53 unless launched with DoH.")
        }
    }
}
