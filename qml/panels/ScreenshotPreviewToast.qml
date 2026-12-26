// REL: qml/services/CaptureOps.qml, qml/services/ShellState.qml. Mounted by shell.qml.
pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts
import Quickshell
import Quickshell.Wayland
import "../components"
import "../services"
import "../theme"

PanelWindow {
    id: root
    property bool preview: false
    readonly property var capture: ShellState.lastCapture
    property var displayedCapture: null
    onCaptureChanged: {
        if (capture && capture.path)
            displayedCapture = capture;
    }
    readonly property bool shown: !preview && capture !== null && !!capture.path
    readonly property int flightPad: 20
    readonly property int rightPad: Math.max(14, Theme.barSideMargin)
    readonly property int bottomPad: Theme.barBottom ? Theme.panelTopMargin + 14 : 20
    readonly property real cardWidth: transition.item ? (transition.item as Item).implicitWidth : 0
    readonly property real cardHeight: transition.item ? (transition.item as Item).implicitHeight : 0

    screen: ShellState.activePanelScreen
    visible: !preview && transition.mounted && !ShellState.authenticationActive
    anchors {
        bottom: true
        right: true
    }
    implicitWidth: cardWidth > 0 ? cardWidth + rightPad + flightPad : 1
    implicitHeight: cardHeight > 0 ? cardHeight + bottomPad + flightPad : 1
    color: "transparent"
    exclusionMode: ExclusionMode.Ignore
    WlrLayershell.layer: WlrLayer.Overlay
    WlrLayershell.namespace: "lme-notifications"
    WlrLayershell.keyboardFocus: WlrKeyboardFocus.None
    BackgroundEffect.blurRegion: visible && (ShellState.liquidBlurEnabled || ShellState.popupBlurEnabled)
        ? glassBlur
        : null
    SurfaceBlurRegion {
        id: glassBlur
        surface: transition.item as Item
    }
    mask: Region {
        item: transition.mounted && root.shown ? transition : null
    }

    SlideLoader {
        id: transition
        anchors.right: parent.right
        anchors.rightMargin: root.rightPad
        anchors.bottom: parent.bottom
        anchors.bottomMargin: root.bottomPad
        shown: root.shown
        direction: "up"
        exitToEdge: false
        localTravel: 18
        exitEdge: "bottom"
        onMountedChanged: if (!mounted && !root.shown) root.displayedCapture = null
        content: GlassPanel {
            id: card
            implicitWidth: 348
            implicitHeight: cardContent.implicitHeight + 24

            ColumnLayout {
                id: cardContent
                anchors.fill: parent
                anchors.margins: 12
                spacing: 10

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 8
                    ShellIcon {
                        name: "image"
                        color: Theme.accent
                        implicitWidth: 16
                        implicitHeight: 16
                    }
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 1
                        LabelText {
                            Layout.fillWidth: true
                            text: "Screenshot saved"
                            font.pixelSize: Theme.smallSize
                            font.weight: Theme.emphasisWeight
                            elide: Text.ElideRight
                        }
                        LabelText {
                            Layout.fillWidth: true
                            readonly property var cap: root.displayedCapture
                            readonly property string dims: cap && cap.width > 0 && cap.height > 0
                                ? (cap.width + " × " + cap.height)
                                : ""
                            text: cap
                                ? (dims && cap.name ? (dims + " · " + cap.name) : (cap.name || dims))
                                : ""
                            color: Theme.muted
                            font.pixelSize: Theme.microSize
                            elide: Text.ElideMiddle
                        }
                    }
                    IconButton {
                        glyph: "×"
                        glyphSize: Theme.smallSize
                        implicitWidth: 28
                        implicitHeight: 28
                        tooltip: "Dismiss"
                        onClicked: ShellState.dismissCapture()
                    }
                }

                Rectangle {
                    Layout.fillWidth: true
                    Layout.preferredHeight: 156
                    radius: Theme.smallRadius
                    color: Theme.surfaceContainer
                    border.width: 1
                    border.color: Theme.outlineVariant
                    clip: true

                    Image {
                        anchors.fill: parent
                        anchors.margins: 2
                        source: root.displayedCapture ? root.displayedCapture.url : ""
                        sourceSize.width: 320
                        sourceSize.height: 180
                        asynchronous: true
                        cache: false
                        fillMode: Image.PreserveAspectCrop
                        clip: true
                    }

                    MouseArea {
                        anchors.fill: parent
                        cursorShape: Qt.PointingHandCursor
                        onClicked: ShellState.openCapture()
                    }
                }

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 6
                    LiquidButton {
                        Layout.fillWidth: true
                        text: "Copy"
                        onClicked: ShellState.copyCapture()
                    }
                    LiquidButton {
                        Layout.fillWidth: true
                        text: "Open"
                        onClicked: ShellState.openCapture()
                    }
                    LiquidButton {
                        Layout.fillWidth: true
                        text: "Folder"
                        onClicked: ShellState.openCaptureFolder()
                    }
                    LiquidButton {
                        Layout.fillWidth: true
                        text: "Trash"
                        onClicked: ShellState.trashCapture()
                    }
                }
            }

            Timer {
                id: autoDismiss
                interval: 7000
                repeat: false
                onTriggered: if (root.shown) ShellState.dismissCapture()
            }

            Component.onCompleted: if (root.shown) autoDismiss.restart()

            Connections {
                target: root
                function onCaptureChanged() {
                    if (root.shown)
                        autoDismiss.restart();
                    else
                        autoDismiss.stop();
                }
            }

            HoverHandler {
                onHoveredChanged: {
                    if (hovered)
                        autoDismiss.stop();
                    else if (root.shown)
                        autoDismiss.restart();
                }
            }
        }
    }
}
