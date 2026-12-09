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
    readonly property real expansion: progress
    readonly property real compactRadius: 15
    readonly property real expandedRadius: compactRadius + Motion.rTile
    readonly property real sideInset: parent ? Math.min(14, Math.max(0, parent.width / 2 - 1)) : 14
    readonly property real edgeInset: parent ? Math.min(Theme.barTopMargin + 6, Math.max(0, parent.height / 2 - 1)) : Theme.barTopMargin + 6
    readonly property real compactWidth: Math.min(expandedWidth, Math.max(54, ShellState.activityAnchorWidth))
    readonly property real expandedWidth: Math.max(1, Math.min(Theme.activityPopupMaxWidth, parent ? parent.width - 2 * sideInset : Theme.activityPopupMaxWidth))
    readonly property Item panel: item as Item
    readonly property real expandedHeight: Math.max(1, Math.min(panel ? panel.implicitHeight : 680, Theme.activityPopupMaxHeight || Infinity, parent ? parent.height - edgeInset - 14 : 680))
    shown: expanded
    // Retain the built island across closes for instant animated reopens.
    keepAlive: true
    exitToEdge: false
    localTravel: 12
    exitEdge: Theme.barBottom ? "bottom" : "top"
    animateResize: false
    direction: Theme.barBottom ? "up" : "down"
    visible: mounted && (!dormant || warmupActive)
    width: Math.max(1, Math.min(expandedWidth, widthSpring.value))
    height: Math.max(1, Math.min(expandedHeight, heightSpring.value))
    x: Math.max(sideInset, Math.min((parent ? parent.width : width) - width - sideInset, (ShellState.activityAnchorX >= 0 ? ShellState.activityAnchorX : (parent ? parent.width / 2 : width / 2)) - width / 2))
    y: Theme.barBottom && parent ? parent.height - edgeInset - height : edgeInset
    focus: expanded
    Keys.onEscapePressed: ShellState.closePanels()
    // The pill family's motion language (A4b): width rides the morph token, height the long shapeshift tail.
    MotionValue { id: widthSpring; large: true; morphMs: Motion.morph; value: root.compactWidth; target: root.mounted && (root.shown || root.warmupActive) ? root.expandedWidth : root.compactWidth }
    MotionValue { id: heightSpring; large: true; morphMs: Math.min(Motion.shapeshift, Motion.morph + 120); value: 30; target: root.mounted && (root.shown || root.warmupActive) ? root.expandedHeight : 30 }
    // A4c: the corner radius rides the same morph as the width — one flight, not two clocks.
    MotionValue { id: radiusSpring; morphMs: Motion.morph; value: root.compactRadius; target: root.mounted && (root.shown || root.warmupActive) ? root.expandedRadius : root.compactRadius }
    // Rewind to the compact size when dormant so the next open re-expands.
    onDormantChanged: if (dormant) { widthSpring.snapTo(root.compactWidth); heightSpring.snapTo(30); radiusSpring.snapTo(root.compactRadius) }
    // The size morph must follow the flight, not just the mount state: a close
    // mid-expansion (open + ESC in quick succession) reverses the morph with
    // the exit instead of the island visibly still growing while it leaves.
    // The warm pass renders at full open geometry instantly (springs would
    // still be mid-expansion during the few forced frames) and rewinds to the
    // compact park size so every real open expands from the pill.
    onWarmupActiveChanged: {
        if (warmupActive) { widthSpring.snapTo(root.expandedWidth); heightSpring.snapTo(root.expandedHeight); radiusSpring.snapTo(root.expandedRadius); }
        else { widthSpring.snapTo(root.compactWidth); heightSpring.snapTo(30); radiusSpring.snapTo(root.compactRadius); }
    }
    content: GlassPanel { role: "islandFill";
        implicitHeight: islandLayout.implicitHeight + 28
        anchors.fill: parent; radius: radiusSpring.value; clip: true
        MouseArea { anchors.fill: parent }
        ColumnLayout {
            id: islandLayout
            anchors.fill: parent; anchors.margins: 14; spacing: 10
            RowLayout {
                id: islandHeader
                Layout.fillWidth: true; spacing: 8
                ShellIcon { name: ActivityState.icon; width: 18; height: 18; color: ActivityState.kind === "recording" ? Theme.red : Theme.accent }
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
