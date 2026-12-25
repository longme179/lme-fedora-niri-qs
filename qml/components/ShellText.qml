// SPDX-License-Identifier: AGPL-3.0-or-later
// REL: qml/components/LabelText.qml – shared text contract; qml/theme/Theme.qml – font/color tokens.
import QtQuick
import "../theme"

Text {
    id: root
    color: Theme.text
    font.family: Theme.fontFamily
    font.pixelSize: Theme.bodySize
    font.weight: Theme.bodyWeight
    font.hintingPreference: Font.PreferFullHinting
    textFormat: Text.PlainText
    renderType: Text.QtRendering
}
