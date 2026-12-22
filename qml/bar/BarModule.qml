// Role: BarModule.qml (host layer, fan-in 2).
// Bar surface item; opens/toggles panels or islands via ShellState/registries.
pragma ComponentBehavior: Bound
import QtQuick
import Quickshell
import Quickshell.Services.SystemTray
import Quickshell.Services.Mpris
import "../components"
import "../services"
import "../theme"

Loader {
    id: root
    required property string moduleId
    property var screenInfo: null
    property var windowInfo: null
    property bool compact: false
    property real titleBudget: 360
    readonly property var catalogEntry: BarRegistry.info(moduleId)
    readonly property var battery: moduleId === "battery" ? (ShellState.system.battery || {}) : ({})
    readonly property var player: moduleId === "media" && !ShellState.demo
        ? (Mpris.players.values.find(p => p.isPlaying) || Mpris.players.values[0] || null)
        : null
    readonly property bool available: moduleId === "launchpad"
        ? ShellState.preferences.launchpadEnabled !== false
        : moduleId === "privacy"
            ? ShellState.preferences.privacyIndicators !== false && PrivacyState.indicators.length > 0
        : moduleId === "activity"
            ? ShellState.preferences.activityEnabled !== false
        : moduleId === "tray"
            ? !ShellState.demo && SystemTray.items.values.length > 0
        : moduleId === "ime"
            ? ImeState.available
        : moduleId === "battery"
            ? battery.available === true
        : moduleId === "media"
            ? player !== null
        : true
    active: available && catalogEntry.enabled !== false
    visible: active
    width: available && item ? (item as Item).implicitWidth : 0
    height: 30
    y: parent ? (parent.height - height) / 2 : 0
    sourceComponent: catalogEntry.entry
        ? catalogComponent
        : moduleId === "privacy"
            ? privacyComponent
        : (moduleId === "activity"
            || moduleId === "windowTitle" && ShellState.preferences.activityEnabled !== false)
            ? activityComponent
        : moduleId === "workspaces"
            ? workspaceComponent
        : moduleId === "windowTitle"
            ? titleComponent
        : ["launchpad", "launcher", "overview", "tray", "notifications", "settings", "power", "desktop"].includes(moduleId)
            ? actionComponent
        : statusComponent

    ModuleGestures {
        anchors.fill: parent
        moduleId: root.moduleId
        screenInfo: root.screenInfo
    }

    Component {
        id: catalogComponent
        Loader {
            source: FeatureCatalog.url(root.catalogEntry.entry)
            onLoaded: {
                for (const key of ["screenInfo", "windowInfo", "compact", "titleBudget"]) {
                    if (key in item)
                        item[key] = Qt.binding(() => root[key]);
                }
            }
        }
    }

    Component {
        id: privacyComponent
        PrivacyIndicator {
            function primaryAction() {
                return BarGestures.perform(root.moduleId, "left", root.screenInfo);
            }
        }
    }

    Component {
        id: activityComponent
        ActivityButton {
            screenInfo: root.screenInfo
            windowInfo: root.windowInfo
            budget: root.titleBudget
            function primaryAction() {
                return BarGestures.perform(root.moduleId, "left", root.screenInfo);
            }
        }
    }

    Component {
        id: actionComponent
        ActionBarButton {
            moduleId: root.moduleId
            screenInfo: root.screenInfo
            windowInfo: root.windowInfo
        }
    }

    Component {
        id: workspaceComponent
        Flickable {
            id: workspaceScroller
            implicitWidth: Math.min(workspaceRow.implicitWidth, root.compact ? 150 : 280)
            contentWidth: workspaceRow.implicitWidth
            contentHeight: height
            clip: contentWidth > width
            flickableDirection: Flickable.HorizontalFlick
            boundsBehavior: Flickable.StopAtBounds

            ListModel {
                id: wsModel
            }

            readonly property var workspaceList: ShellState.workspacesFor(root.screenInfo)

            function syncWorkspaces() {
                const list = workspaceList || [];
                const len = list.length;
                while (wsModel.count > len)
                    wsModel.remove(wsModel.count - 1);
                for (let i = 0; i < len; i++) {
                    const w = list[i];
                    const wid = Number(w.id || 0);
                    const idx = Number(w.idx || 0);
                    const label = String(w.name || idx);
                    const focused = w.is_focused === true;
                    if (i < wsModel.count) {
                        const row = wsModel.get(i);
                        if (row.wsId !== wid)
                            wsModel.setProperty(i, "wsId", wid);
                        if (row.wsLabel !== label)
                            wsModel.setProperty(i, "wsLabel", label);
                        if (row.wsFocused !== focused)
                            wsModel.setProperty(i, "wsFocused", focused);
                    } else {
                        wsModel.append({wsId: wid, wsLabel: label, wsFocused: focused});
                    }
                }
            }

            onWorkspaceListChanged: syncWorkspaces()
            Component.onCompleted: syncWorkspaces()

            Row {
                id: workspaceRow
                height: 30
                spacing: 4
                Repeater {
                    model: wsModel
                    delegate: LiquidButton {
                        id: workspace
                        required property real wsId
                        required property string wsLabel
                        required property bool wsFocused
                        width: Math.min(
                            120,
                            Math.max(
                                wsFocused ? 42 : 34,
                                Math.ceil(wsMeasure.implicitWidth) + (wsFocused ? 22 : 16)
                            )
                        )
                        height: 30
                        implicitHeight: 30
                        LabelText {
                            id: wsMeasure
                            visible: false
                            text: workspace.wsLabel
                            font.family: Theme.barFamily
                            font.pixelSize: Theme.barFontSize
                            font.weight: Theme.barFontWeight
                        }
                        // This nested viewport has no vertical overdraw; retain width/radius motion.
                        scale: 1
                        leftPadding: 0
                        rightPadding: 0
                        topPadding: 0
                        bottomPadding: 0
                        hoverEnabled: true
                        Behavior on width {
                            MotionAnimation {}
                        }
                        Accessible.name: "Workspace " + wsLabel
                        selected: wsFocused
                        selectionColor: Theme.workspaceActive
                        palette.buttonText: wsFocused ? Theme.workspaceText : Theme.barMuted
                        background: Rectangle {
                            radius: workspace.wsFocused ? 12 : 15
                            color: workspace.wsFocused
                                ? Theme.workspaceActive
                                : workspace.hovered ? Theme.barHover : "transparent"
                            border.width: workspace.visualFocus ? 2 : 0
                            border.color: Theme.text
                            Behavior on color {
                                ColorAnimation {
                                    duration: Theme.animationDuration
                                }
                            }
                            Behavior on radius {
                                MotionAnimation {}
                            }
                        }
                        contentItem: LabelText {
                            text: workspace.wsLabel
                            color: workspace.palette.buttonText
                            font.family: Theme.barFamily
                            font.pixelSize: Theme.barFontSize
                            font.weight: Theme.barFontWeight
                            horizontalAlignment: Text.AlignHCenter
                            verticalAlignment: Text.AlignVCenter
                            elide: Text.ElideRight
                        }
                        onClicked: {
                            if (!BarGestures.perform(root.moduleId, "left", root.screenInfo))
                                ShellState.run("workspace", {id: wsId});
                        }
                        onActiveFocusChanged: {
                            if (activeFocus) {
                                workspaceScroller.contentX = Math.max(
                                    0,
                                    Math.min(x, workspaceScroller.contentWidth - workspaceScroller.width)
                                );
                            }
                        }
                    }
                }
            }
        }
    }

    Component {
        id: titleComponent
        Item {
            implicitWidth: Math.min(titleMetrics.width + 16, Math.max(0, root.titleBudget))
            TapHandler {
                onTapped: BarGestures.perform(root.moduleId, "left", root.screenInfo)
            }
            TextMetrics {
                id: titleMetrics
                text: titleText.text
                font.family: Theme.barFamily
                font.pixelSize: Theme.barFontSize
                font.weight: Theme.barFontWeight
            }
            LabelText {
                id: titleText
                anchors.fill: parent
                leftPadding: 8
                rightPadding: 8
                text: ShellState.niri.available
                    ? ShellState.focusedTitle
                    : ShellState.demo ? ShellState.shellName : "niri unavailable"
                color: Theme.barMuted
                elide: Text.ElideRight
                verticalAlignment: Text.AlignVCenter
                font.family: Theme.barFamily
                font.pixelSize: Theme.barFontSize
                font.weight: Theme.barFontWeight
            }
        }
    }

    Component {
        id: statusComponent
        LiquidButton {
            id: statusButton
            readonly property date now: clock.date
            readonly property var audio: root.moduleId === "audio" ? (ShellState.system.audio || {}) : ({})
            readonly property var network: root.moduleId === "network" ? (ShellState.system.network || {}) : ({})
            readonly property var monitor: root.moduleId === "resources"
                ? (ShellState.demo ? ShellState.system : MonitorState.systemFields)
                : ({})
            readonly property string caption: root.moduleId === "clock"
                ? Qt.locale("en_US").toString(now, root.compact ? "HH:mm" : "ddd, MMM d  ·  HH:mm")
                : root.moduleId === "audio"
                    ? (audio.available ? (audio.muted ? "Mute" : Math.round(audio.volume) + "%") : "—")
                : root.moduleId === "network"
                    ? (network.connected ? (network.ssid === "Ethernet" ? "Ethernet" : "Wi-Fi") : "Offline")
                : root.moduleId === "battery"
                    ? (root.battery.charging ? "+" : "") + Math.round(root.battery.percent || 0) + "%"
                : root.moduleId === "resources"
                    ? Math.round(monitor.cpu || 0) + "% CPU · " + Math.round(monitor.memoryPercent || 0) + "% RAM"
                : root.player
                    ? root.player.trackTitle || root.player.identity
                : "Media"
            // Measure an unconstrained label with the exact rendered font. A
            // separately configured TextMetrics can undercount hinted glyphs.
            implicitWidth: Math.min(
                Math.ceil(captionMeasure.implicitWidth) + 2 + (root.moduleId === "clock" ? 24 : 48),
                root.moduleId === "media" ? 220 : 300
            )
            implicitHeight: 30
            leftPadding: 0
            rightPadding: 0
            topPadding: 0
            bottomPadding: 0
            hoverEnabled: true
            Accessible.name: BarRegistry.info(root.moduleId).title + ": " + caption
            onClicked: {
                if (!BarGestures.perform(root.moduleId, "left", root.screenInfo))
                    ShellState.togglePanel(root.moduleId === "network" ? "wifi" : "control", root.screenInfo);
            }
            background: Rectangle {
                radius: 15
                color: statusButton.hovered
                    || (root.moduleId === "network" ? ShellState.wifiOpen : ShellState.controlOpen)
                    ? Theme.barHover
                    : "transparent"
                border.width: statusButton.visualFocus ? 2 : 0
                border.color: Theme.accent
            }
            ShellText {
                id: captionMeasure
                visible: false
                text: statusButton.caption
                font: statusText.font
            }
            contentItem: Item {
                Row {
                    id: content
                    anchors.centerIn: parent
                    spacing: 6
                    ShellIcon {
                        visible: root.moduleId !== "clock"
                        name: BarRegistry.info(root.moduleId).icon
                        color: root.moduleId === "battery" && root.battery.percent < 20
                            ? Theme.red
                            : Theme.barMuted
                        width: 18
                        height: 18
                        anchors.verticalCenter: parent.verticalCenter
                    }
                    LabelText {
                        id: statusText
                        text: statusButton.caption
                        color: Theme.barText
                        width: Math.max(0, statusButton.width - (root.moduleId === "clock" ? 24 : 48))
                        elide: Text.ElideRight
                        font.family: Theme.barFamily
                        font.pixelSize: Theme.barFontSize
                        font.weight: Theme.barFontWeight
                        font.features: root.moduleId === "clock"
                            || root.moduleId === "resources"
                            || root.moduleId === "battery"
                            || root.moduleId === "audio"
                            ? ({"tnum": 1})
                            : ({})
                        anchors.verticalCenter: parent.verticalCenter
                    }
                }
            }
            SystemClock {
                id: clock
                precision: SystemClock.Minutes
                enabled: root.moduleId === "clock"
            }
            Component.onCompleted: {
                if (root.moduleId === "resources")
                    MonitorState.watchSummary(statusButton, true);
            }
            Component.onDestruction: {
                if (root.moduleId === "resources")
                    MonitorState.watchSummary(statusButton, false);
            }
        }
    }
}
