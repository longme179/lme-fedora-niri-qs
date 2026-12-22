// SPDX-License-Identifier: AGPL-3.0-or-later
// Ported from snowarch/iNiR v3.1.0 modules/shared/lock/LockContext.qml @ edca6cc (GPL-3.0, THIRD_PARTY.md).
// REL: qml/services/LockState.qml, config/pam/fprintd.conf
pragma ComponentBehavior: Bound
import QtQuick
import Quickshell
import Quickshell.Io
import Quickshell.Services.Pam

QtObject {
    id: root

    enum ActionEnum { Unlock, Poweroff, Reboot }

    signal shouldReFocus()
    signal unlocked(var targetAction)
    signal failed()

    property string currentText: ""
    property bool unlockInProgress: false
    property bool showFailure: false
    property bool fingerprintsConfigured: false
    property int targetAction: LockContext.ActionEnum.Unlock
    property bool alsoInhibitIdle: false
    property bool locked: false

    property string pamConfig: "login"
    property string pamConfigDirectory: ""

    function resetTargetAction(): void {
        root.targetAction = LockContext.ActionEnum.Unlock;
    }

    function clearText(): void {
        root.currentText = "";
    }

    function resetClearTimer(): void {
        passwordClearTimer.restart();
    }

    function reset(): void {
        root.resetTargetAction();
        root.clearText();
        root.unlockInProgress = false;
        root.showFailure = false;
        stopFingerPam();
        if (root.locked)
            Qt.callLater(root.tryFingerUnlock);
    }

    property Timer passwordClearTimer: Timer {
        interval: 10000
        onTriggered: root.reset()
    }

    onCurrentTextChanged: {
        if (currentText.length > 0) {
            showFailure = false;
            if (fingerPam.active)
                stopFingerPam();
            passwordClearTimer.restart();
        } else {
            passwordClearTimer.stop();
        }
    }

    function tryUnlock(alsoInhibitIdle = false): void {
        if (root.unlockInProgress || pam.active) return;
        passwordClearTimer.stop();
        root.alsoInhibitIdle = alsoInhibitIdle;
        root.unlockInProgress = true;
        pamTimeoutTimer.restart();
        if (!pam.start()) {
            pamTimeoutTimer.stop();
            root.unlockInProgress = false;
            root.showFailure = true;
            root.failed();
        }
    }

    property Timer pamTimeoutTimer: Timer {
        interval: 10000
        onTriggered: {
            if (root.unlockInProgress) {
                console.warn("[LockContext] PAM timeout - resetting state");
                if (root.pam.active) root.pam.abort();
                root.clearText();
                root.unlockInProgress = false;
                root.showFailure = true;
                root.failed();
            }
        }
    }

    function tryFingerUnlock(): void {
        if (!root.locked || !root.fingerprintsConfigured || fingerPam.active)
            return;
        fingerprintRetryTimer.stop();
        if (!fingerPam.start())
            fingerprintRetryTimer.restart();
    }

    function stopFingerPam(): void {
        fingerprintRetryTimer.stop();
        if (fingerPam.active)
            fingerPam.abort();
    }

    property Timer fingerprintRetryTimer: Timer {
        interval: 750
        repeat: false
        onTriggered: root.tryFingerUnlock()
    }

    // Match fprintd-list's "- #N:" entries so enrollment detection stays locale-independent.
    readonly property bool probeFingerprint: SessionEnv.liveSession
        && Quickshell.env("LME_SHELL_LOCK_ENABLED") !== "0"
    property Process fingerprintCheckProc: Process {
        running: root.probeFingerprint
        command: ["bash", "-c", "command -v fprintd-list >/dev/null && fprintd-list $(whoami) 2>/dev/null || exit 1"]
        stdout: StdioCollector {
            id: fingerprintOutputCollector
            onStreamFinished: {
                root.fingerprintsConfigured = /(^|\n)\s*-\s*#\d+:/.test(fingerprintOutputCollector.text);
                if (root.fingerprintsConfigured && root.locked)
                    Qt.callLater(root.tryFingerUnlock);
            }
        }
        onExited: (exitCode, exitStatus) => {
            if (exitCode !== 0)
                root.fingerprintsConfigured = false;
        }
    }

    property PamContext pam: PamContext {
        id: pam

        config: root.pamConfig
        configDirectory: root.pamConfigDirectory.length > 0 ? root.pamConfigDirectory : "/etc/pam.d"

        onPamMessage: if (pam.responseRequired) pam.respond(root.currentText)

        onCompleted: result => {
            root.pamTimeoutTimer.stop();
            if (result == PamResult.Success) {
                root.unlockInProgress = false;
                root.unlocked(root.targetAction);
                root.stopFingerPam();
            } else {
                root.clearText();
                root.unlockInProgress = false;
                root.showFailure = true;
                root.failed();
            }
        }
    }

    property PamContext fingerPam: PamContext {

        configDirectory: Quickshell.shellPath("config/pam")
        config: "fprintd.conf"

        onCompleted: result => {
            if (result == PamResult.Success) {
                root.fingerprintRetryTimer.stop();
                root.unlocked(root.targetAction);
            } else if (root.locked && root.fingerprintsConfigured) {
                // Retry via timer so a failing PAM/fprintd stack cannot spin in a tight loop.
                root.fingerprintRetryTimer.restart();
            }
        }
    }
}
