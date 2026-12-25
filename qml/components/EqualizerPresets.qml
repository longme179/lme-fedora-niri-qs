pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../theme"

// Adapted from Serpantinum MusicPresetButton (AGPL-3.0-or-later, third_party/Serpantinum-NOTICE).
ColumnLayout {
    id: root
    property var eqData: ({})
    property var rows: ["Flat", "Bass", "Treble", "Vocal", "Pop", "Rock", "Jazz", "Classic"]
    property color accentColor: Theme.accent
    signal presetSelected(string name)
    spacing: 8

    Repeater {
        model: [root.rows.slice(0, 4), root.rows.slice(4, 8)]
        delegate: RowLayout {
            id: presetRow
            required property var modelData
            Layout.fillWidth: true
            spacing: 8

            Repeater {
                model: presetRow.modelData
                delegate: AbstractButton {
                    id: chip
                    required property string modelData
                    readonly property bool active: root.eqData && root.eqData.preset === modelData
                    Layout.fillWidth: true
                    Layout.preferredHeight: 30
                    hoverEnabled: true
                    Accessible.name: modelData + " preset"
                    Accessible.role: Accessible.Button
                    onClicked: root.presetSelected(chip.modelData)

                    background: Rectangle {
                        radius: height / 2
                        color: chip.active ? root.accentColor : chip.hovered ? Theme.buttonHover : Theme.buttonFill
                        border.width: chip.visualFocus ? 2 : (chip.active ? 0 : 1)
                        border.color: chip.visualFocus ? Theme.text : Theme.outlineVariant
                        Behavior on color { ColorMotion {} }
                    }

                    contentItem: LabelText {
                        text: chip.modelData
                        horizontalAlignment: Text.AlignHCenter
                        verticalAlignment: Text.AlignVCenter
                        color: chip.active ? Theme.onPrimary : Theme.muted
                        font.family: Theme.buttonFamily
                        font.pixelSize: Theme.labelSize
                        font.weight: chip.active ? Theme.emphasisWeight : Theme.subtleEmphasisWeight
                        Behavior on color { ColorMotion {} }
                    }
                }
            }
        }
    }
}
