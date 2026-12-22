// Role: ActivityIsland.qml (activity layer, fan-in 4).
// Panel/feature UI; dispatches backend actions via ShellState.run(action,payload) where applicable.
pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "../services"
import "../theme"

SlideLoader {
    id: root
    property bool expanded: ShellState.activityOpen && !ShellState.authenticationActive
    readonly property real expansion: slideProgress
    readonly property real compactRadius: 15
    readonly property real expandedRadius: compactRadius + Motion.rTile
    readonly property real sideInset: parent ? Math.min(14, Math.max(0, parent.width / 2 - 1)) : 14
    readonly property real edgeInset: parent ? Math.min(Theme.liquidBlend ? Theme.panelTopMargin : Theme.barTopMargin + 6, Math.max(0, parent.height / 2 - 1)) : (Theme.liquidBlend ? Theme.panelTopMargin : Theme.barTopMargin + 6)
    readonly property real compactWidth: Math.min(expandedWidth, Math.max(54, ShellState.activityAnchorWidth))
    readonly property real expandedWidth: Math.max(1, Math.min(Theme.activityPopupMaxWidth, parent ? parent.width - 2 * sideInset : Theme.activityPopupMaxWidth))
    readonly property Item panel: item as Item
    readonly property real expandedHeight: Math.max(1, Math.min(panel ? panel.implicitHeight : 680, Theme.activityPopupMaxHeight || Infinity, parent ? parent.height - edgeInset - 14 : 680))
    // 2D SDF droplet detach parameters (fluid preset only; unloaded at rest for zero idle GPU cost).
    readonly property real liquidSmoothFactor: 22
    readonly property real neckProgress: Math.max(0, Math.min(1, expansion))
    readonly property real neckStrength: Math.max(0, 1 - Math.max(0, (neckProgress - 0.15) / 0.62))
    readonly property bool liquidNeckActive: Theme.liquidBlend && Theme.animations && !Theme.batterySaver
        && GraphicsInfo.api !== GraphicsInfo.Software && mounted && !dormant && !warmupActive
        && (transitioning || widthSpring.running || heightSpring.running || radiusSpring.running
            || widthSpring.morphAnimator.running || heightSpring.morphAnimator.running || radiusSpring.morphAnimator.running
            || neckProgress < 0.99)
    shown: expanded
    // Retain the built island across closes for instant animated reopens.
    keepAlive: true
    exitToEdge: false
    localTravel: Theme.liquidBlend ? 16 : 12
    exitEdge: Theme.barBottom ? "bottom" : "top"
    animateResize: false
    // Keep elasticity and reveal scale permanently off in fluid mode so dropletBlob rect1 never shifts or clips.
    allowElasticity: !Theme.liquidBlend
    suppressRevealScale: Theme.liquidBlend
    direction: Theme.barBottom ? "up" : "down"
    width: Math.max(1, Math.min(Theme.liquidBlend && parent ? parent.width - 2 * sideInset : expandedWidth, widthSpring.value))
    height: Math.max(1, Math.min(Theme.liquidBlend && parent ? parent.height - edgeInset - 8 : expandedHeight, heightSpring.value))
    x: Math.max(sideInset, Math.min((parent ? parent.width : width) - width - sideInset, (ShellState.activityAnchorX >= 0 ? ShellState.activityAnchorX : (parent ? parent.width / 2 : width / 2)) - width / 2))
    y: Theme.barBottom && parent ? parent.height - edgeInset - height : edgeInset
    focus: expanded
    Keys.onEscapePressed: ShellState.closePanels()
    // The pill family's motion language (A4b): fluid uses live spatial springs when enabled; legacy presets keep morph tokens.
    // Gate on status === Loader.Ready so cold async opens never expand while opacity is still 0.
    MotionValue { id: widthSpring; large: true; morphMs: Theme.liquidBlend && Theme.springMotion ? 0 : Motion.morph; value: root.compactWidth; target: root.status === Loader.Ready && (root.shown || root.warmupActive) ? root.expandedWidth : root.compactWidth }
    MotionValue { id: heightSpring; large: true; morphMs: Theme.liquidBlend && Theme.springMotion ? 0 : Math.min(Motion.shapeshift, Motion.morph + 120); value: 30; target: root.status === Loader.Ready && (root.shown || root.warmupActive) ? root.expandedHeight : 30 }
    // A4c: the corner radius rides the same morph as the width — one flight, not two clocks.
    MotionValue { id: radiusSpring; morphMs: Theme.liquidBlend && Theme.springMotion ? 0 : Motion.morph; value: root.compactRadius; target: root.status === Loader.Ready && (root.shown || root.warmupActive) ? root.expandedRadius : root.compactRadius }
    LiquidBlobSurface {
        id: dropletBlob
        z: -1
        readonly property real sidePad: Math.ceil(root.liquidSmoothFactor) + 12
        readonly property real neckReach: Math.round(Theme.barHeight + 24)
        readonly property real topPad: Theme.barBottom ? sidePad : sidePad + neckReach
        readonly property real bottomPad: Theme.barBottom ? sidePad + neckReach : sidePad
        readonly property real anchorScreenX: ShellState.activityAnchorX >= 0 ? ShellState.activityAnchorX : (root.parent ? root.parent.width / 2 : root.x + root.width / 2)
        readonly property real ghostScreenY: Theme.barBottom && root.parent ? root.parent.height - Theme.barTopMargin - Theme.barHeight + 4 : Theme.barTopMargin + Theme.barHeight - 4
        readonly property real ghostHalfW: root.neckStrength > 0.01 ? root.compactWidth * 0.40 * (0.25 + 0.75 * root.neckStrength) : 0
        readonly property real ghostHalfH: root.neckStrength > 0.01 ? 12 * root.neckStrength : 0
        readonly property real ghostRadius: Math.min(ghostHalfW, ghostHalfH)
        readonly property real islandR: Math.max(0, radiusSpring.value)
        x: -sidePad
        y: -topPad
        width: root.width + sidePad * 2
        height: root.height + topPad + bottomPad
        allowed: root.liquidNeckActive
        smoothFactor: root.liquidSmoothFactor * root.neckStrength
        bezelReference: Math.min(root.width, root.height)
        tintColor: Theme.islandFill
        panelOpacity: Theme.panelOpacity
        borderColor: Theme.outlineVariant
        borderWidth: 1
        rectCount: root.neckStrength > 0.01 ? 2 : 1
        rect0: Qt.vector4d(sidePad + root.width / 2, topPad + root.height / 2, root.width / 2, root.height / 2)
        radii0: Qt.vector4d(islandR, islandR, islandR, islandR)
        rect1: Qt.vector4d(sidePad + (anchorScreenX - root.x) - root.offsetX, topPad + (ghostScreenY - root.y) - root.offsetY, ghostHalfW, ghostHalfH)
        radii1: Qt.vector4d(ghostRadius, ghostRadius, ghostRadius, ghostRadius)
    }
    // Rewind to the compact size when dormant so the next open re-expands.
    onDormantChanged: if (dormant) { widthSpring.snapTo(root.compactWidth); heightSpring.snapTo(30); radiusSpring.snapTo(root.compactRadius) }
    // The size morph must follow the flight, not just the mount state: a close
    // mid-expansion (open + ESC in quick succession) reverses the morph with
    // the exit instead of the island visibly still growing while it leaves.
    // The warm pass renders at full open geometry instantly (springs would
    // still be mid-expansion during the few forced frames) and rewinds to the
    // compact park size so every real open expands from the pill.
    onWarmupActiveChanged: {
        if (warmupActive) {
            widthSpring.snapTo(root.expandedWidth); heightSpring.snapTo(root.expandedHeight); radiusSpring.snapTo(root.expandedRadius);
        } else if (root.shown && root.status === Loader.Ready) {
            if (widthSpring.morphMs > 0) widthSpring.morphRetarget(root.expandedWidth); else widthSpring.retarget(root.expandedWidth);
            if (heightSpring.morphMs > 0) heightSpring.morphRetarget(root.expandedHeight); else heightSpring.retarget(root.expandedHeight);
            if (radiusSpring.morphMs > 0) radiusSpring.morphRetarget(root.expandedRadius); else radiusSpring.retarget(root.expandedRadius);
        } else {
            widthSpring.snapTo(root.compactWidth); heightSpring.snapTo(30); radiusSpring.snapTo(root.compactRadius);
        }
    }
    content: GlassPanel { role: "islandFill"; keepMaterialWarm: Theme.liquidBlend; suppressVisual: dropletBlob.ready;
        implicitHeight: islandLayout.implicitHeight + 28
        anchors.fill: parent; radius: radiusSpring.value; clip: true
        MouseArea { anchors.fill: parent }
        ColumnLayout {
            id: islandLayout
            anchors.fill: parent; anchors.margins: 14; spacing: 10
            RowLayout {
                id: islandHeader
                Layout.fillWidth: true; spacing: 8
                ShellIcon { name: ActivityState.icon; Layout.preferredWidth: 18; Layout.preferredHeight: 18; color: ActivityState.kind === "recording" ? Theme.red : Theme.accent }
                LabelText { objectName: "activityPanelTitle"; text: "Activity Island"; Layout.fillWidth: true; elide: Text.ElideRight; font.family: Theme.headingFamily; font.pixelSize: Theme.subheadingSize; font.weight: Theme.headingWeight }
                IconButton { objectName: "activityClose"; implicitWidth: 30; implicitHeight: 30; glyph: "×"; Accessible.name: "Close activity"; onClicked: ShellState.closePanels(); Component.onCompleted: Qt.callLater(() => forceActiveFocus()) }
            }
            ScrollView {
                id: activityScroll
                Layout.fillWidth: true; Layout.fillHeight: true
                implicitHeight: card.implicitHeight
                clip: true
                contentWidth: availableWidth
                ScrollBar.horizontal.policy: ScrollBar.AlwaysOff
                ActivityCard { id: card; presented: root.shown && !root.dormant; width: activityScroll.availableWidth }
            }
        }
    }
}
