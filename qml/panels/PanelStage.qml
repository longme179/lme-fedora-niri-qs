// SPDX-License-Identifier: AGPL-3.0-or-later
// REL: shell.qml – panelLoader content; qml/components/PageHost.qml – retained page host.
pragma ComponentBehavior: Bound
import QtQuick
import "../components"
import "../services"
import "../theme"

PageHost {
    id: root
    property var windowInfo: null
    animate: false
    crossfade: Theme.panelSwapMode === "morph" && Theme.animations
    suppressChildBackdrop: Theme.panelSwapMode === "morph"
    readonly property bool morphShellActive: Theme.panelSwapMode === "morph" && root.item !== null && "suppressVisual" in root.item
    readonly property Item blurSurface: morphShellActive ? morphShell : (root.item as Item)
    GlassPanel {
        id: morphShell
        z: -1
        anchors.fill: parent
        visible: root.morphShellActive
        allowed: root.morphShellActive
        role: root.item && "role" in root.item ? root.item.role : "panelFill"
        radius: root.item && "radius" in root.item ? root.item.radius : Theme.radius
    }
    implicitWidth: item ? (item as Item).implicitWidth : 0
    implicitHeight: item ? (item as Item).implicitHeight : 0
    key: ShellState.panelKind
    readonly property var legacy: ({launchpad: launchpadComponent, launcher: launcherComponent, control: controlComponent, wifi: wifiComponent,
        settings: settingsComponent, tray: trayComponent, overview: overviewComponent, power: powerComponent})
    resolve: kind => FeatureCatalog.panel(kind) ? FeatureCatalog.component(FeatureCatalog.panel(kind).entry) : legacy[kind] || powerComponent

    Timer {
        interval: 6000; repeat: false
        running: root.pageCount > 0
        onTriggered: root.prewarm(() => ["launcher"], () => !ShellState.panelOpen && !ShellState.activityOpen)
    }

    Component { id: launchpadComponent; LaunchpadPanel {} }
    Component { id: launcherComponent; Launcher {} }
    Component { id: controlComponent; ControlCenter {} }
    Component { id: settingsComponent; SettingsPanel {} }
    Component { id: powerComponent; PowerMenu {} }
    Component { id: trayComponent; TrayMenu { windowInfo: root.windowInfo } }
    Component { id: overviewComponent; Overview {} }
    Component { id: wifiComponent; WifiPanel {} }
}
