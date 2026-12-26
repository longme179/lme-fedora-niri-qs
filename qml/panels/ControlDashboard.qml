pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import Quickshell
import Quickshell.Services.Mpris
import "../services"
import "../services/PowerModel.js" as PowerModel
import "../theme"
import "../components"

Item {
    id: root
    implicitWidth: 386
    implicitHeight: 710
    focus: true
    readonly property var network: ShellState.system.network || {}
    readonly property bool wifiConnected: network.wifiConnected === undefined ? !!network.connected : !!network.wifiConnected
    readonly property var bluetooth: ShellState.system.bluetooth || {}
    readonly property var microphone: ShellState.system.microphone || {}
    readonly property var battery: ShellState.system.battery || {}
    readonly property var monitorFields: ShellState.demo ? ShellState.system : MonitorState.systemFields
    readonly property var players: ShellState.demo ? [] : Mpris.players.values
    property string selectedPlayerName: ""
    readonly property var player: players.find(item => item.dbusName === selectedPlayerName) || players.find(item => item.isPlaying) || players[0] || null
    MediaPresentation { id: mediaPresentation; player: root.player; enabled: ShellState.preferences.mediaStability !== false }
    readonly property var mediaDisplay: mediaPresentation.current
    readonly property date now: clock.date
    property bool editing: false
    property bool presented: false
    Component.onCompleted: MonitorState.watchSummary(root, presented)
    onPresentedChanged: MonitorState.watchSummary(root, presented)
    Component.onDestruction: MonitorState.watchSummary(root, false)
    property alias grid: quickGrid
    readonly property var cards: (ShellState.preferences.controlLayout || []).filter(item => ControlRegistry.cardIds.includes(item.id))
    readonly property var cardComponents: ({weather: ShellState.settingsPageAvailable("weather") ? weatherModule : null, charging: chargingModule, media: mediaModule, resources: resourcesModule, capture: ShellState.preferences.recordingEnabled !== false ? captureModule : null})

    function numeric(value, suffix) {
        return value === null || value === undefined ? "—" : Math.round(value) + (suffix || "");
    }

    SystemClock { id: clock; precision: SystemClock.Minutes; enabled: root.presented }
    Keys.onEscapePressed: event => { if (root.editing) event.accepted = false; else ShellState.closePanels(); }

    component Tile: LiquidButton {
        id: tile
        required property string label
        required property string detail
        property bool active: false
        property color accent: Theme.purple
        property string iconName: "settings"
        Layout.fillWidth: true
        implicitHeight: Theme.compact ? 82 : 90
        leftPadding: 8; rightPadding: 8; topPadding: 8; bottomPadding: 8
        opacity: root.editing || enabled ? 1 : .35
        Accessible.name: label + ": " + detail
        background: Rectangle {
            MotionValue { id: tileRadius; target: Theme.claudeStyle ? Theme.cardRadius : (tile.active ? 24 : 16) }
            radius: Theme.claudeStyle ? Theme.cardRadius : (Theme.springMotion ? tileRadius.value : tile.active ? 24 : 16)
            color: tile.active
                ? (Theme.liquidGlass ? Theme.alpha(tile.accent, tile.hovered ? .12 : .08)
                    : Theme.claudeStyle ? (tile.hovered ? Theme.buttonPressed : Theme.primaryContainer)
                    : Theme.mix(Theme.panel, tile.accent, tile.hovered ? 0.38 : 0.28))
                : (Theme.claudeStyle && tile.hovered ? Theme.buttonHover : Theme.surfaceContainerHigh)
            border.color: tile.visualFocus ? tile.accent : tile.active ? (Theme.claudeStyle ? Theme.accent : Theme.alpha(tile.accent, 0.48)) : Theme.border
            border.width: tile.visualFocus ? 2 : 1
            Behavior on radius { enabled: !Theme.springMotion && Theme.animations && !Theme.calmControls; MotionAnimation {} }
            Behavior on color { ColorMotion {} }
        }
        contentItem: GridLayout {
            columns: tile.width < 150 ? 1 : 2; rowSpacing: 5; columnSpacing: 10
            ShellIcon { name: tile.iconName; color: tile.active ? (Theme.claudeStyle ? Theme.accent : tile.accent) : Theme.text; Layout.preferredWidth: 24; Layout.preferredHeight: 24; Layout.alignment: Qt.AlignHCenter }
            ColumnLayout {
                Layout.fillWidth: true; Layout.preferredWidth: 1; spacing: 4
                ShellText { Layout.fillWidth: true; wrapMode: tile.width < 150 ? Text.WordWrap : Text.Wrap; maximumLineCount: 2; elide: Text.ElideRight; horizontalAlignment: tile.width < 150 ? Text.AlignHCenter : Text.AlignLeft; text: tile.label; color: Theme.text; font.family: Theme.buttonFamily; font.pixelSize: tile.width < 150 ? Theme.labelSize : Theme.bodySize; font.weight: Theme.emphasisWeight }
                ShellText { visible: tile.width >= 150; Layout.fillWidth: true; text: tile.detail; textFormat: Text.PlainText; elide: Text.ElideRight; color: Theme.muted; font.family: Theme.fontFamily; font.pixelSize: Theme.labelSize }
            }
        }
    }

    component Caption: ShellText {
        color: Theme.muted
        font.family: Theme.fontFamily
        font.pixelSize: Theme.labelSize
    }

    Flickable {
        id: scroll
        anchors.fill: parent; anchors.margins: 8
        contentWidth: width; contentHeight: body.implicitHeight + 8
        clip: true; boundsBehavior: Flickable.StopAtBounds
        ScrollBar.vertical: ScrollBar {}
        ColumnLayout {
            id: body; x: 4; y: 4; width: scroll.width - 16; spacing: Theme.cardSpacing
            RowLayout {
                Layout.fillWidth: true
                ColumnLayout {
                    spacing: 4
                    ShellText { text: Qt.formatDateTime(root.now, "hh:mm"); color: Theme.text; font.family: Theme.monoFamily; font.pixelSize: Theme.counterSize; font.weight: Theme.emphasisWeight }
                    Caption { text: Qt.locale("en_US").toString(root.now, "dddd, MMMM d") }
                }
                Item { Layout.fillWidth: true }
                LiquidButton { text: "Lock"; enabled: !root.editing; onClicked: { ShellState.closePanels(); ShellState.run("lock"); } }
            }
            ControlGrid {
                id: quickGrid
                Layout.fillWidth: true
                editing: root.editing; dragLayer: root; viewport: scroll
                components: ({wifi: wifiModule, bluetooth: bluetoothModule, microphone: microphoneModule, dnd: ShellState.settingsPageAvailable("notifications") ? dndModule : null,
                    stayAwake: ShellState.settingsPageAvailable("idle") ? stayAwakeModule : null, motion: motionModule, nightLight: ShellState.settingsPageAvailable("nightLight") ? nightLightModule : null, overview: overviewModule,
                    captureScreen: screenModule, captureArea: areaModule, captureWindow: windowModule,
                    volume: volumeModule, micLevel: micLevelModule, brightness: brightnessModule, powerProfile: powerProfileModule,
                    batterySaver: batterySaverModule, equalizer: equalizerModule, vpn: vpnModule, wallpaper: wallpaperModule, settings: settingsModule, power: powerModule})
            }
            LiquidButton { visible: root.editing; text: "Reset grid"; enabled: quickGrid.ready; onClicked: quickGrid.reset() }
            GridLayout {
                id: content; Layout.fillWidth: true
                columns: width >= 500 ? 2 : 1
                columnSpacing: 12; rowSpacing: Theme.cardSpacing
                Repeater {
                    model: ControlRegistry.cards.length
                    delegate: Loader {
                        id: card
                        required property int index
                        readonly property var modelData: root.cards[index] || null
                        objectName: "controlCard-" + (modelData ? modelData.id : "")
                        active: modelData !== null && modelData.enabled && root.cardComponents[modelData.id] !== null
                        enabled: !root.editing
                        visible: active && (!item || (item as Item).visible)
                        Layout.fillWidth: true; Layout.preferredWidth: 1
                        Layout.columnSpan: content.columns === 1 || modelData && modelData.size === "full" ? content.columns : 1
                        Layout.preferredHeight: item ? (item as Item).implicitHeight : 0
                        sourceComponent: modelData ? root.cardComponents[modelData.id] : null
                    }
                }
            }
            LabelText { visible: !(ShellState.preferences.controlLayout || []).some(m => m.enabled); text: "All widgets are hidden. Use Edit layout to restore them."; wrapMode: Text.Wrap; Layout.fillWidth: true; color: Theme.muted }
        }
    }
    Component {
        id: weatherModule
        WeatherWidget {}
    }
    Component {
        id: chargingModule
        ChargingWidget {}
    }
    Component {
        id: wifiModule
        Tile {
            label: "Wi-Fi"; iconName: "wifi"
            detail: !root.network.available ? "Unavailable" : root.wifiConnected ? root.network.ssid || "Connected" : root.network.enabled ? "Not connected" : "Turned off"
            active: !!root.network.enabled
            enabled: !!root.network.available
            accent: Theme.cyan
            onClicked: ShellState.togglePanel("wifi")
        }
    }
    Component {
        id: bluetoothModule
        Tile {
            label: "Bluetooth"; iconName: "bluetooth"
            detail: ShellState.pendingActions.bluetoothToggle ? "Changing power…" : root.bluetooth.hardBlocked ? "Hardware blocked" : root.bluetooth.softBlocked ? "Software blocked" : !root.bluetooth.available ? "No adapter" : root.bluetooth.enabled ? "Powered on" : "Turned off"
            active: !!root.bluetooth.enabled
            enabled: !!root.bluetooth.available && !root.bluetooth.hardBlocked && !ShellState.pendingActions.bluetoothToggle
            onClicked: ShellState.run("bluetoothToggle")
        }
    }
    Component {
        id: microphoneModule
        Tile {
            label: "Microphone"; iconName: "microphone"; detail: !root.microphone.available ? "Unavailable" : root.microphone.muted ? "Muted" : "Ready to record"
            active: !!root.microphone.available && !root.microphone.muted; enabled: !!root.microphone.available
            accent: Theme.pink; onClicked: ShellState.run("micMute")
        }
    }
    Component {
        id: dndModule
        Tile { label: "Do not disturb"; iconName: "bell-off"; detail: Notifications.dnd ? "Popups silenced" : "Notifications enabled"; active: Notifications.dnd; accent: Theme.yellow; onClicked: Notifications.setDnd(Notifications.dnd ? 0 : -1) }
    }
    Component {
        id: stayAwakeModule
        Tile { label: "Stay awake"; iconName: "clock"; detail: ShellState.stayAwake ? "Idle sleep inhibited" : "Normal idle behavior"; active: ShellState.stayAwake; accent: Theme.green; onClicked: ShellState.stayAwake = !ShellState.stayAwake }
    }
    Component {
        id: motionModule
        Tile { label: "Motion"; iconName: "refresh"; detail: ShellState.batterySaverActive ? "Managed by Battery saver" : Theme.animations ? (Theme.activeMotionPreset.label || Theme.motionPreset) + " · " + Theme.motionSpeed.toFixed(1) + "×" : "Reduced motion"; active: Theme.animations; enabled: !ShellState.batterySaverActive; onClicked: ShellState.run("setting", {key: "animations", value: !Theme.animations}) }
    }
    Component {
        id: batterySaverModule
        Tile {
            objectName: "batterySaverTile"
            label: "Battery saver"; iconName: "battery"; accent: Theme.green
            readonly property var saver: ShellState.batterySaver || {}
            active: ShellState.batterySaverActive
            detail: saver.busy ? "Applying changes…" : saver.error ? "Needs attention · Settings" : active ? "Saving power" : "Normal settings"
            enabled: ShellState.backendReady && !saver.busy && !ShellState.pendingActions.batterySaver
            onClicked: ShellState.run("batterySaver", {enabled: !ShellState.batterySaverActive})
        }
    }
    Component {
        id: nightLightModule
        Tile {
            label: "Night Light"; iconName: "weather-sun"; accent: Theme.yellow
            readonly property var night: ShellState.nightLight || {}
            active: !!night.active
            detail: night.error ? "Needs attention · Settings" : night.active ? (night.temperature || 4500) + " K" : ShellState.preferences.nightLightEnabled ? "Scheduled" : "Turned off"
            onClicked: if (night.error || night.available === false) ShellState.openSettingsPage("nightLight"); else ShellState.run("setting", {key: "nightLightEnabled", value: !ShellState.preferences.nightLightEnabled})
        }
    }
    Component { id: volumeModule; ControlSlider { channel: "volume"; editing: root.editing } }
    Component { id: micLevelModule; ControlSlider { channel: "micLevel"; editing: root.editing } }
    Component { id: brightnessModule; ControlSlider { channel: "brightness"; editing: root.editing } }
    Component {
        id: powerProfileModule
        Tile {
            label: "Power profile"; iconName: "battery"
            readonly property var profiles: ShellState.system.powerProfiles || []
            readonly property string currentProfile: ShellState.system.powerProfile || ""
            readonly property string degraded: ShellState.system.powerProfileDegraded || ""
            readonly property string nextMode: PowerModel.nextProfile(currentProfile, profiles)
            active: !!currentProfile && currentProfile !== "balanced"
            accent: currentProfile === "power-saver" ? Theme.green : Theme.pink
            detail: ShellState.batterySaverActive ? "Managed by Battery saver"
                : ShellState.pendingActions.powerProfile ? "Switching…"
                : currentProfile === "performance" && degraded ? "Performance · degraded"
                : ({"power-saver": "Power saver", balanced: "Balanced", performance: "Performance"})[currentProfile] || "Unavailable"
            enabled: !ShellState.batterySaverActive && !!nextMode && profiles.length > 1 && !ShellState.pendingActions.powerProfile
            onClicked: if (nextMode) ShellState.run("powerProfile", {value: nextMode})
        }
    }
    Component { id: equalizerModule; Tile { label: "Equalizer"; detail: "Serpantinum bands"; iconName: "audio"; accent: Theme.pink; active: ShellState.isPanelOpen("equalizer"); onClicked: ShellState.togglePanel("equalizer") } }
    Component {
        id: vpnModule
        Tile {
            readonly property var vpn: ShellState.vpn || {}
            readonly property int count: vpn.activeCount || 0
            readonly property bool tsConnected: !!(vpn.tailscale && vpn.tailscale.running)
            label: "VPN"
            iconName: count > 0 || tsConnected ? "shield-check" : (vpn.error ? "shield-alert" : "shield")
            accent: Theme.green
            active: count > 0 || tsConnected
            detail: count > 0 ? ((vpn.activeNames && vpn.activeNames[0]) || (count + " active"))
                : tsConnected ? "Tailscale"
                : vpn.killSwitchActive ? "Kill switch on" : "Disconnected"
            onClicked: ShellState.togglePanel("vpn")
        }
    }
    Component {
        id: wallpaperModule
        Tile {
            label: "Wallpaper"; iconName: "image"; accent: Theme.cyan
            readonly property var playlist: ShellState.preferences.wallpaperPlaylist || []
            detail: playlist.length === 0 ? "Playlist empty" : ShellState.preferences.wallpaperPlaylistPaused ? "Playlist paused" : ShellState.pendingActions.wallpaperNext ? "Changing\u2026" : playlist.length + " image" + (playlist.length === 1 ? "" : "s") + " \u00b7 next"
            enabled: playlist.length > 0 && !ShellState.pendingActions.wallpaperNext
            onClicked: ShellState.run("wallpaperNext", {output: ShellState.preferences.wallpaperPlaylistOutput || ""})
        }
    }
    Component { id: settingsModule; Tile { label: "Settings"; detail: "Shell preferences"; iconName: "settings"; onClicked: ShellState.togglePanel("settings") } }
    Component { id: powerModule; Tile { label: "Power"; detail: "Lock, sleep or shut down"; iconName: "power"; accent: Theme.pink; onClicked: ShellState.togglePanel("power") } }
    Component {
        id: mediaModule
        Rectangle {
            Layout.fillWidth: true
            implicitHeight: media.implicitHeight + 28
            MediaAmbient { anchors.fill: parent; anchors.margins: 12; presented: root.presented; playing: ShellState.demo ? ActivityState.demoPlaying : !!root.player && root.player.isPlaying }
            radius: Theme.claudeStyle ? Theme.cardRadius : 20
            color: Theme.cardFill
            border.width: Theme.claudeStyle ? 1 : 0
            border.color: Theme.border
            GlassMaterial { anchors.fill: parent; radius: parent.radius }
            ColumnLayout {
                id: media
                anchors.fill: parent
                anchors.margins: 14
                spacing: 10
                RowLayout {
                    Layout.fillWidth: true
                    Rectangle {
                        Layout.preferredWidth: 48
                        Layout.preferredHeight: 48
                        radius: 10
                        color: Theme.panel
                        clip: true
                        SmartImage { anchors.fill: parent; cache: false; source: root.mediaDisplay ? root.mediaDisplay.artUrl : "" }
                        ShellIcon { anchors.centerIn: parent; visible: !root.mediaDisplay || !root.mediaDisplay.artUrl; name: "media"; width: 24; height: 24; color: Theme.pink }
                    }
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 4
                        ShellText { Layout.fillWidth: true; text: root.mediaDisplay ? root.mediaDisplay.title || root.mediaDisplay.identity : "Nothing playing"; textFormat: Text.PlainText; elide: Text.ElideRight; color: Theme.text; font.family: Theme.headingFamily; font.pixelSize: Theme.bodySize; font.weight: Theme.emphasisWeight }
                        Caption { Layout.fillWidth: true; text: root.mediaDisplay ? root.mediaDisplay.artist || root.mediaDisplay.identity : "Play media in an app"; textFormat: Text.PlainText; elide: Text.ElideRight }
                    }
                }
                MediaActions { Layout.fillWidth: true; player: root.player; prefix: "control" }
                AudioVisualizer { Layout.fillWidth: true; hasMedia: root.player !== null; presented: root.presented; playing: !!root.player && root.player.isPlaying }
                MediaProgress { objectName: "controlMediaProgress"; Layout.fillWidth: true; presented: root.presented; player: root.player }
                LyricsView { Layout.fillWidth: true; presented: root.presented; player: root.player }
                LiquidComboBox {
                    id: playerSelector
                    objectName: "controlPlayerSelector"
                    visible: root.players.length > 1
                    Layout.fillWidth: true
                    model: root.players.map(item => item.identity)
                    boundIndex: root.players.indexOf(root.player)
                    Accessible.name: "Media player"
                    onActivated: root.selectedPlayerName = root.players[currentIndex].dbusName
                    palette.button: Theme.panel
                }
            }
        }
    }
    Component {
        id: resourcesModule
        Rectangle {
            implicitHeight: resourcesColumn.implicitHeight + 28
            radius: Theme.claudeStyle ? Theme.cardRadius : 20; color: Theme.cardFill
            border.width: Theme.claudeStyle ? 1 : 0; border.color: Theme.border
            GlassMaterial { anchors.fill: parent; radius: parent.radius }
            ColumnLayout {
                id: resourcesColumn
                anchors.fill: parent; anchors.margins: 14
                RowLayout {
                    Layout.fillWidth: true
                    ColumnLayout {
                        Layout.fillWidth: true
                        Layout.preferredWidth: Math.max(60, (resourcesColumn.width - 12) / 3)
                        spacing: 5
                        Caption { text: "CPU" }
                        ShellText { text: root.presented ? root.numeric(root.monitorFields.cpu, "%") : "—"; color: Theme.cyan; font.family: Theme.monoFamily; font.pixelSize: Theme.metricSize }
                    }
                    ColumnLayout {
                        Layout.fillWidth: true
                        Layout.preferredWidth: Math.max(60, (resourcesColumn.width - 12) / 3)
                        spacing: 5
                        Caption { text: "RAM" }
                        ShellText { text: root.presented ? root.numeric(root.monitorFields.memoryPercent, "%") : "—"; color: Theme.purple; font.family: Theme.monoFamily; font.pixelSize: Theme.metricSize }
                    }
                    ColumnLayout {
                        Layout.fillWidth: true
                        Layout.preferredWidth: Math.max(60, (resourcesColumn.width - 12) / 3)
                        spacing: 5
                        Caption { text: "Battery" }
                        ShellText { text: root.battery.available ? root.numeric(root.battery.percent, "%") + (root.battery.charging ? " +" : "") : "—"; color: Theme.green; font.family: Theme.monoFamily; font.pixelSize: Theme.metricSize }
                    }
                }
                Caption {
                    Layout.fillWidth: true
                    font.pixelSize: Theme.microSize
                    wrapMode: Text.WordWrap
                    text: {
                        if (!root.presented) return "";
                        const details = [];
                        if (ShellState.system.tempC !== null && ShellState.system.tempC !== undefined)
                            details.push("Temp " + Math.round(ShellState.system.tempC) + "°C");
                        if (root.monitorFields.memoryUsedGiB !== null && root.monitorFields.memoryUsedGiB !== undefined
                                && root.monitorFields.memoryTotalGiB !== null && root.monitorFields.memoryTotalGiB !== undefined)
                            details.push(Number(root.monitorFields.memoryUsedGiB).toFixed(1) + " / " + Number(root.monitorFields.memoryTotalGiB).toFixed(1) + " GiB");
                        if (root.battery.available) details.push(root.battery.charging ? "Charging" : "On battery");
                        return details.length ? details.join("  ·  ") : "Hardware details unavailable";
                    }
                }
                LiquidButton { text: "System monitor"; Layout.fillWidth: true; onClicked: ShellState.selectControlTab("system") }
            }
        }
    }
    Component {
        id: captureModule
        RecorderWidget { Layout.fillWidth: true; visible: ShellState.preferences.recordingEnabled !== false }
    }
    Component {
        id: overviewModule
        Tile { label: "Overview"; detail: "Windows and workspaces"; iconName: "overview"; onClicked: ShellState.togglePanel("overview") }
    }
    Component { id: screenModule; Tile { label: "Screen capture"; detail: "Capture your display"; iconName: "camera"; onClicked: ShellState.takeScreenshot("screen") } }
    Component { id: areaModule; Tile { label: "Select area"; detail: "Choose a region"; iconName: "camera"; onClicked: ShellState.takeScreenshot("area") } }
    Component { id: windowModule; Tile { label: "Focused window"; detail: "Capture active window"; iconName: "overview"; onClicked: ShellState.takeScreenshot("window") } }
}
