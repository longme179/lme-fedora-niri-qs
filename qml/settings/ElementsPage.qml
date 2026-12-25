pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts
import QtQuick.Controls
import "../components"
import "../services"
import "../theme"

ColumnLayout {
    id: root
    spacing: 20
    property alias colorMenu: picker
    property string pickerToken: ""
    QtObject {
        property ColorPicker picker: ColorPicker { id: picker; parent: root.Overlay.overlay; anchors.centerIn: parent; onChosen: color => root.save(root.pickerToken,color.toString(),false) }
    }
    function save(key, value, fonts) {
        const preference = fonts ? "fontOverrides" : "themeOverrides";
        ShellState.run("setting", {key: preference, token: key, value: value.trim()});
    }
    function fontOverride(key) {
        return (ShellState.preferences.fontOverrides || {})[key] || "";
    }
    function rolePreviewText(key) {
        if (key === "heading") return "Heading · Control center & section titles";
        if (key === "button") return "Button · Apply changes & search fields";
        if (key === "bar") return "Bar · 1  2  3  ·  76%  ·  23:30";
        if (key === "mono") return "Mono · 25:00  ·  50%  ·  #9580ff  ·  Mod+Space";
        return "Body · The quick brown fox · Tiếng Việt có dấu · 0123456789";
    }
    SettingsCard {
        title: "Type that feels like you"
        description: "Preview all five typography roles live. Uncustomized roles follow Body automatically; Monospace defaults to an installed mono font."
        FontShowcase { Layout.fillWidth: true }
        PreferenceSwitch { title: "Searchable font menus"; detail: "Browse installed fonts while retaining manual input and live preview"; preference: "fontPicker" }
        Repeater {
            model: Theme.catalog.fonts
            delegate: ColumnLayout {
                id: fontRow; required property var modelData
                readonly property string roleKey: fontRow.modelData.key
                readonly property string overrideValue: root.fontOverride(roleKey)
                readonly property bool isCustom: overrideValue.length > 0
                readonly property string effectiveFamily: family.text.trim() || Theme.fontFor(roleKey)
                readonly property string subWeightBase: Theme.subWeightSuggestion(effectiveFamily)
                readonly property bool missingFont: !Theme.isFontInstalled(effectiveFamily)
                Layout.fillWidth: true; spacing: 6
                RowLayout {
                    Layout.fillWidth: true; spacing: 8
                    LabelText { text: fontRow.modelData.title; Layout.fillWidth: true; Layout.minimumWidth: 0; wrapMode: Text.Wrap; font.weight: Theme.emphasisWeight }
                    LabelText {
                        text: fontRow.isCustom ? "Custom"
                            : (Theme.claudeStyle && (fontRow.roleKey === "heading" || fontRow.roleKey === "body")) ? "Editorial"
                            : (fontRow.roleKey === "body" || fontRow.roleKey === "mono" ? "Default" : "Inherited")
                        font.pixelSize: Theme.labelSize
                        color: fontRow.isCustom ? Theme.accent : Theme.muted
                    }
                    FontPicker {
                        id: family; objectName: "font-" + fontRow.roleKey
                        Layout.preferredWidth: 235; Layout.minimumWidth: 120; maximumLength: 80
                        text: fontRow.overrideValue
                        placeholderText: Theme.fontFor(fontRow.roleKey)
                        Accessible.name: fontRow.modelData.title + " font family"
                        onAccepted: root.save(fontRow.roleKey, text, true)
                        onFontSelected: name => root.save(fontRow.roleKey, name, true)
                    }
                    LiquidButton { text: "Apply"; enabled: !!family.text.trim() && ShellState.backendReady; Accessible.name: "Apply " + fontRow.modelData.title + " font"; onClicked: root.save(fontRow.roleKey, family.text, true) }
                    IconButton { glyph: "↺"; tooltip: "Reset " + fontRow.modelData.title + " font"; enabled: fontRow.isCustom && ShellState.backendReady; onClicked: root.save(fontRow.roleKey, "", true) }
                }
                LabelText {
                    text: root.rolePreviewText(fontRow.roleKey)
                    font.family: fontRow.effectiveFamily
                    font.pixelSize: fontRow.roleKey === "heading" ? Theme.subheadingSize : fontRow.roleKey === "bar" ? Theme.barFontSize : fontRow.roleKey === "mono" ? Theme.monoSize : fontRow.roleKey === "button" ? Theme.buttonSize : Theme.bodySize
                    font.weight: Theme.fontWeightFor(fontRow.roleKey)
                    color: fontRow.isCustom ? Theme.text : Theme.muted
                    Layout.fillWidth: true; elide: Text.ElideRight
                }
                Rectangle {
                    visible: (fontRow.isCustom || fontRow.roleKey === "body" || fontRow.roleKey === "mono") && (fontRow.missingFont || fontRow.subWeightBase.length > 0)
                    Layout.fillWidth: true
                    implicitHeight: warnRow.implicitHeight + 12
                    radius: 10
                    color: Theme.alpha(Theme.yellow, 0.14)
                    border.width: 1
                    border.color: Theme.alpha(Theme.yellow, 0.45)
                    RowLayout {
                        id: warnRow
                        anchors.fill: parent
                        anchors.margins: 6
                        anchors.leftMargin: 10
                        anchors.rightMargin: 8
                        spacing: 8
                        LabelText {
                            text: fontRow.missingFont ? "Font not installed — Qt will use a system fallback." : "Single-weight face collapses bold/regular hierarchy."
                            color: Theme.yellow; font.pixelSize: Theme.labelSize; Layout.fillWidth: true; wrapMode: Text.Wrap
                        }
                        LiquidButton {
                            visible: !fontRow.missingFont && fontRow.subWeightBase.length > 0
                            text: "Use " + fontRow.subWeightBase
                            onClicked: root.save(fontRow.roleKey, fontRow.subWeightBase, true)
                        }
                    }
                }
                Connections { target: ShellState; function onPreferencesChanged() { if (!family.activeFocus) family.text = root.fontOverride(fontRow.roleKey); } }
            }
        }
        LabelText { text: "Text weights"; font.weight: Theme.emphasisWeight; Layout.topMargin: 4 }
        LabelText {
            text: "Adjust thickness per role. Two-weight fonts snap intermediate steps to Regular or Bold; variable or multi-weight fonts render every step."
            color: Theme.muted; font.pixelSize: Theme.smallSize; Layout.fillWidth: true; wrapMode: Text.Wrap
        }
        Repeater {
            model: Theme.catalog.fontWeights || Theme.defaultFontWeights
            delegate: RowLayout {
                id: weightRow; required property var modelData
                readonly property var choices: Theme.catalog.fontWeightChoices || Theme.defaultFontWeightChoices
                readonly property int currentValue: Theme.fontWeightPref(weightRow.modelData.key)
                readonly property int activeIndex: Math.max(0, choices.findIndex(item => item.value === currentValue))
                Layout.fillWidth: true; spacing: 8
                LabelText { text: weightRow.modelData.title; Layout.fillWidth: true; Layout.minimumWidth: 0; wrapMode: Text.Wrap; font.weight: Theme.emphasisWeight }
                LiquidComboBox {
                    id: weightBox; objectName: "weight-" + weightRow.modelData.key
                    Layout.preferredWidth: 235; Layout.minimumWidth: 160
                    enabled: ShellState.backendReady
                    Accessible.name: weightRow.modelData.title
                    model: weightRow.choices.map(item => item.value === 0 ? (weightRow.modelData.autoLabel || item.label) : item.label)
                    boundIndex: weightRow.activeIndex
                    onActivated: index => {
                        const choice = weightRow.choices[index];
                        if (choice !== undefined)
                            ShellState.run("setting", {key: weightRow.modelData.key, value: choice.value});
                    }
                }
                IconButton {
                    glyph: "↺"; tooltip: "Reset " + weightRow.modelData.title
                    enabled: weightRow.currentValue !== 0 && ShellState.backendReady
                    onClicked: ShellState.run("setting", {key: weightRow.modelData.key, value: 0})
                }
            }
        }
        LabelText { text: "Text sizes"; font.weight: Theme.emphasisWeight; Layout.topMargin: 4 }
        Repeater {
            model: Theme.catalog.fontSizes || Theme.defaultFontSizes
            delegate: ColumnLayout {
                id: sizeRow; required property var modelData
                readonly property string unitText: sizeRow.modelData.unit || " px"
                readonly property int stepVal: sizeRow.modelData.step || 1
                Layout.fillWidth: true; spacing: 6
                LabelText { text: sizeRow.modelData.title + " · " + Math.round(sizeSlider.value) + sizeRow.unitText; font.weight: Theme.emphasisWeight }
                LiquidSlider {
                    id: sizeSlider; objectName: "size-" + sizeRow.modelData.key
                    Layout.fillWidth: true; from: sizeRow.modelData.min; to: sizeRow.modelData.max; stepSize: sizeRow.stepVal
                    enabled: ShellState.backendReady; Accessible.name: sizeRow.modelData.title
                    onMoved: if (!pressed) ShellState.run("setting", {key: sizeRow.modelData.key, value: Math.round(value)})
                    onPressedChanged: if (!pressed) ShellState.run("setting", {key: sizeRow.modelData.key, value: Math.round(value)})
                }
                Binding { target: sizeSlider; property: "value"; value: Theme.fontSizeValue(sizeRow.modelData.key); when: !sizeSlider.pressed; restoreMode: Binding.RestoreNone }
            }
        }
        Flow {
            Layout.fillWidth: true; spacing: 8
            LiquidButton {
                text: "Reset font overrides"
                enabled: Object.keys(ShellState.preferences.fontOverrides || {}).length > 0 && ShellState.backendReady
                onClicked: {
                    const gone = ShellState.preferences.fontOverrides || {};
                    if (!Object.keys(gone).length) return;
                    ShellState.run("setting", {key: "fontOverrides", value: {}});
                    UndoState.offer("Font overrides reset", () => ShellState.run("setting", {key: "fontOverrides", value: gone}));
                }
            }
            LiquidButton {
                text: "Reset text weights"
                readonly property bool hasCustomWeight: (Theme.catalog.fontWeights || Theme.defaultFontWeights).some(w => Theme.fontWeightPref(w.key) !== 0)
                enabled: hasCustomWeight && ShellState.backendReady
                onClicked: {
                    const specs = Theme.catalog.fontWeights || Theme.defaultFontWeights;
                    const previous = {};
                    for (const spec of specs) {
                        const current = Theme.fontWeightPref(spec.key);
                        if (current !== 0) {
                            previous[spec.key] = current;
                            ShellState.run("setting", {key: spec.key, value: 0});
                        }
                    }
                    if (!Object.keys(previous).length) return;
                    UndoState.offer("Text weights reset", () => {
                        for (const key of Object.keys(previous))
                            ShellState.run("setting", {key: key, value: previous[key]});
                    });
                }
            }
            LiquidButton {
                text: "Reset text sizes"
                readonly property bool hasCustomSize: (Theme.catalog.fontSizes || Theme.defaultFontSizes).some(s => Theme.fontSizeValue(s.key) !== s.default)
                enabled: hasCustomSize && ShellState.backendReady
                onClicked: {
                    const specs = Theme.catalog.fontSizes || Theme.defaultFontSizes;
                    const previous = {};
                    for (const spec of specs) {
                        const current = Theme.fontSizeValue(spec.key);
                        if (current !== spec.default) {
                            previous[spec.key] = current;
                            ShellState.run("setting", {key: spec.key, value: spec.default});
                        }
                    }
                    if (!Object.keys(previous).length) return;
                    UndoState.offer("Text sizes reset", () => {
                        for (const key of Object.keys(previous))
                            ShellState.run("setting", {key: key, value: previous[key]});
                    });
                }
            }
        }
    }
    SettingsCard {
        title: "Live element preview"
        description: "Hover and press these controls while editing. They use the same colors, fonts and motion as the desktop."
        Flow {
            Layout.fillWidth: true; spacing: 12
            LiquidButton { objectName: "elementPreviewButton"; text: "Preview" }
            IconButton { iconName: "settings"; tooltip: "Preview icon" }
            ExpressiveSwitch { checked: true; Accessible.name: "Preview switch" }
            ExpressiveField { width: 160; placeholderText: "Preview input"; Accessible.name: "Preview input" }
        }
    }
    SettingsCard {
        title: "Color your elements"
        enabled: !Theme.paletteLocked
        description: Theme.liquidGlass ? "Liquid glass is active. Switch to Smoked in Appearance to edit your saved element colors. Font settings above still apply."
            : Theme.claudeStyle ? "Claude editorial is active. Switch to Smoked in Appearance to edit your saved element colors. Font settings above still apply."
            : "Change individual UI classes using #RRGGBB or #AARRGGBB (alpha first). Reset returns an element to its inherited palette. Changes apply immediately and save in Appearance profiles."
        PreferenceSwitch { title: "Visual color picker"; detail: "Choose HSV and opacity, with alpha-first hex input"; preference: "colorPicker" }
        RowLayout {
            Layout.fillWidth: true
            LiquidComboBox { id: group; objectName: "elementGroup"; model: Theme.catalog.colors.map(g => g.title); Accessible.name: "Element color group" }
            ExpressiveField { id: filter; Layout.fillWidth: true; placeholderText: "Filter elements"; Accessible.name: "Filter theme elements" }
        }
        Repeater {
            model: (Theme.catalog.colors[group.currentIndex] || {tokens: []}).tokens
            delegate: ColumnLayout {
                id: row
                required property string modelData
                visible: filter.text.length === 0 || Theme.tokenTitle(modelData).toLowerCase().includes(filter.text.toLowerCase())
                Layout.fillWidth: true; spacing: 4
                property string error: ""
                function apply() {
                    const value = hex.text.trim();
                    if (!/^#(?:[0-9a-fA-F]{6}|[0-9a-fA-F]{8})$/.test(value)) { error = "Use #RRGGBB or #AARRGGBB"; return; }
                    error = ""; root.save(modelData, value, false);
                }
                RowLayout {
                    Layout.fillWidth: true; spacing: 10
                    IconButton { objectName: "color-" + row.modelData; visible: ShellState.preferences.colorPicker !== false; tooltip: "Choose " + Theme.tokenTitle(row.modelData); contentItem: Item { Rectangle { anchors.centerIn: parent; width: 24; height: 24; radius: 8; color: Theme.tokenColor(row.modelData); border.width: 1; border.color: Theme.border } } onClicked: { root.pickerToken=row.modelData; picker.initialColor=Theme.tokenColor(row.modelData); picker.open(); } }
                    LabelText { text: Theme.tokenTitle(row.modelData); Layout.fillWidth: true; wrapMode: Text.Wrap; font.weight: Theme.subtleEmphasisWeight }
                    ExpressiveField {
                        id: hex; objectName: "element-" + row.modelData; Layout.preferredWidth: 126; maximumLength: 9
                        font.family: Theme.monoFamily
                        text: (ShellState.preferences.themeOverrides || {})[row.modelData] || Theme.tokenColor(row.modelData).toString()
                        Accessible.name: Theme.tokenTitle(row.modelData) + " hex color"
                        onAccepted: row.apply()
                    }
                    LiquidButton { text: "Apply"; enabled: ShellState.backendReady; Accessible.name: "Apply " + Theme.tokenTitle(row.modelData); onClicked: row.apply() }
                    IconButton { glyph: "↺"; tooltip: "Reset " + Theme.tokenTitle(row.modelData); enabled: ShellState.backendReady; onClicked: { row.error = ""; root.save(row.modelData, "", false); } }
                }
                LabelText { visible: !!row.error; text: row.error; color: Theme.red; Layout.fillWidth: true }
                Connections { target: ShellState; function onPreferencesChanged() { if (!hex.activeFocus) hex.text = (ShellState.preferences.themeOverrides || {})[row.modelData] || Theme.tokenColor(row.modelData).toString(); } }
            }
        }
        LiquidButton {
            text: "Reset all element colors"
            onClicked: {
                const gone = ShellState.preferences.themeOverrides || {};
                if (!Object.keys(gone).length) return;
                ShellState.run("setting", {key: "themeOverrides", value: {}});
                UndoState.offer("Element colors reset", () => ShellState.run("setting", {key: "themeOverrides", value: gone}));
            }
        }
    }
}
