// Role: ClipboardPanel.qml (clipboard layer, fan-in 3).
// Panel/feature UI; dispatches backend actions via ShellState.run(action,payload) where applicable.
pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "../services"
import "../theme"

GlassPanel {
    id: root
    implicitWidth: 620
    implicitHeight: 710
    property bool presented: false
    property string selectedId: ""
    property string previewImage: ""
    property bool activateAfterSearch: false
    readonly property bool previewOpen: !!previewImage
    readonly property bool searchFocused: search.activeFocus
    focus: true; property bool escapeFocusPending: false; Connections { target: root.Window.window; function onActiveFocusItemChanged() { if (root.escapeFocusPending && !root.previewOpen) { root.escapeFocusPending = false; root.focusSearch(); } } }
    // The host (SlideLoader) parks closed panels off-screen without toggling visible,
    // so this panel cannot gate refresh on its own visibility — ClipboardState.monitoring
    // derives from ShellState's panel routing instead (Q6 live-fix round 2).
    function focusSearch() { search.forceActiveFocus(); }
    function activateSelected() {
        const item = ClipboardState.entries[history.currentIndex];
        if (!item) return;
        if (item.kind === "image") { root.previewImage = item.image; previewBack.forceActiveFocus(); }
        else if (!ClipboardState.copyPending) ClipboardState.send("copy", {id: item.id});
    }
    function moveSelection(delta) {
        if (!ClipboardState.entries.length) {
            history.currentIndex = -1;
            selectedId = "";
            return;
        }
        history.currentIndex = Math.max(0, Math.min(ClipboardState.entries.length - 1, history.currentIndex + delta));
        if (history.currentIndex >= 0) selectedId = ClipboardState.entries[history.currentIndex].id;
        history.positionViewAtIndex(history.currentIndex, ListView.Contain);
    }
    Component.onCompleted: if (presented) { ClipboardState.search("", "all"); Qt.callLater(focusSearch); }
    onPresentedChanged: {
        if (presented) {
            ClipboardState.search(search.text, ClipboardState.filter);
            Qt.callLater(focusSearch);
        } else {
            previewImage = "";
            activateAfterSearch = false;
            queryDelay.stop();
        }
    }
    Connections {
        target: ClipboardState
        function onCopied() { ShellState.closePanels(); }
        function onSearched(success) {
            if (!root.activateAfterSearch) return;
            root.activateAfterSearch = false;
            if (success) Qt.callLater(root.activateSelected);
        }
    }
    Keys.onEscapePressed: { if (previewImage) { escapeFocusPending = true; previewImage = ""; } else ShellState.closePanels(); }
    ColumnLayout {
        anchors.fill: parent; anchors.margins: 22; spacing: 14
        RowLayout {
            Layout.fillWidth: true
            ColumnLayout {
                Layout.fillWidth: true; spacing: 5
                LabelText { text: "Clipboard"; Layout.fillWidth: true; font.family: Theme.headingFamily; font.pixelSize: Theme.panelTitleSize; font.weight: Theme.headingWeight }
                LabelText { Layout.fillWidth: true; elide: Text.ElideRight; text: ClipboardState.paused ? "Capture paused" : ClipboardState.capturing ? "Text and images, ready when you need them" : "History is available · capture inactive"; color: Theme.muted; font.pixelSize: Theme.labelSize }
            }
            LiquidButton { text: ClipboardState.paused ? "Resume" : "Pause"; enabled: ClipboardState.ready; onClicked: ClipboardState.send("pause", {value: !ClipboardState.paused}) }
            IconButton { glyph: "×"; tooltip: "Close clipboard"; onClicked: ShellState.closePanels() }
        }
        ExpressiveField {
            id: search
            Layout.fillWidth: true
            placeholderText: "Search clipboard history"
            Accessible.name: "Search clipboard history"
            onTextChanged: queryDelay.restart()
            onAccepted: {
                if (queryDelay.running || ClipboardState.searching || ClipboardState.query !== text) {
                    queryDelay.stop(); root.activateAfterSearch = true; ClipboardState.search(text, ClipboardState.filter);
                } else root.activateSelected();
            }
            Keys.onPressed: event => {
                if (event.key === Qt.Key_Down || event.key === Qt.Key_Up) { root.moveSelection(event.key === Qt.Key_Down ? 1 : -1); event.accepted = true; }
            }
            Timer { id: queryDelay; interval: 160; onTriggered: ClipboardState.search(search.text, ClipboardState.filter) }
        }
        RowLayout {
            Layout.fillWidth: true; spacing: 8
            Repeater {
                model: ["all", "text", "image"]
                delegate: LiquidButton {
                    required property string modelData
                    text: modelData === "all" ? "All" : modelData === "text" ? "Text" : "Images"
                    selected: ClipboardState.filter === modelData
                    onClicked: ClipboardState.search(search.text, modelData)
                }
            }
            Item { Layout.fillWidth: true }
            LabelText { text: ClipboardState.entries.length + " / " + ClipboardState.total; color: Theme.muted; font.family: Theme.monoFamily; font.pixelSize: Theme.labelSize }
            LiquidButton { objectName: "clipboardClear"; text: "Clear"; enabled: ClipboardState.ready && ClipboardState.total > 0; onClicked: ClipboardState.send("clear", {includePinned: false}) }
        }
        LabelText {
            visible: !!text
            text: ClipboardState.message || ClipboardState.state.error || ""
            color: ClipboardState.messageError || ClipboardState.state.error ? Theme.red : Theme.muted
            wrapMode: Text.Wrap; Layout.fillWidth: true; font.pixelSize: 12
        }
        Item {
            Layout.fillWidth: true; Layout.fillHeight: true
            ListView {
                id: history
                anchors.fill: parent; clip: true; spacing: 8
                reuseItems: true; cacheBuffer: 300
                model: root.presented ? ClipboardState.entries : []
                currentIndex: count > 0 ? 0 : -1
                boundsBehavior: Flickable.StopAtBounds
                ScrollBar.vertical: ScrollBar { id: clipScrollBar }
                header: Item { height: 4 }
                footer: Item { height: 4 }
                onModelChanged: {
                    const previous = ClipboardState.entries.findIndex(item => item.id === root.selectedId);
                    currentIndex = previous >= 0 ? previous : ClipboardState.entries.length ? 0 : -1;
                }
                delegate: Item {
                    id: entryWrap
                    required property var modelData
                    required property int index
                    width: history.width; height: modelData.kind === "image" ? 116 : 92
                    Rectangle {
                        id: entry
                        x: 4; width: parent.width - (clipScrollBar.visible ? 16 : 8); height: parent.height
                        radius: 18
                        color: history.currentIndex === entryWrap.index ? Theme.primaryContainer : Theme.surfaceContainerHigh
                        border.width: rowBtn.visualFocus ? 2 : (history.currentIndex === entryWrap.index ? 1 : 0); border.color: Theme.accent
                        RowLayout {
                            anchors.fill: parent; anchors.margins: 12; spacing: 12
                            Item {
                                visible: entryWrap.modelData.kind === "image"
                                Layout.preferredWidth: 104; Layout.fillHeight: true
                                SmartImage { anchors.fill: parent; cache: false; source: entryWrap.modelData.image; fillMode: Image.PreserveAspectFit }
                                MouseArea { objectName: "clipboardImage" + entryWrap.index; anchors.fill: parent; onClicked: { root.previewImage = entryWrap.modelData.image; previewBack.forceActiveFocus(); } }
                            }
                            AbstractButton {
                                id: rowBtn
                                Layout.fillWidth: true; Layout.fillHeight: true
                                Accessible.name: entryWrap.modelData.kind === "image" ? "Preview image" : "Copy clipboard text"
                                enabled: entryWrap.modelData.kind === "image" || ClipboardState.available && !ClipboardState.copyPending
                                onClicked: { root.selectedId = entryWrap.modelData.id; if (entryWrap.modelData.kind === "image") { root.previewImage = entryWrap.modelData.image; previewBack.forceActiveFocus(); } else ClipboardState.send("copy", {id: entryWrap.modelData.id}); }
                                contentItem: ColumnLayout {
                                    spacing: 5
                                    LabelText { text: entryWrap.modelData.preview; Layout.fillWidth: true; wrapMode: Text.Wrap; maximumLineCount: 2; elide: Text.ElideRight; font.pixelSize: 14 }
                                    LabelText { text: (entryWrap.modelData.pinned ? "Pinned · " : "") + (entryWrap.modelData.kind === "image" ? "Click to preview" : Math.max(1, Math.round(entryWrap.modelData.bytes / 1024)) + " KB · Text"); color: Theme.muted; font.pixelSize: 11; Layout.fillWidth: true; wrapMode: Text.Wrap }
                                }
                            }
                            ColumnLayout {
                                spacing: 2
                                IconButton { objectName: "clipboardCopy" + entryWrap.index; visible: entryWrap.modelData.kind === "image"; glyph: "⧉"; tooltip: "Copy image"; implicitWidth: 28; implicitHeight: 28; enabled: ClipboardState.available && !ClipboardState.copyPending; onClicked: ClipboardState.send("copy", {id: entryWrap.modelData.id}) }
                                IconButton { objectName: "clipboardPin" + entryWrap.index; glyph: entryWrap.modelData.pinned ? "◆" : "◇"; tooltip: entryWrap.modelData.pinned ? "Unpin item" : "Pin item"; implicitWidth: 28; implicitHeight: 28; active: entryWrap.modelData.pinned; onClicked: ClipboardState.send("pin", {id: entryWrap.modelData.id}) }
                                IconButton { objectName: "clipboardDelete" + entryWrap.index; glyph: "×"; tooltip: "Delete item"; implicitWidth: 28; implicitHeight: 28; onClicked: ClipboardState.send("delete", {id: entryWrap.modelData.id}) }
                            }
                        }
                    }
                }
            }
            ColumnLayout {
                visible: history.count === 0
                anchors.centerIn: parent; width: parent.width - 64; spacing: 10
                ShellIcon { name: "clipboard"; color: Theme.accent; Layout.preferredWidth: 36; Layout.preferredHeight: 36; Layout.alignment: Qt.AlignHCenter }
                LabelText { text: search.text ? "No matching clipboard items" : "Your next copy starts here"; font.weight: Font.Bold; font.pixelSize: 18; Layout.fillWidth: true; horizontalAlignment: Text.AlignHCenter }
                LabelText { text: search.text ? "Try another word or filter." : "Copy text or an image from an application. It will appear in this history."; color: Theme.muted; Layout.fillWidth: true; wrapMode: Text.Wrap; horizontalAlignment: Text.AlignHCenter }
            }
        }
        Rectangle { Layout.fillWidth: true; Layout.preferredHeight: 1; color: Theme.outlineVariant }
        LabelText { text: "↑ ↓ select · Enter copy text or preview · Esc close"; color: Theme.muted; font.pixelSize: 12; Layout.fillWidth: true; wrapMode: Text.Wrap }
    }
    Rectangle {
        visible: !!root.previewImage
        anchors.fill: parent; radius: parent.radius; color: Theme.alpha(Theme.background, 0.96)
        MouseArea { anchors.fill: parent }
        ColumnLayout {
            anchors.fill: parent; anchors.margins: 28; spacing: 18
            LabelText { text: "Image preview"; font.pixelSize: 22; font.weight: Font.Bold; Layout.fillWidth: true }
            SmartImage { Layout.fillWidth: true; Layout.fillHeight: true; cache: false; source: root.previewImage; fillMode: Image.PreserveAspectFit }
            RowLayout {
                Layout.fillWidth: true
                LiquidButton { id: previewBack; objectName: "clipboardPreviewBack"; text: "Back"; onClicked: { root.previewImage = ""; root.focusSearch(); } }
                Item { Layout.fillWidth: true }
                LiquidButton { objectName: "clipboardOpenImage"; text: "Open with default viewer"; enabled: !ShellState.pendingActions.imageOpen; onClicked: ShellState.run("imageOpen", {path: root.previewImage}) }
            }
        }
    }
}
