// SPDX-License-Identifier: AGPL-3.0-or-later
// Adapted from iNiR Lock.qml @ edca6cc (GPL-3.0).
// REL: qml/services/LockState.qml, qml/features/lock/LockSurface.qml
pragma ComponentBehavior: Bound
import QtQuick
import Quickshell.Wayland
import "../../services"

QtObject {
    id: root

    property Binding keyringPolicy: Binding {
        target: LockState
        property: "keyringEnabled"
        value: ShellState.preferences.lockKeyringUnlock !== false
    }

    property Loader lockLoader: Loader {
        active: LockState.enabled && LockState.wayland
        sourceComponent: lockComponent
    }

    property Component lockComponent: Component {
        id: lockComponent
        WlSessionLock {
            id: lock
            locked: LockState.screenLocked
            property int readySurfaces: 0
            onSecureChanged: LockState.secure = lock.secure
            onReadySurfacesChanged: LockState.surfaceReady = readySurfaces > 0

            WlSessionLockSurface {
                id: lockSurface
                color: "#22212c"
                property bool countedReady: false
                Component.onDestruction: {
                    if (countedReady) {
                        countedReady = false;
                        lock.readySurfaces = Math.max(0, lock.readySurfaces - 1);
                    }
                }

                Loader {
                    id: surfaceLoader
                    anchors.fill: parent
                    active: LockState.screenLocked
                    sourceComponent: lockSurfaceComponent
                    onStatusChanged: {
                        if (status !== Loader.Ready && lockSurface.countedReady) {
                            lockSurface.countedReady = false;
                            lock.readySurfaces = Math.max(0, lock.readySurfaces - 1);
                        }
                        if (status === Loader.Error) {
                            console.error("[LockMechanism] lock surface failed to load");
                            LockState.useFallbackLock();
                        }
                    }
                    onLoaded: {
                        if (item) {
                            if (lock.readySurfaces === 0)
                                item.forceActiveFocus();
                            fallbackTimer.stop();
                            Qt.callLater(() => {
                                if (LockState.screenLocked && surfaceLoader.item && !lockSurface.countedReady) {
                                    lockSurface.countedReady = true;
                                    lock.readySurfaces++;
                                }
                            });
                        }
                    }
                }

                Component {
                    id: lockSurfaceComponent
                    LockSurface { context: LockState.lockContext }
                }

                Timer {
                    id: fallbackTimer
                    interval: 2000
                    running: LockState.screenLocked && !surfaceLoader.item
                    onTriggered: {
                        console.warn("[LockMechanism] lock surface never loaded; falling back");
                        LockState.useFallbackLock();
                    }
                }

                Connections {
                    target: LockState
                    function onScreenLockedChanged() {
                        if (LockState.screenLocked && surfaceLoader.item)
                            Qt.callLater(() => { if (LockState.screenLocked && surfaceLoader.item) surfaceLoader.item.forceActiveFocus(); });
                    }
                }
            }
        }
    }

    property Connections loaderWatch: Connections {
        target: root.lockLoader
        function onItemChanged() {
            if (!root.lockLoader.item) {
                LockState.secure = false;
                LockState.surfaceReady = false;
            }
        }
        function onActiveChanged() {
            if (!root.lockLoader.active) {
                LockState.secure = false;
                LockState.surfaceReady = false;
            }
        }
    }

    property Connections powerWatch: Connections {
        target: LockState
        function onPowerActionRequested(action) { ShellState.run(action); }
        function onIdleInhibitRequested() { ShellState.run("idleInhibit", {value: true}); }
    }
}
