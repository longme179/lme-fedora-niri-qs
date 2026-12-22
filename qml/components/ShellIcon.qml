import QtQuick
import QtQuick.Shapes
import "ShellIconPaths.js" as Paths

Item {
    id: root
    property string name: "bell"
    property color color: "white"
    readonly property var iconPaths: Paths.icon(name)
    readonly property real uniformScale: Math.min(width, height) / 24
    implicitWidth: 18
    implicitHeight: 18

    Shape {
        width: 24
        height: 24
        x: (root.width - 24 * root.uniformScale) / 2
        y: (root.height - 24 * root.uniformScale) / 2
        antialiasing: true
        preferredRendererType: Shape.CurveRenderer
        transform: Scale { xScale: root.uniformScale; yScale: root.uniformScale }

        ShapePath {
            strokeColor: root.color
            fillColor: "transparent"
            strokeWidth: 2.0
            capStyle: ShapePath.RoundCap
            joinStyle: ShapePath.RoundJoin
            PathSvg { path: root.iconPaths.stroke }
        }
        ShapePath {
            strokeColor: "transparent"
            fillColor: root.iconPaths.fill ? root.color : "transparent"
            strokeWidth: -1
            PathSvg { path: root.iconPaths.fill }
        }
    }
}
