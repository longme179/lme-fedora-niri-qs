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
    readonly property var monitorState: presented ? (NativeState.monitor(ShellState.snapshot.monitor) || {}) : ({})
    readonly property var monitorFields: ShellState.demo ? ShellState.system : MonitorState.systemFields
    readonly property var samples: monitorState.history || []
    property string query: ""
    property int order: 0
    readonly property var processes: {
        if (!presented) return [];
        const needle = query.toLowerCase();
        const list = (monitorState.processes || []).filter(p => !needle || (p.name + " " + p.pid + " " + p.user).toLowerCase().includes(needle));
        return list.sort((a, b) => order === 0 ? (b.cpu || 0) - (a.cpu || 0) || b.memoryBytes - a.memoryBytes
            : order === 1 ? b.memoryBytes - a.memoryBytes
            : (a.name < b.name ? -1 : a.name > b.name ? 1 : 0));
    }
    function percent(value) { return value === null || value === undefined ? "—" : Number(value).toFixed(1)+"%"; }
    function bytes(value) { if (value === null || value === undefined) return "—"; return value >= 1048576 ? (value/1048576).toFixed(1)+" MiB" : (value/1024).toFixed(1)+" KiB"; }
    property bool presented: false
    property Timer unsubscribeDelay: Timer {
        interval: 5000
        onTriggered: root.syncSubscription()
    }
    function syncSubscription() {
        const wanted = presented;
        if (wanted) unsubscribeDelay.stop();
        if (wanted !== MonitorState.enabled) MonitorState.enabled = wanted;
    }
    onPresentedChanged: {
        if (presented) syncSubscription();
        else {
            unsubscribeDelay.restart();
            scroll.contentY = 0;
            processList.contentY = 0;
            if (!ShellState.controlOpen) processSearch.text = "";
        }
    }
    Component.onCompleted: syncSubscription()
    Component.onDestruction: { unsubscribeDelay.stop(); MonitorState.enabled = false; }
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
                    LabelText { text: "System monitor"; font.family: Theme.headingFamily; font.pixelSize: Theme.panelTitleSize; font.weight: Theme.headingWeight }
                    LabelText { text: "2-second samples · only while open"; color: Theme.muted; font.pixelSize: Theme.labelSize }
                }
                LabelText { text: !root.presented || ShellState.system.tempC === null || ShellState.system.tempC === undefined ? "CPU temp —" : "CPU "+Number(ShellState.system.tempC).toFixed(0)+" °C"; color: Theme.yellow; font.family: Theme.monoFamily; font.weight: Theme.emphasisWeight }
            }
            LabelText { visible: !!root.monitorState.error; text: root.monitorState.error || ""; color: Theme.red; Layout.fillWidth: true; wrapMode: Text.Wrap }
            GridLayout {
                Layout.fillWidth: true; columns: root.width >= 500 ? 2 : 1; columnSpacing: 12; rowSpacing: 12
                Repeater {
                    // Fixed integer model prevents Qt Repeater from recreating HistoryChart delegates on each tick.
                    model: 2
                    delegate: Rectangle {
                        id: card; required property int index
                        readonly property string titleText: index === 0 ? "CPU" : "Memory"
                        readonly property string seriesKey: index === 0 ? "cpu" : "memory"
                        readonly property color accentCol: index === 0 ? Theme.cyan : Theme.purple
                        readonly property string valueText: !root.presented ? "—" : index === 0 ? root.percent(root.monitorFields.cpu) : root.percent(root.monitorFields.memoryPercent)
                        Layout.fillWidth: true; implicitHeight: chartBody.implicitHeight + 28; radius: 20; color: Theme.surfaceContainer
                        ColumnLayout {
                            id: chartBody; anchors.left: card.left; anchors.right: card.right; anchors.top: card.top; anchors.margins: 14; spacing: 8
                            RowLayout {
                                Layout.fillWidth: true
                                LabelText { text: card.titleText; font.weight: Theme.emphasisWeight; Layout.fillWidth: true }
                                LabelText {
                                    readonly property bool hasMemory: root.monitorFields.memoryUsedGiB !== undefined && root.monitorFields.memoryUsedGiB !== null && root.monitorFields.memoryTotalGiB !== undefined && root.monitorFields.memoryTotalGiB !== null
                                    visible: card.index === 1 && root.presented && hasMemory
                                    text: hasMemory ? Number(root.monitorFields.memoryUsedGiB).toFixed(1) + " / " + Number(root.monitorFields.memoryTotalGiB).toFixed(1) + " GiB" : ""
                                    color: Theme.muted; font.family: Theme.monoFamily; font.pixelSize: Theme.microSize; font.features: ({ "tnum": 1 })
                                }
                                LabelText { text: card.valueText; color: card.accentCol; font.family: Theme.monoFamily; font.pixelSize: Theme.metricSize; font.weight: Theme.emphasisWeight; font.features: ({ "tnum": 1 }) }
                            }
                            HistoryChart { samples: root.samples; series: card.seriesKey; lineColor: card.accentCol }
                        }
                    }
                }
            }
            Flow {
                Layout.fillWidth: true; spacing: 6
                Repeater {
                    model: (root.monitorState.cores || []).length
                    delegate: Rectangle {
                        id: core; required property int index
                        readonly property var entry: (root.monitorState.cores || [])[index] || ({name: "", percent: null})
                        width: 92; height: 42; radius: 12; color: Theme.surfaceContainerHigh
                        Column {
                            anchors.centerIn: parent; spacing: 1
                            LabelText { anchors.horizontalCenter: parent.horizontalCenter; text: core.entry.name.replace("CPU", "CPU "); color: Theme.muted; font.pixelSize: Theme.microSize; font.weight: Theme.subtleEmphasisWeight }
                            LabelText { anchors.horizontalCenter: parent.horizontalCenter; text: core.entry.percent === null || core.entry.percent === undefined ? "—" : Math.round(core.entry.percent) + "%"; font.family: Theme.monoFamily; font.pixelSize: Theme.labelSize; font.weight: Theme.emphasisWeight; font.features: ({ "tnum": 1 }) }
                        }
                    }
                }
            }
            Rectangle {
                Layout.fillWidth: true; implicitHeight: networkBody.implicitHeight+28; radius: 20; color: Theme.surfaceContainer
                ColumnLayout {
                    id: networkBody; anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top; anchors.margins: 14; spacing: 8
                    LabelText { text: "Network"; font.weight: Theme.emphasisWeight }
                    Repeater {
                        model: (root.monitorState.interfaces || []).length
                        delegate: LabelText {
                            required property int index
                            readonly property var iface: (root.monitorState.interfaces || [])[index] || ({name: "", download: null, upload: null})
                            Layout.fillWidth: true; wrapMode: Text.Wrap; font.family: Theme.monoFamily; font.pixelSize: Theme.labelSize
                            text: iface.name + "   ↓ " + root.bytes(iface.download) + "/s   ↑ " + root.bytes(iface.upload) + "/s"
                            color: Theme.muted
                        }
                    }
                    HistoryChart { series: "download"; samples: root.samples; lineColor: Theme.green; maximum: Math.max(1024,...root.samples.map(s=>s.download || 0)) }
                    LabelText { text: "Download · peak "+root.bytes(Math.max(0,...root.samples.map(s=>s.download || 0)))+"/s"; color: Theme.green; font.family: Theme.monoFamily; font.pixelSize: Theme.microSize }
                }
            }
            RowLayout {
                Layout.fillWidth: true
                LabelText { text: "Processes"; font.weight: Theme.emphasisWeight; font.pixelSize: Theme.cardTitleSize; Layout.fillWidth: true }
                LiquidComboBox { objectName: "processSort"; model: ["CPU", "Memory", "Name"]; boundIndex: root.order; onActivated: root.order = currentIndex; implicitWidth: 120 }
            }
            ExpressiveField { id: processSearch; objectName: "processSearch"; Layout.fillWidth: true; placeholderText: "Search name, PID or user"; maximumLength: 160; Accessible.name: placeholderText; onTextChanged: root.query = text }
            RowLayout {
                Layout.fillWidth: true; Layout.leftMargin: 10; Layout.rightMargin: 20; spacing: 8
                LabelText { text: "Process / PID / user"; color: Theme.muted; font.pixelSize: Theme.microSize; Layout.fillWidth: true }
                LabelText { text: "CPU*"; color: Theme.muted; font.pixelSize: Theme.microSize; Layout.preferredWidth: 60; horizontalAlignment: Text.AlignRight }
                LabelText { text: "Memory"; color: Theme.muted; font.pixelSize: Theme.microSize; Layout.preferredWidth: 82; horizontalAlignment: Text.AlignRight }
            }
            ListView {
                id: processList; objectName: "processList"; Layout.fillWidth: true; Layout.preferredHeight: 260; clip: true
                reuseItems: true; cacheBuffer: 200
                model: root.processes; spacing: 4; boundsBehavior: Flickable.StopAtBounds; ScrollBar.vertical: ScrollBar {}
                delegate: Rectangle {
                    id: row; required property var modelData
                    width: processList.width-10; height: 54; radius: 12; color: Theme.surfaceContainerHigh
                    RowLayout {
                        anchors.fill: parent; anchors.margins: 10; spacing: 8
                        ColumnLayout {
                            Layout.fillWidth: true; spacing: 2
                            LabelText { text: row.modelData.name; textFormat: Text.PlainText; Layout.fillWidth: true; elide: Text.ElideRight; font.weight: Theme.subtleEmphasisWeight }
                            LabelText { text: row.modelData.pid+" · "+row.modelData.user; textFormat: Text.PlainText; Layout.fillWidth: true; elide: Text.ElideRight; color: Theme.muted; font.family: Theme.monoFamily; font.pixelSize: Theme.microSize }
                        }
                        LabelText { text: root.percent(row.modelData.cpu); color: Theme.cyan; font.family: Theme.monoFamily; font.pixelSize: Theme.labelSize; font.features: ({ "tnum": 1 }); Layout.preferredWidth: 60; horizontalAlignment: Text.AlignRight }
                        LabelText { text: root.bytes(row.modelData.memoryBytes); font.family: Theme.monoFamily; font.pixelSize: Theme.labelSize; font.features: ({ "tnum": 1 }); Layout.preferredWidth: 82; horizontalAlignment: Text.AlignRight }
                    }
                }
                LabelText { anchors.centerIn: parent; visible: processList.count === 0; text: ShellState.backendReady ? "No matching processes" : "Connecting…"; color: Theme.muted }
            }
            LabelText { text: root.processes.length+" / "+(root.monitorState.processCount || 0)+" processes · *100% = one CPU thread"; color: Theme.muted; font.pixelSize: Theme.microSize; Layout.fillWidth: true; wrapMode: Text.Wrap }
        }
    }
}
