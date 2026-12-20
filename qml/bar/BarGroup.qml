// Role: BarGroup.qml (host layer, fan-in 2).
// Bar surface item; opens/toggles panels or islands via ShellState/registries.
pragma ComponentBehavior: Bound
import QtQuick
import "../theme"

Item {
    id: root
    required property var modules
    property var screenInfo: null
    property var windowInfo: null
    property real budget: 500
    property bool compact: false
    property string zone: "left"
    property bool island: true
    property bool suppressSurface: false
    property alias blurRegion: surface.blurRegion
    implicitWidth: Math.min(budget, row.implicitWidth > 0 ? row.implicitWidth + 20 : 0)
    implicitHeight: Theme.barHeight
    visible: implicitWidth > 0
    onXChanged: blurRegion.changed()
    onYChanged: blurRegion.changed()
    onWidthChanged: blurRegion.changed()
    BarSurface { id: surface; zone: root.zone; anchors.fill: parent; visible: root.island; suppressVisual: root.suppressSurface }
    Flickable {
        id: scroller
        objectName: "barModuleViewport"
        anchors.fill: parent; anchors.margins: 1; anchors.leftMargin: 7; anchors.rightMargin: 7
        contentWidth: row.implicitWidth + 6; contentHeight: height
        clip: contentWidth > width; boundsBehavior: Flickable.StopAtBounds; flickableDirection: Flickable.HorizontalFlick
        Row {
            id: row
            x: 3
            height: parent.height; spacing: 4
            Repeater {
                model: root.modules
                delegate: BarModule {
                    id: barModule
                    required property string modelData
                    moduleId: modelData; screenInfo: root.screenInfo; windowInfo: root.windowInfo
                    compact: root.compact; titleBudget: Math.max(0, root.budget - 20)
                    Connections {
                        target: barModule.item
                        function onActiveFocusChanged() {
                            const item = barModule.item as Item;
                            if (item && item.activeFocus) {
                                if (barModule.x < scroller.contentX) scroller.contentX = barModule.x;
                                else if (barModule.x + barModule.width + 6 > scroller.contentX + scroller.width)
                                    scroller.contentX = Math.max(0, barModule.x + barModule.width + 6 - scroller.width);
                            }
                        }
                    }
                }
            }
        }
    }
}
