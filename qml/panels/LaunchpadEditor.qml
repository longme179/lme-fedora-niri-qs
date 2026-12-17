// Role: LaunchpadEditor.qml (launchpad layer, fan-in 3).
// Panel/feature UI; dispatches backend actions via ShellState.run(action,payload) where applicable.
pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Dialogs
import "../components"
import "../services"
import "../services/LauncherSearch.js" as Search
import "../theme"

ColumnLayout {
    id: root
    spacing: 12
    property bool editing: false
    property bool saving: false
    property string editingId: ""
    property string error: ""
    property string draftName: ""
    property string draftCommand: ""
    property int draftKindIndex: 0
    property int draftModeIndex: 0
    property string draftCwd: ""
    property int editRevision: 0
    readonly property var entries: ShellState.preferences.launchpadEntries || ({})
    readonly property var matches: Search.apps(filter.text,Object.keys(entries).map(id=>Object.assign({id:id},entries[id])))
    function edit(id) {
        editingId = id; const entry = entries[id] || {name: "", command: "", kind: "command", terminal: false, cwd: ""};
        draftName = entry.name; draftCommand = entry.command; draftKindIndex = entry.kind === "bash" ? 1 : 0;
        draftModeIndex = entry.terminal ? 1 : 0; draftCwd = entry.cwd; error = ""; editing = true; editRevision++;
    }
    function save() {
        if (!draftName.trim() || !draftCommand.trim()) { error = "Enter a name and command first."; return; }
        const id = editingId || "task-" + Date.now() + "-" + Math.floor(Math.random() * 100000);
        saving = true; ShellState.run("setting", {key: "launchpadEntries", token: id, value: {name: draftName, command: draftCommand, kind: draftKindIndex ? "bash" : "command", terminal: draftModeIndex === 1, cwd: draftCwd}});
    }
    Connections {
        target: ShellState
        function onLastResultChanged() {
            const result = ShellState.lastResult;
            if (result && result.action === "setting" && !result.pending && root.saving) { root.saving = false; if (result.ok) { root.editing = false; root.error = ""; } else root.error = result.message; }
        }
    }
    Loader {
        id: binaryLoader
        active: false
        onLoaded: (item as FileDialog).open()
        sourceComponent: FileDialog {
            title: "Choose a script or executable"
            onAccepted: {
                const path = decodeURIComponent(selectedFile.toString().replace(/^file:\/\//, ""));
                root.draftCommand = '"' + path.replace(/\\/g, "\\\\").replace(/"/g, '\\"') + '"';
                root.draftKindIndex = 0;
                root.editRevision++;
                Qt.callLater(() => { binaryLoader.active = false; });
            }
            onRejected: Qt.callLater(() => { binaryLoader.active = false; })
            onVisibleChanged: if (!visible) Qt.callLater(() => { binaryLoader.active = false; })
        }
    }
    RowLayout {
        Layout.fillWidth:true
        ExpressiveField { id:filter; objectName:"launchpadSearch"; Layout.fillWidth:true; placeholderText:"Search commands"; Accessible.name:"Search Launchpad" }
        LiquidButton { objectName:"launchpadAdd"; text:"Add command"; enabled:ShellState.backendReady && Object.keys(root.entries).length<100; onClicked:root.edit("") }
    }
    ListView {
        id:list; visible: root.matches.length > 0; Layout.fillWidth:true; Layout.preferredHeight:Math.min(280,contentHeight); clip:true
        reuseItems:true; cacheBuffer:250
        model:root.matches; spacing:8; boundsBehavior:Flickable.StopAtBounds; ScrollBar.vertical:ScrollBar {}
        delegate: Rectangle {
            id:row; required property var modelData; width:list.width-8; height:Math.max(100, rowCol.implicitHeight + 20); radius:16; color:Theme.surface
            readonly property var job:(ShellState.launchpadJobs || {})[modelData.id] || ({})
            ColumnLayout {
                id: rowCol
                anchors.left:parent.left; anchors.right:parent.right; anchors.top:parent.top; anchors.margins:10; spacing:5
                RowLayout {
                    Layout.fillWidth:true
                    LabelText { text:row.modelData.name; font.weight:Font.Bold; Layout.fillWidth:true; elide:Text.ElideRight }
                    LiquidButton { text:"Run"; enabled:ShellState.preferences.launchpadEnabled!==false && !row.job.running; onClicked:ShellState.run("launchpadRun",{id:row.modelData.id}) }
                    IconButton { iconName:"settings"; tooltip:"Edit command"; onClicked:root.edit(row.modelData.id) }
                }
                LabelText { text:row.job.running ? "Running…" : row.job.exitCode!==undefined && row.job.exitCode!==null ? "Exit status: "+row.job.exitCode : (row.modelData.kind==="bash" ? "Bash script" : "Executable")+" · "+(row.modelData.terminal ? "Terminal" : "Background"); color:row.job.exitCode ? Theme.red : Theme.muted; font.pixelSize:12; Layout.fillWidth:true; elide:Text.ElideRight }
                LabelText { text:row.job.log || row.modelData.command.replace(/\n/g," · "); Layout.fillWidth:true; elide:Text.ElideMiddle; color:Theme.muted; font.family:Theme.monoFamily; font.pixelSize:11 }
            }
        }
    }
    LabelText { visible:!root.matches.length; text:"No commands yet. Add a binary command or paste a Bash script."; color:Theme.muted; wrapMode:Text.Wrap; Layout.fillWidth:true }
    Loader {
        active: root.editing
        visible: active
        Layout.fillWidth: true
        sourceComponent: ColumnLayout {
            id: editorForm
            spacing: 10
            function syncFromDraft() {
                title.text = root.draftName;
                command.text = root.draftCommand;
                folder.text = root.draftCwd;
                kind.currentIndex = root.draftKindIndex;
                mode.currentIndex = root.draftModeIndex;
            }
            Component.onCompleted: syncFromDraft()
            Connections {
                target: root
                function onEditRevisionChanged() { editorForm.syncFromDraft(); }
            }
            LabelText { text: root.editingId ? "Edit command" : "New command"; font.weight: Font.Bold }
            ExpressiveField { id: title; objectName: "launchpadName"; Layout.fillWidth: true; placeholderText: "Name"; maximumLength: 80; onTextEdited: root.draftName = text; Accessible.name: "Command name" }
            RowLayout {
                Layout.fillWidth: true
                LiquidComboBox { id: kind; objectName: "launchpadKind"; model: ["Executable + arguments", "Bash script"]; onActivated: root.draftKindIndex = currentIndex; Accessible.name: "Command type" }
                LiquidComboBox { id: mode; objectName: "launchpadMode"; model: ["Background", "Terminal"]; onActivated: root.draftModeIndex = currentIndex; Accessible.name: "Launch mode" }
                LiquidButton { text: "Browse…"; onClicked: { if (binaryLoader.item) (binaryLoader.item as FileDialog).open(); else binaryLoader.active = true; } }
            }
            Rectangle {
                Layout.fillWidth: true; Layout.preferredHeight: 150; radius: 14; color: Theme.surface; border.color: Theme.border
                ScrollView {
                    anchors.fill: parent; anchors.margins: 10; clip: true
                    TextArea {
                        id: command; objectName: "launchpadCommand"; placeholderText: "Executable and arguments, or paste Bash here"
                        wrapMode: TextEdit.Wrap; color: Theme.text; font.family: Theme.monoFamily; font.pixelSize: Theme.bodySize; selectByMouse: true
                        onTextChanged: if (text !== root.draftCommand) root.draftCommand = text
                        Accessible.name: "Command or Bash script"
                    }
                }
            }
            ExpressiveField { id: folder; Layout.fillWidth: true; placeholderText: "Working directory (empty = home)"; onTextEdited: root.draftCwd = text; Accessible.name: "Working directory" }
            LabelText { text: root.error || "Executable mode uses quoted arguments. Use Bash for pipes, variables and multiline scripts. Run only commands you trust."; color: root.error ? Theme.red : Theme.muted; wrapMode: Text.Wrap; Layout.fillWidth: true; font.pixelSize: 12 }
            RowLayout {
                Layout.fillWidth: true
                LiquidButton { objectName: "launchpadSave"; text: "Save"; enabled: !ShellState.pendingActions.setting; onClicked: root.save() }
                LiquidButton { text: "Cancel"; onClicked: root.editing = false }
                Item { Layout.fillWidth: true }
                LiquidButton {
                    text: "Delete"; visible: !!root.editingId; enabled: !ShellState.pendingActions.setting
                    onClicked: {
                        const id = root.editingId;
                        const gone = root.entries[id] || null;
                        root.saving = true;
                        ShellState.run("setting", {key: "launchpadEntries", token: id, value: null});
                        if (gone) UndoState.offer("Removed " + (gone.name || "command"),
                            () => ShellState.run("setting", {key: "launchpadEntries", token: id, value: gone}));
                    }
                }
            }
        }
    }
}
