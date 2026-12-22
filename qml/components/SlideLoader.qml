import QtQuick
import "../theme"

Loader {
    id: root
    property bool shown: true
    property Component content
    property Component retainedContent
    property string direction: "right"
    property bool exitToEdge: false
    property real localTravel: 0
    property bool animateResize: true
    property bool allowElasticity: true
    property bool suppressRevealScale: false
    property bool resizeMorphReady: false
    property string exitEdge: "nearest"
    readonly property bool isSlideLoader: true
    property bool keepAlive: false
    property bool dormant: false
    property bool pendingSwap: false
    property bool seededEmptyGeometry: false
    property bool controlWarmupPending: false
    property bool warmupActive: false
    property bool controlWarmupDone: false
    property real rememberedWidth: 0
    property real rememberedHeight: 0
    property int travelEdge: -1
    property real exitX: 0
    property real exitY: 0
    property real slideProgress: Theme.springMotion ? spring.value : 0
    property bool mounted: false
    property bool initialized: false
    readonly property var motionPreset: Theme.activeMotionPreset
    readonly property bool morphSwapEnabled: motionPreset.panelSwapMode === "morph"
    property real morphTargetWidth: -1
    property real morphTargetHeight: -1
    readonly property bool springResizeActive: morphSwapEnabled && morphTargetWidth > 0 && morphTargetHeight > 0 && animateResize && Theme.springMotion && Theme.animations
    readonly property bool resizeRunning: springResizeActive && (resizeWidthSpring.running || resizeHeightSpring.running)
    readonly property real morphedWidth: springResizeActive ? Math.max(1, resizeWidthSpring.value) : morphTargetWidth
    readonly property real morphedHeight: springResizeActive ? Math.max(1, resizeHeightSpring.value) : morphTargetHeight
    readonly property real resizeVelocityX: springResizeActive ? resizeWidthSpring.velocity : 0
    readonly property real resizeVelocityY: springResizeActive ? resizeHeightSpring.velocity : 0
    readonly property bool localReveal: !exitToEdge || motionPreset.travelMode === "local"
    readonly property real effectiveLocalTravel: localTravel > 0 ? localTravel : (motionPreset.localTravelPx || 24)
    readonly property real fadeWindow: Math.max(.05, Number(motionPreset.fadeWindow) || .35)
    readonly property real exitStiffnessScale: Math.max(.2, Number(motionPreset.exitStiffnessScale) || 1)
    readonly property real revealDelta: 1 - slideProgress
    readonly property bool horizontalDirection: direction === "right" || direction === "left"
    readonly property real revealScaleX: !Theme.animations || elasticity.engaged || suppressRevealScale ? 1
        : Math.max(.5, 1 - revealDelta * (1 - (localReveal ? (direction === "center" ? (motionPreset.centeredScale ?? .94)
            : horizontalDirection ? (motionPreset.entryAxisScale ?? 1) : (motionPreset.entryCrossScale ?? 1)) : 1)) - revealDelta * Theme.deformation)
    readonly property real revealScaleY: !Theme.animations || elasticity.engaged || suppressRevealScale ? 1
        : Math.max(.5, 1 - revealDelta * (1 - (localReveal ? (direction === "center" ? (motionPreset.centeredScale ?? .94)
            : horizontalDirection ? (motionPreset.entryCrossScale ?? 1) : (motionPreset.entryAxisScale ?? 1)) : 1)) + revealDelta * Theme.deformation)
    readonly property bool transitioning: mounted && (motion.running || spring.running || exitSpringX.running || exitSpringY.running || exitMotionX.running || exitMotionY.running)
    readonly property real slideOffsetX: !localReveal ? 0 : direction === "right" ? revealDelta * effectiveLocalTravel : direction === "left" ? -revealDelta * effectiveLocalTravel : 0
    readonly property real slideOffsetY: !localReveal ? 0 : direction === "down" ? -revealDelta * effectiveLocalTravel : direction === "up" ? revealDelta * effectiveLocalTravel : direction === "center" ? revealDelta * Math.min(effectiveLocalTravel, 24) : 0
    readonly property real offsetX: slideOffsetX + (Theme.springMotion ? exitSpringX.value : exitX)
    readonly property real offsetY: slideOffsetY + (Theme.springMotion ? exitSpringY.value : exitY)
    readonly property bool fillsTravelAxis: parent && (!localReveal ? (travelEdge < 2 ? width >= parent.width - 1 : height >= parent.height - 1)
        : (horizontalDirection ? width >= parent.width - 1 : height >= parent.height - 1))
    readonly property real overdraw: Math.max(width, height) * Math.abs(elasticity.strain) + Math.max(width, height, Math.abs(offsetX), Math.abs(offsetY)) * Math.abs(Theme.deformation * revealDelta) + 2
    readonly property bool outsideViewport: parent && (x + offsetX + width + overdraw < 0 || x + offsetX - overdraw > parent.width || y + offsetY + height + overdraw < 0 || y + offsetY - overdraw > parent.height)
    readonly property bool invisibleClose: localReveal && !shown && (!Theme.animations || slideProgress <= 0.015)
    active: mounted
    asynchronous: true
    // Keep dormant trees visible and park off-screen: toggling Item.visible costs ~800ms propagation.
    enabled: shown
    opacity: warmupActive || pendingSwap || (keepAlive && dormant) ? 0
        : (localReveal && Theme.animations) ? Math.max(0, Math.min(1, slideProgress / fadeWindow)) : 1
    sourceComponent: retainedContent
    Behavior on width { enabled: !root.springResizeActive && root.animateResize && root.shown && root.mounted && root.slideProgress >= .99 && Theme.animations; MotionAnimation { large: true; easing.bezierCurve: root.morphSwapEnabled ? Theme.spatialCurve : Theme.effectsCurve } }
    Behavior on height { enabled: !root.springResizeActive && root.animateResize && root.shown && root.mounted && root.slideProgress >= .99 && Theme.animations; MotionAnimation { large: true; easing.bezierCurve: root.morphSwapEnabled ? Theme.spatialCurve : Theme.effectsCurve } }
    transform: [
        Translate { x: root.offsetX; y: root.offsetY },
        Scale {
            origin.x: root.direction === "right" ? root.width : root.direction === "left" ? 0 : root.width / 2
            origin.y: root.direction === "down" ? 0 : root.direction === "up" ? root.height : root.height / 2
            xScale: root.revealScaleX
            yScale: root.revealScaleY
        }
    ]
    readonly property real slideVelocity: !root.localReveal ? (root.travelEdge < 2 ? exitSpringX.velocity : exitSpringY.velocity)
        : (root.direction === "left" || root.direction === "down" ? root.effectiveLocalTravel : -root.effectiveLocalTravel) * spring.velocity
    PopupElasticity {
        id: elasticity; objectName: "popupElasticity"
        surface: root; allowed: root.allowElasticity; mounted: root.mounted; warmup: root.warmupActive
        horizontal: !root.localReveal ? root.travelEdge < 2 : root.horizontalDirection
        velocity: root.slideVelocity
        resizeVelocityX: root.resizeVelocityX
        resizeVelocityY: root.resizeVelocityY
        bounded: root.fillsTravelAxis
    }
    onSlideProgressChanged: if (shown && mounted && !dormant && !warmupActive && !pendingSwap && slideProgress >= 0.5) resizeMorphReady = true
    function snapResizeToTarget() {
        resizeMorphReady = false;
        if (morphTargetWidth > 0) resizeWidthSpring.snapTo(morphTargetWidth);
        if (morphTargetHeight > 0) resizeHeightSpring.snapTo(morphTargetHeight);
    }
    function finishClose() {
        if (warmupActive || shown || !mounted) return;
        if (!localReveal ? !outsideViewport && transitioning : !invisibleClose && transitioning) return;
        snapResizeToTarget();
        if (keepAlive) {
            dormant = true;
            pendingSwap = false;
            motion.stop(); exitMotionX.stop(); exitMotionY.stop();
            const park = edgeOffset(true);
            spring.snapTo(0); exitSpringX.snapTo(park.x); exitSpringY.snapTo(park.y);
            if (!Theme.springMotion) slideProgress = 0;
            exitX = park.x; exitY = park.y;
            travelEdge = -1;
            return;
        }
        mounted = false;
        pendingSwap = false;
        motion.stop(); exitMotionX.stop(); exitMotionY.stop();
        spring.snapTo(0); exitSpringX.snapTo(0); exitSpringY.snapTo(0);
        if (!Theme.springMotion) slideProgress = 0;
        exitX = 0; exitY = 0;
        travelEdge = -1;
    }
    function prepareSwap() {
        if (!shown || !mounted) return;
        motion.stop(); exitMotionX.stop(); exitMotionY.stop();
        snapResizeToTarget();
        spring.snapTo(0);
        if (!Theme.springMotion) slideProgress = 0;
        travelEdge = -1;
        pendingSwap = true;
    }
    function finishSwap() {
        if (!pendingSwap) return;
        pendingSwap = false;
        if (!shown || !mounted) return;
        if (localReveal || !Theme.animations) {
            exitSpringX.snapTo(0); exitSpringY.snapTo(0);
            exitX = 0; exitY = 0;
        } else {
            travelEdge = -1;
            const offset = edgeOffset(true);
            exitSpringX.snapTo(offset.x); exitSpringY.snapTo(offset.y);
            exitX = offset.x; exitY = offset.y;
        }
        move(1);
    }
    function snapOut() {
        if (shown || !mounted) return;
        pendingSwap = false;
        motion.stop(); exitMotionX.stop(); exitMotionY.stop();
        snapResizeToTarget();
        const park = keepAlive ? edgeOffset(true) : {x: 0, y: 0};
        spring.snapTo(0); exitSpringX.snapTo(park.x); exitSpringY.snapTo(park.y);
        if (!Theme.springMotion) slideProgress = 0;
        exitX = park.x; exitY = park.y;
        travelEdge = -1;
        if (keepAlive) dormant = true;
        else mounted = false;
    }
    function warmupShow() { motion.stop(); exitMotionX.stop(); exitMotionY.stop(); snapResizeToTarget(); spring.snapTo(1); exitSpringX.snapTo(0); exitSpringY.snapTo(0); if (!Theme.springMotion) slideProgress = 1; exitX = 0; exitY = 0; }
    function warmupPark() { motion.stop(); exitMotionX.stop(); exitMotionY.stop(); snapResizeToTarget(); const park = edgeOffset(true); spring.snapTo(0); exitSpringX.snapTo(park.x); exitSpringY.snapTo(park.y); if (!Theme.springMotion) slideProgress = 0; exitX = park.x; exitY = park.y; travelEdge = -1; }
    Binding {
        target: root.layer
        property: "enabled"
        value: true
        when: root.warmupActive && !elasticity.engaged
        restoreMode: Binding.RestoreBindingOrValue
    }
    function startControlWarmup(panelOpen, activityOpen) {
        if (controlWarmupDone || warmupActive || !controlWarmupPending) return;
        if (!Theme.animations) { controlWarmupPending = false; controlWarmupDone = true; return; }
        if (panelOpen || activityOpen) return;
        if (!mounted || !dormant || !item) return;
        warmupActive = true; warmupShow();
    }
    function finishControlWarmup() { if (!warmupActive) return; warmupFrames.frames = 0; warmupPark(); warmupActive = false; controlWarmupPending = false; controlWarmupDone = true; }
    FrameAnimation { id: warmupFrames; running: root.warmupActive; property int frames: 0; onTriggered: { frames++; if (frames >= 3) root.finishControlWarmup(); } }
    // Quickshell only steps async Loader incubation on rendered frames; pump until Loader.Loading finishes.
    FrameAnimation { id: incubationPump; running: root.mounted && root.status === Loader.Loading }
    function edgeOffset(forceEdge) {
        let dx = 0, dy = 0;
        if ((forceEdge || !localReveal) && parent) {
            const w = Math.max(width, rememberedWidth);
            const h = Math.max(height, rememberedHeight);
            const gaps = [x, parent.width - x - w, y, parent.height - y - h];
            const forced = ["left", "right", "top", "bottom"].indexOf(exitEdge);
            const edge = travelEdge >= 0 ? travelEdge : (forced >= 0 ? forced : gaps.indexOf(Math.min(...gaps)));
            if (!forceEdge || !localReveal) travelEdge = edge;
            const cushion = Math.max(w, h) * Theme.deformation + 16;
            if (edge === 0) dx = -(x + w + cushion) * 1.3;
            else if (edge === 1) dx = (parent.width - x + cushion) * 1.3;
            else if (edge === 2) dy = -(y + h + cushion) * 1.3;
            else dy = (parent.height - y + cushion) * 1.3;
        }
        return {x: dx, y: dy};
    }
    function moveExit(open) {
        if (localReveal) {
            exitMotionX.stop(); exitMotionY.stop();
            if (open) { exitSpringX.snapTo(0); exitSpringY.snapTo(0); exitX = 0; exitY = 0; travelEdge = -1; }
            return;
        }
        const offset = open ? {x: 0, y: 0} : edgeOffset(false);
        exitMotionX.stop(); exitMotionY.stop();
        if (Theme.springMotion) { exitSpringX.retarget(offset.x); exitSpringY.retarget(offset.y); }
        else if (Theme.animations) { exitMotionX.to = offset.x; exitMotionY.to = offset.y; exitMotionX.start(); exitMotionY.start(); }
        else { exitX = offset.x; exitY = offset.y; }
    }
    function move(to) {
        if (to === 0 && !mounted) return;
        const wakingFromDormant = to === 1 && dormant;
        if (to === 1) {
            dormant = false;
            if (warmupActive) { warmupPark(); warmupActive = false; controlWarmupPending = false; controlWarmupDone = true; }
        }
        if (to === 1 && (!mounted || wakingFromDormant)) {
            travelEdge = -1;
            if (!mounted) mounted = true;
            if (localReveal || !Theme.animations) {
                exitSpringX.snapTo(0); exitSpringY.snapTo(0);
                exitX = 0; exitY = 0;
            } else {
                const offset = edgeOffset(true);
                exitSpringX.snapTo(offset.x); exitSpringY.snapTo(offset.y);
                exitX = offset.x; exitY = offset.y;
            }
        }
        motion.stop();
        moveExit(to === 1);
        if (Theme.springMotion) { spring.retarget(to); finishClose(); return; }
        spring.snapTo(to);
        if (!Theme.animations) { slideProgress = to; if (to === 0) finishClose(); return; }
        motion.to = to; motion.start();
    }
    onOutsideViewportChanged: if (outsideViewport) Qt.callLater(finishClose)
    onInvisibleCloseChanged: if (invisibleClose && mounted && !dormant) Qt.callLater(finishClose)
    function replay() {
        if (Theme.springMotion) spring.snapTo(0); else slideProgress = 0;
        if (shown) {
            if (localReveal || !Theme.animations) {
                exitSpringX.snapTo(0); exitSpringY.snapTo(0);
                exitX = 0; exitY = 0;
            } else {
                travelEdge = -1;
                const offset = edgeOffset(true);
                exitSpringX.snapTo(offset.x); exitSpringY.snapTo(offset.y);
                exitX = offset.x; exitY = offset.y;
            }
        }
        move(shown ? 1 : 0);
    }
    function syncDirectPresented() {
        if (item && "presented" in item && !("hostPresented" in item))
            item.presented = shown && !dormant && !warmupActive;
    }
    onDormantChanged: syncDirectPresented()
    onWarmupActiveChanged: syncDirectPresented()
    onShownChanged: {
        syncDirectPresented();
        if (initialized) {
        if (shown) {
            retainedContent = content;
            if (status === Loader.Ready) { move(1); controlWarmupPending = false; controlWarmupDone = true; }
            else {
                dormant = false;
                // Seed origin before mounted = true: sync Loaders fire onLoaded() -> move(1) synchronously inside that write.
                travelEdge = -1;
                seededEmptyGeometry = width <= 0 || height <= 0;
                const offset = Theme.animations && !localReveal ? edgeOffset(true) : {x: 0, y: 0};
                exitSpringX.snapTo(offset.x); exitSpringY.snapTo(offset.y);
                exitX = offset.x; exitY = offset.y;
                if (!mounted) mounted = true;
            }
        } else {
            pendingSwap = false;
            resizeMorphReady = false;
            if (mounted) move(0);
        }
        }
    }
    onContentChanged: if (initialized && shown) {
        retainedContent = content;
        if (!mounted) move(1);
        else if (status !== Loader.Ready) {
            travelEdge = -1;
            seededEmptyGeometry = width <= 0 || height <= 0;
            const park = Theme.animations && !localReveal ? edgeOffset(true) : {x: 0, y: 0};
            spring.snapTo(0); exitSpringX.snapTo(park.x); exitSpringY.snapTo(park.y);
            if (!Theme.springMotion) slideProgress = 0;
            exitX = park.x; exitY = park.y;
        }
    }
    Component.onCompleted: { initialized = true; if (shown) { retainedContent = content; move(1); } }
    onLoaded: {
        syncDirectPresented();
        const panel = item as Item;
        if (panel) {
            if (panel.implicitWidth > 0) rememberedWidth = panel.implicitWidth;
            if (panel.implicitHeight > 0) rememberedHeight = panel.implicitHeight;
        }
        if (shown) {
            if (seededEmptyGeometry && Theme.animations && !localReveal) {
                travelEdge = -1;
                const offset = edgeOffset(true);
                exitSpringX.snapTo(offset.x); exitSpringY.snapTo(offset.y);
                exitX = offset.x; exitY = offset.y;
            }
            seededEmptyGeometry = false;
            move(1);
            controlWarmupPending = false; controlWarmupDone = true;
            if (panel) panel.forceActiveFocus();
        } else finishClose();
    }
    SpringMotion {
        id: spring; enabled: Theme.springMotion
        stiffness: Theme.springStiffness(true) * (root.shown ? 1 : root.exitStiffnessScale)
        damping: root.shown ? Theme.springDamping(true) : 2 * Math.sqrt(stiffness)
        positionEpsilon: .001; velocityEpsilon: .001
        onRunningChanged: if (!running) Qt.callLater(root.finishClose)
    }
    MotionValue {
        id: resizeWidthSpring; large: true
        enabled: root.springResizeActive && root.resizeMorphReady
        positionEpsilon: .5; velocityEpsilon: 1
        target: root.morphTargetWidth > 0 ? root.morphTargetWidth : 0
    }
    MotionValue {
        id: resizeHeightSpring; large: true
        enabled: root.springResizeActive && root.resizeMorphReady
        positionEpsilon: .5; velocityEpsilon: 1
        target: root.morphTargetHeight > 0 ? root.morphTargetHeight : 0
    }
    SpringMotion { id: exitSpringX; enabled: Theme.springMotion; stiffness: spring.stiffness; damping: root.shown && !root.fillsTravelAxis ? Math.max(spring.damping, 1.6 * Math.sqrt(stiffness)) : 2 * Math.sqrt(stiffness); onRunningChanged: if (!running) Qt.callLater(root.finishClose) }
    SpringMotion { id: exitSpringY; enabled: Theme.springMotion; stiffness: spring.stiffness; damping: exitSpringX.damping; onRunningChanged: if (!running) Qt.callLater(root.finishClose) }
    MotionAnimation { id: exitMotionX; target: root; property: "exitX"; duration: root.shown ? Theme.slideDuration : Theme.exitDuration; easing.bezierCurve: root.shown ? Theme.effectsCurve : Theme.exitCurve; onFinished: root.finishClose() }
    MotionAnimation { id: exitMotionY; target: root; property: "exitY"; duration: exitMotionX.duration; easing.bezierCurve: exitMotionX.easing.bezierCurve; onFinished: root.finishClose() }
    MotionAnimation {
        id: motion; target: root; property: "slideProgress"; large: true
        duration: to === 0 ? Theme.exitDuration : Theme.slideDuration
        easing.bezierCurve: to === 0 ? Theme.exitCurve : Theme.spatialCurve
        onFinished: root.finishClose()
    }
    Connections {
        target: Theme
        function onSpringMotionChanged() {
            if (Theme.springMotion) { exitSpringX.snapTo(root.exitX); exitSpringY.snapTo(root.exitY); }
            else { root.exitX = exitSpringX.value; root.exitY = exitSpringY.value; }
            root.slideProgress = Qt.binding(() => Theme.springMotion ? spring.value : (root.shown ? 1 : 0));
            root.move(root.shown ? 1 : 0);
        }
        function onAnimationsChanged() {
            if (!Theme.animations) {
                motion.stop(); exitMotionX.stop(); exitMotionY.stop();
                exitSpringX.snapTo(0); exitSpringY.snapTo(0); root.exitX = 0; root.exitY = 0;
                if (Theme.springMotion) spring.snapTo(root.shown ? 1 : 0);
                else root.slideProgress = root.shown ? 1 : 0;
                if (root.shown) { root.dormant = false; root.mounted = true; }
                else { root.finishClose(); }
            }
        }
    }
}
