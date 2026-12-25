// REL: qml/theme/Theme.qml, config/liquid-glass.json – visual roles/tokens must remain coherent.
import QtQuick
import QtQuick.Controls
import "../theme"

Button {
    id: root
    property bool selected: checked
    property bool selectionFill: true
    property color selectionColor: Theme.buttonSelected
    readonly property color targetFill: {
        if (selected) {
            if (!selectionFill) return "transparent";
            if (Theme.claudeStyle && down && Qt.colorEqual(selectionColor, Theme.buttonSelected)) return Theme.pink;
            return selectionColor;
        }
        const base = palette.active.button;
        if (!down && !hovered) return base;
        const custom = !Qt.colorEqual(base, Theme.buttonFill);
        if (down) return custom ? Qt.lighter(base, 1.14) : Theme.buttonPressed;
        return custom ? Qt.lighter(base, 1.08) : Theme.buttonHover;
    }
    property bool glassBackground: !flat && (selected || targetFill.a > 0)
    property real cornerRadius: Theme.controlRadius >= 0 ? Theme.controlRadius : height / 2
    readonly property Rectangle plate: background as Rectangle
    implicitWidth: Math.max(36, contentItem.implicitWidth + leftPadding + rightPadding)
    implicitHeight: Math.max(40, Math.ceil(contentItem.implicitHeight) + topPadding + bottomPadding)
    leftPadding: 16
    rightPadding: 16
    topPadding: 7
    bottomPadding: 7
    hoverEnabled: true
    opacity: enabled ? 1 : 0.35
    palette.button: Theme.buttonFill
    palette.buttonText: Theme.buttonText
    font.family: Theme.buttonFamily
    font.pixelSize: Theme.buttonSize
    font.weight: Theme.buttonWeight
    Accessible.name: text
    z: hovered || down ? 1 : 0
    readonly property real scaleTarget: !Theme.animations || flat || Theme.calmControls ? 1 : down ? .98 - Theme.deformation * .3 : hovered ? 1 + Math.min(.012 + Theme.deformation * .2, 4 / Math.max(1, width, height)) : 1
    readonly property real radiusTarget: flat || Theme.calmControls ? cornerRadius : down ? Math.min(cornerRadius, 12) : hovered && Theme.animations ? Math.min(cornerRadius, Math.max(14, height / 2 - 4)) : cornerRadius
    scale: scaleTarget
    Behavior on scale {
        enabled: Theme.animations
        ScaleAnimator {
            duration: Motion.durationFor("spatial", false, 0)
            easing.type: Easing.BezierSpline
            easing.bezierCurve: Theme.spatialCurve
        }
    }
    background: Rectangle {
        id: plateRect
        readonly property bool glassCoverActive: Theme.liquidGlass && buttonGlass.visible && buttonGlass.shaderActive
        readonly property bool nestedGlassFallback: Theme.liquidGlass && buttonGlass.visible && !buttonGlass.shaderActive
        readonly property bool claudeOutline: Theme.claudeStyle && !root.flat && !(root.selected && root.selectionFill)
        radius: root.radiusTarget
        color: glassCoverActive ? "transparent" : root.targetFill
        border.width: root.visualFocus ? 2 : (nestedGlassFallback || claudeOutline ? 1 : 0)
        border.color: root.visualFocus ? Theme.accent : claudeOutline ? Theme.border : Qt.rgba(1, 1, 1, root.hovered || root.down ? 0.24 : 0.14)
        Behavior on color { enabled: Theme.animations && Theme.animationDuration > 0; ColorMotion {} }
        Behavior on radius { enabled: Theme.animations; MotionAnimation {} }
    }
    GlassMaterial {
        id: buttonGlass
        parent: root.background
        anchors.fill: parent
        skipWhenNested: true
        radius: root.plate ? root.plate.radius : root.cornerRadius
        tintColor: {
            if (root.selected && root.selectionFill) {
                const sel = Qt.color(root.selectionColor);
                return Theme.mix(Theme.panel, sel, sel.a);
            }
            const base = root.palette.active.button;
            const custom = !Qt.colorEqual(base, Theme.buttonFill);
            if (!custom && !root.hovered && !root.down) return Theme.panel;
            const fill = Qt.color(root.targetFill);
            return fill.a > 0 ? Theme.mix(Theme.panel, fill, fill.a) : Theme.panel;
        }
        visible: !!root.background && root.glassBackground && (!root.selected || root.selectionFill || !Theme.glassSelection)
    }
    LiquidFeedback { objectName: "liquidFeedback"; z: -.5; hovered: root.hovered; pressed: root.down; originX: root.pressX; originY: root.pressY; radius: root.plate ? root.plate.radius : root.cornerRadius }
    contentItem: ShellText {
        text: root.text
        textFormat: Text.PlainText
        color: root.selected && root.selectionFill ? Theme.readableOn(buttonGlass.shaderActive ? buttonGlass.tintColor : root.selectionColor) : root.palette.buttonText
        font: root.font
        horizontalAlignment: Text.AlignHCenter
        verticalAlignment: Text.AlignVCenter
        elide: Text.ElideRight
    }
}
