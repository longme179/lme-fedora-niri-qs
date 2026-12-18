// Role: OSDWindow.qml (shared layer, fan-in 1).
// Shared component/helper; keep API stable for wide QML reuse.
pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts
import Quickshell
import Quickshell.Wayland
import "../services"
import "../theme"
PanelWindow {
    id: root
    required property var screenInfo
    readonly property var entry: OSDManager.entries[screenInfo.name] || null
    readonly property string position: ShellState.preferences.osdPosition || "bottom-center"
    readonly property bool vertical: ShellState.preferences.osdLayout === "vertical"
    property bool open: false
    screen: screenInfo
    visible: transition.mounted && !ShellState.authenticationActive && ShellState.preferences.osdEnabled !== false
    onEntryChanged: if(entry) { open=true; timeout.restart(); }
    anchors.top: position.startsWith("top")
    anchors.bottom: position.startsWith("bottom")
    anchors.left: position.endsWith("left")
    anchors.right: position.endsWith("right")
    readonly property int baseMargin: ShellState.preferences.osdMargin ?? 24
    readonly property int flightPad: 20
    readonly property int cardWidth: vertical ? 90 : 280
    readonly property int cardHeight: vertical ? 240 : 86
    readonly property int topGap: (!Theme.barBottom && position.startsWith("top") ? Theme.panelTopMargin : 0) + baseMargin
    readonly property int bottomGap: (Theme.barBottom && position.startsWith("bottom") ? Theme.panelTopMargin : 0) + baseMargin
    readonly property int topPad: position.startsWith("top") ? Math.min(flightPad, topGap) : flightPad
    readonly property int bottomPad: position.startsWith("bottom") ? Math.min(flightPad, bottomGap) : flightPad
    readonly property int leftPad: position.endsWith("left") ? Math.min(flightPad, baseMargin) : flightPad
    readonly property int rightPad: position.endsWith("right") ? Math.min(flightPad, baseMargin) : flightPad
    margins {
        top: topGap - topPad
        bottom: bottomGap - bottomPad
        left: baseMargin - leftPad; right: baseMargin - rightPad
    }
    implicitWidth: cardWidth + leftPad + rightPad; implicitHeight: cardHeight + topPad + bottomPad
    color: "transparent"; exclusionMode: ExclusionMode.Ignore
    mask: Region { item: root.open ? transition : null }
    WlrLayershell.layer: WlrLayer.Overlay; WlrLayershell.namespace: "lme-osd"
    WlrLayershell.keyboardFocus: WlrKeyboardFocus.None
    BackgroundEffect.blurRegion: visible && (ShellState.liquidBlurEnabled || ShellState.popupBlurEnabled) ? glassBlur : null
    SurfaceBlurRegion { id: glassBlur; surface: transition.item as Item }
    Timer { id: timeout; interval: 1600; onTriggered: root.open=false }
    Item {
        width: root.implicitWidth; height: root.implicitHeight
        SlideLoader {
                id: transition; x: root.leftPad; y: root.topPad; width: root.cardWidth; height: root.cardHeight
                shown: root.open
                direction: root.position === "center" ? "center" : root.position.endsWith("left") ? "left" : root.position.endsWith("right") ? "right" : root.position.startsWith("top") ? "down" : "up"
                exitToEdge: false
                localTravel: 18
                exitEdge: root.position.endsWith("left") ? "left" : root.position.endsWith("right") ? "right" : root.position.startsWith("top") ? "top" : "bottom"
                content: GlassPanel {
                    anchors.fill: parent; radius: 28
                    ColumnLayout {
                        anchors.fill: parent; anchors.margins: 16; spacing: 10
                        RowLayout {
                            Layout.fillWidth: true; spacing: 8
                            LabelText {
                                text: root.entry ? root.entry.label : ""
                                Layout.fillWidth: true; elide: Text.ElideRight
                                horizontalAlignment: root.vertical ? Text.AlignHCenter : Text.AlignLeft
                                font.weight: Font.Bold; font.pixelSize: 13
                            }
                            LabelText {
                                visible: !root.vertical && !(root.entry && root.entry.text)
                                text: root.entry ? Math.round(root.entry.value) + "%" : ""
                                color: Theme.accent; font.weight: Font.Bold; font.pixelSize: 13; font.features: ({ "tnum": 1 })
                            }
                        }
                        Item {
                            Layout.fillWidth: true; Layout.fillHeight: true
                            Rectangle {
                                visible: !(root.entry && root.entry.text)
                                anchors.centerIn: parent; width: root.vertical ? 8 : parent.width; height: root.vertical ? parent.height : 8
                                color: Theme.sliderTrack; radius: 4
                                Rectangle {
                                    readonly property real level: Math.max(0,Math.min(100,root.entry ? root.entry.value : 0))/100
                                    width: root.vertical ? parent.width : parent.width*level; height: root.vertical ? parent.height*level : parent.height
                                    anchors.bottom: parent.bottom; radius: 4; color: Theme.sliderFill
                                    Behavior on width { MotionAnimation {} } Behavior on height { MotionAnimation {} }
                                }
                            }
                            LabelText {
                                visible: !!(root.entry && root.entry.text)
                                anchors.centerIn: parent; width: parent.width; elide: Text.ElideRight
                                text: root.entry ? root.entry.text : ""
                                font.weight: Font.Bold; font.pixelSize: 18; color: Theme.accent; horizontalAlignment: Text.AlignHCenter
                            }
                        }
                        LabelText { visible: root.vertical && !(root.entry && root.entry.text); text: root.entry ? Math.round(root.entry.value)+"%" : ""; Layout.fillWidth: true; horizontalAlignment: Text.AlignHCenter; color: Theme.accent; font.features: ({ "tnum": 1 }) }
                    }
                    HoverHandler { onHoveredChanged: { if(hovered) timeout.stop(); else if(root.open) timeout.restart(); } }
                }
        }
    }
}
