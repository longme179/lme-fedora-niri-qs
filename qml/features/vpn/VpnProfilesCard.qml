pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Dialogs
import QtQuick.Layouts
import Quickshell.Io
import "../../components"
import "../../services"
import "../../services/VpnModel.js" as VpnModel
import "../../settings"
import "../../theme"

SettingsCard {
    id: root
    required property var vpn
    required property var profiles
    required property bool busy

    property string importPath: ""
    property var importPreview: null

    title: qsTr("VPN profiles & config import")
    description: qsTr("Import WireGuard (.conf) or OpenVPN (.ovpn) files into NetworkManager, manage autoconnect, and toggle bar behavior.")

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
            readonly property var pluginList: Array.isArray(root.vpn.plugins) ? root.vpn.plugins : []
            visible: pluginList.length > 0
            text: qsTr("Plugins: ") + pluginList.join(", ")
            color: Theme.muted
            font.pixelSize: Theme.labelSize
            Layout.maximumWidth: 260
            elide: Text.ElideRight
        }
    }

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
                font.weight: Theme.emphasisWeight
                font.pixelSize: Theme.smallSize
                wrapMode: Text.Wrap
                Layout.fillWidth: true
            }

            LabelText {
                visible: !!(root.importPreview && root.importPreview.valid)
                Layout.fillWidth: true
                wrapMode: Text.Wrap
                font.pixelSize: Theme.labelSize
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
            LabelText { text: qsTr("Allow multiple simultaneous VPNs"); font.weight: Theme.subtleEmphasisWeight; Layout.fillWidth: true; wrapMode: Text.Wrap }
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
        font.pixelSize: Theme.smallSize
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
                        font.weight: Theme.subtleEmphasisWeight
                        elide: Text.ElideRight
                        Layout.fillWidth: true
                    }
                    LabelText {
                        text: sProf.modelData.kind
                            + (sProf.modelData.interface ? " · " + sProf.modelData.interface : "")
                            + (sProf.modelData.active ? " · Connected" : "")
                        color: sProf.modelData.active ? Theme.green : Theme.muted
                        font.pixelSize: Theme.labelSize
                        elide: Text.ElideRight
                        Layout.fillWidth: true
                    }
                }

                LabelText { text: qsTr("Auto"); color: Theme.muted; font.pixelSize: Theme.labelSize }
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
