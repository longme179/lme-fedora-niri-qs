// Shared text primitive wrapping ShellText for labels/headings across panels/settings/bar.
// Used by most QML surfaces (high fan-in via qmldir/type resolution); depends on ../theme/Theme.
// REL: qml/components/ShellText.qml – underlying text rendering/font roles must stay compatible.
import QtQuick
import "../theme"
ShellText {
    id: root
    property bool heading: false
    // Auto-promote genuine section/display headings (semibold+ AND larger than body),
    // while preserving explicit `heading: true` and avoiding bold body hijack.
    onFontChanged: value => {
        if (!heading && value.weight >= Font.DemiBold && value.pixelSize >= Theme.bodySize + 2)
            root.heading = true;
    }
    Component.onCompleted: {
        if (!heading && font.weight >= Font.DemiBold && font.pixelSize >= Theme.bodySize + 2)
            heading = true;
    }
    color: Theme.text
    font.family: heading ? Theme.headingFamily : Theme.fontFamily
    font.pixelSize: Theme.bodySize
    font.hintingPreference: Font.PreferFullHinting
    textFormat: Text.PlainText
    renderType: Text.QtRendering
}
