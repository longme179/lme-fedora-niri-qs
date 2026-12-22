pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Io
import "ActionPending.js" as Pending
import "DemoSnapshot.js" as DemoSnapshot
import "NativeCache.js" as NativeCache
import "NiriModel.js" as NiriModel

QtObject {
    id: root
    readonly property bool demo: SessionEnv.demo
    readonly property bool settingsApp: SessionEnv.settingsApp
    readonly property bool nativeSession: SessionEnv.liveSession
    property var snapshot: demo ? DemoSnapshot.initial() : ({})
    // Q2: native app list in real sessions (qml/services/LauncherState.qml)
    readonly property var apps: NativeState.apps(snapshot.apps)
    // Q2: native history store
    readonly property var launcherUsage: NativeState.usage(
        snapshot.launcherUsage,
        preferences.launcherRanking !== false
    )
    // Q3: native audio device inventory (AudioDeviceState.qml)
    readonly property var audioDevices: NativeState.audioDevices(snapshot.audioDevices)
    // Q3: native saved connections (NetworkInventoryState.qml)
    readonly property var networkConnections: NativeState.networkConnections(snapshot.networkConnections)
    readonly property var vpn: NativeState.vpn(snapshot.vpn)
    // Q4: native keybinding viewer (KeybindsState.qml)
    readonly property var keybinds: NativeState.keybinds(snapshot.keybinds)
    // Q4: native niri event-stream section (NiriState.qml)
    readonly property var niri: NativeState.niri(snapshot.niri, draggingWindow)
    readonly property var displays: {
        const base = NativeState.displays(snapshot.displays); // Q4: native display refresh (DisplayState.qml)
        const pPreview = (PlatformState.displays || {}).preview || {};
        const dPreview = (DisplayState.section || {}).preview || {};
        const dStatus = dPreview.status;
        const pDeadline = pPreview.deadline;
        const pExpired = typeof pDeadline === "number"
            && Number.isFinite(pDeadline)
            && (pDeadline > 1e12 ? pDeadline : pDeadline * 1000) <= Date.now();
        if (!demo && pPreview.status === "pending" && !pExpired && (!dStatus || dStatus === "pending")) {
            return Object.assign({}, base, {preview: pPreview});
        }
        return base;
    }
    // Q4: native mirroring (MirrorState.qml)
    readonly property var mirror: NativeState.mirror(snapshot.mirror)
    // Q4: native Night Light (NightLightState.qml)
    readonly property var nightLight: NativeState.nightLight(snapshot.nightLight)
    // Q4: native idle profiles (IdleState.qml)
    readonly property var idle: NativeState.idle(snapshot.idle)
    readonly property var system: demo ? (snapshot.system || {}) : (NativeState.baseSections || {})
    readonly property var recorder: !demo ? PlatformState.recording : (snapshot.recorder || {active: false})
    // Q5: native weather (WeatherState.qml); backend section stays the A/B window
    readonly property var weather: NativeState.weather(snapshot.weather)
    // Q5 leg 3: native search results (FileSearchState.qml); backend section stays the A/B window
    readonly property var fileSearch: NativeState.fileSearch(snapshot.fileSearch)
    readonly property var preferences: (!demo && StorageState.values)
        ? StorageState.values
        : (snapshot.preferences || {})
    readonly property var platform: !demo
        ? PlatformState.platform
        : (snapshot.platform || {niriVersion: "Checking…", popupBlurSupported: false})
    readonly property var batterySaver: !demo ? PlatformState.batterySaver : (snapshot.batterySaver || {})
    readonly property var wallpaperLibrary: !demo
        ? MediaOpsState.wallpaperLibrary
        : (snapshot.wallpaperLibrary || {entries: []})
    readonly property var palettePreview: !demo
        ? MediaOpsState.palettePreview
        : (snapshot.palettePreview || {colors: {}, path: ""})
    readonly property var paletteSinks: !demo ? MediaOpsState.paletteSinks : (snapshot.paletteSinks || {})
    readonly property var imageUtilities: !demo
        ? MediaOpsState.imageUtilities
        : (snapshot.imageUtilities || {themes: [], images: [], colors: []})
    readonly property var wallpaperTransitions: !demo
        ? MediaOpsState.wallpaperTransitions
        : (snapshot.wallpaperTransitions || ["fade"])
    readonly property var launchpadJobs: !demo ? LocalOpsState.launchpadJobs : (snapshot.launchpadJobs || {})
    readonly property var notificationHistory: !demo
        ? LocalOpsState.notificationHistory
        : (snapshot.notificationHistory || [])
    readonly property bool batterySaverActive: (root.batterySaver || {}).active === true
    readonly property bool reducedTransparency: preferences.reducedTransparency === true
    readonly property string shellName: preferences.shellName || "LME Shell"
    readonly property bool popupBlurEnabled: !demo
        && !batterySaverActive
        && !reducedTransparency
        && preferences.surfaceStyle !== "liquid"
        && preferences.popupBlur !== false
        && (root.platform || {}).popupBlurSupported === true
    readonly property bool liquidBlurEnabled: !demo
        && !batterySaverActive
        && !reducedTransparency
        && preferences.surfaceStyle === "liquid"
        && (root.platform || {}).popupBlurSupported === true
    readonly property bool barBlurEnabled: !demo
        && !batterySaverActive
        && !reducedTransparency
        && preferences.barBlur !== false
        && (root.platform || {}).popupBlurSupported === true
    readonly property var legacyPanels: [
        "launchpad",
        "launcher",
        "control",
        "power",
        "settings",
        "tray",
        "overview",
        "activity",
        "wifi"
    ]
    property string panelKind: "control"
    property bool launchpadOpen: false
    property bool launcherOpen: false
    property bool controlOpen: false
    property bool notificationsOpen: false
    property bool powerOpen: false
    property bool settingsOpen: false
    property string settingsPage: "appearance"
    property bool trayOpen: false
    property bool overviewOpen: false
    property bool catalogPanelOpen: false
    property bool activityOpen: false
    property bool wifiOpen: false
    property real activityAnchorX: -1
    property real activityAnchorWidth: 180
    property int controlTab: 0
    readonly property string controlTabId: ControlRegistry.tabForIndex(controlTab).id || ""

    function selectControlTab(id) {
        controlTab = ControlRegistry.indexForId(id);
    }

    property bool stayAwake: false
    onStayAwakeChanged: {
        if (backendReady && !settingsApp)
            run("idleInhibit", {value: stayAwake});
    }
    property bool draggingWindow: false
    property bool authenticationActive: false
    // INVARIANT: action ownership/pending state tracks JSON-lines requests/results.
    property var pendingActions: ({})
    property var pendingState: Pending.initial()
    property real trayAnchorX: -1
    readonly property bool panelOpen: catalogPanelOpen
        || launchpadOpen
        || launcherOpen
        || controlOpen
        || notificationsOpen
        || powerOpen
        || settingsOpen
        || trayOpen
        || overviewOpen
        || activityOpen
        || wifiOpen
    // Two-phase atomic panel swap: panelWillSwap fires before geometry mutates
    // (disabling resize behaviors), then panelSwap retires outgoing surfaces
    // and launches the newcomer's entrance once state bindings settle.
    property int panelWillSwap: 0
    property int panelSwap: 0
    property string nextPanelKind: ""
    property var panelScreen: null
    readonly property var activePanelScreen: {
        const ws = (!demo && !settingsApp && NiriState.section.available)
            ? (NiriState.workspaces || [])
            : ((niri || {}).workspaces || []);
        return NiriModel.resolveScreen(Quickshell.screens, panelScreen, ws);
    }
    property string statusMessage: ""
    property bool statusError: false
    property bool readyFallback: false
    readonly property bool backendReady: demo || StorageState.values !== null || readyFallback
    property Timer readyTimer: Timer {
        interval: 500
        onTriggered: root.readyFallback = true
    }

    Component.onCompleted: {
        OSDManager.enabled = Qt.binding(() => root.preferences.osdEnabled !== false);
        OSDManager.settingsApp = Qt.binding(() => root.settingsApp);
        OSDManager.outputPreference = Qt.binding(() => root.preferences.osdOutput || "focused");
        OSDManager.workspaces = Qt.binding(() => root.niri.workspaces || []);
        OSDManager.panelScreen = Qt.binding(() => root.activePanelScreen);

        VpnState.demo = Qt.binding(() => root.demo);
        VpnState.settingsApp = Qt.binding(() => root.settingsApp);
        VpnState.preferences = Qt.binding(() => root.preferences);
        VpnState.initialized = true;

        if (!root.demo) {
            PrivacyState.liveNative = Qt.binding(() => !root.demo && !root.settingsApp);
            PrivacyState.watching = Qt.binding(
                () => !root.demo
                    && !root.settingsApp
                    && (root.preferences.privacyIndicators !== false
                        || root.preferences.dndWhileSharing !== false)
            );
            PrivacyState.mirror = Qt.binding(() => root.mirror || ({}));
            PrivacyState.systemRecording = Qt.binding(() => (root.system || {}).recording || ({}));

            EqualizerState.backendReady = Qt.binding(() => root.backendReady);
            EqualizerState.animationsEnabled = Qt.binding(
                () => !root.batterySaverActive && root.preferences.animations !== false
            );
        }

        if (!root.demo && !root.settingsApp) {
            BluetoothState.preferredAdapter = Qt.binding(() => root.preferences.bluetoothAdapter || "");
            BluetoothState.pairingAllowed = Qt.binding(
                () => !root.demo && !root.settingsApp && root.preferences.bluetoothPairing !== false
            );

            NativeState.bluetoothAdapter = Qt.binding(() => root.preferences.bluetoothAdapter || "");

            LauncherState.terminal = Qt.binding(() => root.preferences.terminal || "kitty");
            LauncherState.launcherRanking = Qt.binding(() => root.preferences.launcherRanking !== false);
            LauncherState.vpnSplitMode = Qt.binding(() => root.preferences.vpnSplitMode || "off");
            LauncherState.vpnSplitApps = Qt.binding(() => root.preferences.vpnSplitApps || []);
            LauncherState.vpnAppRoutes = Qt.binding(() => root.preferences.vpnAppRoutes || ({}));
        }

        ImeState.imeIndicatorEnabled = Qt.binding(
            () => !root.demo && !root.settingsApp && root.preferences.imeIndicator !== false
        );

        if (FeatureCatalog.error && statusMessage === "") {
            statusMessage = FeatureCatalog.error;
            statusError = true;
        }
        if (!demo)
            readyTimer.start();
        if (backendReady && nativeSession) {
            syncNativeServices();
            checkPeripheralBatteries();
        }
    }

    property var wifiConsumers: []

    function watchWifi(consumer, enabled) {
        if (enabled && !wifiConsumers.includes(consumer))
            wifiConsumers = [...wifiConsumers, consumer];
        else if (!enabled)
            wifiConsumers = wifiConsumers.filter(item => item !== consumer);
        const watching = wifiConsumers.length > 0;
        if (!demo && !settingsApp)
            NetworkState.watching = watching; // Q3: native scanner + list gating (A6)
    }

    onBackendReadyChanged: {
        if (backendReady && stayAwake && !settingsApp)
            run("idleInhibit", {value: true});
        if (backendReady && nativeSession) {
            syncNativeServices();
            checkPeripheralBatteries();
        }
    }

    property var lastResult: null
    onLastResultChanged: {
        if (lastResult)
            EqualizerState.handleResult(lastResult);
    }
    signal notificationMarkReadRequested()
    signal localNotificationRequested(string title, string body)
    property var wifiResult: null
    property int lastFocusedWindowId: -1
    readonly property var niriWindows: niri.windows || []
    onNiriWindowsChanged: {
        const focused = niriWindows.find(w => w.is_focused);
        if (focused && focused.id !== undefined)
            lastFocusedWindowId = Number(focused.id);
        else if (lastFocusedWindowId >= 0 && !niriWindows.some(w => Number(w.id) === lastFocusedWindowId))
            lastFocusedWindowId = -1;
    }
    readonly property string focusedTitle: {
        const windows = niriWindows;
        const focused = windows.find(w => w.is_focused)
            || ((panelOpen || authenticationActive) && lastFocusedWindowId >= 0
                ? windows.find(w => Number(w.id) === lastFocusedWindowId)
                : null);
        return focused && focused.title ? focused.title : root.shellName;
    }

    function isPanelOpen(name) {
        return FeatureCatalog.panel(name)
            ? catalogPanelOpen && panelKind === name
            : root[name + "Open"] === true;
    }

    function closePanels(exceptProp) {
        if (exceptProp !== "catalogPanelOpen") catalogPanelOpen = false;
        if (exceptProp !== "launchpadOpen") launchpadOpen = false;
        if (exceptProp !== "launcherOpen") launcherOpen = false;
        if (exceptProp !== "controlOpen") controlOpen = false;
        if (exceptProp !== "notificationsOpen") notificationsOpen = false;
        if (exceptProp !== "powerOpen") powerOpen = false;
        if (exceptProp !== "settingsOpen") settingsOpen = false;
        if (exceptProp !== "trayOpen") trayOpen = false;
        if (exceptProp !== "overviewOpen") overviewOpen = false;
        if (exceptProp !== "activityOpen") activityOpen = false;
        if (exceptProp !== "wifiOpen") wifiOpen = false;
    }

    function togglePanel(name, screen) {
        if (authenticationActive)
            return;
        if (name === "settings" && !demo && !settingsApp) {
            openSettingsPage("appearance");
            return;
        }
        if (FeatureCatalog.panel(name)) {
            const wasOpen = isPanelOpen(name);
            const replacing = panelOpen && !wasOpen;
            if (wasOpen) {
                closePanels();
                return;
            }
            nextPanelKind = name;
            if (replacing)
                panelWillSwap++;
            if (screen)
                panelScreen = screen;
            else if (!replacing)
                panelScreen = null;
            panelKind = name;
            catalogPanelOpen = true;
            if (name === "notifications") {
                notificationsOpen = true;
                notificationMarkReadRequested();
            }
            closePanels(name === "notifications" ? "notificationsOpen" : "catalogPanelOpen");
            if (name === "notifications")
                catalogPanelOpen = true;
            if (replacing)
                panelSwap++;
            nextPanelKind = "";
            return;
        }
        const key = name + "Open";
        if (!legacyPanels.includes(name))
            return;
        const wasOpen = root[key];
        const replacing = panelOpen && !wasOpen;
        if (wasOpen) {
            closePanels();
            return;
        }
        nextPanelKind = name;
        if (replacing)
            panelWillSwap++;
        if (screen)
            panelScreen = screen;
        else if (!replacing)
            panelScreen = null;
        if (name !== "activity")
            panelKind = name;
        root[key] = true;
        closePanels(key);
        if (notificationsOpen)
            notificationMarkReadRequested();
        if (replacing)
            panelSwap++;
        nextPanelKind = "";
    }

    function settingsPageAvailable(page) {
        return ["appearance", "elements", "topbar", "controlLayout", "display", "behavior"].includes(page)
            || (FeatureCatalog.data.settingsPage || []).some(entry => entry.key === page);
    }

    function featureEnabled(id) {
        return FeatureCatalog.featureEnabled(id);
    }

    function openSettingsPage(page) {
        if (!settingsPageAvailable(page))
            return;
        closePanels();
        settingsPage = page;
        if (demo) {
            panelKind = "settings";
            settingsOpen = true;
        } else if (!settingsProcess.running) {
            settingsProcess.running = true;
        }
    }

    function appIcon(icon) {
        if (!icon)
            return "";
        if (icon.startsWith("/"))
            return "file://" + icon;
        return NativeCache.cachedAppIcon(icon, name => Quickshell.iconPath(name, true));
    }

    function workspacesFor(screen) {
        if (!demo && !settingsApp && NiriState.section.available) {
            const list = NiriState.workspaces || [];
            return !screen ? list : list.filter(w => !w.output || w.output === screen.name);
        }
        return (niri.workspaces || [])
            .filter(w => !screen || !w.output || w.output === screen.name)
            .slice()
            .sort((a, b) =>
                String(a.output || "").localeCompare(String(b.output || ""))
                || Number(a.idx) - Number(b.idx)
                || Number(a.id) - Number(b.id)
            );
    }

    function windowIcon(window) {
        return NativeCache.cachedWindowIcon(window ? window.app_id : "", apps, appIcon);
    }

    function nativeOverview() {
        if (demo) {
            togglePanel("overview");
            return;
        }
        closePanels();
        nativeOverviewDelay.restart();
    }

    // A capture attempt while the session is locked parks in the two timers
    // below: the deadline bump has already raised the lock surface's capture
    // notice, and flameshot is never spawned while locked.
    property bool overlayVisible: false
    property real captureDeadline: 0
    onOverlayVisibleChanged: {
        if (!overlayVisible && !panelOpen && panelScreen)
            panelScreen = null;
    }
    property real recordDeadline: 0
    property var recordingRequest: ({})

    function startRecording(request) {
        if (demo || authenticationActive)
            return;
        closePanels();
        captureDelay.stop();
        statusMessage = "";
        recordingRequest = request;
        recordDeadline = Date.now() + 3000;
        recordDelay.restart();
    }

    property Timer recordDelay: Timer {
        interval: 80
        onTriggered: {
            if (LockState.locked)
                return;
            if (root.authenticationActive)
                return;
            if (root.panelOpen)
                return;
            if (root.overlayVisible) {
                if (Date.now() < root.recordDeadline) {
                    restart();
                } else {
                    root.statusMessage = "Recording cancelled: the overlay did not close";
                    root.statusTimer.restart();
                }
                return;
            }
            root.run("recordStart", root.recordingRequest);
        }
    }
    property string captureMode: "screen"
    property real captureStartedAt: 0
    signal captureSaved(real startedAt)

    function takeScreenshot(mode) {
        if (!['screen', 'area', 'window'].includes(mode) || demo || authenticationActive || shooter.running)
            return;
        closePanels();
        recordDelay.stop();
        statusMessage = "";
        captureMode = mode;
        captureDeadline = Date.now() + 3000;
        captureDelay.restart();
    }

    function launchFlameshot() {
        if (LockState.locked || demo || authenticationActive || shooter.running)
            return;
        captureDeadline = Date.now() + 3000;
        captureStartedAt = Date.now();
        if (captureMode === "window") {
            shooter.command = [
                "sh",
                "-c",
                "umask 077; mkdir -p \"$HOME/Pictures/Screenshots\"; exec niri msg action screenshot-window --write-to-disk true --path \"$HOME/Pictures/Screenshots/window-$(date +%Y%m%d-%H%M%S).png\""
            ];
        } else {
            const mode = captureMode === "area" ? "gui" : "full";
            shooter.command = [
                "sh",
                "-c",
                "umask 077; mkdir -p \"$HOME/Pictures/Screenshots\"; exec env XDG_CURRENT_DESKTOP=sway flameshot " + mode + " -p \"$HOME/Pictures/Screenshots\""
            ];
        }
        shooter.running = true;
    }

    property Timer captureDelay: Timer {
        interval: 250
        onTriggered: {
            if (LockState.locked)
                return;
            if (root.authenticationActive)
                return;
            if (root.panelOpen)
                return;
            if (root.overlayVisible) {
                if (Date.now() < root.captureDeadline) {
                    restart();
                } else {
                    root.statusMessage = "Capture cancelled: the overlay did not close";
                    root.statusTimer.restart();
                }
                return;
            }
            root.launchFlameshot();
        }
    }
    // Capture re-entrancy follows the flameshot process itself, so an Escape
    // exit clears it without a manual flag. The deadline is cleared on exit so
    // the lock notice only rides an actual attempt.
    property Process shooter: Process {
        onExited: exitCode => {
            root.captureDeadline = 0;
            if (exitCode !== 0) {
                root.statusMessage = root.captureMode === "window"
                    ? "Window screenshot failed. Focus a window and try again."
                    : "Screenshot failed. Install Flameshot or check the shell log.";
                root.statusError = true;
                root.statusTimer.restart();
                return;
            }
            root.captureSaved(root.captureStartedAt);
        }
    }
    // Q3 native router — the write families (plan §5 Q3). Real sessions route a family's
    // action names to the owning service's native calls (Pending sequencing unchanged so
    // busy/status UX is identical); fixture modes keep the backend round-trip, and real
    // sessions a service cannot serve natively fall back to the backend registry.
    readonly property var nativeMutationActions: [
        "wifiConnect",
        "wifiSaved",
        "wifiDisconnect",
        "wifiForget",
        "wifiToggle",
        "networkConnect",
        "networkDisconnect",
        "networkHotspotStart",
        "networkEdit"
    ]

    function nativeOwner(action) {
        if (NetworkInventoryState.handles(action)) return NetworkInventoryState;
        if (AudioDeviceState.handles(action)) return AudioDeviceState;
        if (KeybindsState.handles(action)) return KeybindsState; // Q4: keybinding viewer
        if (DisplayState.handles(action)) return DisplayState; // Q4: display refresh
        if (MirrorState.handles(action)) return MirrorState; // Q4: display mirroring
        if (NightLightState.handles(action)) return NightLightState; // Q4: Night Light retry
        if (IdleState.handles(action)) return IdleState; // Q4: idle refresh + inhibit
        // Q5: search/detect/refresh; Q6 leg 1: select writes preferences through StorageState
        if (WeatherState.handles(action)) return WeatherState;
        // Q5 leg 2: daemon status/ensure + the playlist advance (settingsApp routes wallpaperNext to MediaOpsState)
        if (WallpaperState.handles(action) && !(settingsApp && action === "wallpaperNext")) return WallpaperState;
        // Q5 leg 3b: the eq staging machine + daemon runner + test tone
        if (EqualizerState.handles(action)) return EqualizerState;
        if (VpnState.handles(action)) return VpnState;
        if (settingsApp) return null;
        if (NetworkState.handles(action)) return NetworkState;
        if (AudioState.handles(action)) return AudioState;
        if (BluetoothState.handles(action)) return BluetoothState;
        if (PowerState.handles(action)) return PowerState;
        if (WindowState.handles(action)) return WindowState; // Q4: compositor window/workspace actions
        if (ImeState.handles(action)) return ImeState; // Q4: input-method name
        // Q5 leg 3: the search worker + fileOpen entry validation
        if (FileSearchState.handles(action)) return FileSearchState;
        if (LockState.handles(action)) return LockState; // Native session lock
        return null;
    }

    // The inventory families' pending gates: one audio operation at a time
    // (bluetoothDevice included — a route may target its card), and the connection actions
    // block each other including refresh/plan (mutations also block wifi work below).
    function inventoryBusy(action) {
        const audioFamily = [
            "audioDevicesRefresh",
            "audioPort",
            "audioProfile",
            "audioRoute",
            "bluetoothDevice"
        ];
        const connections = [
            "networkRefresh",
            "networkConnect",
            "networkDisconnect",
            "networkHotspotPlan",
            "networkHotspotStart",
            "networkEdit"
        ];
        if (audioFamily.indexOf(action) >= 0 && audioFamily.some(name => pendingActions[name]))
            return "An audio device operation is already running";
        if (connections.indexOf(action) >= 0 && connections.some(name => pendingActions[name]))
            return "This operation is already running";
        return "";
    }

    function run(action, payload) {
        // Release the layer-shell keyboard grab before any external agent opens.
        // The built-in Polkit agent also closes panels for requests from apps.
        if (
            ((action === "imageOpen" || action === "chargeMode") && !demo)
            || [
                "suspend",
                "networkConnect",
                "networkDisconnect",
                "networkHotspotStart",
                "networkEdit",
                "vpnKillSwitch",
                "vpnAppSplitApply",
                "vpnMultiSplitApply",
                "vpnAppSplitClear",
                "vpnWgStats",
                "vpnInstallHelper"
            ].includes(action)
        ) {
            closePanels();
        }
        if (demo) {
            const applied = DemoSnapshot.apply(snapshot, action, payload);
            snapshot = applied.snapshot;
            lastResult = applied.result;
            if (String(action).startsWith("wifi"))
                wifiResult = applied.result;
            if (applied.result.message && (!applied.result.ok || !routineActions.includes(action))) {
                statusMessage = applied.result.message;
                statusError = !applied.result.ok;
                statusTimer.restart();
            }
            return true;
        }
        if (action === "controlsRefresh") {
            PlatformState.probeSystem();
            nativeDone(action, true, "");
            return true;
        }
        if (action === "refresh") {
            StorageState.refresh();
            PlatformState.refresh();
            PlatformState.probeSystem();
            nativeDone(action, true, "");
            return true;
        }
        let owner = StorageState.handles(action) ? StorageState : nativeOwner(action);
        if (!owner) {
            if (MediaOpsState.handles(action)) {
                owner = MediaOpsState;
            } else if (PlatformState.handles(action)) {
                owner = PlatformState;
            } else if (
                LocalOpsState.handles(action)
                && (!settingsApp
                    || action === "launchpadRun"
                    || action === "launcherHistoryClear"
                    || action === "notifyTest")
            ) {
                owner = LocalOpsState;
            }
        }
        if (owner) {
            const context = {
                system: system,
                niri: niri,
                preferences: preferences,
                status: message => {
                    statusMessage = message;
                    statusError = false;
                    statusTimer.restart();
                }
            };
            const busy = inventoryBusy(action)
                || (nativeMutationActions.includes(action)
                    && nativeMutationActions.some(name => pendingActions[name])
                    ? "This operation is already running"
                    : "");
            if (busy) {
                statusMessage = busy;
                statusError = true;
                statusTimer.restart();
                return false;
            }
            let sent;
            try {
                sent = Pending.sent(pendingState, action);
            } catch (error) {
                statusMessage = String(error);
                statusError = true;
                statusTimer.restart();
                return false;
            }
            pendingState = sent;
            pendingActions = sent.pending;
            const reqSerial = sent.serial;
            owner.perform(
                action,
                payload || {},
                (ok, message, extra) => nativeDone(action, ok, message, extra, reqSerial),
                context
            );
            return true;
        }
        console.warn("ShellState: Action unavailable:", action);
        statusMessage = "Action unavailable: " + action;
        statusError = true;
        statusTimer.restart();
        return false;
    }

    // Settle a natively-served action: update Pending state and surface result/toast.
    readonly property var routineActions: [
        "calculate",
        "notificationSave",
        "displayRefresh",
        "controlsRefresh",
        "audioDevicesRefresh",
        "networkRefresh",
        "networkHotspotPlan",
        "vpnRefresh",
        "keybindRefresh",
        "idleRefresh",
        "idleInhibit",
        "platformRefresh",
        "nightLightRefresh",
        "mirrorRefresh",
        "ready",
        "volume",
        "mute",
        "micVolume",
        "micMute",
        "brightness",
        "bluetoothDevice",
        "focusWindow",
        "workspace",
        "moveWindow",
        "nativeOverview",
        "weatherSearch",
        "weatherDetect",
        "weatherRefresh",
        "fileSearch",
        "notesInit",
        "recordStart",
        "inputMethod",
        "eqGet",
        "lock"
    ]

    function nativeDone(action, ok, message, extra, serial) {
        pendingState = Pending.settled(pendingState, action, serial);
        pendingActions = pendingState.pending;
        const result = Object.assign({action: action, ok: ok, message: message, pending: false}, extra || {});
        lastResult = result;
        if (action === "nativeOverview" && !ok)
            togglePanel("overview");
        if (String(action).startsWith("wifi"))
            wifiResult = result;
        if (ok && (action === "chargeMode" || action === "bluetoothToggle"))
            PlatformState.probeSystem();
        if (message && (!ok || (!routineActions.includes(action) && (!settingsApp || action !== "setting")))) {
            statusMessage = message;
            statusError = !ok;
            statusTimer.restart();
        }
    }

    readonly property bool acOnline: (system.battery || {}).acOnline === true
    readonly property var peripheralList: system.peripheralBatteries || []

    function niriOutputNames() {
        const ws = (!demo && !settingsApp && NiriState.section.available)
            ? (NiriState.workspaces || [])
            : ((niri || {}).workspaces || []);
        const seen = {};
        const out = [];
        for (let i = 0; i < ws.length; i++) {
            const name = ws[i] && ws[i].output;
            if (name && !seen[name]) {
                seen[name] = true;
                out.push(name);
            }
        }
        return out;
    }

    function syncWallpaper() {
        if (!nativeSession || !backendReady)
            return;
        WallpaperState.sync(
            preferences,
            niriOutputNames(),
            batterySaverActive,
            (key, value, token) => run("setting", {key: key, value: value, token: token}),
            (action, payload) => run(action, payload)
        );
    }

    function syncNightLight() {
        if (!nativeSession || !backendReady)
            return;
        NightLightState.sync(
            preferences,
            ((WeatherState.section || {}).location) || ((snapshot.weather || {}).location) || null
        );
    }

    function syncNativeServices() {
        if (!nativeSession || !backendReady)
            return;
        WeatherState.sync(preferences);
        syncWallpaper();
        syncNightLight();
        IdleState.sync(preferences, acOnline);
        if ((MirrorState.section || {}).active)
            MirrorState.recheck(preferences);
    }

    function checkPeripheralBatteries() {
        if (demo || settingsApp || !backendReady)
            return;
        const low = PeripheralBatteries.check(
            peripheralList,
            preferences.peripheralBatteryAlerts !== false,
            preferences.peripheralBatteryThreshold
        );
        if (low.length) {
            localNotificationRequested(
                "Device battery low",
                low.map(device => device.name + " · " + Math.round(device.percentage) + "%").join("\n")
            );
        }
    }

    onPreferencesChanged: {
        if (nativeSession && backendReady)
            syncNativeServices();
        checkPeripheralBatteries();
    }
    onBatterySaverActiveChanged: {
        if (nativeSession && backendReady)
            syncWallpaper();
    }
    onAcOnlineChanged: {
        if (nativeSession && backendReady)
            IdleState.sync(preferences, acOnline);
    }
    onPeripheralListChanged: checkPeripheralBatteries()

    property Connections nativeSyncLinks: Connections {
        target: NiriState
        function onWorkspacesChanged() {
            root.syncWallpaper();
        }
    }
    property Connections weatherSyncLink: Connections {
        target: WeatherState
        function onSectionChanged() {
            root.syncNightLight();
        }
    }
    property Connections mirrorScreenLink: Connections {
        target: Quickshell
        function onScreensChanged() {
            if (root.panelScreen) {
                const screens = Quickshell.screens;
                let alive = false;
                if (screens) {
                    for (let i = 0; i < screens.length; i++) {
                        if (screens[i] === root.panelScreen) {
                            alive = true;
                            break;
                        }
                    }
                }
                if (!alive)
                    root.panelScreen = null;
            }
            if (root.nativeSession && (MirrorState.section || {}).active)
                MirrorState.recheck(root.preferences);
        }
    }

    property Connections featureCatalogLink: Connections {
        target: FeatureCatalog
        function onDiagnosticError(message) {
            root.statusMessage = message;
            root.statusError = true;
        }
    }
    property Connections launcherLink: Connections {
        target: LauncherState
        function onLaunchRequested(id) {
            root.run("launch", {id: id});
        }
        function onLaunchError(message) {
            root.statusMessage = message;
            root.statusError = true;
            root.statusTimer.restart();
        }
    }
    property Connections equalizerLink: Connections {
        target: EqualizerState
        function onActionRequested(action, payload) {
            root.run(action, payload);
        }
    }
    property Connections vpnPresetsLink: Connections {
        target: VpnState
        function onPresetsMerged(items) {
            if (!Array.isArray(items) || !items.length)
                return;
            const current = Array.isArray(root.preferences.vpnCountryPresets)
                ? root.preferences.vpnCountryPresets.slice()
                : [];
            for (let i = 0; i < items.length; i++) {
                const it = items[i];
                if (!it || !it.profileUuid)
                    continue;
                const idx = current.findIndex(
                    p => p && (p.profileUuid === it.profileUuid || p.id === it.id)
                );
                if (idx >= 0)
                    current[idx] = it;
                else
                    current.push(it);
            }
            root.run("setting", {key: "vpnCountryPresets", value: current.slice(0, 64)});
        }
    }
    property Connections audioOsd: Connections {
        target: AudioState
        function onOsd(volume, muted) {
            OSDManager.show(muted ? "Muted" : "Volume", muted ? 0 : volume);
        }
        function onBrightnessWritten(percent) {
            PlatformState.brightness = {available: true, percent: percent};
            OSDManager.show("Brightness", percent);
        }
    }
    property Process settingsProcess: Process {
        command: [
            "env",
            "LME_SHELL_ENTRY=" + Quickshell.shellPath("shell.qml"),
            "bash",
            Quickshell.shellPath("scripts/settings.sh"),
            "--daemonize",
            "--page",
            root.settingsPage
        ]
        stdout: SplitParser {
            onRead: data => console.log("Settings:", data)
        }
        stderr: SplitParser {
            onRead: data => console.warn("Settings:", data)
        }
        onExited: exitCode => {
            if (exitCode !== 0) {
                root.statusMessage = "Settings could not be opened. Check the shell log.";
                root.statusError = true;
                root.statusTimer.restart();
            }
        }
    }
    property Timer statusTimer: Timer {
        interval: 4500
        onTriggered: root.statusMessage = ""
    }
    property Timer nativeOverviewDelay: Timer {
        interval: 80
        onTriggered: root.run("nativeOverview")
    }
}
