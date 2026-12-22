// SPDX-License-Identifier: AGPL-3.0-or-later
// Ported from snowarch/iNiR v3.1.0 modules/shared/lock/Lock.qml @ edca6cc (GPL-3.0, THIRD_PARTY.md).
// REL: qml/features/lock/LockMechanism.qml, scripts/idle_control.py
pragma Singleton
pragma ComponentBehavior: Bound

import QtQuick
import Quickshell
import Quickshell.Io

QtObject {
    id: root

    readonly property bool settingsApp: SessionEnv.settingsApp
    readonly property bool enabled: SessionEnv.liveSession && Quickshell.env("LME_SHELL_LOCK_ENABLED") !== "0"
    readonly property bool wayland: SessionEnv.wayland

    property bool screenLocked: false
    readonly property bool locked: screenLocked
    property bool secure: false
    property bool surfaceReady: false
    signal systemResumed()
    readonly property string status: {
        if (!enabled) return "unlocked";
        if (secure) return "secure";
        if (screenLocked) return "locked";
        if (activateDelay.running) return "activating";
        return "unlocked";
    }

    function activate(): void {
        if (!enabled || screenLocked || activateDelay.running)
            return;
        activateDelay.restart();
    }

    function deactivate(): void {
        if (!enabled)
            return;
        activateDelay.stop();
        recedeRelease.stop();
        surfaceReady = false;
        screenLocked = false;
        writeRecoveryState(false);
    }

    function prepareSleep(): string {
        if (!enabled)
            return "unlocked";
        activateDelay.stop();
        if (!screenLocked)
            screenLocked = true;
        return secure ? "secure" : "locking";
    }

    function focus(): void {
        if (enabled) {
            lockContext.shouldReFocus();
            if (screenLocked) startFocusBurst();
        }
    }

    function useFallbackLock(): void {
        if (!screenLocked && !activateDelay.running)
            return;
        activateDelay.stop();
        recedeRelease.stop();
        surfaceReady = false;
        screenLocked = false;
        writeRecoveryState(false);
        Quickshell.execDetached(["python3", Quickshell.shellPath("scripts/idle_control.py"), "lock"]);
    }

    property LockContext lockContext: LockContext {
        locked: root.screenLocked
        onUnlocked: targetAction => root.handleUnlocked(targetAction)
    }

    signal powerActionRequested(string action)
    signal idleInhibitRequested()
    function handleUnlocked(targetAction): void {
        if (targetAction === LockContext.ActionEnum.Poweroff) {
            root.powerActionRequested("poweroff");
            return;
        }
        if (targetAction === LockContext.ActionEnum.Reboot) {
            root.powerActionRequested("reboot");
            return;
        }
        if (lockContext.alsoInhibitIdle) {
            lockContext.alsoInhibitIdle = false;
            root.idleInhibitRequested();
        }
        unlockKeyring();
        recedeRelease.restart();
    }

    function finishUnlock(): void {
        // Release ext-session-lock before resetting state, or Niri keeps an uninteractable fallback lock surface.
        surfaceReady = false;
        screenLocked = false;
        writeRecoveryState(false);
        lockContext.reset();
    }

    readonly property int recedeDuration: 250
    property Timer recedeRelease: Timer {
        interval: root.recedeDuration + 60
        onTriggered: root.finishUnlock()
    }

    property CommandRunner keyringTool: CommandRunner {}
    property bool keyringEnabled: true

    function unlockKeyring(): void {
        if (!keyringEnabled || Quickshell.env("LME_SHELL_LOCK_KEYRING") === "0")
            return;
        const secret = lockContext.currentText;
        if (!secret)
            return;
        keyringTool.dispatchStdin("keyring_unlock",
            ["bash", Quickshell.shellPath("scripts/keyring_unlock.sh")],
            secret + "\n", 8000, 0, (ok, _text, error) => {
                if (!ok)
                    console.warn("[LockState] keyring unlock failed:", error);
            });
    }

    property Timer activateDelay: Timer {
        interval: 150
        onTriggered: root.screenLocked = true
    }

    // Niri drops lock-surface keyboard focus after resume and output changes; bound retries to avoid overnight wakeups.
    property int focusBurstRemaining: 0
    function startFocusBurst(): void {
        focusBurstRemaining = 5;
        focusHeartbeat.restart();
    }
    property Timer focusHeartbeat: Timer {
        interval: 750
        repeat: true
        running: root.screenLocked && root.focusBurstRemaining > 0
        onTriggered: {
            root.focusBurstRemaining = Math.max(0, root.focusBurstRemaining - 1);
            root.lockContext.shouldReFocus();
        }
    }
    property Connections screensWatch: Connections {
        target: Quickshell
        function onScreensChanged() {
            if (root.screenLocked) {
                Qt.callLater(() => root.lockContext.shouldReFocus());
                root.startFocusBurst();
            }
        }
    }

    property bool sleepMonitorAvailable: true
    function handleSystemResume(): void {
        if (!enabled || !screenLocked)
            return;
        Quickshell.execDetached(["niri", "msg", "action", "power-on-monitors"]);
        lockContext.shouldReFocus();
        startFocusBurst();
        systemResumed();
    }
    property Process sleepMonitor: Process {
        running: root.screenLocked && root.enabled && root.wayland && root.sleepMonitorAvailable
                 && !root.settingsApp
        command: ["gdbus", "monitor", "--system", "--dest", "org.freedesktop.login1",
                  "--object-path", "/org/freedesktop/login1"]
        stdinEnabled: false
        stdout: SplitParser {
            onRead: line => {
                if (line.indexOf("PrepareForSleep") >= 0 && line.indexOf("(false,)") >= 0)
                    root.handleSystemResume();
            }
        }
        onExited: exitCode => {
            if (exitCode !== 0 && root.screenLocked)
                root.sleepMonitorAvailable = false;
        }
    }

    readonly property string sessionSocket: SessionEnv.niriSocket
    readonly property string recoveryPath: {
        const runtime = Quickshell.env("XDG_RUNTIME_DIR");
        return runtime.length > 0 ? runtime + "/lme-shell/session-lock-v2.state" : "";
    }
    property bool recoveryLoaded: false

    function writeRecoveryState(lockedValue): void {
        if (sessionSocket.length === 0 || !recoveryLoaded || recoveryPath.length === 0)
            return;
        recoveryFile.setText((lockedValue ? "locked" : "unlocked") + "\n" + sessionSocket + "\n");
    }

    function loadRecoveryState(): void {
        if (recoveryLoaded)
            return;
        const lines = recoveryFile.text().split("\n");
        const wasLocked = lines[0] === "locked";
        const previousSocket = lines[1] ?? "";
        recoveryLoaded = true;
        if (sessionSocket.length === 0)
            return;
        if (wasLocked && previousSocket === sessionSocket) {
            console.warn("[LockState] recovering an interrupted compositor session lock");
            screenLocked = true;
            return;
        }
        writeRecoveryState(screenLocked);
    }

    property FileView recoveryFile: FileView {
        path: root.enabled ? root.recoveryPath : ""
        blockLoading: true
        atomicWrites: true
        printErrors: false
        onLoaded: if (root.enabled) root.loadRecoveryState()
        onLoadFailed: {
            if (!root.enabled) return;
            root.recoveryLoaded = true;
            // Quickshell FileView drops writes initiated inside onLoadFailed.
            Qt.callLater(() => root.writeRecoveryState(root.screenLocked));
        }
    }

    // Do not write "unlocked" here: hot-reload teardown must not clear the recovery file while Niri's lock stays active.
    onScreenLockedChanged: {
        if (screenLocked) {
            writeRecoveryState(true);
            startFocusBurst();
        } else {
            surfaceReady = false;
            focusBurstRemaining = 0;
        }
    }

    property CommandRunner fallbackLockTool: CommandRunner { }
    readonly property var handledActions: ["lock"]
    function handles(action) { return handledActions.includes(action); }
    function perform(action, payload, done, context) {
        if (root.enabled) {
            activate();
            if (done) done(true, "");
            return;
        }
        fallbackLockTool.dispatch("idle_control", ["python3", Quickshell.shellPath("scripts/idle_control.py"), "lock"], 5000, 65536, (ok, text, error) => {
            if (done) done(ok, ok ? "" : (error || "Lock failed."));
        });
    }

    property LazyLoader lockIpc: LazyLoader {
        active: !root.settingsApp
        component: IpcHandler {
            target: "lock"

            /// Lock the screen (debounced 150ms).
            function activate(): void {
                root.activate();
            }

            /// Suspend handshake: lock immediately; "secure" once the compositor confirms.
            function prepareSleep(): string {
                return root.prepareSleep();
            }

            /// Cancel the lock and mark the session unlocked.
            function deactivate(): void {
                root.deactivate();
            }

            /// Return the lock state ("secure", "locked", "activating" or "unlocked").
            function status(): string {
                return root.status;
            }

            /// Return "ready" once the compositor confirms the lock AND the surface loaded.
            function ready(): string {
                return root.secure && root.surfaceReady ? "ready" : root.status;
            }

            /// Refocus the lock surface input (called after logind resume).
            function focus(): void {
                root.focus();
            }
        }
    }
}
