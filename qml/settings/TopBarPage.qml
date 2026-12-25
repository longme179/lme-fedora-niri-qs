pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts
import QtQuick.Controls
import "../bar"
import "../components"
import "../services"
import "../theme"

ColumnLayout {
    id: root
    spacing: 20
    readonly property var layout: ShellState.preferences.barLayout || BarRegistry.defaults
    readonly property bool ready: ShellState.backendReady && !ShellState.pendingActions.setting
    readonly property var cornerKeys: ["topLeft", "topRight", "bottomLeft", "bottomRight"]
    readonly property var cornerPresets: [[-1, -1, -1, -1], [0, 0, 0, 0], [0, -1, 0, -1], [-1, 0, -1, 0]]
    readonly property bool islands: ShellState.preferences.barStyle === "islands"
    readonly property string styleZone: styleTarget.currentIndex > 0 ? BarRegistry.zones[styleTarget.currentIndex - 1] : ""
    readonly property var selectedStyle: styleZone ? Theme.islandStyle(styleZone) : ({})
    readonly property var selectedCorners: Theme.cornersFor(styleZone)
    readonly property int selectedBorderWidth: styleZone ? (selectedStyle.borderWidth === undefined ? 1 : selectedStyle.borderWidth) : Theme.barBorderWidth
    property string pickerField: "borderColor"
    property string zoneMenuModuleId: ""
    property string zoneMenuCurrent: ""
    function openZoneMenu(anchorItem, moduleId, currentZone) {
        zoneMenuModuleId = moduleId;
        zoneMenuCurrent = currentZone;
        const host = Overlay.overlay;
        if (host) {
            const pos = anchorItem.mapToItem(host, 0, anchorItem.height + 4);
            zoneMenu.x = Math.max(8, Math.min(host.width - zoneMenu.width - 8, pos.x + anchorItem.width - zoneMenu.width));
            zoneMenu.y = Math.max(8, Math.min(host.height - 140, pos.y));
        }
        zoneMenu.open();
    }
    QtObject {
        property MotionPopup zoneMenu: MotionPopup {
            id: zoneMenu
            parent: root.Overlay.overlay
            width: 148; padding: 6; popupType: Popup.Item
            closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside
            background: Rectangle {
                color: Theme.liquidGlass ? Theme.alpha(Theme.solid(Theme.panel), 0.94) : Theme.panel; radius: Theme.smallRadius
                border.width: Theme.liquidGlass ? 0 : 1; border.color: Theme.border
                GlassMaterial { anchors.fill: parent; radius: parent.radius; visible: zoneMenu.visible }
            }
            contentItem: Loader {
                active: zoneMenu.visible
                sourceComponent: ColumnLayout {
                    spacing: 2
                    Repeater {
                        model: BarRegistry.zones
                        delegate: LiquidButton {
                            required property string modelData
                            Layout.fillWidth: true; implicitHeight: 34; flat: true
                            palette.button: "transparent"
                            selected: modelData === root.zoneMenuCurrent
                            text: modelData.charAt(0).toUpperCase() + modelData.slice(1)
                            onClicked: {
                                root.move(root.zoneMenuModuleId, modelData, root.layout[modelData].length);
                                zoneMenu.close();
                            }
                        }
                    }
                }
            }
        }
        property ColorPicker borderPicker: ColorPicker {
            id: borderPicker; parent: root.Overlay.overlay; anchors.centerIn: parent
            onChosen: color => root.patchStyle(root.pickerField, color.toString())
        }
        property Rectangle proxy: Rectangle {
            id: proxy
            parent: root.parent
            property string moduleId: ""
            visible: false; z: 100
            width: 170; height: 44; radius: 16; color: Theme.primaryContainer
            Drag.keys: ["bar-module"]; Drag.source: proxy; Drag.hotSpot.x: 15; Drag.hotSpot.y: 20
            LabelText { anchors.centerIn: parent; text: BarRegistry.info(proxy.moduleId).title; font.weight: Theme.emphasisWeight }
        }
    }
    onIslandsChanged: styleTarget.currentIndex = islands ? 1 : 0
    function patchStyle(field, value) {
        if (styleZone) ShellState.run("setting", {key: "barIslandStyles", token: styleZone, value: Object.assign({}, selectedStyle, {[field]: value})});
        else if (field === "corners" || field === "borderWidth") ShellState.run("setting", {key: field === "corners" ? "barCorners" : "barBorderWidth", value: value});
        else ShellState.run("setting", {key: "themeOverrides", token: field === "borderColor" ? "barBorder" : "barFill", value: value});
    }
    function styleColor(field) { return selectedStyle[field] || (field === "borderColor" ? Theme.barBorder : Theme.barFill); }
    function corner(key, value) { patchStyle("corners", Object.assign({}, selectedCorners, {[key]: value})); }
    property alias dragProxy: proxy
    function save(value) { if (ready) ShellState.run("setting", {key: "barLayout", value: value}); }
    function move(id, zone, index) {
        const next = BarRegistry.clone(layout);
        let previous = -1;
        for (const key of BarRegistry.zones) {
            const position = next[key].indexOf(id);
            if (position >= 0) { if (key === zone) previous = position; next[key].splice(position, 1); }
        }
        if (previous >= 0 && previous < index) index--;
        next[zone].splice(Math.max(0, Math.min(index, next[zone].length)), 0, id);
        save(next);
    }
    function remove(id) {
        const next = BarRegistry.clone(layout);
        for (const zone of BarRegistry.zones) next[zone] = next[zone].filter(m => m !== id);
        save(next);
    }
    SettingsCard {
        title: "A bar that fits you"
        description: "Choose connected glass or three islands. Every module can move between Left, Center and Right. Changes apply immediately."
        PreferenceSwitch { title: "Activity island"; detail: "Expand media and timers from Activity or Window title modules."; preference: "activityEnabled" }
        RowLayout {
            Layout.fillWidth: true
            LabelText { text: "Shape"; Layout.fillWidth: true }
            LiquidComboBox {
                model: ["Three islands", "Connected pill"]
                boundIndex: ShellState.preferences.barStyle === "islands" ? 0 : 1
                enabled: root.ready
                Accessible.name: "Top bar shape"
                onActivated: ShellState.run("setting", {key: "barStyle", value: currentIndex ? "connected" : "islands"})
            }
        }
        RowLayout {
            Layout.fillWidth: true
            LabelText { text: "Bar text size · " + Math.round(fontSize.value) + " px"; font.weight: Theme.emphasisWeight; Layout.fillWidth: true }
            LiquidButton { text: "Font families & sizes…"; onClicked: ShellState.openSettingsPage("elements") }
        }
        LiquidSlider {
            id: fontSize
            readonly property var spec: Theme.fontSizeSpec("barFontSize")
            Layout.fillWidth: true; from: spec.min; to: spec.max; stepSize: spec.step || 1
            enabled: ShellState.backendReady
            Accessible.name: "Top bar font size"
            onPressedChanged: if (!pressed) ShellState.run("setting", {key: "barFontSize", value: Math.round(value)})
            onMoved: if (!pressed) ShellState.run("setting", {key: "barFontSize", value: Math.round(value)})
        }
        Binding { target: fontSize; property: "value"; value: Theme.barFontSize; when: !fontSize.pressed; restoreMode: Binding.RestoreNone }
    }
    SettingsCard {
        title: "Make room at the edge"
        description: "Move the horizontal bar to either edge. Popups, tray and the Activity island follow it. Space reserved for applications updates with the bar."
        RowLayout {
            Layout.fillWidth: true
            LabelText { text: "Screen edge"; Layout.fillWidth: true }
            LiquidComboBox { objectName: "barEdge"; model: ["Top", "Bottom"]; boundIndex: Theme.barBottom ? 1 : 0; Accessible.name: "Bar screen edge"; onActivated: ShellState.run("setting", {key: "barEdge", value: currentIndex ? "bottom" : "top"}) }
        }
        Repeater {
            model: [{key: "barEdgeMargin", title: "Distance from edge", min: 0, max: 64}, {key: "barSideMargin", title: "Side margins", min: 0, max: 160}, {key: "barHeight", title: "Bar height", min: 36, max: 72}]
            delegate: ColumnLayout {
                id: dimension; required property var modelData; Layout.fillWidth: true; spacing: 8
                LabelText { text: dimension.modelData.title + " · " + Math.round(distance.value) + " px"; font.weight: Theme.emphasisWeight }
                LiquidSlider {
                    id: distance; objectName: dimension.modelData.key; Layout.fillWidth: true; from: dimension.modelData.min; to: dimension.modelData.max; stepSize: 1
                    Accessible.name: dimension.modelData.title
                    onMoved: if (!pressed) ShellState.run("setting", {key: dimension.modelData.key, value: Math.round(value)})
                    onPressedChanged: if (!pressed) ShellState.run("setting", {key: dimension.modelData.key, value: Math.round(value)})
                }
                Binding { target: distance; property: "value"; value: ShellState.preferences[dimension.modelData.key] === undefined ? ({barEdgeMargin: 8, barSideMargin: 12, barHeight: 42})[dimension.modelData.key] : ShellState.preferences[dimension.modelData.key]; when: !distance.pressed; restoreMode: Binding.RestoreNone }
            }
        }
    }
    SettingsCard {
        title: "Edges and outline"
        description: "Choose the connected bar or one island. Each island has independent corners, fill and outline; changing the connected bar does not reshape islands. Automatic corners follow the bar height; 0 px is square."
        PreferenceSwitch {
            objectName: "barPillShadowSwitch"
            title: "Pill shadows"
            detail: "Soft drop shadow around bar islands. Turn off for a flat silhouette without the reserved shadow padding."
            preference: "barPillShadow"
        }
        LiquidComboBox {
            id: styleTarget; objectName: "barStyleTarget"; Layout.fillWidth: true
            model: ["Connected bar", "Left island", "Center island", "Right island"]
            Accessible.name: "Bar surface to customize"
            Component.onCompleted: currentIndex = root.islands ? 1 : 0
        }
        Item {
            Layout.fillWidth: true; Layout.preferredHeight: Theme.barHeight + 24
            BarSurface { zone: root.styleZone; anchors.fill: parent; anchors.margins: 12 }
            LabelText { anchors.centerIn: parent; text: "Live bar preview"; font.family: Theme.barFamily; font.pixelSize: Theme.barFontSize; font.weight: Theme.barFontWeight; color: Theme.barText }
        }
        LiquidComboBox {
            objectName: "barCornerPreset"; Layout.fillWidth: true
            model: ["Pill", "Square", "Square left end", "Square right end", "Custom corners"]
            boundIndex: {
                const found = root.cornerPresets.findIndex(p => root.cornerKeys.every((key, index) => root.selectedCorners[key] === p[index]));
                return found < 0 ? 4 : found;
            }
            enabled: root.ready; Accessible.name: "Bar corner preset"
            onActivated: {
                if (currentIndex >= root.cornerPresets.length) return;
                const next = {};
                root.cornerKeys.forEach((key, index) => next[key] = root.cornerPresets[currentIndex][index]);
                root.patchStyle("corners", next);
            }
        }
        Repeater {
            model: root.cornerKeys
            delegate: ColumnLayout {
                id: cornerRow; required property string modelData
                Layout.fillWidth: true; spacing: 6
                readonly property bool automatic: root.selectedCorners[modelData] < 0
                RowLayout {
                    Layout.fillWidth: true
                    LabelText { text: Theme.tokenTitle(cornerRow.modelData); font.weight: Theme.emphasisWeight; Layout.fillWidth: true }
                    LabelText { text: cornerRow.automatic ? "Automatic" : root.selectedCorners[cornerRow.modelData] + " px"; color: Theme.muted }
                    ExpressiveSwitch {
                        checked: cornerRow.automatic; enabled: root.ready
                        Accessible.name: "Automatic " + Theme.tokenTitle(cornerRow.modelData) + " corner"
                        onToggled: {
                            const requested = checked;
                            checked = Qt.binding(() => cornerRow.automatic);
                            root.corner(cornerRow.modelData, requested ? -1 : Math.round(Theme.barHeight / 2));
                        }
                    }
                }
                LiquidSlider {
                    id: cornerRadius; objectName: "barCorner-" + cornerRow.modelData
                    Layout.fillWidth: true; from: 0; to: 32; stepSize: 1
                    enabled: root.ready && !cornerRow.automatic
                    Accessible.name: Theme.tokenTitle(cornerRow.modelData) + " corner radius"
                    onMoved: if (!pressed) root.corner(cornerRow.modelData, Math.round(value))
                    onPressedChanged: if (!pressed) root.corner(cornerRow.modelData, Math.round(value))
                }
                Binding { target: cornerRadius; property: "value"; value: Theme.barCornerRadius(cornerRow.modelData, Theme.barHeight, root.styleZone); when: !cornerRadius.pressed; restoreMode: Binding.RestoreNone }
            }
        }
        LabelText { visible: Theme.paletteLocked; Layout.fillWidth: true; wrapMode: Text.Wrap; color: Theme.muted; text: (Theme.claudeStyle ? "Claude editorial" : "Liquid glass") + " uses its own fill and outline. Your saved colors and border thickness return in Smoked mode; corners still apply here." }
        LabelText { text: "Outline · " + Math.round(outline.value) + " px (0 hides the border)"; font.weight: Theme.emphasisWeight }
        LiquidSlider {
            id: outline; objectName: "barBorderWidth"; Layout.fillWidth: true; from: 0; to: 4; stepSize: 1
            enabled: root.ready && !Theme.paletteLocked; Accessible.name: "Bar border thickness"
            onMoved: if (!pressed) root.patchStyle("borderWidth", Math.round(value))
            onPressedChanged: if (!pressed) root.patchStyle("borderWidth", Math.round(value))
        }
        Binding { target: outline; property: "value"; value: root.selectedBorderWidth; when: !outline.pressed; restoreMode: Binding.RestoreNone }
        Repeater {
            model: [{key: "borderColor", title: "Border color"}, {key: "fillColor", title: "Fill color"}]
            delegate: ColumnLayout {
                id: colorRow; required property var modelData; Layout.fillWidth: true; enabled: !Theme.paletteLocked
                property string error: ""
                readonly property color selectedColor: root.styleColor(modelData.key)
                function sync() { if (hex && !hex.activeFocus) hex.text = selectedColor.toString(); }
                RowLayout {
                    Layout.fillWidth: true
                    LabelText { text: colorRow.modelData.title; Layout.fillWidth: true }
                    IconButton {
                        visible: ShellState.preferences.colorPicker !== false; enabled: root.ready; tooltip: "Choose " + colorRow.modelData.title.toLowerCase()
                        contentItem: Item { Rectangle { anchors.centerIn: parent; width: 24; height: 24; radius: 8; color: colorRow.selectedColor; border.width: 1; border.color: Theme.border } }
                        onClicked: { root.pickerField = colorRow.modelData.key; borderPicker.initialColor = colorRow.selectedColor; borderPicker.open(); }
                    }
                    ExpressiveField {
                        id: hex; objectName: colorRow.modelData.key === "borderColor" ? "barBorderColor" : "barFillColor"; Layout.preferredWidth: 126; maximumLength: 9
                        font.family: Theme.monoFamily
                        text: colorRow.selectedColor.toString(); Accessible.name: colorRow.modelData.title + " hex color"
                        onEditingFinished: {
                            const value = text.trim();
                            if (!/^#(?:[0-9a-fA-F]{6}|[0-9a-fA-F]{8})$/.test(value)) { colorRow.error = "Use #RRGGBB or #AARRGGBB"; return; }
                            colorRow.error = ""; root.patchStyle(colorRow.modelData.key, value);
                        }
                    }
                    LiquidButton { text: "Reset"; enabled: root.ready; onClicked: { colorRow.error = ""; root.patchStyle(colorRow.modelData.key, ""); } }
                }
                onSelectedColorChanged: sync()
                Connections { target: root; function onStyleZoneChanged() { colorRow.error = ""; colorRow.sync(); } }
                LabelText { visible: !!colorRow.error; text: colorRow.error; color: Theme.red; Layout.fillWidth: true }
            }
        }
        LiquidButton { visible: !!root.styleZone; text: "Reset this island"; enabled: root.ready; onClicked: ShellState.run("setting", {key: "barIslandStyles", token: root.styleZone, value: ""}) }
    }
    Repeater {
        model: BarRegistry.zones
        delegate: SettingsCard {
            id: zoneCard
            required property string modelData
            title: modelData.charAt(0).toUpperCase() + modelData.slice(1)
            description: "Drag with the grip, or use the arrows and position menu."
            LabelText { visible: root.layout[zoneCard.modelData].length === 0; text: "Drop a module here"; color: Theme.muted; Layout.fillWidth: true; horizontalAlignment: Text.AlignHCenter }
            Repeater {
                model: root.layout[zoneCard.modelData]
                delegate: Rectangle {
                    id: moduleRow
                    required property string modelData
                    required property int index
                    Layout.fillWidth: true; implicitHeight: 56; radius: 16
                    color: rowDrop.containsDrag ? Theme.primaryContainer : Theme.surfaceContainer
                    DropArea {
                        id: rowDrop
                        anchors.fill: parent; keys: ["bar-module"]
                        onDropped: drop => { if (drop.source === proxy) { root.move(proxy.moduleId, zoneCard.modelData, moduleRow.index); drop.acceptProposedAction(); } }
                    }
                    RowLayout {
                        anchors.fill: parent; anchors.margins: 8; spacing: 8
                        Item {
                            Layout.preferredWidth: 30; Layout.fillHeight: true
                            LabelText { anchors.centerIn: parent; text: "⠿"; color: Theme.muted; font.pixelSize: Theme.panelTitleSize }
                            MouseArea {
                                anchors.fill: parent; enabled: root.ready
                                cursorShape: Qt.SizeAllCursor
                                drag.target: proxy; drag.axis: Drag.XAndYAxis
                                onPressed: {
                                    const p = mapToItem(proxy.parent, 0, 0);
                                    proxy.x = p.x; proxy.y = p.y; proxy.moduleId = moduleRow.modelData; proxy.visible = true;
                                }
                                onPositionChanged: proxy.Drag.active = drag.active
                                onReleased: { proxy.Drag.drop(); proxy.Drag.active = false; proxy.visible = false; }
                                onCanceled: { proxy.Drag.cancel(); proxy.Drag.active = false; proxy.visible = false; }
                            }
                        }
                        ShellIcon { name: BarRegistry.info(moduleRow.modelData).icon; color: Theme.accent; Layout.preferredWidth: 18; Layout.preferredHeight: 18 }
                        LabelText { text: BarRegistry.info(moduleRow.modelData).title; Layout.fillWidth: true; elide: Text.ElideRight; font.weight: Theme.subtleEmphasisWeight }
                        IconButton { glyph: "↑"; implicitWidth: 28; implicitHeight: 32; enabled: root.ready && moduleRow.index > 0; tooltip: "Move module earlier"; onClicked: root.move(moduleRow.modelData, zoneCard.modelData, moduleRow.index - 1) }
                        IconButton { glyph: "↓"; implicitWidth: 28; implicitHeight: 32; enabled: root.ready && moduleRow.index < root.layout[zoneCard.modelData].length - 1; tooltip: "Move module later"; onClicked: root.move(moduleRow.modelData, zoneCard.modelData, moduleRow.index + 2) }
                        LiquidButton {
                            id: zoneBtn
                            Layout.preferredWidth: 116; implicitHeight: 34; leftPadding: 10; rightPadding: 10
                            enabled: root.ready
                            Accessible.name: BarRegistry.info(moduleRow.modelData).title + " position"
                            onClicked: root.openZoneMenu(zoneBtn, moduleRow.modelData, zoneCard.modelData)
                            contentItem: RowLayout {
                                spacing: 4
                                ShellText {
                                    Layout.fillWidth: true
                                    text: zoneCard.modelData.charAt(0).toUpperCase() + zoneCard.modelData.slice(1)
                                    textFormat: Text.PlainText
                                    color: zoneBtn.palette.buttonText
                                    font: zoneBtn.font
                                    elide: Text.ElideRight
                                    verticalAlignment: Text.AlignVCenter
                                }
                                ShellIcon { name: "chevron-down"; Layout.preferredWidth: 12; Layout.preferredHeight: 12; color: Theme.muted }
                            }
                        }
                        IconButton { glyph: "×"; implicitWidth: 28; implicitHeight: 32; enabled: root.ready; tooltip: "Remove " + BarRegistry.info(moduleRow.modelData).title; onClicked: root.remove(moduleRow.modelData) }
                    }
                }
            }
            Rectangle {
                Layout.fillWidth: true; implicitHeight: 36; radius: 12
                color: appendDrop.containsDrag ? Theme.primaryContainer : "transparent"
                border.color: Theme.outlineVariant; border.width: 1
                LabelText { anchors.centerIn: parent; text: "Drop here to append"; color: Theme.muted; font.pixelSize: Theme.labelSize }
                DropArea {
                    id: appendDrop
                    anchors.fill: parent; keys: ["bar-module"]
                    onDropped: drop => { if (drop.source === proxy) { root.move(proxy.moduleId, zoneCard.modelData, root.layout[zoneCard.modelData].length); drop.acceptProposedAction(); } }
                }
            }
        }
    }
    SettingsCard {
        title: "Available modules"
        description: "Add a module to Right, then choose its position above. Tray, battery and media hide when unavailable. Crowded groups scroll horizontally."
        Repeater {
            model: BarRegistry.modules.filter(m => !BarRegistry.zones.some(z => root.layout[z].includes(m.id)))
            delegate: RowLayout {
                id: availableRow
                required property var modelData
                Layout.fillWidth: true; spacing: 16
                ColumnLayout {
                    Layout.fillWidth: true; spacing: 4
                    LabelText { text: availableRow.modelData.title; font.weight: Theme.emphasisWeight }
                    LabelText { text: availableRow.modelData.detail; color: Theme.muted; font.pixelSize: Theme.smallSize; Layout.fillWidth: true; wrapMode: Text.Wrap }
                }
                LiquidButton { text: "Add"; enabled: root.ready; Accessible.name: "Add " + availableRow.modelData.title; onClicked: root.move(availableRow.modelData.id, "right", root.layout.right.length) }
            }
        }
        LiquidButton { text: "Restore default layout"; enabled: root.ready; onClicked: root.save(BarRegistry.clone(BarRegistry.defaults)) }
    }
    SettingsCard {
        title: "Click and scroll actions"
        description: "Choose a module, then assign its mouse gestures. Default keeps its normal left click; audio scroll adjusts volume, right click mutes, and notifications right click toggles Do Not Disturb. Workspace left click selects the clicked workspace."
        LiquidComboBox {
            id: gestureModule; objectName: "gestureModule"; Layout.fillWidth: true
            model: BarRegistry.modules.map(m => m.title)
            Accessible.name: "Module gestures"
        }
        Repeater {
            model: BarGestures.gestures
            delegate: RowLayout {
                id: gestureRow
                required property string modelData
                required property int index
                readonly property string moduleId: BarRegistry.modules[gestureModule.currentIndex].id
                readonly property string configured: (ShellState.preferences.barGestures || {})[moduleId]?.[modelData] || "default"
                Layout.fillWidth: true
                LabelText { text: BarGestures.labels[gestureRow.index]; Layout.fillWidth: true }
                LiquidComboBox {
                    objectName: "gesture-" + gestureRow.modelData
                    Layout.preferredWidth: 230; Layout.maximumWidth: root.width * .6
                    model: BarGestures.actions.map(a => a.title)
                    boundIndex: Math.max(0, BarGestures.actions.findIndex(a => a.id === gestureRow.configured))
                    enabled: root.ready
                    Accessible.name: BarGestures.labels[gestureRow.index] + " action"
                    onActivated: {
                        const bindings = ShellState.preferences.barGestures || {};
                        const next = Object.assign({}, bindings, {[gestureRow.moduleId]: Object.assign({}, bindings[gestureRow.moduleId] || {}, {[gestureRow.modelData]: BarGestures.actions[currentIndex].id})});
                        ShellState.run("setting", {key: "barGestures", value: next});
                    }
                }
            }
        }
        LiquidButton { text: "Restore default gestures"; enabled: root.ready; onClicked: ShellState.run("setting", {key: "barGestures", value: {}}) }
    }
}
