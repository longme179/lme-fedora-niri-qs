pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Layouts
import "../../services"

ColumnLayout {
    id: root
    spacing: 20

    property bool presented: false

    readonly property var vpn: ShellState.vpn || ({})
    readonly property var profiles: vpn.profiles || []
    readonly property var activeTunnels: vpn.activeTunnels || []
    readonly property var ts: vpn.tailscale || ({})
    readonly property var opt: vpn.optionalProviders || ({})
    readonly property var catalog: vpn.catalog || ({vpngate: [], riseup: [], folderFiles: [], folderDir: "", loading: false, error: ""})
    readonly property var countryPresets: Array.isArray(ShellState.preferences.vpnCountryPresets)
        ? ShellState.preferences.vpnCountryPresets : []
    readonly property var appRoutes: ShellState.preferences.vpnAppRoutes || ({})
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

    onPresentedChanged: {
        if (presented && !ShellState.demo) ShellState.run("vpnRefresh");
    }

    Component.onCompleted: {
        if (presented && !ShellState.demo) ShellState.run("vpnRefresh");
    }

    VpnProfilesCard {
        vpn: root.vpn
        profiles: root.profiles
        busy: root.busy
    }

    VpnPresetsCard {
        profiles: root.profiles
        catalog: root.catalog
        countryPresets: root.countryPresets
        busy: root.busy
    }

    VpnNmSplitCard {
        profiles: root.profiles
        busy: root.busy
    }

    VpnProvidersCard {
        ts: root.ts
        opt: root.opt
    }

    VpnKernelControlsCard {
        vpn: root.vpn
        profiles: root.profiles
        activeTunnels: root.activeTunnels
        countryPresets: root.countryPresets
        appRoutes: root.appRoutes
        busy: root.busy
    }
}
