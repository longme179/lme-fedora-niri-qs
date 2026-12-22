// SPDX-License-Identifier: AGPL-3.0-or-later
// Role: LockState.qml (lock family, Phase 1 mechanism; owner: the lock IPC surface).
// Ported from snowarch/iNiR v3.1.0 modules/shared/lock/Lock.qml @ edca6cc (GPL-3.0,
// THIRD_PARTY.md): the gated state machine with a 150ms activate debounce, the v2
// recovery file (a lock survives shell restarts inside one compositor session),
// the idle_control fallback hand-off, the 2s focus heartbeat (niri drops focus
// after resume), keyring unlock (engine fixtures set LME_SHELL_LOCK_KEYRING=0 so
// a driven unlock never touches the real session keyring), the 250ms unlock
// recede, the `lock` IPC target and the native-router
// hooks for the PowerMenu "lock" action. The WlSessionLock object itself lives in
// qml/features/lock/LockMechanism.qml (shell.qml host) so this shared service
// never imports a feature folder.
// INVARIANT: LME_SHELL_DEMO=1 or LME_SHELL_LOCK_ENABLED=0 keeps every entry point
// inert — IPC answers "unlocked" so swayidle/idle_control keep their swaylock path.
pragma Singleton
pragma ComponentBehavior: Bound

import QtQuick
import Quickshell
import Quickshell.Io

QtObject {
    id: root

    readonly property bool settingsApp: Quickshell.env("LME_SHELL_SETTINGS") === "1"
    readonly property bool enabled:
        !settingsApp
        && Quickshell.env("LME_SHELL_DEMO") !== "1"
        && Quickshell.env("LME_SHELL_PREVIEW") !== "1"
        && Quickshell.env("LME_SHELL_BACKEND_DEMO") !== "1"
        && Quickshell.env("LME_SHELL_LOCK_ENABLED") !== "0"
    // ext-session-lock exists only under a compositor; fixtures blank WAYLAND_DISPLAY.
    readonly property bool wayland: (Quickshell.env("WAYLAND_DISPLAY") || "").length > 0

    property bool screenLocked: false
    readonly property bool locked: screenLocked
    property bool secure: false // mirrored from the mechanism's WlSessionLock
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
        writeRecoveryState(false); // an explicit cancel is a deliberate release
    }

    // Suspend handshake: lock immediately (skip the debounce) and report whether
    // the compositor has confirmed the lock ("secure") or is still engaging.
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

    // Fallback chain: release the QS lock, then hand over to the already-tested
    // secure_lock() in idle_control.py (swaylock + ready-fd + its own state file).
    function useFallbackLock(): void {
        if (!screenLocked && !activateDelay.running)
            return;
        activateDelay.stop();
        recedeRelease.stop();
        surfaceReady = false;
        screenLocked = false;
        writeRecoveryState(false); // the fallback keeps its own state file (the v2 split)
        Quickshell.execDetached(["python3", Quickshell.shellPath("scripts/idle_control.py"), "lock"]);
    }

    // ---- shared context + unlock flow ---------------------------------------
    property LockContext lockContext: LockContext {
        locked: root.screenLocked
        onUnlocked: targetAction => root.handleUnlocked(targetAction)
    }

    // Power actions and idle-inhibit run through the mechanism (features/lock),
    // which may talk to ShellState; a shared service must not (acyclic layering).
    // The lock stays engaged while the machine powers down — no keyring, no release (iNiR).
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
        // Unlock the keyring with the accepted password before the text clears,
        // then let the surfaces recede (250ms) before the lock releases (iNiR).
        unlockKeyring();
        recedeRelease.restart();
    }

    function finishUnlock(): void {
        // Release before anything else, or the compositor keeps its own fallback
        // lock surface that cannot be interacted with (iNiR lesson).
        surfaceReady = false;
        screenLocked = false;
        writeRecoveryState(false); // authenticated: the only unlock that persists
        lockContext.reset();
    }

    // The recede window: the unlock overlay fades while the session stays locked
    // (iNiR recede; +60ms = 310ms clears LockSurface's 300ms unlockFadeAnim).
    readonly property int recedeDuration: 250
    property Timer recedeRelease: Timer {
        interval: root.recedeDuration + 60
        onTriggered: root.finishUnlock()
    }

    property Process keyringProc: Process {
        onExited: (exitCode, exitStatus) => {
            root.keyringWatchdog.stop();
            if (exitCode !== 0)
                console.warn("[LockState] keyring unlock exited with", exitCode);
        }
    }
    property Timer keyringWatchdog: Timer {
        interval: 8000
        onTriggered: {
            if (root.keyringProc.running) {
                console.warn("[LockState] keyring unlock timed out after 8s; stopping");
                root.keyringProc.running = false;
            }
        }
    }
    // The keyring opt-out (D3, Phase 3 PR2): LockMechanism — the feature side,
    // which may talk to ShellState — binds the preference in; a shared service
    // must not read ShellState directly (acyclic layering).
    property bool keyringEnabled: true

    function unlockKeyring(): void {
        // Engine fixtures drive handleUnlocked end-to-end; they must not run the
        // real keyring script (it unlocks the real session's gnome-keyring-daemon).
        if (!keyringEnabled || Quickshell.env("LME_SHELL_LOCK_KEYRING") === "0")
            return;
        const secret = lockContext.currentText;
        if (!secret)
            return;
        keyringWatchdog.restart();
        keyringProc.stdinEnabled = true;
        keyringProc.command = ["bash", Quickshell.shellPath("scripts/keyring_unlock.sh")];
        keyringProc.running = true;
        keyringProc.write(secret + "\n");
        keyringProc.stdinEnabled = false;
    }

    // ---- the 150ms activate debounce ------------------------------------------
    property Timer activateDelay: Timer {
        interval: 150
        onTriggered: root.screenLocked = true
    }

    // ---- focus settle burst (niri can drop lock-surface focus right after lock/resume) ---
    // Bounded 5-tick burst avoids waking the CPU while locked overnight.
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

    // ---- logind PrepareForSleep(false) resume recovery (independent of swayidle) ---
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
                 && Quickshell.env("LME_SHELL_SETTINGS") !== "1"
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

    // ---- recovery across shell restarts --------------------------------------
    readonly property string sessionSocket: Quickshell.env("NIRI_SOCKET")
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
            // stock Quickshell forgets a write started inside its own load signal
            Qt.callLater(() => root.writeRecoveryState(root.screenLocked));
        }
    }

    // A lock persists the moment it engages; an unlock persists only through the
    // deliberate release paths (finishUnlock, deactivate, useFallbackLock). A hot
    // reload tears the engine down mid-lock and must never downgrade the file to
    // "unlocked" on the way out, or the reloaded shell abandons a still-locked
    // compositor session to niri's dead-locker screen (2026-11-16 deploy incident).
    onScreenLockedChanged: {
        if (screenLocked) {
            writeRecoveryState(true);
            startFocusBurst();
        } else {
            surfaceReady = false;
            focusBurstRemaining = 0;
        }
    }

    // ---- native router (PowerMenu "lock"; the backend stays the A/B fallback) --
    property CommandRunner fallbackLockTool: CommandRunner { }
    readonly property var handledActions: ["lock"]
    function handles(action) { return handledActions.includes(action); }
    function canRoute(action, payload, context) { return handles(action); }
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
