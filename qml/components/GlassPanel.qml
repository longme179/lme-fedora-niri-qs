// Glass-styled panel surface with Theme role mapping; base for cards/popups/settings surfaces.
// REL: qml/theme/Theme.qml, qml/components/GlassMaterial.qml – role/color/blur semantics.
import QtQuick
import "../theme"

Rectangle {
    id: root
    property string role: "panelFill"
    // Glass-on-glass marker: hosts that layer content above this panel
    // count it as the glass stratum below.
    readonly property bool isGlassFill: true
    property bool allowed: true
    property bool suppressVisual: false
    property bool keepMaterialWarm: false
    property bool opaqueGlass: false
    property real shadow: 0
    radius: Theme.radius
    color: suppressVisual ? "transparent"
        : Theme.liquidGlass ? (opaqueGlass ? Theme.alpha(Theme.solid(Theme.panel), 0.94) : "transparent")
        : Theme.alpha(Theme.tokenColor(role), Theme.panelOpacity)
    border.width: suppressVisual || Theme.liquidGlass ? 0 : 1
    border.color: Theme.outlineVariant
    GlassMaterial {
        anchors.fill: parent
        allowed: root.allowed && (!root.suppressVisual || root.keepMaterialWarm)
        visualHidden: root.suppressVisual
        radius: root.radius
        shadow: root.shadow
        topLeftRadius: root.topLeftRadius; topRightRadius: root.topRightRadius
        bottomLeftRadius: root.bottomLeftRadius; bottomRightRadius: root.bottomRightRadius
    }
    Rectangle {
        visible: !root.suppressVisual && !Theme.liquidGlass && parent.border.width === 0
        readonly property real leftR: parent.topLeftRadius >= 0 ? parent.topLeftRadius : parent.radius
        readonly property real rightR: parent.topRightRadius >= 0 ? parent.topRightRadius : parent.radius
        anchors.top: parent.top
        x: leftR
        width: Math.max(0, parent.width - leftR - rightR)
        height: 1
        color: Theme.alpha(Theme.text, 0.14)
    }
}
