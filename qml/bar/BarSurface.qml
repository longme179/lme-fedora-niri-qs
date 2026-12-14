// Role: BarSurface.qml (shared layer, fan-in 4).
// Bar surface item; opens/toggles panels or islands via ShellState/registries.
import QtQuick
import Quickshell
import "../components"
import "../theme"

GlassPanel {
    id: root
    readonly property Region blurRegion: Region {
        item: root.visible && root.width > 0 ? root : null
        topLeftRadius: Math.round(root.topLeftRadius)
        topRightRadius: Math.round(root.topRightRadius)
        bottomLeftRadius: Math.round(root.bottomLeftRadius)
        bottomRightRadius: Math.round(root.bottomRightRadius)
    }
    property string zone: ""
    readonly property color fill: Theme.batterySaver ? Theme.solid(style.fillColor || Theme.barFill) : Theme.liquidGlass ? Theme.barFill : style.fillColor || Theme.barFill
    readonly property var style: zone ? Theme.islandStyle(zone) : ({})
    objectName: "barSurface"
    role: "barFill"
    keepMaterialWarm: Theme.liquidBlend
    shadow: Theme.glassPillShadow
    radius: Math.max(0, height / 2)
    topLeftRadius: Theme.barCornerRadius("topLeft", height, zone)
    topRightRadius: Theme.barCornerRadius("topRight", height, zone)
    bottomLeftRadius: Theme.barCornerRadius("bottomLeft", height, zone)
    bottomRightRadius: Theme.barCornerRadius("bottomRight", height, zone)
    color: root.suppressVisual || Theme.liquidGlass ? "transparent" : Theme.alpha(fill, Theme.panelOpacity)
    border.width: root.suppressVisual || Theme.liquidGlass ? 0 : zone ? (style.borderWidth === undefined ? 1 : style.borderWidth) : Theme.barBorderWidth
    border.color: Theme.liquidGlass ? Theme.barBorder : style.borderColor || Theme.barBorder
}
