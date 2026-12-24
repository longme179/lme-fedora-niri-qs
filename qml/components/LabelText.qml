// REL: qml/components/ShellText.qml – underlying text rendering/font roles must stay compatible.
import QtQuick
import "../theme"
ShellText {
    id: root
    property bool heading: false
    onFontChanged: value => {
        if (!heading && (value.weight >= Font.DemiBold || (Theme.claudeStyle && value.family === Theme.headingFamily)) && value.pixelSize >= Theme.bodySize + 2)
            root.heading = true;
    }
    Component.onCompleted: {
        if (!heading && (font.weight >= Font.DemiBold || (Theme.claudeStyle && font.family === Theme.headingFamily)) && font.pixelSize >= Theme.bodySize + 2)
            heading = true;
    }
    color: Theme.text
    font.family: heading ? Theme.headingFamily : Theme.fontFamily
    font.pixelSize: Theme.bodySize
    font.letterSpacing: heading ? Theme.headingLetterSpacing : 0
    font.hintingPreference: Font.PreferFullHinting
    textFormat: Text.PlainText
    renderType: Text.QtRendering
}
