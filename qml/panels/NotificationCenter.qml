// Role: NotificationCenter.qml (notifications layer, fan-in 4).
// Panel/feature UI; dispatches backend actions via ShellState.run(action,payload) where applicable.
pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../services"
import "../theme"
import "../components"

Item {
    id: root
    implicitWidth: 520
    implicitHeight: 760
    focus: true
    property bool embedded: false
    property bool presented: false
    property bool suppressVisual: false
    property string role: "notificationFill"
    property real radius: Theme.radius
    property date now: new Date()
    property string query: ""
    readonly property var filtered: presented ? Notifications.history.filter(e => [e.appName, e.summary, e.body].join(" ").toLowerCase().includes(query.toLowerCase().trim())) : []
    readonly property var grouped: {
        if (!presented || !filtered.length) return [];
        const groups = new Map();
        for (const entry of filtered) {
            const name = entry.appName;
            let list = groups.get(name);
            if (!list) { list = []; groups.set(name, list); }
            list.push(entry);
        }
        const result = [];
        groups.forEach((entries, name) => {
            result.push({group: true, appName: name, total: entries.length});
            for (const item of entries) result.push(item);
        });
        return result;
    }
    Timer { interval: 60000; running: root.presented; repeat: true; onTriggered: root.now = new Date() }

    function timeText(timestamp) {
        const elapsed = Math.max(0, Math.floor((root.now.getTime() - timestamp) / 60000));
        return elapsed < 1 ? "Now" : elapsed < 60 ? elapsed + " min ago" : Qt.formatDateTime(new Date(timestamp), "hh:mm");
    }
    Component.onCompleted: if (presented) Notifications.markRead()
    onPresentedChanged: if (presented) { now = new Date(); Notifications.markRead(); }
    Connections {
        target: ShellState
        function onNotificationsOpenChanged() {
            if (ShellState.notificationsOpen) Notifications.markRead();
        }
    }
    Keys.onEscapePressed: ShellState.closePanels()

    GlassPanel { role: root.role; radius: root.radius; suppressVisual: root.suppressVisual; anchors.fill: parent; visible: !root.embedded }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 22
        spacing: 16
        RowLayout {
            Layout.fillWidth: true
            ShellText { text: "Notifications"; color: Theme.text; font.family: Theme.headingFamily; font.pixelSize: Theme.panelTitleSize; font.weight: Theme.headingWeight }
            Item { Layout.fillWidth: true }
            IconButton { iconName: "settings"; tooltip: "Notification settings"; onClicked: ShellState.openSettingsPage("notifications") }
            IconButton { glyph: "×"; tooltip: "Close notifications"; onClicked: ShellState.closePanels() }
        }
        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: 68
            color: Theme.surface
            radius: Theme.smallRadius
            RowLayout {
                anchors.fill: parent
                anchors.margins: 14
                ColumnLayout {
                    spacing: 3
                    ShellText { text: "Do not disturb"; color: Theme.text; font.family: Theme.headingFamily; font.pixelSize: Theme.bodySize; font.weight: Font.Bold }
                    ShellText { text: "Keep notifications in history"; color: Theme.muted; font.family: Theme.fontFamily; font.pixelSize: Theme.labelSize }
                }
                Item { Layout.fillWidth: true }
                ExpressiveSwitch {
                    checked: Notifications.dnd
                    Accessible.name: "Do not disturb"
                    onToggled: {
                        const requested = checked;
                        checked = Qt.binding(() => Notifications.dnd);
                        Notifications.setDnd(requested ? -1 : 0);
                    }
                    palette.highlight: Theme.purple
                }
            }
        }
        RowLayout {
            Layout.fillWidth: true
            ExpressiveField { Layout.fillWidth: true; Layout.minimumWidth: 0; placeholderText: "Search notification history"; Accessible.name: "Search notifications"; onTextChanged: root.query = text }
            LiquidComboBox { Layout.minimumWidth: 148; model: ["DND timer", "15 minutes", "1 hour", "8 hours", "Until turned off", "Turn off DND"]; Accessible.name: "Do not disturb duration"; onActivated: { if (currentIndex) Notifications.setDnd([0, 15, 60, 480, -1, 0][currentIndex]); currentIndex = 0; } }
        }
        LabelText { visible: Notifications.sharingDnd; text: "Notification popups are paused while sharing your screen"; color: Theme.green; Layout.fillWidth: true; wrapMode: Text.Wrap }
        LabelText { visible: Notifications.dnd; Layout.fillWidth: true; color: Theme.yellow; wrapMode: Text.Wrap; text: Notifications.dndUntil === -1 ? "Popups silenced until turned off" : "Popups resume at " + Qt.formatDateTime(new Date(Notifications.dndUntil), "hh:mm") }
        RowLayout {
            visible: Notifications.saveError !== ""
            Layout.fillWidth: true
            LabelText { Layout.fillWidth: true; Layout.minimumWidth: 0; wrapMode: Text.Wrap; color: Theme.yellow; text: "Notification history has unsaved changes. " + Notifications.saveError }
            LiquidButton {
                objectName: "notificationSaveRetry"; text: Notifications.saving ? "Saving…" : "Retry"
                Accessible.name: "Retry saving notification history"
                enabled: ShellState.backendReady && !Notifications.saving
                onClicked: Notifications.retrySave()
            }
        }
        RowLayout {
            visible: Notifications.mutedApps.length > 0
            Layout.fillWidth: true
            LabelText { text: "Muted apps"; font.pixelSize: 12; color: Theme.muted }
            LiquidComboBox { id: mutedSelector; Layout.fillWidth: true; model: Notifications.mutedApps; Accessible.name: "Muted notification application" }
            LiquidButton { text: "Allow popups"; enabled: mutedSelector.currentIndex >= 0; onClicked: Notifications.muteApp(mutedSelector.currentText, false) }
        }
        RowLayout {
            Layout.fillWidth: true
            LabelText { text: root.filtered.length + " in history"; color: Theme.muted; font.pixelSize: Theme.labelSize }
            Item { Layout.fillWidth: true }
            LiquidButton { text: "Clear all"; enabled: Notifications.count > 0; onClicked: Notifications.dismissAll(); palette.button: Theme.surface; palette.buttonText: Theme.pink }
        }
        Item {
            Layout.fillWidth: true
            Layout.fillHeight: true
            ListView {
                id: notificationList
                anchors.fill: parent
                clip: true
                spacing: 10
                reuseItems: true
                cacheBuffer: 300
                model: root.grouped
                boundsBehavior: Flickable.StopAtBounds
                ScrollBar.vertical: ScrollBar { id: notificationScrollBar }
                delegate: Item {
                    id: historyEntry
                    objectName: "notificationCard-" + (modelData.id || modelData.appName)
                    required property var modelData
                    width: notificationList.width - (notificationScrollBar.visible ? 10 : 0)
                    height: modelData.group ? (groupLoader.item ? (groupLoader.item as Item).implicitHeight + 18 : 42)
                        : (cardLoader.item ? (cardLoader.item as Item).implicitHeight : 96)
                    Loader {
                        id: groupLoader
                        anchors.left: parent.left; anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter
                        active: !!historyEntry.modelData.group
                        visible: active
                        sourceComponent: RowLayout {
                            spacing: 8
                            LabelText { text: historyEntry.modelData.appName + " · " + (historyEntry.modelData.total || 0); Layout.fillWidth: true; Layout.minimumWidth: 0; elide: Text.ElideRight; font.weight: Font.Bold }
                            LiquidButton { text: Notifications.mutedApps.includes(historyEntry.modelData.appName) ? "Allow popups" : "Mute popups"; font.pixelSize: 11; onClicked: Notifications.muteApp(historyEntry.modelData.appName, !Notifications.mutedApps.includes(historyEntry.modelData.appName)) }
                            LiquidButton { text: "Block"; font.pixelSize: 11; onClicked: Notifications.blockApp(historyEntry.modelData.appName, true) }
                        }
                    }
                    Loader {
                        id: cardLoader
                        anchors.left: parent.left; anchors.right: parent.right
                        active: !historyEntry.modelData.group
                        visible: active
                        sourceComponent: NotificationCard {
                            height: implicitHeight
                            entry: historyEntry.modelData
                            timeText: root.timeText(historyEntry.modelData.timestamp)
                            animateIdle: false
                            onDismissRequested: Notifications.dismiss(historyEntry.modelData.id)
                            onActionRequested: identifier => Notifications.invokeAction(historyEntry.modelData.id, identifier)
                        }
                    }
                }
            }
            Column {
                visible: root.filtered.length === 0
                anchors.centerIn: parent
                width: parent.width - 30
                spacing: 12
                ShellText { width: parent.width; text: root.query ? "No matching notifications" : "All caught up"; horizontalAlignment: Text.AlignHCenter; color: Theme.text; font.family: Theme.headingFamily; font.pixelSize: Theme.cardTitleSize; font.weight: Theme.headingWeight }
                ShellText { width: parent.width; text: "New notifications will appear here."; horizontalAlignment: Text.AlignHCenter; wrapMode: Text.WordWrap; color: Theme.muted; font.family: Theme.fontFamily; font.pixelSize: Theme.smallSize }
            }
        }
    }
}
