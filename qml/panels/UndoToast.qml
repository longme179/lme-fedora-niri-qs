// Role: UndoToast.qml (shared layer) — the bottom-center toast window hosting UndoCard
// while an undo offer is pending. One offer at a time (a newer act settles the last).
// REL: qml/services/UndoState.qml; qml/components/UndoCard.qml. Mounted by shell.qml.
pragma ComponentBehavior: Bound
import QtQuick
import Quickshell
import Quickshell.Wayland
import "../components"
import "../services"
import "../theme"

PanelWindow {
    id: root
    readonly property int flightPad: 20
    readonly property real cardWidth: transition.item ? (transition.item as Item).implicitWidth : 0
    readonly property real cardHeight: transition.item ? (transition.item as Item).implicitHeight : 0
    screen: ShellState.activePanelScreen
    visible: transition.mounted && !ShellState.authenticationActive
    anchors { bottom: true }
    margins { bottom: Math.max(0, (Theme.barBottom ? Theme.panelTopMargin + 16 : 24) - flightPad) }
    implicitWidth: cardWidth > 0 ? cardWidth + flightPad * 2 : 1
    implicitHeight: cardHeight > 0 ? cardHeight + flightPad * 2 : 1
    color: "transparent"; exclusionMode: ExclusionMode.Ignore
    WlrLayershell.layer: WlrLayer.Overlay; WlrLayershell.namespace: "lme-undo"
    WlrLayershell.keyboardFocus: WlrKeyboardFocus.None
    BackgroundEffect.blurRegion: visible && (ShellState.liquidBlurEnabled || ShellState.popupBlurEnabled) ? glassBlur : null
    SurfaceBlurRegion { id: glassBlur; surface: transition.item as Item }
    mask: Region { item: transition.mounted && UndoState.pending ? transition : null }
    SlideLoader {
        id: transition
        anchors.centerIn: parent
        shown: UndoState.pending
        direction: "up"
        exitToEdge: false
        localTravel: 18
        exitEdge: "bottom"
        content: UndoCard {}
    }
}
