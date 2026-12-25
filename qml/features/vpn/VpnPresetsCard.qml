pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Dialogs
import QtQuick.Layouts
import "../../components"
import "../../services"
import "../../services/VpnModel.js" as VpnModel
import "../../settings"
import "../../theme"

SettingsCard {
    id: root
    required property var profiles
    required property var catalog
    required property var countryPresets
    required property bool busy

    property int presetTab: 0
    property string tagCountryInput: ""

    title: qsTr("Multi-country presets")
    description: qsTr("Connect to multiple countries concurrently without hijacking host traffic (ipv4.never-default=yes). Supports BYO config folders, RiseupVPN (LEAP), and VPNGate public relays.")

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

    FolderDialog {
        id: folderDialog
        title: qsTr("Select folder with WireGuard (.conf) or OpenVPN (.ovpn) files")
        onAccepted: {
            const urlStr = String(selectedFolder || "");
            const dir = decodeURIComponent(urlStr.replace(/^file:\/\//, ""));
            if (dir) ShellState.run("vpnFolderScan", {dir: dir});
        }
    }

    SegmentSwitch {
        options: [qsTr("Saved"), qsTr("BYO folder"), qsTr("RiseupVPN"), qsTr("VPNGate")]
        currentIndex: root.presetTab
        onActivated: idx => { root.presetTab = idx; }
    }

    ColumnLayout {
        visible: root.presetTab === 0
        Layout.fillWidth: true
        spacing: 10

        LabelText {
            visible: root.countryPresets.length === 0
            text: qsTr("No country presets saved yet. Import from BYO folder, RiseupVPN, or VPNGate tabs, or tag an existing NetworkManager profile below.")
            color: Theme.muted
            font.pixelSize: Theme.labelSize
            wrapMode: Text.Wrap
            Layout.fillWidth: true
        }

        Repeater {
            model: root.countryPresets
            delegate: Rectangle {
                id: savedPreset
                required property var modelData
                readonly property var prof: VpnModel.profileForUuid(root.profiles, savedPreset.modelData.profileUuid)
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
                            font.pixelSize: Theme.cardTitleSize
                        }

                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: 2
                            LabelText {
                                text: savedPreset.modelData.label || savedPreset.modelData.countryName
                                font.weight: Theme.subtleEmphasisWeight
                                elide: Text.ElideRight
                                Layout.fillWidth: true
                            }
                            LabelText {
                                text: (savedPreset.modelData.countryCode || "??")
                                    + " · " + String(savedPreset.modelData.source || "nm").toUpperCase()
                                    + (savedPreset.isDefault ? " · Default" : "")
                                    + (savedPreset.isActive ? " · Connected" : "")
                                color: savedPreset.isActive ? Theme.cyan : Theme.muted
                                font.pixelSize: Theme.microSize
                                elide: Text.ElideRight
                                Layout.fillWidth: true
                            }
                        }

                        LabelText { text: qsTr("Pin"); color: Theme.muted; font.pixelSize: Theme.microSize }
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
            font.pixelSize: Theme.labelSize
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
                LabelText { text: VpnModel.countryFlag(fRow.modelData.countryCode); font.pixelSize: Theme.bodySize }
                LabelText {
                    text: fRow.modelData.file + (fRow.modelData.countryCode ? (" (" + fRow.modelData.countryCode + ")") : "")
                    Layout.fillWidth: true
                    elide: Text.ElideRight
                    font.pixelSize: Theme.labelSize
                }
                LabelText {
                    text: fRow.modelData.kind + (fRow.modelData.valid ? "" : " · invalid")
                    color: fRow.modelData.valid ? Theme.muted : Theme.red
                    font.pixelSize: Theme.microSize
                }
            }
        }
    }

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
                font.pixelSize: Theme.labelSize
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
                    LabelText { text: VpnModel.countryFlag(rCard.modelData.countryCode); font.pixelSize: Theme.cardTitleSize }
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 2
                        LabelText { text: rCard.modelData.city + ", " + rCard.modelData.countryName; Layout.fillWidth: true; elide: Text.ElideRight; font.weight: Theme.subtleEmphasisWeight; font.pixelSize: Theme.smallSize }
                        LabelText {
                            text: rCard.modelData.proto.toUpperCase() + " :" + rCard.modelData.port + " · " + rCard.modelData.gatewayCount + " gateway(s)"
                            color: Theme.muted
                            font.pixelSize: Theme.microSize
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
                font.pixelSize: Theme.labelSize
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
                    LabelText { text: VpnModel.countryFlag(vgCard.modelData.countryCode); font.pixelSize: Theme.cardTitleSize }
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 2
                        LabelText { text: vgCard.modelData.countryName + " (" + vgCard.modelData.countryCode + ")"; Layout.fillWidth: true; elide: Text.ElideRight; font.weight: Theme.subtleEmphasisWeight; font.pixelSize: Theme.smallSize }
                        LabelText {
                            text: vgCard.modelData.relayCount + " relay(s) · " + vgCard.modelData.bestPingMs + " ms · " + vgCard.modelData.bestSpeedMbps + " Mbps"
                            color: Theme.muted
                            font.pixelSize: Theme.microSize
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
        font.pixelSize: Theme.labelSize
        wrapMode: Text.Wrap
        Layout.fillWidth: true
    }
}
