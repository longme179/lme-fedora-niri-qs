// Role: WallpaperPage.qml (wallpaper layer, fan-in 2).
// Shared component/helper; keep API stable for wide QML reuse.
pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Dialogs
import Quickshell
import "../components"
import "../services"
import "../theme"
ColumnLayout {
    id: root
    spacing: 20
    readonly property var previewPalette: ShellState.palettePreview || {colors:{},path:""}
    readonly property var paletteSinks: ShellState.paletteSinks || {}
    readonly property string targetOutput: ShellState.preferences.wallpaperPlaylistOutput || ""
    readonly property var outputs: ["",...new Set([...Quickshell.screens.map(s=>s.name),...Object.keys(ShellState.preferences.wallpaperOutputs || {}),...(targetOutput ? [targetOutput] : [])])]
    readonly property string currentWallpaper: (ShellState.preferences.wallpaperOutputs || {})[targetOutput] || ShellState.preferences.wallpaper || ""
    readonly property string palettePath: selectedPath || currentWallpaper
    readonly property var wallpaperTransitions: ShellState.wallpaperTransitions || ["fade"]
    readonly property bool wallpaperBusy: !!ShellState.pendingActions.wallpaper || !!ShellState.pendingActions.wallpaperResetOutput || !!ShellState.pendingActions.wallpaperNext
    readonly property var schemes: Theme.paletteSchemes
    readonly property bool previewMatches: previewPalette.path === palettePath && ["paletteScheme", "paletteMode", "paletteContrast"].every(key => previewPalette[key] === ShellState.preferences[key])
    property bool presented: false
    property string query: ""
    property string selectedPath: ""
    readonly property var library: ShellState.wallpaperLibrary || {entries: []}
    readonly property var entries: (library.entries || []).filter(e => e.name.toLowerCase().includes(query.toLowerCase()))
    function scan(path) {
        if (!path.trim()) return;
        ShellState.run("setting", {key: "wallpaperFolder", value: path});
        ShellState.run("wallpaperScan", {folder: path});
    }
    function initialize() {
        if (!presented) return;
        MediaOpsState.refreshSinks();
        if (ShellState.backendReady && (ShellState.preferences.wallpaperFolder || ShellState.demo)) ShellState.run("wallpaperScan", {folder: ShellState.preferences.wallpaperFolder});
    }
    Component.onCompleted: initialize()
    onPresentedChanged: if (presented) initialize()
    Connections { target: ShellState; function onBackendReadyChanged() { if (ShellState.backendReady) root.initialize(); } }
    Loader {
        id: folderChooserLoader
        active: false
        onLoaded: (item as FolderDialog).open()
        sourceComponent: FolderDialog {
            title: "Choose a wallpaper folder"
            onAccepted: {
                const url = selectedFolder.toString();
                if (url.startsWith("file://")) { folder.text = decodeURIComponent(url.substring(7)); root.scan(folder.text); }
                Qt.callLater(() => { folderChooserLoader.active = false; });
            }
            onRejected: Qt.callLater(() => { folderChooserLoader.active = false; })
            onVisibleChanged: if (!visible) Qt.callLater(() => { folderChooserLoader.active = false; })
        }
    }
    Loader {
        id: chooserLoader
        active: false
        onLoaded: (item as FileDialog).open()
        sourceComponent: FileDialog {
            title: "Choose a wallpaper"
            nameFilters: ["Images (*.png *.jpg *.jpeg *.webp *.gif *.bmp)"]
            fileMode: FileDialog.OpenFile
            onAccepted: {
                const url = selectedFile.toString();
                if (url.startsWith("file://")) root.selectedPath = decodeURIComponent(url.substring(7));
                Qt.callLater(() => { chooserLoader.active = false; });
            }
            onRejected: Qt.callLater(() => { chooserLoader.active = false; })
            onVisibleChanged: if (!visible) Qt.callLater(() => { chooserLoader.active = false; })
        }
    }
    SettingsCard {
        title:"Display and transition"
        description:"A shared background is used unless a display has its own image. Playlist playback uses this target too."
        RowLayout {
            Layout.fillWidth:true
            LabelText { text:"Apply to" }
            LiquidComboBox {
                objectName:"wallpaperOutput"; Layout.fillWidth:true
                model:root.outputs.map(name=>name || "Shared background")
                boundIndex:Math.max(0,root.outputs.indexOf(root.targetOutput))
                enabled:!root.wallpaperBusy && !ShellState.pendingActions.setting
                Accessible.name:"Wallpaper display target"
                onActivated:ShellState.run("setting",{key:"wallpaperPlaylistOutput",value:root.outputs[currentIndex]})
            }
            LiquidButton { text:"Use shared image"; visible:!!root.targetOutput && !!(ShellState.preferences.wallpaperOutputs || {})[root.targetOutput]; enabled:!root.wallpaperBusy && !!ShellState.preferences.wallpaper; onClicked:ShellState.run("wallpaperResetOutput",{output:root.targetOutput}) }
        }
        RowLayout {
            Layout.fillWidth:true
            LabelText { text:"Transition"; Layout.fillWidth:true }
            LiquidComboBox { objectName:"wallpaperTransition"; model:root.wallpaperTransitions.map(t=>Theme.tokenTitle(t)); boundIndex:Math.max(0,root.wallpaperTransitions.indexOf(ShellState.preferences.wallpaperTransition || "fade")); Accessible.name:"Wallpaper transition"; onActivated:ShellState.run("setting",{key:"wallpaperTransition",value:root.wallpaperTransitions[currentIndex]}) }
        }
        LabelText { text:"Duration · "+Number(ShellState.preferences.wallpaperTransitionDuration || 3).toFixed(1)+" s"; font.weight:Font.Bold }
        LiquidSlider { id:duration; objectName:"wallpaperDuration"; Layout.fillWidth:true; from:.1; to:10; stepSize:.1; Accessible.name:"Wallpaper transition duration"; onMoved:if(!pressed) ShellState.run("setting",{key:"wallpaperTransitionDuration",value:Math.round(value*10)/10}); onPressedChanged:if(!pressed) ShellState.run("setting",{key:"wallpaperTransitionDuration",value:Math.round(value*10)/10}) }
        Binding { target:duration; property:"value"; value:ShellState.preferences.wallpaperTransitionDuration || 3; when:!duration.pressed; restoreMode:Binding.RestoreNone }
        LabelText { text:"Transitions are instant when animations are off. Simple uses awww's step-based fade instead of this duration."; color:Theme.muted; wrapMode:Text.Wrap; Layout.fillWidth:true }
    }
    AwwwSettings { Layout.fillWidth:true }
    SettingsCard {
        title: "Wallpaper library"
        description: "Browse a folder and search image names. awww applies the selected image."
        RowLayout {
            Layout.fillWidth: true
            ExpressiveField { id: folder; Layout.fillWidth: true; text: ShellState.preferences.wallpaperFolder || ""; placeholderText: "Wallpaper folder path"; Accessible.name: "Wallpaper folder"; onAccepted: root.scan(text) }
            LiquidButton { text: "Browse…"; onClicked: { if (folderChooserLoader.item) (folderChooserLoader.item as FolderDialog).open(); else folderChooserLoader.active = true; } }
        }
        RowLayout {
            Layout.fillWidth: true
            ExpressiveField { Layout.fillWidth: true; placeholderText: "Search images"; Accessible.name: "Search wallpapers"; onTextChanged: root.query = text }
            LiquidButton { text: ShellState.pendingActions.wallpaperScan ? "Scanning…" : "Scan"; enabled: !ShellState.pendingActions.wallpaperScan && folder.text.trim().length > 0; onClicked: root.scan(folder.text) }
        }
        LabelText { visible: !!root.library.error || !!root.library.truncated; text: root.library.error || "Showing up to 500 images from 10,000 paths. Choose a smaller folder to see the rest."; color: Theme.yellow; Layout.fillWidth: true; wrapMode: Text.Wrap }
        Item {
            Layout.fillWidth: true; Layout.preferredHeight: root.entries.length ? 390 : 100
            GridView {
                id: gallery; anchors.fill: parent; clip: true
                reuseItems: true; cacheBuffer: 300
                cellWidth: width / Math.max(1, Math.floor(width / 180)); cellHeight: 150
                model: root.entries; boundsBehavior: Flickable.StopAtBounds; ScrollBar.vertical: ScrollBar {}
                delegate: Item {
                    id: thumb; required property var modelData; width: gallery.cellWidth; height: gallery.cellHeight
                    Rectangle {
                        id: thumbFrame
                        anchors.fill: parent; anchors.margins: 5; radius: 16; color: Theme.surface
                        activeFocusOnTab: true
                        Keys.onReturnPressed: root.selectedPath = thumb.modelData.path
                        Keys.onSpacePressed: root.selectedPath = thumb.modelData.path
                        border.width: root.selectedPath === thumb.modelData.path || thumbFrame.activeFocus ? 2 : 0; border.color: Theme.accent
                        Image { anchors.fill: parent; anchors.margins: 3; anchors.bottomMargin: 34; source: thumb.modelData.url; sourceSize.width: 300; sourceSize.height: 180; asynchronous: true; cache: false; fillMode: Image.PreserveAspectCrop; clip: true }
                        MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; Accessible.role: Accessible.Button; Accessible.name: "Preview " + thumb.modelData.name; onClicked: { thumbFrame.forceActiveFocus(); root.selectedPath = thumb.modelData.path; } }
                        LabelText { anchors.left: parent.left; anchors.right: parent.right; anchors.bottom: parent.bottom; anchors.margins: 10; text: thumb.modelData.name; font.pixelSize: 12; elide: Text.ElideRight }
                    }
                }
            }
            LabelText { anchors.centerIn: parent; width: parent.width - 20; horizontalAlignment: Text.AlignHCenter; wrapMode: Text.Wrap; visible: !root.entries.length; text: ShellState.pendingActions.wallpaperScan ? "Scanning images…" : root.query ? "No matching images" : "Choose a folder to browse your wallpapers."; color: Theme.muted }
        }
    }
    WallpaperPlaylistSettings { selectedPath:root.selectedPath; entries:root.entries }
    SettingsCard {
        title: "Material palette from wallpaper"
        enabled: !Theme.liquidGlass
        description: Theme.liquidGlass ? "Liquid glass uses neutral colors. Switch it off in Appearance to preview and apply Material palettes; your saved palette is preserved."
            : "Choose a Material scheme, dark/light mode and contrast, then preview before applying. Dracula remains the default. Glass opacity and manual element overrides are preserved; no external app themes are changed. Requires matugen."
        RowLayout {
            Layout.fillWidth: true; spacing: 20
            ColumnLayout {
                Layout.fillWidth: true; spacing: 5
                LabelText { text: "Follow wallpaper changes"; font.weight: Font.Medium; Layout.fillWidth: true; wrapMode: Text.Wrap }
                LabelText { text: "The palette tracks every wallpaper change; turning it on switches to Material-from-wallpaper and applies the current image"; color: Theme.muted; font.pixelSize: 13; Layout.fillWidth: true; wrapMode: Text.Wrap }
            }
            ExpressiveSwitch {
                checked: ShellState.preferences.wallpaperPaletteAuto === true
                enabled: ShellState.backendReady && !ShellState.pendingActions.setting && !ShellState.pendingActions.paletteSync
                Accessible.name: "Follow wallpaper changes"
                onToggled: {
                    // Turning the follow on IS the choice of wallpaper-sourced theming:
                    // switch the source and apply the current image immediately, so the
                    // theme follows before the next wallpaper change (fix: previously the
                    // follow stayed inert until a manual Preview/Apply set the source).
                    const requested = checked;
                    checked = Qt.binding(() => ShellState.preferences.wallpaperPaletteAuto === true);
                    ShellState.run("setting", {key: "wallpaperPaletteAuto", value: requested});
                    if (requested) {
                        ShellState.run("setting", {key: "paletteSource", value: "wallpaper"});
                        if (!ShellState.demo && root.palettePath) ShellState.run("paletteSync", {path: root.palettePath});
                    }
                }
            }
        }
        RowLayout {
            Layout.fillWidth: true
            LiquidComboBox { objectName: "paletteScheme"; Layout.fillWidth: true; model: root.schemes.map(s => Theme.tokenTitle(s.replace(/-/g, " "))); boundIndex: root.schemes.indexOf(ShellState.preferences.paletteScheme || "tonal-spot"); Accessible.name: "Material color scheme"; onActivated: ShellState.run("setting", {key:"paletteScheme",value:root.schemes[currentIndex]}) }
            LiquidComboBox { model: ["Dark", "Light"]; boundIndex: ShellState.preferences.paletteMode === "light" ? 1 : 0; Accessible.name: "Material color mode"; onActivated: ShellState.run("setting", {key:"paletteMode",value:currentIndex ? "light" : "dark"}) }
        }
        LabelText { text: "Contrast · " + materialContrast.value.toFixed(1) + " (0 = standard)"; font.weight: Font.Bold }
        LiquidSlider {
            id: materialContrast; Layout.fillWidth: true; from: -1; to: 1; stepSize: .1
            Accessible.name: "Material palette contrast"
            onMoved: if (!pressed) ShellState.run("setting", {key:"paletteContrast",value:Math.round(value*10)/10})
            onPressedChanged: if (!pressed) ShellState.run("setting", {key:"paletteContrast",value:Math.round(value*10)/10})
        }
        Binding { target: materialContrast; property: "value"; value: ShellState.preferences.paletteContrast || 0; when: !materialContrast.pressed; restoreMode: Binding.RestoreNone }
        Flow {
            Layout.fillWidth: true; spacing: 8
            LiquidButton { text: ShellState.pendingActions.palettePreview ? "Generating…" : "Preview palette"; enabled: !ShellState.demo && !!root.palettePath && !ShellState.pendingActions.palettePreview; onClicked: ShellState.run("palettePreview",{path:root.palettePath}) }
            LiquidButton { text: "Apply palette"; enabled: !ShellState.demo && root.previewMatches && !!root.previewPalette.colors.accent; onClicked: ShellState.run("paletteApply",{path:root.palettePath}) }
            LiquidButton { text: "Use Dracula"; onClicked: ShellState.run("paletteReset") }
        }
        Flow {
            Layout.fillWidth: true; spacing: 8
            Repeater {
                model: Object.keys(root.previewPalette.colors || {})
                delegate: Rectangle { required property string modelData; width: 50; height: 42; radius: 12; color: root.previewPalette.colors[modelData]; ToolTip.visible: hovered.hovered; ToolTip.text: Theme.tokenTitle(modelData); HoverHandler { id: hovered } }
            }
        }
        LabelText { text: "Current source: " + (ShellState.preferences.paletteSource || "dracula"); color: Theme.muted }
    }
    SettingsCard {
        id: sinkCard
        title: "External app colors"
        description: "Write the live palette to the kitty terminal. Adds one marked include line to kitty.conf; nothing else on your system is changed."
        readonly property var kitty: root.paletteSinks.kitty || ({})
        readonly property bool sinkOn: ShellState.preferences.paletteSinkKitty === true
        readonly property bool includeActive: kitty.include === "present" || kitty.include === "inserted"
        readonly property bool sinkBusy: !!ShellState.pendingActions.setting || !!ShellState.pendingActions.paletteSinkSync
        readonly property string includeText: kitty.include === "present" ? "include line active"
            : kitty.include === "declined" ? "include not allowed yet"
            : kitty.include === "drifted" ? "kitty.conf markers drifted - resolve manually"
            : kitty.include === "inserted" ? "include line added to kitty.conf"
            : "include line missing from kitty.conf"
        readonly property string statusText: kitty.enabled !== true ? "status unavailable"
            : [includeText, "palette file: " + (kitty.file || "unknown"),
               kitty.lastApply ? "last apply: " + kitty.lastApply.digest + " · " + kitty.lastApply.pids + " kitty window(s) reloaded" : "",
               kitty.error ? "error: " + kitty.error : ""].filter(part => part.length > 0).join("\n")
        RowLayout {
            Layout.fillWidth: true; spacing: 20
            ColumnLayout {
                Layout.fillWidth: true; spacing: 5
                LabelText { text: "Terminal colors (kitty)"; font.weight: Font.Medium; Layout.fillWidth: true; wrapMode: Text.Wrap }
                LabelText { text: "Renders lme-palette.conf next to kitty.conf and reloads running kitty windows; font zoom resets once per palette change."; color: Theme.muted; font.pixelSize: 13; Layout.fillWidth: true; wrapMode: Text.Wrap }
            }
            ExpressiveSwitch {
                checked: sinkCard.sinkOn
                enabled: ShellState.backendReady && !sinkCard.sinkBusy
                Accessible.name: "Terminal colors (kitty)"
                onToggled: {
                    const requested = checked;
                    checked = Qt.binding(() => sinkCard.sinkOn);
                    ShellState.run("setting", {key: "paletteSinkKitty", value: requested});
                    if (requested && !ShellState.demo) ShellState.run("paletteSinkSync", {enabled: requested, include: ShellState.preferences.paletteSinkKittyInclude === true});
                }
            }
        }
        LabelText {
            visible: sinkCard.sinkOn
            text: sinkCard.statusText
            color: Theme.muted; font.pixelSize: 13
            Layout.fillWidth: true; wrapMode: Text.Wrap
        }
        Flow {
            Layout.fillWidth: true; spacing: 8
            LiquidButton {
                text: "Add include to kitty.conf"
                visible: sinkCard.sinkOn && !sinkCard.includeActive
                enabled: !ShellState.demo && !sinkCard.sinkBusy
                Accessible.name: "Add include to kitty.conf"
                onClicked: {
                    ShellState.run("setting", {key: "paletteSinkKittyInclude", value: true});
                    ShellState.run("paletteSinkSync", {enabled: sinkCard.sinkOn, include: true});
                }
            }
            LiquidButton {
                text: ShellState.pendingActions.paletteSinkSync ? "Applying…" : "Apply now"
                enabled: sinkCard.sinkOn && !ShellState.demo && !sinkCard.sinkBusy
                Accessible.name: "Apply kitty colors now"
                onClicked: ShellState.run("paletteSinkSync", {enabled: sinkCard.sinkOn, include: ShellState.preferences.paletteSinkKittyInclude === true})
            }
            LiquidButton {
                text: "Undo"
                enabled: sinkCard.sinkOn && !ShellState.demo && !sinkCard.sinkBusy
                Accessible.name: "Undo kitty colors"
                onClicked: ShellState.run("paletteSinkUndo")
            }
        }
    }
    SettingsCard {
        title: "Your backdrop"
        Rectangle {
            Layout.fillWidth: true; Layout.preferredHeight: 240; radius: 20; color: Theme.surfaceContainer; clip: true
            Image { anchors.fill: parent; source: root.palettePath ? "file://" + root.palettePath.split("/").map(encodeURIComponent).join("/") : "../../assets/wallpapers/liquid-dracula.png"; sourceSize.width: 900; sourceSize.height: 240; asynchronous: true; cache: false; fillMode: Image.PreserveAspectCrop }
        }
        LabelText { text: root.palettePath || "Bundled Dracula wallpaper"; color: Theme.muted; Layout.fillWidth: true; elide: Text.ElideMiddle }
        RowLayout {
            LiquidButton { text: root.wallpaperBusy ? "Applying…" : "Apply wallpaper"; enabled: root.selectedPath.length > 0 && ShellState.backendReady && !root.wallpaperBusy && !ShellState.pendingActions.setting; onClicked: ShellState.run("wallpaper", {path: root.selectedPath,output:root.targetOutput}) }
            LiquidButton { text: "Choose an image…"; onClicked: { if (chooserLoader.item) (chooserLoader.item as FileDialog).open(); else chooserLoader.active = true; } }
        }
    }
}
