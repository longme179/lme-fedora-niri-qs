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
    readonly property var tabEntries: ControlRegistry.tabs
    property var tabs: tabEntries.map(tab => tab.title)
    readonly property var tabComponents: ({ControlDashboard: controls, AudioMixer: audio, DeviceControls: devices, Agenda: agenda, SystemMonitor: monitor})
    property bool editing: false
    property bool initialized: false
    property bool presented: false
    property int currentTab: Quickshell.env("LME_SHELL_CONTROL_TAB") ? ControlRegistry.indexForId(Quickshell.env("LME_SHELL_CONTROL_TAB")) : ShellState.controlTab
    readonly property var selectedTab: ControlRegistry.tabForIndex(currentTab)
    readonly property int tabIndex: ControlRegistry.positionForIndex(currentTab)
    function selectTab(id) { currentTab = ControlRegistry.indexForId(id); }
    function refreshControls() { if (initialized && presented && ControlRegistry.tabForIndex(currentTab).refresh && ShellState.backendReady) ShellState.run("controlsRefresh"); }
    function markTabRead() { if (presented && ControlRegistry.tabForIndex(currentTab).markRead) Notifications.markRead(); }
    onCurrentTabChanged: { editing = false; ShellState.controlTab = currentTab; markTabRead(); refreshControls(); }
    onPresentedChanged: if (presented) { markTabRead(); refreshControls(); }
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
                LabelText { text: "Control center"; font.family: Theme.headingFamily; font.pixelSize: Theme.panelTitleSize; font.weight: Theme.headingWeight }
                LabelText { text: "Your desktop, within reach."; color: Theme.muted; font.pixelSize: Theme.labelSize }
            }
            Item { Layout.fillWidth: true }
            PrivacyIndicator {}
            IconButton { iconName: "settings"; tooltip: "Shell settings"; onClicked: ShellState.togglePanel("settings") }
            IconButton { glyph: "×"; tooltip: "Close control center"; onClicked: ShellState.closePanels() }
        }
        LabelText { visible: !!(ShellState.idle || {}).error; text: (ShellState.idle || {}).error || ""; textFormat: Text.PlainText; color: Theme.red; Layout.fillWidth: true; wrapMode: Text.Wrap; font.pixelSize: Theme.labelSize }
        RowLayout {
            Layout.fillWidth: true
            LiquidComboBox {
                Layout.fillWidth: true
                property var profiles: ShellState.preferences.appearanceProfiles || []
                model: profiles.map(p => p.name)
                currentIndex: profiles.findIndex(p => Object.keys(p).filter(k => k !== "name").every(k => Theme.settingsEqual(p[k], ShellState.preferences[k])))
                enabled: !Theme.paletteLocked
                displayText: Theme.liquidGlass ? "Liquid glass" : Theme.claudeStyle ? (Theme.claudeDark ? "Claude (Dark)" : "Claude (Light)") : currentIndex >= 0 ? currentText : "Custom appearance"
                Accessible.name: "Quick appearance profile"
                onActivated: idx => {
                    const chosen = profiles[idx];
                    currentIndex = Qt.binding(() => profiles.findIndex(p => Object.keys(p).filter(k => k !== "name").every(k => Theme.settingsEqual(p[k], ShellState.preferences[k]))));
                    if (chosen) ShellState.run("appearanceApply", {name: chosen.name});
                }
            }
            LiquidButton { objectName: "controlEdit"; visible: root.selectedTab.id === "controls"; text: root.editing ? "Done" : "Edit layout"; selected: root.editing; onClicked: root.editing = !root.editing }
        }
        RowLayout {
            visible: root.editing; Layout.fillWidth: true
            LabelText { text: "Drop on empty cells, or swap tiles of the same size. Arrow keys find the next valid cell."; Layout.fillWidth: true; wrapMode: Text.Wrap; color: Theme.muted; font.pixelSize: Theme.labelSize }
            LiquidButton { text: "Widgets…"; onClicked: ShellState.openSettingsPage("controlLayout") }
        }
        RowLayout {
            visible: root.editing; Layout.fillWidth: true
            LiquidComboBox {
                objectName: "controlGridColumns"; model: ["4 columns", "8 columns"]
                currentIndex: (ShellState.preferences.controlGrid || {}).columns === 8 ? 1 : 0
                enabled: !ShellState.pendingActions.setting
                Accessible.name: "Control canvas columns"
                onActivated: idx => {
                    const cols = idx ? 8 : 4;
                    currentIndex = Qt.binding(() => (ShellState.preferences.controlGrid || {}).columns === 8 ? 1 : 0);
                    if (dashboard.item) (dashboard.item as ControlDashboard).grid.resize(cols, (ShellState.preferences.controlGrid || {}).rows || 4);
                }
            }
            LiquidComboBox {
                objectName: "controlGridRows"
                readonly property var choices: [...new Set([8, ...((ShellState.preferences.controlGrid || {}).columns === 8 ? [4] : []), (ShellState.preferences.controlGrid || {}).rows || 8])].sort((a, b) => a - b)
                model: choices.map(rows => rows + " rows")
                currentIndex: Math.max(0, choices.indexOf((ShellState.preferences.controlGrid || {}).rows || 8))
                enabled: !ShellState.pendingActions.setting
                Accessible.name: "Control canvas rows"
                onActivated: idx => {
                    const rows = choices[idx];
                    currentIndex = Qt.binding(() => Math.max(0, choices.indexOf((ShellState.preferences.controlGrid || {}).rows || 8)));
                    if (dashboard.item && rows !== undefined) (dashboard.item as ControlDashboard).grid.resize((ShellState.preferences.controlGrid || {}).columns || 4, rows);
                }
            }
            Item { Layout.fillWidth: true }
        }
        Item {
            Layout.fillWidth: true; Layout.preferredHeight: tabGrid.implicitHeight
            StretchIndicator {
                objectName: "controlTabIndicator"
                targetItem: {
                    tabRepeater.population;
                    return root.tabIndex >= 0 && tabRepeater.itemAt(root.tabIndex)
                        ? tabRepeater.itemAt(root.tabIndex) as LiquidButton : null;
                }
                fill: Theme.claudeStyle ? Theme.primaryContainer : Theme.liquidGlass ? Theme.buttonSelected : Theme.accent
            }
        GridLayout {
            id: tabGrid; anchors.fill: parent; columnSpacing: 5; rowSpacing: 5
            columns: width >= 620 ? root.tabEntries.length : 3
            Repeater {
                id: tabRepeater; model: root.tabEntries
                // Qt Repeater.itemAt() is non-notifiable during async incubation; bump population so bindings re-run.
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
                    flat: Theme.claudeStyle
                    selected: Theme.animatedTabs && current; selectionFill: false
                    selectionColor: Theme.claudeStyle ? Theme.primaryContainer : Theme.liquidGlass ? Theme.buttonSelected : Theme.accent
                    Accessible.role: Accessible.PageTab; Accessible.selected: current
                    palette.button: current && !Theme.animatedTabs ? (Theme.claudeStyle ? Theme.primaryContainer : Theme.liquidGlass ? Theme.buttonSelected : Theme.accent) : (Theme.claudeStyle ? "transparent" : Theme.surface)
                    palette.buttonText: current ? (Theme.claudeStyle ? Theme.text : Theme.liquidGlass ? Theme.onPrimary : Theme.background) : (Theme.claudeStyle ? Theme.muted : Theme.text)
                    onClicked: root.selectTab(modelData.id)
                }
            }
        }
        }
        PageHost {
            id: dashboard
            Layout.fillWidth: true; Layout.fillHeight: true
            hostPresented: root.presented
            asyncPages: true
            key: root.selectedTab.id || ""
            resolve: id => { const entry = ControlRegistry.tabs.find(tab => tab.id === id)?.entry; return root.tabComponents[entry] || FeatureCatalog.component(entry); }
            onPageLoaded: item => { if (item && "embedded" in item) item.embedded = true; }
        }
    }
    Component { id: monitor; SystemMonitor {} }
    Component { id: controls; ControlDashboard { editing: root.editing } }
    Component { id: audio; AudioMixer {} }
    Component { id: devices; DeviceControls {} }
    Component { id: agenda; Agenda {} }
}
