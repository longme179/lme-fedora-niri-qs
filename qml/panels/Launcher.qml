pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import Quickshell
import Quickshell.Io
import "../services"
import "../services/LauncherSearch.js" as Search
import "../services/LauncherCommands.js" as Commands
import "../settings"
import "../theme"
import "../components"
Item {
    id: root
    implicitWidth: 700; implicitHeight: 650
    property bool presented: false
    property bool suppressVisual: false
    property string role: "launcherFill"
    property real radius: Theme.radius
    property string query: ""
    property string selectedId: ""
    property var emoji: []
    property bool emojiLoaded: false
    property string calculation: ""
    property string calculationError: ""
    property bool calculating: false
    readonly property string mode: query.startsWith(">") ? "commands" : query.startsWith("/") && ShellState.preferences.fileSearchEnabled !== false ? "files" : query.startsWith(":") ? "emoji" : query.startsWith("@") ? "windows" : query.startsWith("=") || /^[\d\s().+*/%^-]+$/.test(query.trim()) && /[+*/%^-]/.test(query) ? "calculator" : "apps"
    readonly property string fileQuery: query.slice(1).trim()
    readonly property var files: ShellState.fileSearch || {query:"",entries:[]}
    readonly property string expression: query.replace(/^=/, "").trim()
    readonly property var results: {
        if (!presented) return [];
        if (mode === "commands") {
            const list = Commands.buildCommands({
                preferences: ShellState.preferences,
                system: ShellState.system,
                dnd: Notifications.dnd,
                batterySaverActive: ShellState.batterySaverActive,
                stayAwake: ShellState.stayAwake,
                vpnEnabled: !!FeatureCatalog.panel("vpn"),
                clipboardEnabled: !!FeatureCatalog.panel("clipboard")
            }, SettingsRegistry.pages);
            return Commands.filterCommands(list, query.slice(1));
        }
        const text = query.replace(/^[:@]/, "").trim().toLowerCase();
        if (mode === "files") return files.query===fileQuery ? (files.entries || []).map(e => Object.assign({},e,{detail:(e.directory ? "Folder · " : "File · ")+e.path})) : [];
        if (mode === "calculator") return calculation && !calculating ? [{kind: "copy", id: "calculation", name: calculation, detail: "Enter to copy result", value: calculation}] : [];
        if (mode === "emoji") return emoji.filter(e => (e.name + " " + e.keywords).includes(text)).slice(0, 100).map(e => ({kind: "copy", id: e.emoji, name: e.emoji + "  " + e.name, detail: "Copy emoji", value: e.emoji}));
        const needWindows = mode === "windows" || text.length > 0;
        const windows = needWindows ? (ShellState.niri.windows || []).filter(w => [w.title || "", w.app_id || ""].join(" ").toLowerCase().includes(text)).map(w => ({kind: "window", id: "window-" + w.id, windowId: w.id, name: w.title || w.app_id || "Window", detail: "Open window · workspace " + (((ShellState.niri.workspaces || []).find(ws => ws.id === w.workspace_id) || {}).idx || "—"), icon: ShellState.windowIcon(w)})) : [];
        if (mode === "windows") return windows;
        const apps = Search.apps(text, ShellState.apps, ShellState.preferences.launcherRanking === false ? {} : ShellState.launcherUsage).map(a => ({kind: "app", id: a.id, name: a.name, detail: a.genericName || a.comment || "Launch application", iconName: a.icon || ""}));
        const commands=ShellState.preferences.launchpadEnabled===false ? [] : Search.apps(text,Object.keys(ShellState.preferences.launchpadEntries || {}).map(id=>Object.assign({id:id},ShellState.preferences.launchpadEntries[id]))).map(entry=>({kind:"launchpad",id:"launchpad-"+entry.id,commandId:entry.id,name:entry.name,detail:"Launchpad · "+(entry.terminal ? "Terminal" : "Background"),iconName:"utilities-terminal"}));
        return [...apps, ...commands, ...(text ? windows : [])];
    }
    function executeCommand(cmd) {
        if (!cmd) return false;
        if (cmd.type === "panel") {
            const available = ShellState.legacyPanels.includes(cmd.panel) || !!FeatureCatalog.panel(cmd.panel);
            if (!available) return false;
            ShellState.togglePanel(cmd.panel);
            return true;
        }
        if (cmd.type === "settings") {
            ShellState.openSettingsPage(cmd.page);
            return true;
        }
        if (cmd.type === "screenshot") {
            ShellState.takeScreenshot(cmd.mode);
            return true;
        }
        if (cmd.type === "setting") {
            ShellState.run("setting", {key: cmd.key, value: cmd.value});
            return false;
        }
        if (cmd.type === "multiSetting") {
            const items = Array.isArray(cmd.items) ? cmd.items : [];
            for (let i = 0; i < items.length; i++)
                ShellState.run("setting", {key: items[i].key, value: items[i].value});
            return false;
        }
        if (cmd.type === "dnd") {
            Notifications.setDnd(cmd.value);
            return false;
        }
        if (cmd.type === "stayAwake") {
            ShellState.stayAwake = !!cmd.value;
            return false;
        }
        if (cmd.type === "run") {
            ShellState.run(cmd.action, cmd.payload || {});
            return false;
        }
        return false;
    }

    function activate(index) {
        const item = results[index];
        if (!item) return;
        if (item.kind === "command") {
            const managedOverlay = executeCommand(item.command);
            if (!managedOverlay) ShellState.closePanels();
            return;
        }
        if (item.kind === "app") LauncherState.launch(item.id);
        else if (item.kind === "launchpad") ShellState.run("launchpadRun",{id:item.commandId});
        else if (item.kind === "window") ShellState.run("focusWindow", {id: item.windowId});
        else if (item.kind === "file") ShellState.run("fileOpen", {path: item.path});
        else ShellState.run("copyText", {text: item.value});
        ShellState.closePanels();
    }
    function focusSearch() { selectedId = ""; query = ""; search.text = ""; search.forceActiveFocus(); resultsList.currentIndex = 0; }
    onResultsChanged: { const previous = results.findIndex(r => r.id === selectedId); resultsList.currentIndex = previous >= 0 ? previous : results.length ? 0 : -1; }
    onQueryChanged: {
        calculation = ""; calculationError = "";
        calculating = mode === "calculator" && expression.length > 0;
        fileDelay.stop(); if(mode === "files" && fileQuery.length>=2) fileDelay.restart();
        calculateDelay.stop(); if (calculating) calculateDelay.restart();
    }
    Timer { id: fileDelay; interval: 180; onTriggered: ShellState.run("fileSearch",{query:root.fileQuery}) }
    Timer { id: calculateDelay; interval: 140; onTriggered: ShellState.run("calculate", {query: root.expression}) }
    FileView {
        id: emojiFile
        path: !root.emojiLoaded && root.mode === "emoji" ? Quickshell.shellPath("assets/emoji.json") : ""
        printErrors: true
        onLoaded: {
            try {
                root.emoji = JSON.parse(text());
                root.emojiLoaded = true;
            } catch (error) {
                root.calculationError = "Emoji index could not be read";
            }
        }
    }
    Component.onCompleted: if (presented) Qt.callLater(focusSearch)
    onPresentedChanged: if (presented) Qt.callLater(focusSearch)
    Connections {
        target: ShellState
        function onLauncherOpenChanged() { if (ShellState.launcherOpen) Qt.callLater(root.focusSearch); }
        function onLastResultChanged() {
            const result = ShellState.lastResult;
            if (!result || result.action !== "calculate" || result.query !== root.expression || root.mode !== "calculator") return;
            root.calculating = false; root.calculation = result.ok ? result.message : ""; root.calculationError = result.ok ? "" : result.message;
        }
    }
    GlassPanel { role: root.role; radius: root.radius; suppressVisual: root.suppressVisual; anchors.fill: parent }
    ColumnLayout {
        anchors.fill: parent; anchors.margins: 24; spacing: 16
        RowLayout {
            Layout.fillWidth: true
            LabelText { text: "Launcher"; font.family: Theme.headingFamily; font.pixelSize: Theme.panelTitleSize; font.weight: Theme.headingWeight; Layout.fillWidth: true }
            LiquidButton { text: "Esc"; onClicked: ShellState.closePanels(); Accessible.name: "Close launcher" }
        }
        LabelText { visible: root.mode === "files"; text: root.fileQuery.length<2 ? "Enter at least two characters after /" : ShellState.pendingActions.fileSearch ? "Searching local folders…" : root.files.query===root.fileQuery && root.files.truncated ? "Results limited; narrow the name or search folders" : "Local filename search"; Layout.fillWidth: true; color: Theme.muted; font.pixelSize: Theme.labelSize }
        ExpressiveField {
            id: search; objectName: "launcherSearch"; Layout.fillWidth: true; Layout.preferredHeight: 52
            placeholderText: "Apps · > commands · / files · = calculate · : emoji · @ windows"; maximumLength: 160; Accessible.name: "Search launcher"
            onTextChanged: { root.selectedId = ""; root.query = text; }
            Keys.onPressed: event => {
                if (event.key === Qt.Key_Escape) { ShellState.closePanels(); event.accepted = true; }
                else if (event.key === Qt.Key_Return || event.key === Qt.Key_Enter) { root.activate(resultsList.currentIndex); event.accepted = true; }
                else if ([Qt.Key_Down, Qt.Key_Up].includes(event.key)) {
                    if (!root.results.length) {
                        event.accepted = true;
                        return;
                    }
                    resultsList.currentIndex = Math.max(0, Math.min(root.results.length - 1, resultsList.currentIndex + (event.key === Qt.Key_Down ? 1 : -1)));
                    root.selectedId = root.results[resultsList.currentIndex] ? root.results[resultsList.currentIndex].id : "";
                    resultsList.positionViewAtIndex(resultsList.currentIndex, ListView.Contain); event.accepted = true;
                }
            }
        }
        LabelText { text: root.calculationError || (root.calculating ? "Calculating…" : ""); visible: text.length > 0; color: root.calculationError ? Theme.red : Theme.muted; Layout.fillWidth: true; wrapMode: Text.Wrap }
        Item {
            Layout.fillWidth: true; Layout.fillHeight: true
            ListView {
                id: resultsList; anchors.fill: parent; clip: true; spacing: 6; model: root.results
                reuseItems: true; cacheBuffer: 300
                boundsBehavior: Flickable.StopAtBounds; ScrollBar.vertical: ScrollBar {}
                header: Item { height: 4 }
                footer: Item { height: 4 }
                delegate: Item {
                    id: resultRow; required property var modelData; required property int index
                    width: resultsList.width; height: Theme.compact ? 62 : 72
                    Rectangle {
                        anchors.top: parent.top; anchors.bottom: parent.bottom
                        x: 4; width: parent.width - 16; radius: 16
                        color: resultsList.currentIndex === resultRow.index ? Theme.primaryContainer
                            : rowMouse.containsMouse ? Theme.alpha(Theme.surfaceContainerHigh, .85) : Theme.alpha(Theme.surfaceContainer, .6)
                        MouseArea {
                            id: rowMouse
                            objectName: "launcherResult-" + resultRow.index
                            anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                            Accessible.role: Accessible.Button; Accessible.name: resultRow.modelData.name
                            onClicked: root.activate(resultRow.index)
                        }
                        RowLayout {
                            anchors.fill: parent; anchors.margins: 12; spacing: 14
                            Item {
                                Layout.preferredWidth: 36; Layout.preferredHeight: 36
                                Rectangle { anchors.fill: parent; radius: 10; visible: appIcon.status !== Image.Ready; color: Theme.alpha(Theme.accent, 0.14) }
                                ShellIcon { anchors.centerIn: parent; width: 20; height: 20; visible: !!resultRow.modelData.shellIcon && appIcon.status !== Image.Ready; name: resultRow.modelData.shellIcon || ""; color: Theme.accent }
                                Image { id: appIcon; anchors.fill: parent; source: resultRow.modelData.icon || (resultRow.modelData.iconName ? ShellState.appIcon(resultRow.modelData.iconName) : ""); sourceSize.width: 36; sourceSize.height: 36; asynchronous: true; fillMode: Image.PreserveAspectFit }
                                LabelText { anchors.centerIn: parent; visible: appIcon.status !== Image.Ready && !resultRow.modelData.shellIcon; text: resultRow.modelData.id === "calculation" ? "=" : resultRow.modelData.kind === "copy" ? resultRow.modelData.value.substring(0, 2) : resultRow.modelData.name.charAt(0); font.pixelSize: Theme.cardTitleSize; font.weight: Theme.emphasisWeight; color: Theme.accent }
                            }
                            ColumnLayout {
                                Layout.fillWidth: true; spacing: 4
                                LabelText { text: resultRow.modelData.name; font.weight: Theme.emphasisWeight; Layout.fillWidth: true; elide: Text.ElideRight }
                                LabelText { text: resultRow.modelData.detail; color: Theme.muted; font.pixelSize: Theme.labelSize; Layout.fillWidth: true; elide: Text.ElideRight }
                            }
                        }
                    }
                }
            }
            LabelText { anchors.centerIn: parent; width: parent.width - 24; visible: !root.results.length && !root.calculating && !root.calculationError; horizontalAlignment: Text.AlignHCenter; wrapMode: Text.Wrap; color: Theme.muted; text: root.mode === "calculator" ? "Enter an arithmetic expression" : "No matching results" }
        }
        Rectangle { Layout.fillWidth: true; Layout.preferredHeight: 1; color: Theme.outlineVariant }
        LabelText { text: root.results.length + " results · ↑ ↓ navigate · Enter open or copy"; color: Theme.muted; font.pixelSize: Theme.labelSize; Layout.fillWidth: true; wrapMode: Text.Wrap }
    }
}
