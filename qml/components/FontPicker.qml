pragma ComponentBehavior: Bound
// SPDX-License-Identifier: MIT
// Copyright (c) 2025 Avenge Media LLC
// Adapted installed-family enumeration from SettingsFontDropdownRow.qml (6640a943).
// Modified: LME editable field, searchable popup, no DMS runtime dependencies.
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../services"
import "../theme"
ExpressiveField {
    id: root
    property var families: []
    property bool showAllVariants: false
    signal fontSelected(string family)
    rightPadding: ShellState.preferences.fontPicker === false ? 12 : 42
    maximumLength: 80
    function reloadFamilies() {
        families = Theme.installedFontFamilies(showAllVariants);
    }
    function ensureFamilies() {
        if (!families.length) reloadFamilies();
    }
    onShowAllVariantsChanged: reloadFamilies()
    IconButton {
        anchors.right: parent.right; anchors.rightMargin: 6; anchors.verticalCenter: parent.verticalCenter
        visible: ShellState.preferences.fontPicker !== false
        objectName: root.objectName + "-menu"
        iconName: "chevron-down"; iconSize: 14; implicitWidth: 32; implicitHeight: 32; tooltip: "Choose installed font"
        onClicked: { root.ensureFamilies(); menu.open(); }
    }
    MotionPopup {
        id: menu
        property bool openUp: false
        property real maxMenuHeight: 340
        property real menuX: Math.min(0, root.width - width)
        margins: 8
        width: Math.max(300, root.width); height: Math.min(340, maxMenuHeight); x: menuX; y: openUp ? -height - 6 : root.height + 6
        padding: 12; closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside
        onAboutToShow: {
            const ov = root.Overlay.overlay;
            if (!ov) {
                openUp = false;
                maxMenuHeight = 340;
                menuX = Math.min(0, root.width - width);
                return;
            }
            const pos = root.mapToItem(ov, 0, 0);
            const margin = 8, gap = 6;
            const spaceBelow = Math.max(0, ov.height - (pos.y + root.height + gap) - margin);
            const spaceAbove = Math.max(0, pos.y - gap - margin);
            openUp = spaceBelow < 340 && spaceAbove > spaceBelow;
            maxMenuHeight = Math.max(140, Math.min(340, openUp ? spaceAbove : spaceBelow));
            const idealX = Math.min(0, root.width - width);
            const clampedOverlayX = Math.max(margin, Math.min(ov.width - width - margin, pos.x + idealX));
            menuX = clampedOverlayX - pos.x;
        }
        background: Loader {
            active: menu.visible
            sourceComponent: Rectangle {
                radius: 20
                color: Theme.liquidGlass ? Theme.alpha(Theme.solid(Theme.panel), 0.94) : Theme.alpha(Theme.panel, Theme.panelOpacity)
                border.width: Theme.liquidGlass ? 0 : 1
                border.color: Theme.outlineVariant
                GlassMaterial { anchors.fill: parent; radius: parent.radius }
            }
        }
        contentItem: Loader {
            active: menu.visible
            sourceComponent: ColumnLayout {
                Component.onCompleted: Qt.callLater(() => search.forceActiveFocus())
                ExpressiveField {
                    id: search; objectName: "fontSearch"; Layout.fillWidth: true
                    placeholderText: "Search installed fonts"; Accessible.name: "Search installed fonts"
                    onAccepted: if (list.count) root.choose(list.model[0])
                    Keys.onDownPressed: { list.currentIndex = 0; list.forceActiveFocus(); }
                }
                RowLayout {
                    Layout.fillWidth: true
                    LabelText { text: "Show all weight variants"; font.pixelSize: Theme.labelSize; color: Theme.muted; Layout.fillWidth: true }
                    ExpressiveSwitch { checked: root.showAllVariants; Accessible.name: "Show all font weight variants"; onToggled: { root.showAllVariants = checked; checked = Qt.binding(() => root.showAllVariants); } }
                }
                ListView {
                    id: list; Layout.fillWidth: true; Layout.fillHeight: true; clip: true
                    reuseItems: true; cacheBuffer: 250
                    model: root.families.filter(f => f.toLowerCase().includes(search.text.trim().toLowerCase()))
                    currentIndex: -1; boundsBehavior: Flickable.StopAtBounds
                    spacing: 4
                    header: Item { height: 4 }
                    footer: Item { height: 4 }
                    ScrollBar.vertical: ScrollBar {}
                    Keys.onReturnPressed: if (currentIndex >= 0) root.choose(model[currentIndex])
                    delegate: Item {
                        id: fontRow
                        required property string modelData
                        required property int index
                        width: list.width; height: option.implicitHeight + 8
                        LiquidButton {
                            id: option; x: 4; y: 4; width: parent.width - 12
                            text: fontRow.modelData; font.family: fontRow.modelData
                            selected: list.currentIndex === fontRow.index
                            onClicked: root.choose(fontRow.modelData)
                            contentItem: RowLayout {
                                spacing: 8
                                ShellText {
                                    text: fontRow.modelData
                                    font: option.font
                                    color: option.selected && option.selectionFill ? Theme.readableOn(option.selectionColor) : option.palette.buttonText
                                    Layout.fillWidth: true
                                    elide: Text.ElideRight
                                }
                                ShellText {
                                    text: "Aa 0123"
                                    font: option.font
                                    color: option.selected && option.selectionFill ? Theme.alpha(Theme.readableOn(option.selectionColor), 0.72) : Theme.muted
                                }
                            }
                        }
                    }
                }
                LabelText { visible: !list.count; text: "No installed fonts match"; color: Theme.muted }
            }
        }
    }
    function choose(family) { root.text = family; fontSelected(family); menu.close(); root.forceActiveFocus(); }
}
