//@ pragma UseQApplication
//@ pragma Env QT_QUICK_CONTROLS_STYLE=Basic
//@ pragma Env QS_NO_RELOAD_POPUP=1
pragma ComponentBehavior: Bound
import QtQuick
import Quickshell
import Quickshell.Io
import Quickshell.Wayland
import "qml/services"
import "qml/theme"
import "qml/components"
import "qml/features/lock"
import "qml/panels"
import "qml/auth"

ShellRoot {
    id: root
    readonly property string screenshotPath: Quickshell.env("LME_SHELL_SCREENSHOT") || ""
    readonly property bool preview: SessionEnv.preview // scripts/start.sh --preview
    readonly property var centeredLegacyPanels: ["launchpad", "launcher", "power", "overview"]

    function isCenteredPanel(kind) {
        return FeatureCatalog.panel(kind)?.centered === true || centeredLegacyPanels.includes(kind);
    }

    FeatureBootstrap {} // Feature catalog/bootstrap init before live UI surfaces.
    // Arm the lock from the first frame (recovery re-lock + `lock` IPC); inert when gated.
    LockMechanism {}

    LazyLoader {
        id: authentication
        active: !ShellState.demo // Auth agent runs only in live session, not demo/preview.
        component: AuthenticationAgent {}
    }

    IpcHandler {
        target: "shell" // IPC surface for external toggles/scripts; keep names stable.

        function toggle(panel: string): void {
            ShellState.togglePanel(panel);
        }

        function desktopEdit(): bool {
            if (!DesktopState.enabled)
                return false;
            DesktopState.editing = !DesktopState.editing;
            return true;
        }

        function close(): void {
            ShellState.closePanels();
        }

        function mirrorStatus(): string {
            return JSON.stringify(ShellState.mirror || {});
        }

        function mirrorStart(source: string, target: string): bool {
            if (!ShellState.backendReady)
                return false;
            ShellState.run("mirrorStart", {source: source, target: target});
            return true;
        }

        function mirrorStop(): bool {
            if (!ShellState.backendReady)
                return false;
            ShellState.run("mirrorStop");
            return true;
        }

        function idleStatus(): string {
            return JSON.stringify(ShellState.idle || {});
        }

        function mediaStatus(): string {
            const player = ActivityState.player;
            return JSON.stringify({
                demo: ShellState.demo,
                player: player?.dbusName || "",
                playing: ActivityState.playing,
                positionSupported: player?.positionSupported ?? false,
                lengthSupported: player?.lengthSupported ?? false,
                position: player?.position ?? 0,
                duration: player?.lengthSupported ? player.length : 0,
                mediaWave: Theme.mediaWave,
                animations: Theme.animations
            });
        }

        function nightLightStatus(): string {
            return JSON.stringify(ShellState.nightLight || {});
        }

        function retryNightLight(): void {
            ShellState.run("nightLightRefresh");
        }

        function capture(mode: string): void {
            ShellState.takeScreenshot(mode);
        }

        function refresh(): void {
            ShellState.run("refresh");
        }

        function authenticationStatus(): string {
            return ShellState.demo
                ? "disabled in demo"
                : authentication.item && authentication.item.registered
                    ? "registered"
                    : "not registered; check the shell log and other session agents";
        }
    }

    Binding {
        target: ShellState
        property: "overlayVisible"
        value: overlay.surfaceLive
    }

    Variants {
        model: root.preview ? [] : Quickshell.screens
        delegate: Scope {
            id: screenScope
            required property var modelData
            PanelWindow {
                id: barWindow
                screen: screenScope.modelData
                anchors {
                    top: !Theme.barBottom
                    bottom: Theme.barBottom
                    left: true
                    right: true
                }
                // Shadow flight envelope: reserve the pill shadow padding inside the layer
                // surface on every side so the drop shadow is never clipped; collapses when off.
                margins {
                    left: Theme.barWindowSideMargin
                    right: Theme.barWindowSideMargin
                    top: Theme.barWindowTopMargin
                    bottom: 0
                }
                implicitHeight: Theme.barWindowHeight
                exclusiveZone: Theme.barHeight + (
                    Theme.barBottom
                        ? Theme.barTopMargin
                        : Theme.barTopMargin - Theme.barWindowTopMargin
                )
                color: "transparent"
                WlrLayershell.namespace: "lme-bar"
                WlrLayershell.keyboardFocus: WlrKeyboardFocus.None
                BackgroundEffect.blurRegion: visible && ShellState.barBlurEnabled ? bar.blurRegion : null
                mask: bar.inputMask
                Bar {
                    id: bar
                    anchors.top: parent.top
                    anchors.left: parent.left
                    anchors.right: parent.right
                    // Offset the window growth so pills keep their screen position.
                    anchors.topMargin: Theme.barBottom
                        ? Theme.barShadowPad
                        : Theme.barTopMargin - Theme.barWindowTopMargin
                    anchors.leftMargin: Theme.barSideMargin - Theme.barWindowSideMargin
                    anchors.rightMargin: Theme.barSideMargin - Theme.barWindowSideMargin
                    height: Theme.barHeight
                    screenInfo: screenScope.modelData
                    windowInfo: barWindow
                }
                IdleInhibitor {
                    window: barWindow
                    enabled: ShellState.stayAwake && !ShellState.demo
                }
            }
        }
    }

    PanelWindow {
        id: liquidScrim
        screen: overlay.screen
        visible: !root.preview
            && !ShellState.authenticationActive
            && overlay.surfaceLive
            && ShellState.liquidBlurEnabled
        anchors {
            top: true
            bottom: true
            left: true
            right: true
        }
        color: "transparent"
        exclusionMode: ExclusionMode.Ignore
        WlrLayershell.layer: WlrLayer.Top
        WlrLayershell.namespace: "lme-overlay"
        WlrLayershell.keyboardFocus: WlrKeyboardFocus.None
        mask: Region {
            item: ShellState.panelOpen ? liquidScrim.contentItem : null
        }
        MouseArea {
            anchors.fill: parent
            onClicked: ShellState.closePanels()
        }
    }

    PanelWindow {
        id: overlay
        screen: ShellState.activePanelScreen
        // Keep the layer surface mapped for the whole session: re-mapping re-attaches
        // every retained item (~700ms of binding churn before each reopen). While idle it
        // shrinks to a 1x1 transparent, input-transparent sliver.
        visible: !root.preview && !ShellState.authenticationActive
        readonly property bool surfaceLive: ShellState.panelOpen
            || (activityIsland.mounted && !activityIsland.dormant && !activityIsland.warmupActive)
            || (panelLoader.active && !panelLoader.dormant)
        // Non-xray blur captures the native surface; reserve the flight envelope, not the whole output.
        readonly property rect viewport: {
            const w = screen ? screen.width : 1920;
            const h = screen ? screen.height : 1080;
            if (!surfaceLive && !activityIsland.warmupActive && !panelLoader.warmupActive)
                return Qt.rect(0, 0, 1, 1);
            if (!ShellState.liquidBlurEnabled || GlassState.hasModalFor(overlay))
                return Qt.rect(0, 0, w, h);
            const frames = [];
            const liquidPad = Theme.liquidBlend ? Math.ceil(activityIsland.liquidSmoothFactor) : 0;
            function reserve(x, y, width, height, edge) {
                const px = (edge < 0 ? Math.max(48, width * .12) : (edge < 2 ? width * .25 : 0) + 32) + liquidPad;
                const py = (edge < 0 ? Math.max(48, height * .12) : (edge >= 2 ? height * .25 : 0) + 32) + liquidPad;
                frames.push({
                    left: edge === 0 ? 0 : x - px,
                    right: edge === 1 ? w : x + width + px,
                    top: edge === 2 ? 0 : y - py,
                    bottom: edge === 3 ? h : y + height + py
                });
            }
            if (activityIsland.mounted && !activityIsland.dormant || activityIsland.warmupActive) {
                const width = activityIsland.expandedWidth;
                const height = activityIsland.expandedHeight;
                const anchor = ShellState.activityAnchorX >= 0 ? ShellState.activityAnchorX : w / 2;
                const x = Math.max(
                    activityIsland.sideInset,
                    Math.min(w - width - activityIsland.sideInset, anchor - width / 2)
                );
                reserve(
                    x,
                    Theme.barBottom ? h - activityIsland.edgeInset - height : activityIsland.edgeInset,
                    width,
                    height,
                    Theme.barBottom ? 3 : 2
                );
            }
            if (panelLoader.mounted && !panelLoader.dormant) {
                const morphSession = Theme.panelSwapMode === "morph" && !panelLoader.trayPanel;
                const minW = morphSession ? Math.min(w - 32, panelLoader.centered ? 720 : 620) : 0;
                const minH = morphSession
                    ? Math.min(h - Theme.panelTopMargin - 16, panelLoader.centered ? 620 : 760)
                    : 0;
                const pw = morphSession
                    ? Math.max(panelLoader.morphEnvelopeWidth, panelLoader.targetWidth, minW)
                    : (panelLoader.morphEnvelopeWidth > 0
                        ? Math.max(panelLoader.morphEnvelopeWidth, panelLoader.targetWidth)
                        : panelLoader.width);
                const ph = morphSession
                    ? Math.max(panelLoader.morphEnvelopeHeight, panelLoader.targetHeight, minH)
                    : (panelLoader.morphEnvelopeHeight > 0
                        ? Math.max(panelLoader.morphEnvelopeHeight, panelLoader.targetHeight)
                        : panelLoader.height);
                const useStableBounds = morphSession
                    || panelLoader.morphEnvelopeWidth > 0
                    || panelLoader.morphEnvelopeHeight > 0;
                const px = useStableBounds
                    ? (panelLoader.centered
                        ? (w - pw) / 2
                        : ShellState.panelKind === "tray" && ShellState.trayAnchorX >= 0
                            ? Math.max(14, Math.min(w - pw - 14, ShellState.trayAnchorX - pw))
                            : w - pw - 14)
                    : panelLoader.x;
                const py = useStableBounds
                    ? (panelLoader.centered
                        ? (Theme.barBottom
                            ? Math.max(8, (h - Theme.panelTopMargin - ph) / 2)
                            : Math.max(
                                Theme.panelTopMargin,
                                Theme.panelTopMargin + (h - Theme.panelTopMargin - ph) / 2
                            ))
                        : Theme.barBottom ? h - ph - Theme.panelTopMargin : Theme.panelTopMargin)
                    : panelLoader.y;
                reserve(px, py, pw, ph, panelLoader.localReveal ? -1 : panelLoader.travelEdge);
            }
            if (panelLoader.warmupActive && panelLoader.mounted && panelLoader.item) {
                const cw = Math.min(
                    panelLoader.item.implicitWidth || panelLoader.rememberedWidth || 400,
                    w - 32
                );
                const ch = Math.min(
                    panelLoader.item.implicitHeight || panelLoader.rememberedHeight || 500,
                    h - Theme.panelTopMargin - 16
                );
                reserve(
                    w - cw - 14,
                    Theme.barBottom ? h - ch - Theme.panelTopMargin : Theme.panelTopMargin,
                    cw,
                    ch,
                    1
                );
            }
            if (!frames.length)
                return Qt.rect(0, 0, 1, 1);
            const left = Math.max(0, Math.floor(Math.min(...frames.map(r => r.left))));
            const top = Math.max(0, Math.floor(Math.min(...frames.map(r => r.top))));
            return Qt.rect(
                left,
                top,
                Math.max(1, Math.min(w, Math.ceil(Math.max(...frames.map(r => r.right)))) - left),
                Math.max(1, Math.min(h, Math.ceil(Math.max(...frames.map(r => r.bottom)))) - top)
            );
        }
        anchors {
            top: true
            left: true
        }
        margins {
            top: viewport.y
            left: viewport.x
        }
        implicitWidth: viewport.width
        implicitHeight: viewport.height
        color: "transparent"
        exclusionMode: ExclusionMode.Ignore
        WlrLayershell.layer: WlrLayer.Overlay
        WlrLayershell.namespace: "lme-overlay"
        // REL: BOTH surface styles blur through the same per-surface union (the island,
        // the panel and the nested popups on this window). The old Materials branch used a
        // full-screen contentItem region — niri blurred the entire output behind the scrim
        // (the murky reopen the owner reported); the scoped union blurs only behind the
        // popup plates, which show it through their 0.90 opacity, and the rest stays sharp.
        BackgroundEffect.blurRegion: !visible || !surfaceLive
            ? null
            : (ShellState.liquidBlurEnabled || ShellState.popupBlurEnabled) ? glassPopupBlur : null
        Region {
            id: glassPopupBlur
            regions: [islandBlur, panelBlur, ...GlassState.popupsFor(overlay)]
        }
        SurfaceBlurRegion {
            id: islandBlur
            surface: activityIsland.panel
            opacityThreshold: Theme.liquidBlend ? 0.05 : 0.35
        }
        SurfaceBlurRegion {
            id: panelBlur
            surface: panelLoader.mounted && !panelLoader.dormant && panelLoader.item
                ? ((panelLoader.item as PanelStage).blurSurface || (panelLoader.item as PageHost).item as Item)
                : null
            opacityThreshold: panelLoader.mounted
                && panelLoader.item
                && (panelLoader.item as PageHost).crossfading
                ? 0
                : 0.35
        }
        // Closing visuals must not block another bar click or the application beneath.
        mask: Region {
            item: ShellState.panelOpen ? overlay.contentItem : null
        }
        WlrLayershell.keyboardFocus: ShellState.panelOpen ? WlrKeyboardFocus.Exclusive : WlrKeyboardFocus.None
        PopupBackdrop {
            z: -2
            parent: ShellState.liquidBlurEnabled ? liquidScrim.contentItem : overlay.contentItem
            anchors.fill: parent
            shown: ShellState.panelOpen || ShellState.activityOpen
            strength: ShellState.activityOpen
                ? .13
                : (FeatureCatalog.panel(ShellState.panelKind)?.scrim
                    ?? (root.isCenteredPanel(ShellState.panelKind)
                        ? .40
                        : ShellState.panelKind === "tray" ? 0 : .13))
        }
        MouseArea {
            z: -1
            anchors.fill: parent
            onClicked: ShellState.closePanels()
        }
        Item {
            x: -overlay.viewport.x
            y: -overlay.viewport.y
            width: overlay.screen ? overlay.screen.width : overlay.width
            height: overlay.screen ? overlay.screen.height : overlay.height
            focus: true
            Keys.onEscapePressed: ShellState.closePanels()
            ActivityIsland {
                id: activityIsland
                z: 2
                // Mirror the control-center warm-up wiring: the parked tree renders
                // invisibly once after incubation so the first real open is warm.
                Connections {
                    target: activityIsland
                    function onLoaded() {
                        Qt.callLater(() => activityIsland.startControlWarmup(
                            ShellState.panelOpen,
                            ShellState.activityOpen
                        ));
                    }
                    function onDormantChanged() {
                        if (activityIsland.dormant) {
                            Qt.callLater(() => activityIsland.startControlWarmup(
                                ShellState.panelOpen,
                                ShellState.activityOpen
                            ));
                        }
                    }
                }
            }
            SlideLoader {
                id: panelLoader
                readonly property bool centered: root.isCenteredPanel(ShellState.panelKind)
                readonly property bool trayPanel: ShellState.panelKind === "tray"

                function anchorClassFor(kind) {
                    if (kind === "activity") return "activity";
                    if (kind === "tray") return "tray";
                    if (root.isCenteredPanel(kind)) return "center";
                    return "side";
                }

                readonly property real targetWidth: item
                    ? Math.min(item.implicitWidth, parent.width - 32)
                    : rememberedWidth || 400
                readonly property real targetHeight: item
                    ? Math.min(item.implicitHeight, parent.height - Theme.panelTopMargin - 16)
                    : rememberedHeight || 500
                // Monotonic open-session envelope during morph resizes: only resets on dormant so
                // overlay.viewport never triggers a Wayland surface reallocation jump on morph settle.
                property real morphEnvelopeWidth: 0
                property real morphEnvelopeHeight: 0
                onResizeRunningChanged: {
                    if (resizeRunning) {
                        morphEnvelopeWidth = Math.max(morphEnvelopeWidth, width, targetWidth);
                        morphEnvelopeHeight = Math.max(morphEnvelopeHeight, height, targetHeight);
                    }
                }
                onTargetWidthChanged: {
                    if (resizeRunning || morphEnvelopeWidth > 0)
                        morphEnvelopeWidth = Math.max(morphEnvelopeWidth, width, targetWidth);
                }
                onTargetHeightChanged: {
                    if (resizeRunning || morphEnvelopeHeight > 0)
                        morphEnvelopeHeight = Math.max(morphEnvelopeHeight, height, targetHeight);
                }
                onDormantChanged: {
                    if (dormant) {
                        morphEnvelopeWidth = 0;
                        morphEnvelopeHeight = 0;
                    }
                }
                exitToEdge: !centered && !trayPanel
                exitEdge: trayPanel
                    ? (Theme.barBottom ? "bottom" : "top")
                    : centered ? "nearest" : "right"
                localTravel: trayPanel ? 18 : 0
                keepAlive: true
                direction: centered
                    ? "center"
                    : trayPanel ? (Theme.barBottom ? "up" : "down") : "right"
                shown: ShellState.panelOpen && !ShellState.activityOpen
                // One retained stage; the stack inside keeps every built panel (see PageHost).
                // Load it synchronously: Quickshell only grants asynchronous incubation time
                // on rendered frames, and an idle scene swaps none, so an async prewarm never
                // finishes until the first open pays it. The stage is built once, off the
                // critical path (prewarm timer) or on first click at worst.
                asynchronous: false
                content: PanelStage {
                    windowInfo: overlay
                    hostPresented: !panelLoader.dormant && !panelLoader.warmupActive && !panelLoader.pendingSwap
                }
                morphTargetWidth: targetWidth
                morphTargetHeight: targetHeight
                width: springResizeActive ? Math.min(morphedWidth, parent.width - 16) : targetWidth
                height: springResizeActive
                    ? Math.min(morphedHeight, parent.height - Theme.panelTopMargin - 8)
                    : targetHeight
                x: centered
                    ? (parent.width - width) / 2
                    : ShellState.panelKind === "tray" && ShellState.trayAnchorX >= 0
                        ? Math.max(14, Math.min(parent.width - width - 14, ShellState.trayAnchorX - width))
                        : parent.width - width - 14
                y: centered
                    ? (Theme.barBottom
                        ? Math.max(8, (parent.height - Theme.panelTopMargin - height) / 2)
                        : Math.max(
                            Theme.panelTopMargin,
                            Theme.panelTopMargin + (parent.height - Theme.panelTopMargin - height) / 2
                        ))
                    : Theme.barBottom ? parent.height - height - Theme.panelTopMargin : Theme.panelTopMargin
                MouseArea {
                    anchors.fill: parent
                    z: -1
                    onClicked: mouse => mouse.accepted = true
                }
                Connections {
                    target: ShellState
                    function onPanelWillSwapChanged() {
                        if (!panelLoader.shown)
                            return;
                        const nextKind = ShellState.nextPanelKind;
                        const sameAnchor = Theme.panelSwapMode === "morph"
                            && Theme.animations
                            && nextKind !== ""
                            && nextKind !== "activity"
                            && panelLoader.anchorClassFor(ShellState.panelKind)
                                === panelLoader.anchorClassFor(nextKind);
                        if (sameAnchor) {
                            panelLoader.morphEnvelopeWidth = Math.max(panelLoader.width, panelLoader.targetWidth);
                            panelLoader.morphEnvelopeHeight = Math.max(panelLoader.height, panelLoader.targetHeight);
                            return;
                        }
                        panelLoader.prepareSwap();
                    }
                    function onPanelSwapChanged() {
                        activityIsland.snapOut();
                        panelLoader.snapOut();
                        if (panelLoader.pendingSwap)
                            Qt.callLater(() => panelLoader.finishSwap());
                    }
                    function onPanelOpenChanged() {
                        if (ShellState.panelOpen) {
                            // The panel stage is hidden while the activity island is the
                            // open surface (shown: panelOpen && !activityOpen). Focusing a
                            // hidden item clears the window's activeFocusItem, so no Keys
                            // handler sees Escape any more and the island stops closing.
                            if (panelLoader.item && !ShellState.activityOpen)
                                (panelLoader.item as Item).forceActiveFocus();
                            if (panelLoader.warmupActive)
                                panelLoader.finishControlWarmup();
                            if (activityIsland.warmupActive)
                                activityIsland.finishControlWarmup();
                        } else {
                            // The stage went quiet: any warm-up deferred by an open
                            // panel may run now (loaders mid-exit retry at their park).
                            panelLoader.startControlWarmup(false, false);
                            activityIsland.startControlWarmup(false, false);
                        }
                    }
                }
                Connections {
                    target: panelLoader
                    function onLoaded() {
                        Qt.callLater(() => panelLoader.startControlWarmup(
                            ShellState.panelOpen,
                            ShellState.activityOpen
                        ));
                    }
                    function onDormantChanged() {
                        if (panelLoader.dormant) {
                            Qt.callLater(() => panelLoader.startControlWarmup(
                                ShellState.panelOpen,
                                ShellState.activityOpen
                            ));
                        }
                    }
                }
            }
            // Prewarm the heaviest retained panel shortly after startup: the
            // first Control Center open otherwise pays the asynchronous
            // incubation (~300-450 ms of scrim-dim dead time after every
            // login); prewarmed, it opens on the retained path (~70 ms).
            Timer {
                interval: 4000
                repeat: false
                running: !root.preview
                    && (!ShellState.demo || Quickshell.env("LME_SHELL_PREWARM") === "1")
                    && !ShellState.authenticationActive
                    && !Quickshell.env("LME_SHELL_NO_PREWARM")
                    && !panelLoader.controlWarmupDone
                onTriggered: {
                    if (!panelLoader.mounted && !panelLoader.item && !ShellState.panelOpen && !ShellState.activityOpen) {
                        panelLoader.controlWarmupPending = true;
                        panelLoader.dormant = true;
                        panelLoader.retainedContent = panelLoader.content;
                        panelLoader.mounted = true;
                    }
                }
            }
            // Prewarm the retained activity island after the control center settles:
            // its first open otherwise pays the async incubation dead window plus a
            // cold first render mid-flight (the same costs #107/#109 removed for
            // the control center). Staggered so the two startup bursts never overlap.
            Timer {
                interval: 6500
                repeat: false
                running: !root.preview
                    && (!ShellState.demo || Quickshell.env("LME_SHELL_PREWARM") === "1")
                    && !ShellState.authenticationActive
                    && !Quickshell.env("LME_SHELL_NO_PREWARM")
                    && !activityIsland.controlWarmupDone
                onTriggered: {
                    if (!activityIsland.mounted && !activityIsland.item && !ShellState.panelOpen && !ShellState.activityOpen) {
                        activityIsland.controlWarmupPending = true;
                        activityIsland.dormant = true;
                        activityIsland.retainedContent = activityIsland.content;
                        activityIsland.mounted = true;
                    }
                }
            }
        }
    }

    Variants {
        model: root.preview ? [] : Quickshell.screens
        delegate: OSDWindow {
            required property var modelData
            screenInfo: modelData
        }
    }

    StatusWindow {
        preview: root.preview
    }

    UndoToast {} // the undo-first toast host (UndoState offers surface here)

    LazyLoader {
        active: root.preview
        component: FloatingWindow {
            id: previewWindow
            implicitWidth: 1920
            implicitHeight: 1080
            title: ShellState.shellName + " · Demo"
            fullscreen: root.screenshotPath !== ""
            color: Theme.background
            DesktopPreview {
                id: previewContent
                anchors.fill: parent
            }
            property real screenshotDeadline: Date.now() + 10000
            Timer {
                interval: 1200
                repeat: true
                running: root.screenshotPath !== ""
                onTriggered: {
                    if (!ShellState.backendReady)
                        return;
                    stop();
                    previewContent.grabToImage(result => {
                        if (!result.saveToFile(root.screenshotPath))
                            console.error("Screenshot could not be saved");
                        else
                            console.log("Preview screenshot saved");
                        Qt.quit();
                    });
                }
            }
            Timer {
                interval: 500
                repeat: true
                running: root.screenshotPath !== ""
                onTriggered: {
                    if (Date.now() < previewWindow.screenshotDeadline)
                        return;
                    stop();
                    console.error("Preview screenshot deadline exceeded; quitting without a PNG");
                    Qt.quit();
                }
            }
        }
    }
}
