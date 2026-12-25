pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts
import "../components"
import "../services"
import "../theme"

ColumnLayout {
    id: root
    property bool presented: true
    spacing: 12
    Rectangle {
        visible: ActivityState.recording.active === true
        Layout.fillWidth: true; implicitHeight: recordingContent.implicitHeight + 28
        radius: Theme.claudeStyle ? Theme.cardRadius : 20; color: Theme.secondaryContainer
        border.width: Theme.claudeStyle ? 1 : 0; border.color: Theme.border
        GlassMaterial { anchors.fill: parent; radius: parent.radius }
        RowLayout {
            id: recordingContent
            anchors.fill: parent; anchors.margins: 14; spacing: 12
            ShellIcon { name: "record"; Layout.preferredWidth: 22; Layout.preferredHeight: 22; color: Theme.red }
            ColumnLayout {
                Layout.fillWidth: true
                LabelText { text: "Recording · " + FocusTimer.format(ActivityState.recording.elapsed || 0); font.family: Theme.monoFamily; font.weight: Theme.emphasisWeight; Layout.fillWidth: true }
                LabelText { text: (ActivityState.recording.name || "Recorder") + (ActivityState.recording.owned ? " · captured by this shell" : " · stop in the recording app"); color: Theme.muted; font.pixelSize: Theme.labelSize; Layout.fillWidth: true; wrapMode: Text.Wrap }
            }
            LiquidButton { visible: !!ActivityState.recording.owned; text: "Stop and save"; enabled: !ShellState.pendingActions.recordStop; onClicked: ShellState.run("recordStop") }
        }
    }
    Rectangle {
        Layout.fillWidth: true; implicitHeight: mediaContent.implicitHeight + 28
        radius: Theme.claudeStyle ? Theme.cardRadius : 22; color: Theme.surfaceContainerHigh
        border.width: Theme.claudeStyle ? 1 : 0; border.color: Theme.border
        GlassMaterial { anchors.fill: parent; radius: parent.radius }
        MediaAmbient { anchors.fill: parent; anchors.margins: 12; playing: true; presented: root.presented }
        ColumnLayout {
            id: mediaContent
            anchors { left: parent.left; right: parent.right; top: parent.top; margins: 14 }
            spacing: 12
            RowLayout {
                Layout.fillWidth: true; spacing: 12
                Rectangle {
                    Layout.preferredWidth: 62; Layout.preferredHeight: 62; implicitWidth: 62; implicitHeight: 62
                    radius: 18; color: Theme.tertiaryContainer; clip: true
                    SmartImage { anchors.fill: parent; source: root.presented ? ActivityState.artwork : ""; cache: false }
                    ShellIcon { visible: !ActivityState.artwork; anchors.centerIn: parent; width: 28; height: 28; name: "media"; color: Theme.cyan }
                }
                ColumnLayout {
                    Layout.fillWidth: true; spacing: 5
                    LabelText { text: ActivityState.track; Layout.fillWidth: true; font.pixelSize: Theme.cardTitleSize; font.weight: Theme.emphasisWeight; maximumLineCount: 2; wrapMode: Text.Wrap; elide: Text.ElideRight }
                    LabelText { text: ActivityState.artist; Layout.fillWidth: true; color: Theme.muted; font.pixelSize: Theme.labelSize; elide: Text.ElideRight }
                }
            }
            AudioVisualizer { Layout.fillWidth: true; hasMedia: ActivityState.hasMedia; presented: root.presented; playing: ActivityState.playing }
            MediaProgress { objectName: "activityMediaProgress"; Layout.fillWidth: true; presented: root.presented; player: ActivityState.player; playing: ActivityState.playing }
            RowLayout {
                visible: ActivityState.players.length > 1; Layout.fillWidth: true
                LiquidComboBox {
                    objectName: "activityPlayerSelector"
                    Layout.fillWidth: true; model: ActivityState.players.map(p => p.identity)
                    boundIndex: Math.max(0, ActivityState.players.indexOf(ActivityState.player))
                    onActivated: ActivityState.preferredPlayer = ActivityState.players[currentIndex].dbusName
                }
            }
            MediaActions { Layout.fillWidth: true; player: ActivityState.player; prefix: "activity" }
            LyricsView { Layout.fillWidth: true; player: ActivityState.player; presented: root.presented }
        }
    }
    Rectangle {
        Layout.fillWidth: true; implicitHeight: timerContent.implicitHeight + 28
        objectName: "activityTimerCard"
        radius: Theme.claudeStyle ? Theme.cardRadius : 22; color: Theme.cardFill
        border.width: Theme.claudeStyle ? 1 : 0; border.color: Theme.border
        GlassMaterial { anchors.fill: parent; radius: parent.radius }
        ColumnLayout {
            id: timerContent
            anchors { left: parent.left; right: parent.right; top: parent.top; margins: 14 }
            spacing: 12
            RowLayout {
                Layout.fillWidth: true
                LabelText { text: "Focus timer"; font.weight: Theme.emphasisWeight; Layout.fillWidth: true; font.pixelSize: Theme.subheadingSize }
                LabelText { text: FocusTimer.running ? "Running" : FocusTimer.remaining === 0 ? "Complete" : "Paused"; color: Theme.muted; font.pixelSize: Theme.labelSize }
            }
            RowLayout {
                Layout.fillWidth: true; spacing: 6
                Repeater {
                    model: ["Focus", "Short break", "Long break"]
                    delegate: LiquidButton { required property string modelData; required property int index; objectName: "activityMode-" + index; text: modelData; selected: FocusTimer.mode === index; Layout.fillWidth: true; onClicked: FocusTimer.selectMode(index) }
                }
            }
            RowLayout {
                Layout.fillWidth: true; spacing: 10
                LabelText { text: FocusTimer.format(FocusTimer.remaining); font.family: Theme.monoFamily; font.pixelSize: Theme.counterSize; font.weight: Theme.emphasisWeight; Layout.fillWidth: true }
                LiquidButton { objectName: "activityTimer"; text: FocusTimer.running ? "Pause" : "Start"; selected: true; onClicked: FocusTimer.running ? FocusTimer.pause() : FocusTimer.start() }
                LiquidButton { objectName: "activityTimerReset"; text: "Reset"; onClicked: FocusTimer.reset() }
            }
            Rectangle { Layout.fillWidth: true; implicitHeight: 5; Layout.preferredHeight: 5; radius: 3; color: Theme.alpha(Theme.text, 0.10); Rectangle { width: parent.width * Math.max(0, Math.min(1, 1 - FocusTimer.remaining / FocusTimer.durations[FocusTimer.mode])); height: parent.height; radius: 3; color: Theme.accent } }
        }
    }
    Rectangle {
        Layout.fillWidth: true; implicitHeight: stopwatchRow.implicitHeight + 24
        radius: Theme.claudeStyle ? Theme.cardRadius : 22; color: Theme.cardFill
        border.width: Theme.claudeStyle ? 1 : 0; border.color: Theme.border
        GlassMaterial { anchors.fill: parent; radius: parent.radius }
        RowLayout {
            id: stopwatchRow
            anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter; leftMargin: 14; rightMargin: 14 }
            spacing: 10
            ColumnLayout {
                Layout.fillWidth: true; spacing: 4
                LabelText { text: "Stopwatch"; font.weight: Theme.emphasisWeight }
                LabelText { text: FocusTimer.format(FocusTimer.stopwatchElapsed); color: Theme.muted; font.family: Theme.monoFamily; font.pixelSize: Theme.metricSize; font.features: ({ "tnum": 1 }) }
            }
            LiquidButton { objectName: "activityStopwatch"; text: FocusTimer.stopwatchRunning ? "Pause" : "Start"; onClicked: FocusTimer.toggleStopwatch() }
            LiquidButton { objectName: "activityStopwatchReset"; text: "Reset"; onClicked: FocusTimer.resetStopwatch() }
        }
    }
}
