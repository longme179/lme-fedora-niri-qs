pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Layouts
import "../../components"
import "../../services"
import "../../settings"
import "../../theme"

SettingsCard {
    id: root
    required property var ts
    required property var opt

    title: qsTr("Tailscale / Headscale & provider CLIs")
    description: qsTr("Control Tailscale exit nodes and LAN access, plus read-only status for optional Mullvad or OpenVPN3 CLIs.")

    RowLayout {
        Layout.fillWidth: true
        ColumnLayout {
            Layout.fillWidth: true
            spacing: 2
            LabelText { text: qsTr("Tailscale"); font.weight: Theme.subtleEmphasisWeight }
            LabelText {
                text: root.ts.installed
                    ? (root.ts.running
                        ? ((root.ts.selfName || "Running") + (root.ts.magicDns ? " · MagicDNS: " + root.ts.magicDns : ""))
                        : ("Installed (" + (root.ts.backendState || "Stopped") + ")"))
                    : qsTr("tailscale binary not found on PATH")
                color: root.ts.running ? Theme.cyan : Theme.muted
                font.pixelSize: Theme.labelSize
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
        LabelText { text: qsTr("Exit node"); color: Theme.muted; font.pixelSize: Theme.smallSize }
        LiquidComboBox {
            Layout.fillWidth: true
            readonly property var nodes: [{id: "", name: qsTr("None (direct)")}].concat(root.ts.exitNodes || [])
            model: nodes.map(n => n.name)
            boundIndex: {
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

    RowLayout {
        Layout.fillWidth: true
        spacing: 12
        LabelText {
            Layout.fillWidth: true
            font.pixelSize: Theme.labelSize
            color: Theme.muted
            text: "Mullvad CLI: " + (root.opt.mullvad && root.opt.mullvad.installed
                ? (root.opt.mullvad.state + (root.opt.mullvad.detail ? " — " + root.opt.mullvad.detail : ""))
                : "Not installed")
            wrapMode: Text.Wrap
        }
        LabelText {
            Layout.fillWidth: true
            font.pixelSize: Theme.labelSize
            color: Theme.muted
            text: "OpenVPN3 CLI: " + (root.opt.openvpn3 && root.opt.openvpn3.installed
                ? (root.opt.openvpn3.state + (root.opt.openvpn3.detail ? " — " + root.opt.openvpn3.detail : ""))
                : "Not installed")
            wrapMode: Text.Wrap
        }
    }
}
