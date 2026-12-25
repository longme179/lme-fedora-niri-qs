pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Layouts
import "../../components"
import "../../services"
import "../../services/VpnModel.js" as VpnModel
import "../../settings"
import "../../theme"

SettingsCard {
    id: root
    required property var profiles
    required property bool busy

    property string selectedProfileUuid: ""
    property string splitMode: "full"
    property var splitCidrs: []
    property var splitDomains: []
    property bool splitBlockIpv6: true
    property bool splitDirty: false
    property string splitValidationError: ""

    title: qsTr("Split tunneling (NetworkManager)")
    description: qsTr("Configure Full Strict tunneling or Split Network/DNS routing per profile without root privileges.")

    Component.onCompleted: syncSelectedProfile()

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

    LabelText {
        visible: root.profiles.length === 0
        text: qsTr("Import or create a NetworkManager VPN profile above to configure split tunneling.")
        color: Theme.muted
        font.pixelSize: Theme.smallSize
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
            LabelText { text: qsTr("Profile"); font.weight: Theme.subtleEmphasisWeight }
            LiquidComboBox {
                Layout.fillWidth: true
                model: root.profiles.map(p => p.name)
                boundIndex: Math.max(0, root.profiles.findIndex(p => p.uuid === root.selectedProfileUuid))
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

        ColumnLayout {
            visible: root.splitMode === "split"
            Layout.fillWidth: true
            spacing: 8

            LabelText { text: qsTr("Routed IPv4 CIDRs (ipv4.routes)"); font.weight: Theme.subtleEmphasisWeight; font.pixelSize: Theme.smallSize }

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

            LabelText { text: qsTr("Split DNS domains (~domain)"); font.weight: Theme.subtleEmphasisWeight; font.pixelSize: Theme.smallSize; Layout.topMargin: 4 }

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
            font.pixelSize: Theme.labelSize
            Layout.fillWidth: true
            wrapMode: Text.Wrap
        }

        RowLayout {
            Layout.fillWidth: true
            ColumnLayout {
                Layout.fillWidth: true
                spacing: 2
                LabelText { text: qsTr("Block IPv6 on profile (leak protection)"); font.weight: Theme.subtleEmphasisWeight }
                LabelText {
                    text: qsTr("Sets ipv6.method=disabled to prevent host IPv6 traffic bypassing an IPv4-only tunnel.")
                    color: Theme.muted
                    font.pixelSize: Theme.labelSize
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
                const prof = VpnModel.profileForUuid(root.profiles, root.selectedProfileUuid);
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
