pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls
import "../theme"

ComboBox {
    id: root
    property var disabledIndices: []
    // Opt-in declarative index (>= -1; -2 disables): Qt ComboBox breaks currentIndex bindings on user selection.
    property int boundIndex: -2
    Binding {
        target: root
        property: "currentIndex"
        value: root.boundIndex
        when: root.boundIndex >= -1
        restoreMode: Binding.RestoreNone
    }
    onModelChanged: if (boundIndex >= -1) currentIndex = boundIndex
    onActivated: if (boundIndex >= -1) Qt.callLater(() => { if (boundIndex >= -1 && currentIndex !== boundIndex) currentIndex = boundIndex; })
    implicitWidth: Math.max(132, implicitContentWidth + leftPadding + rightPadding)
    implicitHeight: Math.max(40, Math.ceil(contentItem.implicitHeight) + topPadding + bottomPadding)
    leftPadding: 10
    rightPadding: 30
    topPadding: 8
    bottomPadding: 8
    hoverEnabled: true
    font.family: Theme.buttonFamily
    font.pixelSize: Theme.buttonSize
    font.weight: Theme.buttonWeight
    palette.button: Theme.liquidGlass ? Theme.buttonFill : Theme.fieldFill
    palette.buttonText: Theme.liquidGlass ? Theme.buttonText : Theme.fieldText
    palette.text: Theme.liquidGlass ? Theme.buttonText : Theme.fieldText
    palette.base: Theme.panel
    palette.window: Theme.panel
    palette.windowText: Theme.text
    palette.highlight: Theme.accent
    palette.highlightedText: Theme.background

    background: Rectangle {
        radius: root.hovered && Theme.animations && !Theme.calmControls ? 12 : Theme.smallRadius
        color: Theme.claudeStyle
            ? (root.down ? Theme.buttonPressed : root.hovered && root.enabled ? Theme.buttonHover : root.palette.button)
            : (root.down ? Qt.lighter(root.palette.button, 1.18) : root.hovered && root.enabled ? Qt.lighter(root.palette.button, 1.1) : root.palette.button)
        border.width: root.visualFocus ? 2 : 1
        border.color: root.visualFocus ? Theme.accent : Theme.claudeStyle ? Theme.border : Theme.alpha(Theme.border, root.enabled ? 0.65 : 0.35)
        Behavior on color { ColorMotion {} }
        Behavior on radius { MotionAnimation {} }
        GlassMaterial { anchors.fill: parent; radius: parent.radius }
        LiquidFeedback { id: feedback; hovered: root.hovered; pressed: root.down; radius: parent.radius }
    }

    TapHandler { onPressedChanged: if (pressed) { feedback.originX=point.position.x; feedback.originY=point.position.y; } }
    contentItem: ShellText {
        text: root.displayText
        textFormat: Text.PlainText
        color: root.enabled ? (Theme.liquidGlass ? Theme.buttonText : Theme.fieldText) : Theme.muted
        font: root.font
        verticalAlignment: Text.AlignVCenter
        elide: Text.ElideRight
    }

    indicator: ShellIcon {
        x: root.width - width - 10
        y: (root.height - height) / 2
        width: 14
        height: 14
        name: "chevron-down"
        color: root.enabled ? Theme.text : Theme.muted
        rotation: menu.visible ? 180 : 0
        Behavior on rotation { enabled: Theme.animations; MotionAnimation {} }
    }

    delegate: ItemDelegate {
        id: option
        required property int index
        enabled: root.enabled && !root.disabledIndices.includes(index)
        width: Math.max(0, menu.width - menu.leftPadding - menu.rightPadding)
        height: 36
        leftPadding: 12
        rightPadding: 25
        hoverEnabled: menu.opening && menu.progress >= .98
        highlighted: root.highlightedIndex === index
        text: root.textAt(index)
        font: root.font
        Accessible.name: text

        background: Rectangle {
            radius: 8
            color: option.highlighted || option.hovered ? Theme.alpha(Theme.accent, 0.24) : root.currentIndex === option.index ? Theme.alpha(Theme.accent, 0.12) : "transparent"
            Behavior on color { ColorMotion {} }
        }
        contentItem: ShellText {
            text: option.text
            textFormat: Text.PlainText
            color: !option.enabled ? Theme.muted : root.currentIndex === option.index ? Theme.accent : Theme.text
            font: option.font
            verticalAlignment: Text.AlignVCenter
            elide: Text.ElideRight
        }
        Rectangle {
            anchors.right: parent.right
            anchors.rightMargin: 12
            anchors.verticalCenter: parent.verticalCenter
            width: 6
            height: 6
            radius: 3
            color: Theme.accent
            visible: root.currentIndex === option.index
        }
    }

    popup: MotionPopup {
        id: menu
        property bool openUp: false
        property real maxMenuHeight: 300
        property real menuX: root.width - width
        margins: 8
        x: menuX
        y: openUp ? -height - 6 : root.height + 6
        width: Math.max(root.width, 176)
        implicitHeight: Math.min((menuLoader.item ? (menuLoader.item as ListView).contentHeight : Math.max(36, root.count * 36)) + topPadding + bottomPadding, maxMenuHeight)
        padding: 6
        // Keep the menu inside the shell's surface, independent of the system Qt style.
        popupType: Popup.Item
        onAboutToShow: {
            const ov = root.Overlay.overlay;
            if (!ov) {
                openUp = false;
                maxMenuHeight = 300;
                menuX = root.width - width;
                return;
            }
            const pos = root.mapToItem(ov, 0, 0);
            const margin = 8, gap = 6;
            const estH = Math.min(300, Math.max(36, root.count * 36) + topPadding + bottomPadding);
            const spaceBelow = Math.max(0, ov.height - (pos.y + root.height + gap) - margin);
            const spaceAbove = Math.max(0, pos.y - gap - margin);
            openUp = spaceBelow < estH && spaceAbove > spaceBelow;
            maxMenuHeight = Math.max(72, Math.min(300, openUp ? spaceAbove : spaceBelow));
            const idealX = root.width - width;
            const clampedOverlayX = Math.max(margin, Math.min(ov.width - width - margin, pos.x + idealX));
            menuX = clampedOverlayX - pos.x;
        }

        background: Rectangle {
            color: Theme.liquidGlass ? Theme.alpha(Theme.solid(Theme.panel), 0.94) : Theme.panel
            radius: Theme.smallRadius
            border.width: Theme.liquidGlass ? 0 : 1
            border.color: Theme.border
            GlassMaterial { anchors.fill: parent; radius: parent.radius; visible: menu.visible }
        }
        contentItem: Loader {
            id: menuLoader
            active: menu.visible
            sourceComponent: ListView {
                clip: true
                implicitHeight: contentHeight
                model: root.delegateModel
                currentIndex: root.highlightedIndex
                boundsBehavior: Flickable.StopAtBounds
                ScrollIndicator.vertical: ScrollIndicator {}
            }
        }
    }
}
