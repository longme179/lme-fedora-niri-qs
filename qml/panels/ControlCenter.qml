// Role: ControlCenter.qml (host layer, fan-in 4).
// Panel/feature UI; dispatches backend actions via ShellState.run(action,payload) where applicable.
pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts
import Quickshell
import "../components"
import "../services"
import "../theme"

GlassPanel {
    id: root
    role: "controlFill"
    implicitWidth: Math.max(ShellState.preferences.controlWidth || 600, (ShellState.preferences.controlGrid || {}).columns === 8 ? 900 : 480)
    implicitHeight: 900
    focus: true
    property real lastTabChange: 0
    readonly property var tabEntries: ControlRegistry.tabs
    property var tabs: tabEntries.map(tab => tab.title)
    readonly property var tabComponents: ({ControlDashboard: controls, AudioMixer: audio, DeviceControls: devices, Agenda: agenda, SystemMonitor: monitor})
    property bool editing: false
    property bool initialized: false
    // Integer properties remain compatibility boundaries for existing fixtures/imports.
    property int currentTab: Quickshell.env("LME_SHELL_CONTROL_TAB") ? ControlRegistry.indexForId(Quickshell.env("LME_SHELL_CONTROL_TAB")) : ShellState.controlTab
    readonly property var selectedTab: ControlRegistry.tabForIndex(currentTab)
    readonly property int tabIndex: ControlRegistry.positionForIndex(currentTab)
    function selectTab(id) { currentTab = ControlRegistry.indexForId(id); }
    function refreshControls() { if (initialized && visible && ControlRegistry.tabForIndex(currentTab).refresh && ShellState.backendReady) ShellState.run("controlsRefresh"); }
    function markTabRead() { if (ControlRegistry.tabForIndex(currentTab).markRead) Notifications.markRead(); }
    onCurrentTabChanged: { editing = false; ShellState.controlTab = currentTab; markTabRead(); refreshControls(); }
    onVisibleChanged: refreshControls()
    Component.onCompleted: { initialized = true; markTabRead(); refreshControls(); }
    Connections {
        target: ShellState
        function onControlTabChanged() { if (root.currentTab !== ShellState.controlTab) root.currentTab = ShellState.controlTab; }
        function onBackendReadyChanged() { if (ShellState.backendReady) root.refreshControls(); }
    }
    Keys.onEscapePressed: if (editing) editing = false; else ShellState.closePanels()
    Keys.onPressed: event => {
        if (event.key === Qt.Key_Tab && (event.modifiers & Qt.ControlModifier)) {
            const next = ((tabIndex >= 0 ? tabIndex : currentTab) + ((event.modifiers & Qt.ShiftModifier) ? tabs.length - 1 : 1)) % tabs.length;
            if (tabIndex < 0) currentTab = next;
            else selectTab(tabEntries[next].id);
            event.accepted = true;
        }
    }
    ColumnLayout {
        anchors.fill: parent; anchors.margins: 14; spacing: 10
        RowLayout {
            Layout.fillWidth: true; Layout.margins: 8
            ColumnLayout {
                spacing: 3
                LabelText { text: "Control center"; font.pixelSize: 23; font.weight: Font.Bold }
                LabelText { text: "Your desktop, within reach."; color: Theme.muted; font.pixelSize: 12 }
            }
            Item { Layout.fillWidth: true }
            PrivacyIndicator {}
            IconButton { iconName: "settings"; tooltip: "Shell settings"; onClicked: ShellState.togglePanel("settings") }
            IconButton { glyph: "×"; tooltip: "Close control center"; onClicked: ShellState.closePanels() }
        }
        LabelText { visible: !!(ShellState.snapshot.idle || {}).error; text: (ShellState.snapshot.idle || {}).error || ""; textFormat: Text.PlainText; color: Theme.red; Layout.fillWidth: true; wrapMode: Text.Wrap; font.pixelSize: 12 }
        RowLayout {
            Layout.fillWidth: true
            LiquidComboBox {
                Layout.fillWidth: true
                property var profiles: ShellState.preferences.appearanceProfiles || []
                model: profiles.map(p => p.name)
                currentIndex: profiles.findIndex(p => Object.keys(p).filter(k => k !== "name").every(k => Theme.settingsEqual(p[k], ShellState.preferences[k])))
                enabled: !Theme.liquidGlass
                displayText: Theme.liquidGlass ? "Liquid glass" : currentIndex >= 0 ? currentText : "Custom appearance"
                Accessible.name: "Quick appearance profile"
                onActivated: ShellState.run("appearanceApply", {name: currentText})
            }
            LiquidButton { objectName: "controlEdit"; visible: root.selectedTab.id === "controls"; text: root.editing ? "Done" : "Edit layout"; selected: root.editing; onClicked: root.editing = !root.editing }
        }
        RowLayout {
            visible: root.editing; Layout.fillWidth: true
            LabelText { text: "Drop on empty cells, or swap tiles of the same size. Arrow keys find the next valid cell."; Layout.fillWidth: true; wrapMode: Text.Wrap; color: Theme.muted; font.pixelSize: 12 }
            LiquidButton { text: "Widgets…"; onClicked: ShellState.openSettingsPage("controlLayout") }
        }
        RowLayout {
            visible: root.editing; Layout.fillWidth: true
            LiquidComboBox {
                objectName: "controlGridColumns"; model: ["4 columns", "8 columns"]
                currentIndex: (ShellState.preferences.controlGrid || {}).columns === 8 ? 1 : 0
                enabled: !ShellState.pendingActions.setting
                Accessible.name: "Control canvas columns"
                onActivated: if (dashboard.item) (dashboard.item as ControlDashboard).grid.resize(currentIndex ? 8 : 4, (ShellState.preferences.controlGrid || {}).rows || 4)
            }
            LiquidComboBox {
                objectName: "controlGridRows"
                readonly property var choices: [...new Set([8, ...((ShellState.preferences.controlGrid || {}).columns === 8 ? [4] : []), (ShellState.preferences.controlGrid || {}).rows || 8])].sort((a, b) => a - b)
                model: choices.map(rows => rows + " rows")
                currentIndex: Math.max(0, choices.indexOf((ShellState.preferences.controlGrid || {}).rows || 8))
                enabled: !ShellState.pendingActions.setting
                Accessible.name: "Control canvas rows"
                onActivated: if (dashboard.item) (dashboard.item as ControlDashboard).grid.resize((ShellState.preferences.controlGrid || {}).columns || 4, choices[currentIndex])
            }
            Item { Layout.fillWidth: true }
        }
        Item {
            Layout.fillWidth: true; Layout.preferredHeight: tabGrid.implicitHeight
            StretchIndicator {
                objectName: "controlTabIndicator"
                // The `population` statement creates the re-evaluation dependency.
                targetItem: {
                    tabRepeater.population;
                    return root.tabIndex >= 0 && tabRepeater.itemAt(root.tabIndex)
                        ? tabRepeater.itemAt(root.tabIndex) as LiquidButton : null;
                }
                fill: Theme.liquidGlass ? Theme.buttonSelected : Theme.accent
            }
        GridLayout {
            id: tabGrid; anchors.fill: parent; columnSpacing: 5; rowSpacing: 5
            columns: 3
            Repeater {
                id: tabRepeater; model: root.tabEntries
                // itemAt() is not notifiable: count reaches its final value during async
                // incubation before the delegates exist, so bindings resolving itemAt()
                // latch null and never re-run. Expose a revision that changes whenever
                // the delegate population changes.
                property int population: 0
                onItemAdded: population++
                onItemRemoved: population--
                delegate: LiquidButton {
                    required property var modelData
                    required property int index
                    Layout.fillWidth: true
                    Layout.preferredWidth: 1
                    text: modelData.title
                    readonly property bool current: root.currentTab === modelData.legacyIndex
                    selected: Theme.animatedTabs && current; selectionFill: false
                    selectionColor: Theme.liquidGlass ? Theme.buttonSelected : Theme.accent
                    Accessible.role: Accessible.PageTab; Accessible.selected: current
                    palette.button: current && !Theme.animatedTabs ? Theme.liquidGlass ? Theme.buttonSelected : Theme.accent : Theme.surface
                    palette.buttonText: current ? (Theme.liquidGlass ? Theme.onPrimary : Theme.background) : Theme.text
                    onClicked: root.selectTab(modelData.id)
                }
            }
        }
        }
        PageHost {
            id: dashboard
            Layout.fillWidth: true; Layout.fillHeight: true
            // First visits used to build synchronously on the click (a visible stall
            // while the user cycles tabs quickly); the warm-up timer below builds every
            // unvisited tab shortly after the panel opens, so clicks only switch.
            property var pending: []
            property double warmedAt: 0
            property bool warmDone: false
            function warmNext() {
                if (Date.now() - warmedAt < 350) return;
                warmedAt = Date.now();
                if (pending.length) dashboard.preload([pending.shift().id]);
                warmDone = !pending.length   // a plain bool, so the running binding re-evaluates
            }
            // Tab builds incubate (asyncPages): the walk only STARTS builds in quiet
            // windows, and a clicked tab preempts an in-flight incubation. The sync
            // walk used to block the open panel's frames for up to ~1.2 s (devices).
            asyncPages: true
            prewarmGate: () => !root.entering && Date.now() - root.lastTabChange > 600
            Timer {
                interval: 350; repeat: true
                // Runs while the panel is open and — once the stage prewarm builds
                // this tree in the background — also while it sits retained, so
                // the tab walk completes before the first open ever happens. The
                // timer STOPS when the walk is finished (CPU plan Q4/P2a): it used
                // to keep waking ~2.86 times per second forever after the last tab
                // was built, because `entries` stays populated once retained.
                running: root.initialized && !dashboard.warmDone
                         && (root.visible || dashboard.entries && Object.keys(dashboard.entries).length > 0)
                onTriggered: dashboard.warmNext()
                onRunningChanged: if (running) { dashboard.warmDone = false; dashboard.pending = root.tabEntries.filter(tab => tab.id !== root.selectedTab.id) }
            }
            key: root.selectedTab.id || ""
            resolve: id => { const entry = ControlRegistry.tabs.find(tab => tab.id === id)?.entry; return root.tabComponents[entry] || FeatureCatalog.component(entry); }
            onPageLoaded: item => { if (item && "embedded" in item) item.embedded = true; if (item && "host" in item) item.host = dashboard; }
            onKeyChanged: root.lastTabChange = Date.now()
        }
    }
    Component { id: monitor; SystemMonitor {} }
    Component { id: controls; ControlDashboard { editing: root.editing } }
    Component { id: audio; AudioMixer {} }
    Component { id: devices; DeviceControls {} }
    Component { id: agenda; Agenda {} }
}
