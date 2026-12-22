// SPDX-License-Identifier: AGPL-3.0-or-later
// Adapted from iNiR LockSurface.qml @ edca6cc (GPL-3.0).
pragma ComponentBehavior: Bound
import QtQuick
import "../../services"
import "../../theme"

MouseArea {
    id: root
    required property var context

    property string currentView: "clock"
    readonly property bool showLoginView: currentView === "login"
    property bool ctrlHeld: false
    readonly property int recedeDuration: 250
    readonly property bool mediaActive: ShellState.preferences.lockMediaWidget !== false
        && ActivityState.player !== null
        && !!(ActivityState.display && ActivityState.display.title)
    readonly property alias captureNotice: captureNoticeItem.notice
    readonly property alias captureNoticeText: captureNoticeItem.noticeText
    property alias captureNoticeMs: captureNoticeItem.noticeMs

    anchors.fill: parent
    hoverEnabled: false
    focus: true

    function switchToLogin(): void {
        root.currentView = "login";
        Qt.callLater(() => loginView.focusPassword());
    }

    function forceFieldFocus(): void {
        if (root.showLoginView && loginView.visible)
            loginView.focusPassword();
        else if (root.visible)
            root.forceActiveFocus();
    }

    LockWallpaper { anchors.fill: parent }

    Item {
        id: clockView
        anchors.fill: parent
        visible: opacity > 0
        opacity: root.showLoginView ? 0 : 1
        scale: root.showLoginView ? 0.94 : 1

        Behavior on opacity {
            enabled: Theme.animations
            NumberAnimation { duration: Theme.animationDuration; easing.type: Easing.OutCubic }
        }
        Behavior on scale {
            enabled: Theme.animations
            NumberAnimation { duration: Theme.animationDuration; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.spatialCurve }
        }

        LockClockView { anchors.fill: parent }
    }

    Loader {
        id: mediaWidget
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.top: parent.verticalCenter
        anchors.topMargin: 64
        active: root.mediaActive
        visible: active && !root.showLoginView
        sourceComponent: Component {
            LockMediaWidget {
                player: ActivityState.player
                title: ActivityState.display ? ActivityState.display.title : ""
                artist: ActivityState.display ? (ActivityState.display.artist || "") : ""
                artUrl: ActivityState.artwork
            }
        }
    }

    Rectangle {
        id: smokeOverlay
        anchors.fill: parent
        color: "#59000000"
        visible: opacity > 0
        opacity: root.showLoginView ? 1 : 0
        Behavior on opacity {
            enabled: Theme.animations
            NumberAnimation { duration: Motion.scaled(350); easing.type: Easing.OutCubic }
        }
    }

    LockLoginView {
        id: loginView
        anchors.centerIn: parent
        visible: opacity > 0
        opacity: root.showLoginView ? 1 : 0
        scale: root.showLoginView ? 1 : 0.98
        context: root.context

        Behavior on opacity {
            enabled: Theme.animations
            NumberAnimation { duration: Theme.animationDuration; easing.type: Easing.OutCubic }
        }
        Behavior on scale {
            enabled: Theme.animations
            NumberAnimation { duration: Theme.animationDuration; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.spatialCurve }
        }
    }

    LockCaptureNotice {
        id: captureNoticeItem
        context: root.context
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.bottom: parent.bottom
        anchors.bottomMargin: 64
    }

    Keys.onPressed: event => {
        root.context.resetClearTimer();

        if (event.key === Qt.Key_Control) {
            root.ctrlHeld = true;
            return;
        }

        if (event.key === Qt.Key_Escape) {
            if (root.context.currentText.length > 0)
                root.context.currentText = "";
            else if (root.showLoginView)
                root.currentView = "clock";
            event.accepted = true;
            return;
        }

        if (!root.showLoginView) {
            root.currentView = "login";
            const inputChar = event.text;
            Qt.callLater(() => {
                loginView.focusPassword();
                if (inputChar.length === 1 && inputChar.charCodeAt(0) >= 32)
                    root.context.currentText += inputChar;
            });
            event.accepted = true;
            return;
        }

        if (event.key === Qt.Key_Return || event.key === Qt.Key_Enter) {
            if (root.context.currentText.length > 0) {
                loginView.hasAttemptedUnlock = true;
                root.context.tryUnlock(root.ctrlHeld);
            }
            event.accepted = true;
            return;
        }

        if (!loginView.passwordActiveFocus)
            loginView.focusPassword();
    }

    Keys.onReleased: event => {
        if (event.key === Qt.Key_Control)
            root.ctrlHeld = false;
        forceFieldFocus();
    }

    onClicked: root.showLoginView ? forceFieldFocus() : switchToLogin()

    Component.onCompleted: {
        root.currentView = "clock";
        Qt.callLater(() => root.forceActiveFocus());
    }

    // Retry keyboard focus after session-lock surface map/resume (Niri/Qt Loader focus race).
    Timer {
        id: focusEnsureTimer
        interval: 100
        running: root.context.locked && root.visible
        repeat: true
        property int attempts: 0
        onTriggered: {
            attempts++;
            if (attempts > 30) {
                repeat = false;
                return;
            }
            if (!loginView.passwordActiveFocus && root.showLoginView)
                loginView.focusPassword();
            else if (!root.activeFocus && !root.showLoginView)
                root.forceActiveFocus();
        }
    }

    Rectangle {
        id: unlockOverlay
        anchors.fill: parent
        color: Theme.background
        opacity: 0
        z: 100

        NumberAnimation {
            id: unlockFadeAnim
            target: unlockOverlay
            property: "opacity"
            from: 0; to: 1
            duration: Theme.animations ? root.recedeDuration : 0
            easing.type: Easing.InQuad
        }
    }
    Connections {
        target: root.context
        function onLockedChanged() {
            if (root.context.locked) {
                unlockOverlay.opacity = 0;
                root.currentView = "clock";
                Qt.callLater(() => root.forceActiveFocus());
            }
        }
        function onShouldReFocus() {
            root.forceFieldFocus();
        }
        function onUnlocked(action) {
            if (Theme.animations) unlockFadeAnim.restart();
            else unlockOverlay.opacity = 1;
        }
    }
    Connections {
        target: LockState
        function onSystemResumed() {
            focusEnsureTimer.attempts = 0;
            focusEnsureTimer.repeat = true;
            focusEnsureTimer.restart();
            Qt.callLater(() => root.forceFieldFocus());
        }
    }
}
