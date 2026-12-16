// Role: VpnBarButton.qml (vpn layer) — compact bar pill for VPN status and quick toggle.
import QtQuick
import QtQuick.Layouts
import "../../components"
import "../../services"
import "../../theme"

LiquidButton {
    id: root
    objectName: "barAction-vpn"
    property var screenInfo: null

    readonly property var vpn: ShellState.vpn || ({})
    readonly property int activeCount: vpn.activeCount || 0
    readonly property bool tsRunning: !!(vpn.tailscale && vpn.tailscale.running)
    readonly property bool hasLeak: (vpn.activeTunnels || []).some(t => !!t.ipv6Leak)
    readonly property bool isConnected: activeCount > 0 || tsRunning
    readonly property var activeNames: vpn.activeNames || []
    readonly property bool showName: ShellState.preferences.vpnBarShowName !== false && activeNames.length > 0

    implicitWidth: pillRow.implicitWidth + 16
    implicitHeight: 30
    leftPadding: 8
    rightPadding: 8
    topPadding: 0
    bottomPadding: 0
    selected: ShellState.isPanelOpen("vpn") || isConnected
    selectionColor: hasLeak || !!vpn.error ? Theme.yellow : (isConnected ? Theme.green : Theme.accent)
    readonly property color foregroundColor: selected && selectionFill
        ? Theme.readableOn(selectionColor)
        : (hasLeak || !!vpn.error ? Theme.yellow : (isConnected ? Theme.green : Theme.barText))

    tooltip: isConnected
        ? ("VPN connected: " + activeNames.join(", "))
        : (vpn.killSwitchActive ? "VPN disconnected (Kill switch active)" : "VPN disconnected")
    Accessible.name: root.tooltip

    onClicked: ShellState.togglePanel("vpn", root.screenInfo)

    contentItem: RowLayout {
        id: pillRow
        spacing: 5
        ShellIcon {
            name: root.hasLeak || !!root.vpn.error ? "shield-alert" : (root.isConnected ? "shield-check" : "shield")
            Layout.preferredWidth: 16
            Layout.preferredHeight: 16
            color: root.foregroundColor
            Layout.alignment: Qt.AlignVCenter
        }
        LabelText {
            visible: root.showName
            text: root.activeNames.length > 1
                ? (root.activeNames[0] + " +" + (root.activeNames.length - 1))
                : (root.activeNames[0] || "")
            color: root.foregroundColor
            font.family: Theme.barFamily
            font.pixelSize: Theme.barFontSize
            font.weight: Theme.barFontWeight
            elide: Text.ElideRight
            Layout.maximumWidth: 120
            Layout.alignment: Qt.AlignVCenter
        }
    }
}
