import QtQuick
import QtQuick.Layouts
import "../components"
import "../services"
import "../theme"
ColumnLayout {
    id: root
    spacing: 20
    property bool presented: false
    function refreshPlatform() {
        if (!root.presented) return;
        const version = (ShellState.platform || {}).niriVersion;
        if (ShellState.backendReady && (!version || version === "Not checked")) ShellState.run("platformRefresh");
    }
    property bool replayAfterPresetChange: false
    onPresentedChanged: if (presented) root.refreshPlatform()
    Component.onCompleted: if (presented) root.refreshPlatform()
    Connections { target: ShellState; function onBackendReadyChanged() { if (root.presented) root.refreshPlatform(); } }
    Connections {
        target: Theme
        function onMotionPresetChanged() {
            if (!root.replayAfterPresetChange) return;
            root.replayAfterPresetChange = false;
            motionPreview.replay();
        }
    }
    SettingsCard {
        visible: ShellState.batterySaverActive
        title: "Battery saver is on"
        description: "Opaque Material surfaces and reduced motion temporarily override your saved appearance. Turn off Battery saver in Behavior to restore Liquid glass, transparency and animations."
        LiquidButton { text: "Open Battery saver settings"; onClicked: ShellState.openSettingsPage("behavior") }
    }
    SettingsCard {
        title: "Surface style"
        description: "Choose how surfaces look and feel. Smoked uses translucent Material palettes, Liquid glass renders frosted refractive optics, and Claude switches to warm matte editorial surfaces with 1px hairlines and serif headings. Switching styles never erases your saved palette, opacity or font overrides."
        Flow {
            Layout.fillWidth: true
            spacing: 10
            LabelText { text: "Active style"; font.weight: Theme.subtleEmphasisWeight; height: surfaceStyleSwitch.height; verticalAlignment: Text.AlignVCenter }
            SegmentSwitch {
                id: surfaceStyleSwitch
                objectName: "surfaceStyle"
                options: ["Smoked", "Liquid glass", "Claude"]
                readonly property var styleIds: ["smoked", "liquid", "claude"]
                currentIndex: Math.max(0, styleIds.indexOf(ShellState.preferences.surfaceStyle || "smoked"))
                enabled: ShellState.backendReady && !ShellState.pendingActions.setting
                onActivated: index => {
                    const nextStyle = styleIds[index];
                    if (nextStyle) ShellState.run("setting", {key: "surfaceStyle", value: nextStyle});
                }
            }
        }
        LabelText {
            visible: Theme.liquidGlass; Layout.fillWidth: true; wrapMode: Text.Wrap; color: Theme.muted
            text: "Glass blurs only the area beneath each panel or popup on niri 26.04+. Full-screen popup blur and palette controls are paused. Fonts, layout, corners and motion still apply."
        }
        LabelText {
            visible: Theme.claudeStyle; Layout.fillWidth: true; wrapMode: Text.Wrap; color: Theme.muted
            text: "Claude editorial uses opaque warm paper surfaces, 1px hairline borders, architectural corners (8/12/16 px), Claude editorial typography and calm non-rippling controls. Your saved Smoked and Glass settings stay untouched."
        }
    }
    SettingsCard {
        visible: Theme.claudeStyle
        title: "Claude editorial"
        description: "Warm cream parchment for daytime clarity, or warm charcoal for low-light focus. Both share Anthropic-inspired coral accents and restrained motion."
        Flow {
            Layout.fillWidth: true
            spacing: 10
            LabelText { text: "Surface tone"; font.weight: Theme.subtleEmphasisWeight; height: claudeToneSwitch.height; verticalAlignment: Text.AlignVCenter }
            SegmentSwitch {
                id: claudeToneSwitch
                objectName: "claudeTheme"
                options: ["Warm Cream", "Warm Charcoal"]
                currentIndex: Theme.claudeDark ? 1 : 0
                enabled: ShellState.backendReady && !ShellState.pendingActions.setting
                onActivated: index => ShellState.run("setting", {key: "claudeTheme", value: index === 1 ? "dark" : "light"})
            }
        }
        Rectangle {
            Layout.fillWidth: true
            implicitHeight: claudePreviewCol.implicitHeight + 24
            radius: Theme.cardRadius
            color: Theme.panel
            border.width: 1
            border.color: Theme.border
            ColumnLayout {
                id: claudePreviewCol
                anchors { left: parent.left; right: parent.right; top: parent.top; margins: 12 }
                spacing: 8
                LabelText {
                    heading: true
                    text: Theme.claudeDark ? "Warm Charcoal · Editorial Dark" : "Warm Cream · Editorial Light"
                    font.family: Theme.headingFamily
                    font.pixelSize: Theme.cardTitleSize
                    font.weight: Theme.headingWeight
                    Layout.fillWidth: true
                    elide: Text.ElideRight
                }
                LabelText {
                    text: Theme.headingFamily + " (400) · " + Theme.fontFamily + " · " + Theme.monoFamily
                    color: Theme.muted
                    font.pixelSize: Theme.labelSize
                    Layout.fillWidth: true
                    wrapMode: Text.Wrap
                }
                RowLayout {
                    Layout.fillWidth: true
                    spacing: 8
                    Repeater {
                        model: [
                            {label: "Canvas", swatch: Theme.panel},
                            {label: "Card", swatch: Theme.cardFill},
                            {label: "Coral", swatch: Theme.accent},
                            {label: "Ink", swatch: Theme.text}
                        ]
                        delegate: RowLayout {
                            id: swatchRow
                            required property var modelData
                            spacing: 5
                            Rectangle {
                                Layout.preferredWidth: 16; Layout.preferredHeight: 16; radius: 4
                                color: swatchRow.modelData.swatch
                                border.width: 1; border.color: Theme.border
                            }
                            LabelText { text: swatchRow.modelData.label; font.pixelSize: Theme.labelSize; color: Theme.muted }
                        }
                    }
                    Item { Layout.fillWidth: true }
                }
            }
        }
        RowLayout {
            Layout.fillWidth: true
            visible: Theme.motionPreset !== "editorial"
            spacing: 10
            LabelText {
                text: "Want matching calm panel transitions? Pair with the Editorial motion preset."
                color: Theme.muted; font.pixelSize: Theme.labelSize; Layout.fillWidth: true; wrapMode: Text.Wrap
            }
            LiquidButton {
                objectName: "pairEditorialMotion"
                text: "Use Editorial motion"
                selected: true
                enabled: ShellState.backendReady && !ShellState.pendingActions.setting
                onClicked: {
                    root.replayAfterPresetChange = true;
                    ShellState.run("setting", {key: "motionPreset", value: "editorial"});
                }
            }
        }
    }
    SettingsCard {
        title: "Accessibility"
        description: "Reduced transparency swaps glass for opaque Smoked surfaces immediately, without a reload."
        RowLayout {
            Layout.fillWidth: true
            LabelText { text: "Reduced transparency"; Layout.fillWidth: true; font.weight: Theme.subtleEmphasisWeight }
            ExpressiveSwitch {
                objectName: "reducedTransparency"; Accessible.name: "Reduced transparency"
                checked: ShellState.preferences.reducedTransparency === true
                enabled: ShellState.backendReady && !ShellState.pendingActions.setting
                onToggled: {
                    const requested = checked;
                    checked = Qt.binding(() => ShellState.preferences.reducedTransparency === true);
                    ShellState.run("setting", {key: "reducedTransparency", value: requested});
                }
            }
        }
    }
    LiquidGlassSettings { presented: root.presented }
    SettingsCard {
        title: "Shell name"
        description: "Your display name in Settings, the bar's empty-window title and shell notifications."
        RowLayout {
            Layout.fillWidth: true; spacing: 10
            ExpressiveField {
                id: shellName; objectName: "shellNameInput"
                Layout.fillWidth: true; maximumLength: 48
                text: ShellState.shellName; placeholderText: "LME Shell"
                Accessible.name: "Shell display name"
                onAccepted: if (saveName.enabled) saveName.clicked()
            }
            LiquidButton {
                id: saveName; objectName: "shellNameSave"; text: "Save"
                enabled: ShellState.backendReady && !ShellState.pendingActions.setting && !!shellName.text.trim() && shellName.text.trim() !== ShellState.shellName
                onClicked: ShellState.run("setting", {key: "shellName", value: shellName.text.trim()})
            }
            IconButton {
                objectName: "shellNameReset"; glyph: "↺"; tooltip: "Reset shell name"
                enabled: ShellState.backendReady && ShellState.shellName !== "LME Shell"
                onClicked: {
                    const gone = ShellState.shellName;
                    shellName.text = "LME Shell";
                    ShellState.run("setting", {key: "shellName", value: "LME Shell"});
                    UndoState.offer("Shell name reset", () => ShellState.run("setting", {key: "shellName", value: gone}));
                }
            }
        }
        Connections { target: ShellState; function onPreferencesChanged() { if (!shellName.activeFocus) shellName.text = ShellState.shellName; } }
    }
    SettingsCard {
        title: "Appearance profiles"
        description: "Save accent, opacity, density and motion together. Dracula is your built-in default."
        RowLayout {
            Layout.fillWidth: true; enabled: !Theme.paletteLocked
            LiquidComboBox { id: profiles; Layout.fillWidth: true; model: (ShellState.preferences.appearanceProfiles || []).map(p => p.name); Accessible.name: "Appearance profile" }
            LiquidButton { text: "Apply"; enabled: profiles.currentIndex >= 0 && ShellState.backendReady; onClicked: ShellState.run("appearanceApply", {name: profiles.currentText}) }
            LiquidButton { text: "Delete"; enabled: profiles.currentText !== "Dracula" && profiles.currentIndex >= 0; onClicked: ShellState.run("appearanceDelete", {name: profiles.currentText}) }
        }
        RowLayout {
            Layout.fillWidth: true; enabled: !Theme.paletteLocked
            ExpressiveField { id: profileName; objectName: "appearanceProfileName"; Layout.fillWidth: true; placeholderText: "New profile name"; maximumLength: 40; Accessible.name: "Profile name"; onAccepted: if (text.trim()) ShellState.run("appearanceSave", {name: text.trim()}) }
            LiquidButton { text: "Save current"; enabled: profileName.text.trim().length > 0 && ShellState.backendReady; onClicked: ShellState.run("appearanceSave", {name: profileName.text.trim()}) }
        }
        RowLayout {
            Layout.fillWidth: true
            LabelText { text: "Interface density"; Layout.fillWidth: true }
            LiquidComboBox { model: ["Comfortable", "Compact"]; boundIndex: Theme.compact ? 1 : 0; Accessible.name: "Interface density"; onActivated: ShellState.run("setting", {key: "density", value: currentIndex ? "compact" : "comfortable"}) }
        }
    }
    SettingsCard {
        title: "Color palettes"
        enabled: !Theme.paletteLocked
        description: Theme.claudeStyle
            ? "Claude editorial uses its curated warm palette. Switch back to Smoked to preview or apply Gowall palettes; your saved palette is preserved."
            : (Math.max(0, Theme.paletteCatalog.length - 1)) + " Gowall palettes plus LME Dracula. Preview dark or light palettes without changing your desktop, then apply. Save the result as an Appearance profile to switch quickly."
        PalettePicker {}
    }
    SettingsCard {
        title: Theme.claudeStyle ? "Warm editorial surfaces" : "Material, through glass"
        description: Theme.claudeStyle
            ? "Opaque paper surfaces with 1px hairlines, crisp corners and restrained coral accents."
            : "Expressive shapes and flat tonal surfaces, with smoked glass transparency."
        RowLayout {
            Layout.fillWidth: true; spacing: 12
            Rectangle {
                Layout.preferredWidth: 64; Layout.preferredHeight: 64; radius: Theme.cardRadius; color: Theme.primaryContainer
                border.width: Theme.claudeStyle ? 1 : 0; border.color: Theme.border
                ShellIcon { anchors.centerIn: parent; width: 28; height: 28; name: "settings"; color: Theme.accent }
            }
            ColumnLayout {
                Layout.fillWidth: true; spacing: 4
                LabelText {
                    heading: true
                    text: Theme.claudeStyle
                        ? (Theme.claudeDark ? "Claude Editorial · Warm Charcoal" : "Claude Editorial · Warm Cream")
                        : ShellState.preferences.paletteSource === "preset" ? Theme.activePreset.name || "Color palette"
                        : ShellState.preferences.paletteSource === "wallpaper" ? "Material from wallpaper"
                        : "Dracula Pro inspired"
                    font.family: Theme.headingFamily; font.weight: Theme.headingWeight; font.pixelSize: Theme.subheadingSize
                }
                LabelText {
                    text: Theme.claudeStyle
                        ? Theme.headingFamily + " editorial serif · " + Theme.monoFamily + " · 1px hairlines"
                        : Theme.fontFamily + " · bold headings · no gradients"
                    color: Theme.muted; Layout.fillWidth: true; wrapMode: Text.Wrap
                }
            }
        }
    }
    SettingsCard {
        title: "Accent color"
        enabled: !Theme.claudeStyle
        description: Theme.claudeStyle
            ? "Claude editorial reserves terracotta coral (#CC785C) for primary actions. Your saved accent returns in Smoked and Liquid glass."
            : "Your accent flows into selected controls, selection highlights and switch/slider fills in both surface styles. A licensed palette can be loaded from palette.json."
        RowLayout {
            spacing: 12
            Repeater {
                model: [Theme.purple, Theme.pink, Theme.cyan, Theme.green, Theme.yellow]
                delegate: LiquidButton {
                    id: accentChoice
                    glassBackground: false
                    required property var modelData
                    Layout.preferredWidth: 48; Layout.preferredHeight: 48
                    Accessible.name: "Set accent " + modelData
                    enabled: ShellState.backendReady && !ShellState.pendingActions.setting
                    onClicked: ShellState.run("setting", {key: "accent", value: modelData.toString()})
                    background: Rectangle {
                        radius: 18; color: accentChoice.modelData
                        border.width: Theme.accent.toString().toLowerCase() === color.toString().toLowerCase() ? 3 : (accentChoice.visualFocus || accentChoice.hovered ? 2 : 0)
                        border.color: accentChoice.visualFocus ? Theme.accent : Theme.text
                    }
                }
            }
        }
    }
    SettingsCard {
        title: "Activity Island size"
        description: "Set limits for the bar pill and its expanded popup. The available screen and bar space always take priority. Height 0 fits the content to the screen; overflow scrolls inside the popup."
        Repeater {
            model: [{key:"activityCompactMaxWidth",title:"Maximum bar pill width",min:120,max:1200,step:10},
                {key:"activityPopupMaxWidth",title:"Maximum popup width",min:400,max:1600,step:20},
                {key:"activityPopupMaxHeight",title:"Maximum popup height",min:0,max:2160,step:40}]
            delegate: ColumnLayout {
                id: limit; required property var modelData
                Layout.fillWidth: true; spacing: 8
                LabelText { Layout.fillWidth: true; wrapMode: Text.Wrap; font.weight: Theme.emphasisWeight; text: limit.modelData.title + " · " + (dimension.value === 0 ? "Auto" : Math.round(dimension.value) + " px") }
                LiquidSlider {
                    id: dimension; objectName: limit.modelData.key
                    Layout.fillWidth: true; from: limit.modelData.min; to: limit.modelData.max; stepSize: limit.modelData.step
                    enabled: ShellState.backendReady
                    Accessible.name: limit.modelData.title
                    function save() {
                        const size = Math.round(value);
                        ShellState.run("setting", {key:limit.modelData.key, value:limit.modelData.key === "activityPopupMaxHeight" && size > 0 ? Math.max(320,size) : size});
                    }
                    onMoved: if (!pressed) save()
                    onPressedChanged: if (!pressed) save()
                }
                Binding { target: dimension; property: "value"; value: ShellState.preferences[limit.modelData.key] ?? Theme[limit.modelData.key]; when: !dimension.pressed; restoreMode: Binding.RestoreNone }
            }
        }
    }
    SettingsCard {
        title: "Glass and motion"
        enabled: !ShellState.batterySaverActive
        PreferenceSwitch {
            title: "Blur behind popups"; preference: "popupBlur"; enabled: !Theme.paletteLocked
            detail: Theme.liquidGlass ? "Full-screen blur is paused; each glass panel has its own local blur. Your saved preference applies in Smoked mode."
                : Theme.claudeStyle ? "Paused in Claude editorial mode because paper surfaces are opaque. Your saved preference returns in Smoked mode."
                : "Full-screen compositor blur for Island and shell panels. Requires niri 26.04+ and the popup-blur config fragment."
        }
        PreferenceSwitch {
            title: "Blur behind the bar"; preference: "barBlur"; enabled: !Theme.claudeStyle
            detail: Theme.claudeStyle ? "Paused in Claude editorial mode for crisp opaque bar surfaces."
                : "Blur through the bar's glass, following each island and its corners. Uses the same niri 26.04+ config fragment."
        }
        LabelText { text: "Compositor: "+((ShellState.platform || {}).niriVersion || "Checking…"); color: Theme.muted; font.pixelSize: Theme.labelSize }
        PreferenceSwitch { title: "Animations"; detail: "Disable to remove spatial motion and press deformation"; preference: "animations" }
        PreferenceSwitch {
            title: "Geometric shape morph"; preference: "shapeMorph"; enabled: !Theme.calmControls
            detail: Theme.calmControls ? "Paused in Claude editorial mode for calm controls."
                : "Icon buttons morph rounded polygons on hover and press"
        }
        PreferenceSwitch { title: "Moving tab indicator"; detail: "Stretch the selected tab between choices"; preference: "animatedTabs" }
        PreferenceSwitch { title: "Stable media cards"; detail: "Keep artwork and labels through brief incomplete metadata updates"; preference: "mediaStability" }
        PreferenceSwitch { title: "Extended media controls"; detail: "Seek, shuffle and repeat when supported by the selected player"; preference: "mediaControls" }
        PreferenceSwitch { title: "Moving media shapes"; detail: "Subtle Material shapes while the media card is visible and playing"; preference: "mediaShapes" }
        PreferenceSwitch { title: "Wavy media progress"; detail: "Animate media timelines in Activity Island and Control Center while playing"; preference: "mediaWave" }
        PreferenceSwitch {
            title: "Pointer-origin ripple"; preference: "pointerRipple"; enabled: !Theme.calmControls
            detail: Theme.calmControls ? "Paused in Claude editorial mode; buttons darken calmly on press."
                : "Press waves start at the pointer and clip to rounded corners"
        }
        PreferenceSwitch { title: "Spring motion"; detail: "Keep momentum through hover, toggles, tabs and popup reversals"; preference: "springMotion" }
        RowLayout {
            Layout.fillWidth: true
            LabelText { text: "Motion preset"; Layout.fillWidth: true }
            LiquidComboBox {
                objectName: "motionPreset"
                model: Theme.motionPresets.map(preset => preset.label)
                boundIndex: Math.max(0, Theme.motionPresets.findIndex(preset => preset.id === Theme.motionPreset))
                Accessible.name: "Motion preset"
                onActivated: index => {
                    const preset = Theme.motionPresets[index];
                    if (!preset) return;
                    if (preset.id === Theme.motionPreset) {
                        motionPreview.replay();
                        return;
                    }
                    root.replayAfterPresetChange = true;
                    ShellState.run("setting", {key: "motionPreset", value: preset.id});
                }
            }
        }
        LabelText {
            visible: !!Theme.activeMotionPreset.description
            text: Theme.activeMotionPreset.description || ""
            color: Theme.muted; font.pixelSize: Theme.labelSize; Layout.fillWidth: true; wrapMode: Text.Wrap
        }
        LabelText { text: "Speed · " + Theme.motionSpeed.toFixed(1) + "×"; font.weight: Theme.emphasisWeight }
        LiquidSlider {
            id: speed; objectName: "motionSpeed"; Layout.fillWidth: true; from: .5; to: 2; stepSize: .1
            Accessible.name: "Animation speed"
            onPressedChanged: if (!pressed) ShellState.run("setting", {key: "motionSpeed", value: Math.round(value * 10) / 10})
            onMoved: if (!pressed) ShellState.run("setting", {key: "motionSpeed", value: Math.round(value * 10) / 10})
        }
        Binding { target: speed; property: "value"; value: Theme.motionSpeed; when: !speed.pressed; restoreMode: Binding.RestoreNone }
        LabelText { text: "Bounce · " + Math.round(Theme.motionBounce * 100) + "%"; font.weight: Theme.emphasisWeight }
        LiquidSlider {
            id: bounce; objectName: "motionBounce"; Layout.fillWidth: true; from: 0; to: 1; stepSize: .05; enabled: Theme.activeMotionPreset.supportsBounce !== false
            Accessible.name: "Animation bounce"
            onPressedChanged: if (!pressed) ShellState.run("setting", {key: "motionBounce", value: Math.round(value * 100) / 100})
            onMoved: if (!pressed) ShellState.run("setting", {key: "motionBounce", value: Math.round(value * 100) / 100})
        }
        Binding { target: bounce; property: "value"; value: Theme.motionBounce; when: !bounce.pressed; restoreMode: Binding.RestoreNone }
        Rectangle {
            Layout.fillWidth: true; Layout.preferredHeight: 118; radius: 20; color: Theme.surfaceContainer
            SlideLoader {
                id: motionPreview; objectName: "motionPreview"; anchors.centerIn: parent; width: Math.min(260, parent.width - 32); height: 70; direction: "up"
                content: GlassPanel { radius: 28; LabelText { anchors.centerIn: parent; text: "Move with your desktop"; font.weight: Theme.emphasisWeight } }
            }
        }
        LiquidButton { text: "Replay preview"; onClicked: { motionPreview.replay(); } }
        RowLayout {
            Layout.fillWidth: true
            LabelText { text: "Panel opacity"; Layout.fillWidth: true }
            LabelText { text: Math.round(opacitySlider.value * 100) + "%"; color: Theme.accent; font.weight: Theme.emphasisWeight }
        }
        LiquidSlider {
            id: opacitySlider
            Layout.fillWidth: true; from: 0.72; to: 1; stepSize: 0.01
            enabled: ShellState.backendReady && !Theme.paletteLocked
            Accessible.name: "Panel opacity"
            onPressedChanged: if (!pressed) ShellState.run("setting", {key: "opacity", value: Math.round(value * 100) / 100})
            onMoved: if (!pressed) ShellState.run("setting", {key: "opacity", value: Math.round(value * 100) / 100})
        }
        Binding { target: opacitySlider; property: "value"; value: ShellState.preferences.opacity || 0.90; when: !opacitySlider.pressed; restoreMode: Binding.RestoreNone }
        LabelText { text: "Transparency is drawn by the shell. Background blur depends on your compositor."; color: Theme.muted; font.pixelSize: Theme.smallSize; Layout.fillWidth: true; wrapMode: Text.Wrap }
    }
}
