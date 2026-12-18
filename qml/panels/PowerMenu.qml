// Role: PowerMenu.qml (power layer, fan-in 3).
// Panel/feature UI; dispatches backend actions via ShellState.run(action,payload) where applicable.
pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Layouts
import "../services"
import "../theme"
import "../components"

Item {
    id: root
    implicitWidth: 440
    implicitHeight: Math.max(310, bodyCol.implicitHeight + 48)
    focus: true
    property bool suppressVisual: false
    property string role: "panelFill"
    property real radius: Theme.radius
    property string pendingAction: ""
    property string pendingLabel: ""

    function requestAction(action, label) {
        pendingAction = action;
        pendingLabel = label;
    }

    Connections {
        target: ShellState
        function onPowerOpenChanged() { root.pendingAction = ""; }
    }
    Keys.onEscapePressed: ShellState.closePanels()

    component PowerButton: LiquidButton {
        id: powerButton
        required property string actionName
        required property string label
        property string iconName: "power"
        property color accent: Theme.purple
        Layout.fillWidth: true
        Layout.preferredHeight: 58
        Accessible.name: label
        onClicked: {
            if (actionName === "lock") {
                ShellState.run("lock");
                ShellState.closePanels();
            } else root.requestAction(actionName, label);
        }
        background: Rectangle {
            radius: Theme.smallRadius
            color: powerButton.hovered ? Theme.surface : Theme.alpha(Theme.surface, 0.55)
            border.color: powerButton.visualFocus || powerButton.activeFocus ? powerButton.accent : Theme.border
            border.width: powerButton.visualFocus || powerButton.activeFocus ? 2 : 1
        }
        contentItem: RowLayout {
            spacing: 12
            ShellIcon { name: powerButton.iconName; color: powerButton.accent; Layout.preferredWidth: 24; Layout.preferredHeight: 20 }
            ShellText { text: powerButton.label; color: Theme.text; font.family: Theme.buttonFamily; font.pixelSize: Theme.bodySize; font.weight: Font.Medium }
            Item { Layout.fillWidth: true }
            ShellIcon { name: "chevron-right"; Layout.preferredWidth: 14; Layout.preferredHeight: 14; color: Theme.muted }
        }
    }

    GlassPanel { role: root.role; radius: root.radius; suppressVisual: root.suppressVisual; anchors.fill: parent }

    ColumnLayout {
        id: bodyCol
        anchors.fill: parent
        anchors.margins: 24
        spacing: 14
        RowLayout {
            Layout.fillWidth: true
            ColumnLayout {
                spacing: 3
                ShellText { text: root.pendingAction ? root.pendingLabel + "?" : "Take a break"; color: Theme.text; font.family: Theme.headingFamily; font.pixelSize: Theme.panelTitleSize; font.weight: Theme.headingWeight }
                ShellText { text: root.pendingAction ? "Confirm to continue." : "Your session, your pace."; color: Theme.muted; font.family: Theme.fontFamily; font.pixelSize: Theme.smallSize }
            }
            Item { Layout.fillWidth: true }
            IconButton { glyph: "×"; tooltip: "Close power menu"; onClicked: ShellState.closePanels() }
        }

        GridLayout {
            visible: !root.pendingAction
            columns: 2
            columnSpacing: 12
            rowSpacing: 12
            Layout.fillWidth: true
            PowerButton { actionName: "lock"; label: "Lock"; iconName: "lock"; accent: Theme.cyan }
            PowerButton { actionName: "suspend"; label: "Suspend"; iconName: "suspend" }
            PowerButton { actionName: "logout"; label: "Log out"; iconName: "logout"; accent: Theme.yellow }
            PowerButton { actionName: "reboot"; label: "Restart"; iconName: "refresh"; accent: Theme.pink }
            PowerButton { actionName: "poweroff"; label: "Shut down"; iconName: "power"; accent: Theme.red; Layout.columnSpan: 2 }
        }

        Rectangle {
            visible: root.pendingAction.length > 0
            Layout.fillWidth: true
            Layout.fillHeight: true
            radius: Theme.smallRadius
            color: Theme.surface
            ColumnLayout {
                anchors.fill: parent
                anchors.margins: 18
                spacing: 16
                ShellText {
                    Layout.fillWidth: true
                    wrapMode: Text.WordWrap
                    text: root.pendingAction === "suspend" ? "Your session will stay open while the laptop sleeps." : "Save your work before continuing. Open applications may close."
                    color: Theme.text
                    font.family: Theme.fontFamily
                    font.pixelSize: 14
                }
                Item { Layout.fillHeight: true }
                RowLayout {
                    Layout.fillWidth: true
                    LiquidButton {
                        text: "Go back"
                        Layout.fillWidth: true
                        onClicked: root.pendingAction = ""
                        palette.button: Theme.panel
                        palette.buttonText: Theme.text
                    }
                    LiquidButton {
                        text: "Confirm " + root.pendingLabel.toLowerCase()
                        Layout.fillWidth: true
                        onClicked: {
                            const action = root.pendingAction;
                            root.pendingAction = "";
                            ShellState.closePanels();
                            ShellState.run(action);
                        }
                        palette.button: Theme.red
                        palette.buttonText: Theme.background
                    }
                }
            }
        }
        ShellText { Layout.fillWidth: true; wrapMode: Text.WordWrap; text: "Session actions run through Fedora’s user session and logind."; color: Theme.muted; font.family: Theme.fontFamily; font.pixelSize: 12 }
    }
}
