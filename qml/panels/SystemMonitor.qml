// Role: SystemMonitor.qml (systemMonitor layer, fan-in 2).
// Panel/feature UI; dispatches backend actions via ShellState.run(action,payload) where applicable.
pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../components"
import "../services"
import "../theme"
Item {
    id: root
    objectName: "systemMonitor"
    readonly property var state: NativeState.monitor(ShellState.snapshot.monitor) || {} // Q2: native cores/interfaces/history over the backend process table
    readonly property var samples: state.history || []
    property string query: ""
    property int order: 0
    readonly property var processes: {
        const needle = query.toLowerCase();
        return (state.processes || []).filter(p => (p.name+" "+p.pid+" "+p.user).toLowerCase().includes(needle))
            .sort((a,b) => order === 0 ? (b.cpu || 0)-(a.cpu || 0) || b.memoryBytes-a.memoryBytes : order === 1 ? b.memoryBytes-a.memoryBytes : a.name.localeCompare(b.name));
    }
    function percent(value) { return value === null || value === undefined ? "—" : Number(value).toFixed(1)+"%"; }
    function bytes(value) { if (value === null || value === undefined) return "—"; return value >= 1048576 ? (value/1048576).toFixed(1)+" MiB" : (value/1024).toFixed(1)+" KiB"; }
    // Consumer-counted subscription (CPU plan P2a): the page is RETAINED after its
    // first visit, so Component.onDestruction never runs, and the old always-on
    // subscribe kept /proc/net/dev + the backend process-table sampling running
    // forever after one Monitor visit. The host's pagePresented hook flips
    // `presenting`; a parked page unsubscribes, the presented tab resubscribes
    // (the same consumer-count pattern as WifiWidget/ShellState.watchWifi).
    //
    // The unsubscribe is DEBOUNCED (5 s): a quick tab cycle presents and parks the
    // page within milliseconds, and each flip used to send a monitor IPC — the
    // backend rebuilds its sampler on every enable, and the empty state between
    // flips tears the process table down to "Connecting…", so a fast tab walk
    // paid the resubscribe cost dozens of times per visit round. 5 s of grace
    // keeps one subscription across the walk; the parked page still unsubscribes
    // once the cycling stops.
    property bool presenting: false
    property Timer unsubscribeDelay: Timer {
        interval: 5000
        onTriggered: root.syncSubscription()   // presenting is settled false by now
    }
    function syncSubscription() {
        const wanted = presenting;
        if (wanted === MonitorState.enabled) return;   // no state change, no IPC
        if (wanted) { unsubscribeDelay.stop(); MonitorState.enabled = true; if (ShellState.backendReady) ShellState.run("monitor", {enabled: true}); }
        else { MonitorState.enabled = false; if (ShellState.backendReady) ShellState.run("monitor", {enabled: false}); }
    }
    onPresentingChanged: {
        if (presenting) syncSubscription();   // subscribe at once; park defers to the debounce
        else unsubscribeDelay.restart();
    }
    // The control-center host announces every presentation; this page is `it` when
    // the announcement names this item, and a different page means park -> unsubscribe.
    property var host: null
    onHostChanged: if (host) host.pagePresented.connect(function(item) { root.presenting = (item === root); })
    Component.onCompleted: syncSubscription()   // presenting is false: nothing subscribed until the first presentation
    Component.onDestruction: { unsubscribeDelay.stop(); MonitorState.enabled = false; if (ShellState.backendReady) ShellState.run("monitor", {enabled: false}); }
    Connections { target: ShellState; function onBackendReadyChanged() { if (ShellState.backendReady && root.presenting) root.syncSubscription(); } }
    Flickable {
        id: scroll; anchors.fill: parent; clip: true
        contentWidth: width; contentHeight: body.implicitHeight + 16; boundsBehavior: Flickable.StopAtBounds
        ScrollBar.vertical: ScrollBar {}
        ColumnLayout {
            id: body; width: scroll.width-12; spacing: 16
            RowLayout {
                Layout.fillWidth: true
                ColumnLayout {
                    Layout.fillWidth: true
                    LabelText { text: "System monitor"; font.pixelSize: 22; font.weight: Font.Bold }
                    LabelText { text: "2-second samples · only while open"; color: Theme.muted; font.pixelSize: 12 }
                }
                LabelText { text: ShellState.system.tempC === null || ShellState.system.tempC === undefined ? "CPU temp —" : "CPU "+Number(ShellState.system.tempC).toFixed(0)+" °C"; color: Theme.yellow; font.weight: Font.Bold }
            }
            LabelText { visible: !!root.state.error; text: root.state.error || ""; color: Theme.red; Layout.fillWidth: true; wrapMode: Text.Wrap }
            GridLayout {
                Layout.fillWidth: true; columns: root.width >= 500 ? 2 : 1; columnSpacing: 12; rowSpacing: 12
                Repeater {
                    // The model is the formatted values, not fresh [{...}] objects: a var-list
                    // of new objects re-runs setModel on every ShellState.system identity
                    // change (each Wi-Fi signal tick rebuilds it), and VDM then rebuilds both
                    // delegates through QMetaObjectBuilder — the multi-second GUI stall
                    // measured live (s1-n10-b stall stacks). Strings compare by content, so
                    // delegates rebuild only when a displayed number changes; title/key/color
                    // are static per index instead of riding the model.
                    model: [root.percent(ShellState.system.cpu), root.percent(ShellState.system.memoryPercent)]
                    delegate: Rectangle {
                        id: card; required property var modelData; required property int index
                        readonly property var meta: [{title:"CPU",key:"cpu",color:Theme.cyan},
                                                    {title:"Memory",key:"memory",color:Theme.purple}][index]
                        Layout.fillWidth: true; implicitHeight: chartBody.implicitHeight+28; radius: 20; color: Theme.surfaceContainer
                        ColumnLayout {
                            id: chartBody; anchors.left: card.left; anchors.right: card.right; anchors.top: card.top; anchors.margins: 14; spacing: 8
                            RowLayout {
                                Layout.fillWidth: true
                                LabelText { text: card.meta.title; font.weight: Font.Bold; Layout.fillWidth: true }
                                LabelText { text: card.modelData; color: card.meta.color; font.pixelSize: 20; font.weight: Font.Bold }
                            }
                            HistoryChart { samples: root.samples; series: card.meta.key; lineColor: card.meta.color }
                        }
                    }
                }
            }
            LabelText { text: ShellState.system.memoryUsedGiB === undefined ? "" : ShellState.system.memoryUsedGiB+" / "+ShellState.system.memoryTotalGiB+" GiB used"; color: Theme.muted; font.pixelSize: 12 }
            Flow {
                Layout.fillWidth: true; spacing: 6
                Repeater {
                    model: root.state.cores || []
                    delegate: Rectangle {
                        id: core; required property var modelData
                        width: 80; height: 38; radius: 12; color: Theme.surfaceContainerHigh
                        LabelText { anchors.centerIn: parent; text: core.modelData.name+" "+(core.modelData.percent === null ? "—" : Math.round(core.modelData.percent)+"%"); font.pixelSize: 11 }
                    }
                }
            }
            Rectangle {
                Layout.fillWidth: true; implicitHeight: networkBody.implicitHeight+28; radius: 20; color: Theme.surfaceContainer
                ColumnLayout {
                    id: networkBody; anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top; anchors.margins: 14; spacing: 8
                    LabelText { text: "Network"; font.weight: Font.Bold }
                    Repeater {
                        model: root.state.interfaces || []
                        delegate: LabelText { required property var modelData; Layout.fillWidth: true; wrapMode: Text.Wrap; font.pixelSize: 12; text: modelData.name+"   ↓ "+root.bytes(modelData.download)+"/s   ↑ "+root.bytes(modelData.upload)+"/s"; color: Theme.muted }
                    }
                    HistoryChart { series: "download"; samples: root.samples; lineColor: Theme.green; maximum: Math.max(1024,...root.samples.map(s=>s.download || 0)) }
                    LabelText { text: "Download · peak "+root.bytes(Math.max(0,...root.samples.map(s=>s.download || 0)))+"/s"; color: Theme.green; font.pixelSize: 11 }
                }
            }
            RowLayout {
                Layout.fillWidth: true
                LabelText { text: "Processes"; font.weight: Font.Bold; font.pixelSize: 18; Layout.fillWidth: true }
                LiquidComboBox { objectName: "processSort"; model: ["CPU", "Memory", "Name"]; currentIndex: root.order; onActivated: root.order = currentIndex; implicitWidth: 120 }
            }
            ExpressiveField { objectName: "processSearch"; Layout.fillWidth: true; placeholderText: "Search name, PID or user"; maximumLength: 160; Accessible.name: placeholderText; onTextChanged: root.query = text }
            RowLayout {
                Layout.fillWidth: true
                LabelText { text: "Process / PID / user"; color: Theme.muted; font.pixelSize: 11; Layout.fillWidth: true }
                LabelText { text: "CPU*"; color: Theme.muted; font.pixelSize: 11; Layout.preferredWidth: 60; horizontalAlignment: Text.AlignRight }
                LabelText { text: "Memory"; color: Theme.muted; font.pixelSize: 11; Layout.preferredWidth: 82; horizontalAlignment: Text.AlignRight }
            }
            ListView {
                id: processList; objectName: "processList"; Layout.fillWidth: true; Layout.preferredHeight: 260; clip: true
                model: root.processes; spacing: 4; boundsBehavior: Flickable.StopAtBounds; ScrollBar.vertical: ScrollBar {}
                delegate: Rectangle {
                    id: row; required property var modelData
                    width: processList.width-10; height: 54; radius: 12; color: Theme.surfaceContainerHigh
                    RowLayout {
                        anchors.fill: parent; anchors.margins: 10; spacing: 8
                        ColumnLayout {
                            Layout.fillWidth: true; spacing: 2
                            LabelText { text: row.modelData.name; textFormat: Text.PlainText; Layout.fillWidth: true; elide: Text.ElideRight; font.weight: Font.Medium }
                            LabelText { text: row.modelData.pid+" · "+row.modelData.user; textFormat: Text.PlainText; color: Theme.muted; font.pixelSize: 10 }
                        }
                        LabelText { text: root.percent(row.modelData.cpu); color: Theme.cyan; font.pixelSize: 12; Layout.preferredWidth: 60; horizontalAlignment: Text.AlignRight }
                        LabelText { text: root.bytes(row.modelData.memoryBytes); font.pixelSize: 12; Layout.preferredWidth: 82; horizontalAlignment: Text.AlignRight }
                    }
                }
                LabelText { anchors.centerIn: parent; visible: processList.count === 0; text: ShellState.backendReady ? "No matching processes" : "Connecting…"; color: Theme.muted }
            }
            LabelText { text: root.processes.length+" / "+(root.state.processCount || 0)+" processes · *100% = one CPU thread"; color: Theme.muted; font.pixelSize: 11; Layout.fillWidth: true; wrapMode: Text.Wrap }
        }
    }
}
