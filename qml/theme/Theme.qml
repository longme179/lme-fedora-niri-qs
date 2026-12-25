pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Io
import "../services"
import "../services/NativeCache.js" as NativeCache
import "../services/FontCatalog.js" as FontCatalog

QtObject {
    id: root
    readonly property bool ready: glassConfig.settled
        && claudeThemeConfig.settled
        && palettePresets.settled
        && motionPresetsConfig.settled
        && tokenCatalog.settled
        && customPalette.settled
    property string themeDiagnosticsText: ""

    function themeProblem(message, error) {
        const text = message + (error === undefined ? "" : ": " + String(error));
        if (themeDiagnosticsText.includes(text))
            return;
        themeDiagnosticsText = themeDiagnosticsText ? themeDiagnosticsText + " · " + text : text;
        console.warn(text);
    }

    readonly property bool batterySaver: ShellState.batterySaverActive
    readonly property bool reducedTransparency: ShellState.preferences.reducedTransparency === true
    readonly property bool liquidGlass: !batterySaver
        && !reducedTransparency
        && ShellState.preferences.surfaceStyle === "liquid"
    readonly property bool claudeStyle: ShellState.preferences.surfaceStyle === "claude"
    readonly property bool claudeDark: claudeStyle && ShellState.preferences.claudeTheme === "dark"
    readonly property bool calmControls: claudeStyle
    readonly property bool paletteLocked: liquidGlass || claudeStyle
    readonly property bool glassSelection: liquidGlass && ShellState.preferences.glassSelection !== false
    property var claudeThemes: ({
        light: {
            background: "#faf9f5", panel: "#faf9f5", surface: "#f5f0e8", text: "#141413", muted: "#6c6a64", border: "#e6dfd8",
            purple: "#cc785c", pink: "#a9583e", cyan: "#2b7a6b", green: "#5db872", yellow: "#d4a017", red: "#c64545", accent: "#cc785c",
            primaryContainer: "#e8e0d2", secondaryContainer: "#f5f0e8", tertiaryContainer: "#efe9de", surfaceContainer: "#f5f0e8",
            surfaceContainerHigh: "#efe9de", onPrimary: "#ffffff", buttonFill: "#faf9f5", buttonHover: "#f5f0e8", buttonPressed: "#e8e0d2",
            buttonSelected: "#cc785c", buttonText: "#141413", iconColor: "#252523", iconHover: "#efe9de", fieldFill: "#faf9f5",
            fieldText: "#141413", switchTrack: "#cc785c", switchThumb: "#ffffff", sliderTrack: "#e6dfd8", sliderFill: "#cc785c",
            barFill: "#faf9f5", barBorder: "#e6dfd8", barText: "#141413", barMuted: "#6c6a64", barHover: "#efe9de",
            workspaceActive: "#141413", workspaceText: "#faf9f5", panelFill: "#faf9f5", cardFill: "#efe9de", controlFill: "#faf9f5",
            launcherFill: "#faf9f5", islandFill: "#faf9f5", settingsFill: "#faf9f5", notificationFill: "#faf9f5",
            notificationTitle: "#141413", notificationBody: "#3d3d3a", notificationAccent: "#cc785c", notificationBorder: "#e6dfd8"
        },
        dark: {
            background: "#181715", panel: "#181715", surface: "#1f1e1b", text: "#faf9f5", muted: "#a09d96", border: "#36332e",
            purple: "#cc785c", pink: "#d9896e", cyan: "#5db8a6", green: "#5db872", yellow: "#e8a55a", red: "#d96b6b", accent: "#cc785c",
            primaryContainer: "#3a352e", secondaryContainer: "#252320", tertiaryContainer: "#252320", surfaceContainer: "#1f1e1b",
            surfaceContainerHigh: "#252320", onPrimary: "#ffffff", buttonFill: "#252320", buttonHover: "#2e2b27", buttonPressed: "#38342f",
            buttonSelected: "#cc785c", buttonText: "#faf9f5", iconColor: "#faf9f5", iconHover: "#2e2b27", fieldFill: "#1f1e1b",
            fieldText: "#faf9f5", switchTrack: "#cc785c", switchThumb: "#faf9f5", sliderTrack: "#36332e", sliderFill: "#cc785c",
            barFill: "#181715", barBorder: "#36332e", barText: "#faf9f5", barMuted: "#a09d96", barHover: "#252320",
            workspaceActive: "#faf9f5", workspaceText: "#181715", panelFill: "#181715", cardFill: "#252320", controlFill: "#181715",
            launcherFill: "#181715", islandFill: "#181715", settingsFill: "#181715", notificationFill: "#1f1e1b",
            notificationTitle: "#faf9f5", notificationBody: "#a09d96", notificationAccent: "#cc785c", notificationBorder: "#36332e"
        }
    })
    readonly property var claudeColors: claudeDark ? claudeThemes.dark : claudeThemes.light
    property FileView claudeThemeFile: FileView {
        id: claudeThemeConfig
        property bool settled: false
        path: Quickshell.shellPath("config/claude-theme.json")
        onLoaded: {
            try {
                const data = JSON.parse(text());
                if (!data || typeof data !== "object" || !data.light || !data.dark) {
                    throw new Error("expected light and dark palettes");
                }
                root.claudeThemes = {
                    light: Object.assign({}, root.claudeThemes.light, data.light),
                    dark: Object.assign({}, root.claudeThemes.dark, data.dark)
                };
            } catch (error) {
                root.themeProblem("Claude theme could not be loaded", error);
            }
            settled = true;
        }
        onLoadFailed: {
            root.themeProblem("Claude theme could not be read");
            settled = true;
        }
    }
    property var glassControls: ({})
    readonly property var glass: NativeCache.stable(
        "theme.glass",
        Object.assign(
            Object.keys(glassControls).reduce((values, key) => {
                values[key] = glassControls[key].default;
                return values;
            }, {}),
            ShellState.preferences.liquidGlass || {}
        )
    )
    property FileView glassFile: FileView {
        id: glassConfig
        property bool settled: false
        path: Quickshell.shellPath("config/liquid-glass.json")
        onLoaded: {
            try {
                const data = JSON.parse(text());
                if (
                    !data
                    || typeof data !== "object"
                    || Array.isArray(data)
                    || Object.values(data).some(value => !value || typeof value !== "object" || !("default" in value))
                ) {
                    throw new Error("expected named controls with defaults");
                }
                root.glassControls = data;
            } catch (error) {
                root.themeProblem("Glass controls could not be loaded", error);
            }
            settled = true;
        }
        onLoadFailed: {
            root.themeProblem("Glass controls could not be read");
            settled = true;
        }
    }
    readonly property color glassBase: glass.tint || "#f0081420"
    readonly property color glassInk: readableOn(glassBase, "#151b23", "#ffffff")
    readonly property color glassMutedInk: readableOn(glassBase, "#3c4654", "#e5ebf5")
    readonly property var glassColors: ({
        background: "#151b23",
        panel: glassBase,
        surface: "#0cffffff",
        text: glassInk,
        muted: glassMutedInk,
        border: "#66ffffff",
        purple: "#c9d6e7",
        pink: "#dbd3df",
        cyan: "#c9e1e7",
        green: "#8ed7ae",
        yellow: "#eed295",
        red: "#f4a0a0",
        primaryContainer: "#20ffffff",
        secondaryContainer: "#08ffffff",
        tertiaryContainer: "#08ffffff",
        surfaceContainer: "#0cffffff",
        surfaceContainerHigh: "#0cffffff",
        onPrimary: readableOn(glassAccent),
        buttonFill: "#10ffffff",
        buttonHover: "#20ffffff",
        buttonPressed: "#30ffffff",
        buttonSelected: glassAccent,
        buttonText: glassInk,
        iconColor: glassInk,
        iconHover: "#33ffffff",
        fieldFill: readableOn(glassBase, "#52ffffff", "#52101c28"),
        fieldText: glassInk,
        switchTrack: glassAccent,
        switchThumb: readableOn(glassAccent, "#273442", "#eef4fb"),
        sliderTrack: "#18ffffff",
        sliderFill: glassAccent,
        barFill: glassBase,
        barBorder: "#55ffffff",
        barText: glassInk,
        barMuted: glassMutedInk,
        barHover: "#18ffffff",
        workspaceActive: "#28ffffff",
        workspaceText: glassInk,
        panelFill: glassBase,
        cardFill: "#0cffffff",
        controlFill: glassBase,
        launcherFill: glassBase,
        islandFill: glassBase,
        settingsFill: glassBase,
        notificationFill: glassBase,
        notificationTitle: glassInk,
        notificationBody: glassMutedInk,
        notificationAccent: glassAccent,
        notificationBorder: "#55ffffff"
    })
    property var custom: ({})
    readonly property var overrides: NativeCache.stable("theme.overrides", ShellState.preferences.themeOverrides || ({}))
    readonly property var fonts: NativeCache.stable("theme.fonts", ShellState.preferences.fontOverrides || ({}))
    readonly property var defaultFontSizes: [
        {key: "fontSize", title: "Body text size", default: 14, min: 10, max: 28, step: 1, unit: " px"},
        {key: "headingFontSize", title: "Headings and titles", default: 18, min: 14, max: 36, step: 1, unit: " px"},
        {key: "labelFontSize", title: "Captions and metadata", default: 12, min: 9, max: 22, step: 1, unit: " px"},
        {key: "buttonFontSize", title: "Buttons, tabs and inputs", default: 13, min: 10, max: 24, step: 1, unit: " px"},
        {key: "barFontSize", title: "Top bar text size", default: 13, min: 10, max: 26, step: 1, unit: " px"},
        {key: "monoFontSize", title: "Monospace and counters", default: 13, min: 10, max: 28, step: 1, unit: " px"},
        {key: "clockFontScale", title: "Lock and desktop clocks", default: 100, min: 70, max: 160, step: 5, unit: "%"},
        {key: "notificationTitleSize", title: "Notification title size", default: 14, min: 10, max: 32, step: 1, unit: " px"},
        {key: "notificationBodySize", title: "Notification body size", default: 13, min: 10, max: 28, step: 1, unit: " px"}
    ]
    readonly property var defaultFontWeightChoices: [
        {value: 0, label: "Auto"},
        {value: 300, label: "Light (300)"},
        {value: 400, label: "Regular (400)"},
        {value: 500, label: "Medium (500)"},
        {value: 600, label: "SemiBold (600)"},
        {value: 700, label: "Bold (700)"},
        {value: 800, label: "ExtraBold (800)"}
    ]
    readonly property var defaultFontWeights: [
        {key: "bodyFontWeight", role: "body", title: "Body text weight", default: 0, autoLabel: "Auto (Regular 400)"},
        {key: "headingFontWeight", role: "heading", title: "Headings weight", default: 0, autoLabel: "Auto (style default)"},
        {key: "barFontWeight", role: "bar", title: "Top bar weight", default: 0, autoLabel: "Auto (Medium 500)"},
        {key: "buttonFontWeight", role: "button", title: "Buttons and tabs weight", default: 0, autoLabel: "Auto (Medium 500)"},
        {key: "emphasisFontWeight", role: "emphasis", title: "Labels and emphasis", default: 0, autoLabel: "Auto (style default)"}
    ]
    property var catalog: ({
        colors: [],
        fonts: [],
        fontSizes: defaultFontSizes,
        fontWeights: defaultFontWeights,
        fontWeightChoices: defaultFontWeightChoices
    })
    property var paletteCatalog: []
    property var paletteSchemes: []
    readonly property var activePreset: NativeCache.stable(
        "theme.preset",
        paletteCatalog.find(p => p.id === ShellState.preferences.palettePreset) || ({})
    )
    readonly property var generated: NativeCache.stable(
        "theme.generated",
        ShellState.preferences.paletteSource === "wallpaper"
            ? ShellState.preferences.wallpaperPalette || ({})
            : ShellState.preferences.paletteSource === "preset"
                ? activePreset.colors || ({})
                : ({})
    )
    property FileView presetsFile: FileView {
        id: palettePresets
        property bool settled: false
        path: Quickshell.shellPath("config/palettes.json")
        onLoaded: {
            try {
                const data = JSON.parse(text());
                if (
                    !data
                    || typeof data !== "object"
                    || Array.isArray(data)
                    || !Array.isArray(data.palettes)
                    || data.schemes !== undefined && !Array.isArray(data.schemes)
                ) {
                    throw new Error("palettes and schemes must be arrays");
                }
                root.paletteCatalog = data.palettes.filter(
                    entry => entry && typeof entry === "object" && typeof entry.id === "string"
                );
                root.paletteSchemes = (data.schemes || []).filter(value => typeof value === "string");
            } catch (error) {
                root.themeProblem("Palette catalog could not be loaded", error);
            }
            settled = true;
        }
        onLoadFailed: {
            root.themeProblem("Palette catalog could not be read");
            settled = true;
        }
    }
    readonly property var solidBatteryKeys: ({
        background: true,
        panel: true,
        surface: true,
        primaryContainer: true,
        secondaryContainer: true,
        tertiaryContainer: true,
        surfaceContainer: true,
        surfaceContainerHigh: true
    })

    function solid(color) {
        const value = Qt.color(color);
        return Qt.rgba(value.r, value.g, value.b, 1);
    }

    function colorFor(key, fallback) {
        const value = liquidGlass
            ? glassColors[key] || fallback
            : claudeStyle
                ? claudeColors[key] || fallback
                : overrides[key] || generated[key] || fallback;
        return batterySaver && (solidBatteryKeys[key] === true || key.endsWith("Fill"))
            ? solid(value)
            : value;
    }

    function tokenColor(key) {
        return root[key];
    }

    function tokenTitle(key) {
        return key.replace(/([A-Z])/g, " $1").replace(/^./, c => c.toUpperCase());
    }

    function settingsEqual(a, b) {
        if (a === b)
            return true;
        if (
            !a
            || !b
            || typeof a !== "object"
            || typeof b !== "object"
            || Array.isArray(a) !== Array.isArray(b)
        ) {
            return false;
        }
        const keys = Object.keys(a);
        return keys.length === Object.keys(b).length
            && keys.every(
                key => Object.prototype.hasOwnProperty.call(b, key) && settingsEqual(a[key], b[key])
            );
    }

    function fontFor(key) {
        if (fonts[key])
            return fonts[key];
        if (key === "mono")
            return defaultMonoFamily;
        if (key === "heading" && claudeStyle)
            return defaultEditorialSerifFamily;
        if (key === "body")
            return claudeStyle ? defaultEditorialSerifFamily : defaultBodyFamily;
        return fontFamily;
    }

    function isFontCustom(key) {
        return typeof fonts[key] === "string" && fonts[key].trim().length > 0;
    }

    function isFontInstalled(name) {
        return FontCatalog.isInstalled(name, rawFontFamilies());
    }

    function subWeightSuggestion(name) {
        return FontCatalog.subWeightReplacement(name, rawFontFamilies());
    }

    function fontSizeSpec(key) {
        const list = (catalog && Array.isArray(catalog.fontSizes) && catalog.fontSizes.length)
            ? catalog.fontSizes
            : defaultFontSizes;
        return list.find(item => item && item.key === key)
            || defaultFontSizes.find(item => item.key === key)
            || {key: key, title: key, default: 14, min: 10, max: 28, step: 1, unit: " px"};
    }

    function fontSizeValue(key) {
        const spec = fontSizeSpec(key);
        const raw = ShellState.preferences[key];
        return typeof raw === "number" && Number.isFinite(raw) ? raw : spec.default;
    }

    function fontWeightPref(key) {
        const raw = ShellState.preferences[key];
        const choices = (catalog && Array.isArray(catalog.fontWeightChoices) && catalog.fontWeightChoices.length)
            ? catalog.fontWeightChoices
            : defaultFontWeightChoices;
        if (typeof raw === "number" && Number.isInteger(raw) && choices.some(item => item && item.value === raw))
            return raw;
        return 0;
    }

    function fontWeightValue(key, autoWeight) {
        const pref = fontWeightPref(key);
        return pref > 0 ? pref : autoWeight;
    }

    function fontWeightFor(role) {
        if (role === "heading")
            return headingWeight;
        if (role === "bar")
            return barFontWeight;
        if (role === "button")
            return buttonWeight;
        if (role === "emphasis")
            return emphasisWeight;
        return bodyWeight;
    }

    property FileView catalogFile: FileView {
        id: tokenCatalog
        property bool settled: false
        path: Quickshell.shellPath("config/theme-tokens.json")
        onLoaded: {
            try {
                const data = JSON.parse(text());
                if (
                    !data
                    || typeof data !== "object"
                    || Array.isArray(data)
                    || !Array.isArray(data.colors)
                    || !Array.isArray(data.fonts)
                ) {
                    throw new Error("colors and fonts must be arrays");
                }
                const fontSizes = Array.isArray(data.fontSizes) && data.fontSizes.length
                    ? data.fontSizes
                    : root.defaultFontSizes;
                const fontWeights = Array.isArray(data.fontWeights) && data.fontWeights.length
                    ? data.fontWeights
                    : root.defaultFontWeights;
                const fontWeightChoices = Array.isArray(data.fontWeightChoices) && data.fontWeightChoices.length
                    ? data.fontWeightChoices
                    : root.defaultFontWeightChoices;
                root.catalog = {
                    colors: data.colors,
                    fonts: data.fonts,
                    fontSizes: fontSizes,
                    fontWeights: fontWeights,
                    fontWeightChoices: fontWeightChoices
                };
            } catch (error) {
                root.themeProblem("Theme catalog could not be loaded", error);
            }
            settled = true;
        }
        onLoadFailed: {
            root.themeProblem("Theme catalog could not be read");
            settled = true;
        }
    }

    readonly property color background: colorFor("background", custom.background || "#22212c")
    readonly property color panel: colorFor("panel", custom.panel || "#2d293d")
    readonly property color surface: colorFor("surface", custom.surface || "#393447")
    readonly property color text: colorFor("text", custom.text || "#f8f8f2")
    readonly property color muted: colorFor("muted", custom.muted || "#aaa6c0")
    readonly property color purple: colorFor("purple", custom.purple || "#9580ff")
    readonly property color pink: colorFor("pink", custom.pink || "#ff80bf")
    readonly property color cyan: colorFor("cyan", custom.cyan || "#80ffea")
    readonly property color green: colorFor("green", custom.green || "#8aff80")
    readonly property color yellow: colorFor("yellow", custom.yellow || "#ffff80")
    readonly property color red: colorFor("red", custom.red || "#ff9580")
    readonly property color border: colorFor("border", custom.border || "#605975")
    readonly property color glassAccent: ShellState.preferences.accent || "#d7e7f5"
    readonly property color accent: liquidGlass ? glassAccent : claudeStyle ? claudeColors.accent : ShellState.preferences.accent || purple
    readonly property color primaryContainer: colorFor("primaryContainer", mix(panel, accent, 0.30))
    readonly property color secondaryContainer: colorFor("secondaryContainer", mix(panel, pink, 0.22))
    readonly property color tertiaryContainer: colorFor("tertiaryContainer", mix(panel, cyan, 0.19))
    readonly property color surfaceContainer: colorFor("surfaceContainer", mix(background, surface, 0.66))
    readonly property color surfaceContainerHigh: colorFor("surfaceContainerHigh", mix(panel, surface, 0.74))
    readonly property color outlineVariant: claudeStyle ? border : alpha(border, 0.52)
    readonly property color onPrimary: colorFor("onPrimary", readableOn(accent))
    readonly property color buttonFill: colorFor("buttonFill", surfaceContainerHigh)
    readonly property color buttonHover: colorFor("buttonHover", mix(buttonFill, text, .08))
    readonly property color buttonPressed: colorFor("buttonPressed", mix(buttonFill, text, .14))
    readonly property color buttonSelected: colorFor("buttonSelected", primaryContainer)
    readonly property color buttonText: colorFor("buttonText", text)
    readonly property color iconColor: colorFor("iconColor", text)
    readonly property color iconHover: colorFor("iconHover", alpha(text, .09))
    readonly property color fieldFill: colorFor("fieldFill", surfaceContainer)
    readonly property color fieldText: colorFor("fieldText", text)
    readonly property color switchTrack: colorFor("switchTrack", accent)
    readonly property color switchThumb: colorFor("switchThumb", onPrimary)
    readonly property color sliderTrack: colorFor("sliderTrack", surfaceContainerHigh)
    readonly property color sliderFill: colorFor("sliderFill", accent)
    readonly property color barFill: colorFor("barFill", surfaceContainer)
    readonly property color barBorder: colorFor("barBorder", outlineVariant)
    readonly property color barText: colorFor("barText", text)
    readonly property color barMuted: colorFor("barMuted", muted)
    readonly property color barHover: colorFor("barHover", primaryContainer)
    readonly property color workspaceActive: colorFor("workspaceActive", accent)
    readonly property color workspaceText: colorFor("workspaceText", onPrimary)
    readonly property color panelFill: colorFor("panelFill", surfaceContainer)
    readonly property color cardFill: colorFor("cardFill", surfaceContainerHigh)
    readonly property color controlFill: colorFor("controlFill", panelFill)
    readonly property color launcherFill: colorFor("launcherFill", panelFill)
    readonly property color notificationFill: colorFor("notificationFill", panelFill)
    readonly property color notificationTitle: colorFor("notificationTitle", text)
    readonly property color notificationBody: colorFor("notificationBody", muted)
    readonly property color notificationAccent: colorFor("notificationAccent", accent)
    readonly property color notificationBorder: colorFor("notificationBorder", outlineVariant)
    readonly property int notificationWidth: ShellState.preferences.notificationWidth ?? 380
    readonly property int notificationMargin: ShellState.preferences.notificationMargin ?? 14
    readonly property int notificationRadius: claudeStyle ? 12 : ShellState.preferences.notificationRadius ?? 28
    readonly property int notificationPadding: ShellState.preferences.notificationPadding ?? 16
    readonly property real notificationOpacity: batterySaver || claudeStyle
        ? 1
        : liquidGlass ? panelOpacity : ShellState.preferences.notificationOpacity ?? .90
    readonly property int notificationBorderWidth: liquidGlass || claudeStyle
        ? 1
        : ShellState.preferences.notificationBorderWidth ?? 1
    readonly property int notificationTitleSize: fontSizeValue("notificationTitleSize")
    readonly property int notificationBodySize: fontSizeValue("notificationBodySize")
    readonly property bool notificationIdleAnimation: ShellState.preferences.notificationIdleAnimation !== false
    readonly property int notificationIdleSpeed: ShellState.preferences.notificationIdleSpeed ?? 16
    readonly property int activityCompactMaxWidth: ShellState.preferences.activityCompactMaxWidth ?? 300
    readonly property int activityPopupMaxWidth: ShellState.preferences.activityPopupMaxWidth ?? 460
    readonly property int activityPopupMaxHeight: ShellState.preferences.activityPopupMaxHeight ?? 0
    readonly property color islandFill: colorFor("islandFill", panelFill)
    readonly property color settingsFill: colorFor("settingsFill", panelFill)
    readonly property real panelOpacity: batterySaver || claudeStyle
        ? 1
        : liquidGlass
            ? glass.opacity ?? .65
            : ShellState.preferences.opacity === undefined ? 0.90 : ShellState.preferences.opacity
    readonly property int radius: claudeStyle ? 16 : 28
    readonly property int cardRadius: claudeStyle ? 12 : 24
    readonly property int smallRadius: claudeStyle ? 8 : 16
    readonly property int controlRadius: claudeStyle ? 8 : -1
    readonly property int barFontSize: fontSizeValue("barFontSize")
    readonly property int barHeight: Math.max(ShellState.preferences.barHeight || 42, barFontSize + 16)
    readonly property real glassShadowPad: 12
    readonly property real glassPillShadow: ShellState.preferences.barPillShadow === false ? 0 : 3.0
    readonly property int barShadowPad: liquidGlass && glassPillShadow > 0 ? glassShadowPad : 0
    readonly property int barWindowSideMargin: Math.max(0, barSideMargin - barShadowPad)
    readonly property int barWindowTopMargin: barBottom ? 0 : Math.max(0, barTopMargin - barShadowPad)
    readonly property int barWindowHeight: barBottom
        ? (barShadowPad + barHeight + barTopMargin)
        : (barTopMargin - barWindowTopMargin + barHeight + barShadowPad)
    readonly property int barBorderWidth: ShellState.preferences.barBorderWidth === undefined
        ? 1
        : ShellState.preferences.barBorderWidth
    readonly property var barCorners: NativeCache.stable(
        "theme.barCorners",
        ShellState.preferences.barCorners || ({
            topLeft: -1,
            topRight: -1,
            bottomLeft: -1,
            bottomRight: -1
        })
    )
    readonly property var emptyStyleObj: ({})

    function islandStyle(zone) {
        return (ShellState.preferences.barIslandStyles || {})[zone] || emptyStyleObj;
    }

    function cornersFor(zone) {
        return zone ? islandStyle(zone).corners || barCorners : barCorners;
    }

    function barCornerRadius(corner, height, zone) {
        const value = cornersFor(zone || "")[corner];
        const fallback = claudeStyle ? Math.min(10, height / 2) : height / 2;
        return Math.max(0, value === undefined || value < 0 ? fallback : Math.min(value, height / 2));
    }

    readonly property int bodyWeight: fontWeightValue("bodyFontWeight", Font.Normal)
    readonly property int barFontWeight: fontWeightValue("barFontWeight", Font.Medium)
    readonly property int buttonWeight: fontWeightValue("buttonFontWeight", Font.Medium)
    readonly property int emphasisWeight: fontWeightValue("emphasisFontWeight", claudeStyle ? Font.DemiBold : Font.Bold)
    readonly property int subtleEmphasisWeight: fontWeightPref("emphasisFontWeight") === 0
        ? Math.min(emphasisWeight, Math.max(bodyWeight, Font.Medium))
        : (emphasisWeight >= Font.DemiBold ? emphasisWeight - 100 : emphasisWeight)
    readonly property int clockWeight: Math.max(Font.Light, bodyWeight - 100)
    readonly property int strongButtonWeight: Math.min(Font.ExtraBold, Math.max(Font.DemiBold, buttonWeight + 100))
    readonly property bool barBottom: ShellState.preferences.barEdge === "bottom"
    readonly property int barTopMargin: ShellState.preferences.barEdgeMargin === undefined
        ? 8
        : ShellState.preferences.barEdgeMargin
    readonly property int barSideMargin: ShellState.preferences.barSideMargin === undefined
        ? 12
        : ShellState.preferences.barSideMargin
    readonly property int panelTopMargin: barTopMargin + barHeight + 8
    readonly property string defaultBodyFamily: FontCatalog.defaultBody(rawFontFamilies())
    readonly property string defaultMonoFamily: FontCatalog.defaultMono(rawFontFamilies())
    readonly property string defaultEditorialSerifFamily: FontCatalog.defaultEditorialSerif(rawFontFamilies())
    readonly property string defaultEditorialSansFamily: FontCatalog.defaultEditorialSans(rawFontFamilies())
    readonly property string fontFamily: fonts.body || (claudeStyle ? defaultEditorialSerifFamily : defaultBodyFamily)
    readonly property string headingFamily: fontFor("heading")
    readonly property string buttonFamily: fontFor("button")
    readonly property string barFamily: fontFor("bar")
    readonly property int bodySize: fontSizeValue("fontSize")
    readonly property int headingSize: fontSizeValue("headingFontSize")
    readonly property int labelSize: fontSizeValue("labelFontSize")
    readonly property int microSize: Math.max(9, labelSize - 1)
    readonly property int smallSize: Math.max(labelSize, Math.round((bodySize + labelSize) / 2))
    readonly property int buttonSize: fontSizeValue("buttonFontSize")
    readonly property int monoSize: fontSizeValue("monoFontSize")
    readonly property int metricSize: monoSize + 4
    readonly property int counterSize: Math.round(monoSize * 2.4)
    readonly property real clockScale: fontSizeValue("clockFontScale") / 100
    readonly property int subheadingSize: Math.max(bodySize + 1, headingSize - 2)
    readonly property int cardTitleSize: headingSize
    readonly property int panelTitleSize: headingSize + 5
    readonly property int pageTitleSize: Math.min(48, headingSize + 14)
    readonly property int headingWeight: fontWeightValue("headingFontWeight", claudeStyle ? Font.Normal : Font.Bold)
    readonly property real headingLetterSpacing: claudeStyle ? -0.4 : 0
    readonly property bool compact: ShellState.preferences.density === "compact"
    readonly property int cardPadding: compact ? 14 : 20
    readonly property int cardSpacing: compact ? 10 : 16
    readonly property string monoFamily: fontFor("mono")
    readonly property bool animations: !batterySaver && ShellState.preferences.animations !== false
    readonly property bool pointerRipple: !calmControls && ShellState.preferences.pointerRipple !== false
    readonly property bool animatedTabs: ShellState.preferences.animatedTabs !== false
    readonly property bool mediaWave: ShellState.preferences.mediaWave !== false
    readonly property bool shapeMorph: !calmControls && ShellState.preferences.shapeMorph !== false
    readonly property bool springMotion: ShellState.preferences.springMotion !== false
    property string defaultMotionPreset: "expressive"
    property var motionPresets: [
        {
            id: "expressive",
            label: "Expressive",
            description: "Material-inspired spring slides with subtle, tunable overshoot.",
            supportsBounce: true,
            slideMs: 460,
            exitMs: 200,
            spatialCurve: [.38, 1, .22, 1, 1, 1],
            spatialOvershoot: .6,
            fastSpatialCurve: [.42, 1, .21, .9, 1, 1],
            fastSpatialOvershoot: .67,
            springStiffnessScale: 1,
            springDampingBase: .86,
            springDampingBounce: .22,
            exitStiffnessScale: 1,
            deformation: 0,
            elasticity: "none",
            travelMode: "edge",
            localTravelPx: 24,
            entryAxisScale: 1,
            entryCrossScale: 1,
            centeredScale: .94,
            fadeWindow: .35,
            panelSwapMode: "reenter",
            liquidBlend: false
        }
    ]
    property FileView motionPresetsFile: FileView {
        id: motionPresetsConfig
        property bool settled: false
        path: Quickshell.shellPath("config/motion-presets.json")
        onLoaded: {
            try {
                const data = JSON.parse(text());
                if (
                    !data
                    || typeof data !== "object"
                    || Array.isArray(data)
                    || !Array.isArray(data.presets)
                ) {
                    throw new Error("presets must be an array");
                }
                const valid = data.presets.filter(
                    entry => entry && typeof entry === "object" && typeof entry.id === "string" && entry.id.length > 0
                );
                if (valid.length === 0)
                    throw new Error("expected at least one motion preset");
                root.motionPresets = valid;
                if (typeof data.default === "string" && valid.some(entry => entry.id === data.default))
                    root.defaultMotionPreset = data.default;
            } catch (error) {
                root.themeProblem("Motion presets could not be loaded", error);
            }
            settled = true;
        }
        onLoadFailed: {
            root.themeProblem("Motion presets could not be read");
            settled = true;
        }
    }
    readonly property string motionPreset: ShellState.preferences.motionPreset || defaultMotionPreset
    readonly property var activeMotionPreset: NativeCache.stable(
        "theme.motionPreset",
        motionPresets.find(p => p.id === motionPreset)
            || motionPresets.find(p => p.id === defaultMotionPreset)
            || motionPresets[0]
            || ({})
    )
    readonly property string panelSwapMode: activeMotionPreset.panelSwapMode === "morph" ? "morph" : "reenter"
    readonly property bool liquidBlend: animations && !batterySaver && !claudeStyle && activeMotionPreset.liquidBlend === true
    readonly property real motionSpeed: ShellState.preferences.motionSpeed || 1
    readonly property real motionBounce: ShellState.preferences.motionBounce === undefined
        ? .35
        : ShellState.preferences.motionBounce
    readonly property real effectiveMotionBounce: activeMotionPreset.supportsBounce === false ? 0 : motionBounce
    readonly property int animationDuration: animations ? Math.round(190 / motionSpeed) : 0
    readonly property int slideDuration: animations
        ? Math.round((activeMotionPreset.slideMs || 460) / motionSpeed)
        : 0
    readonly property int exitDuration: animations
        ? Math.round((activeMotionPreset.exitMs || 200) / motionSpeed)
        : 0

    function motionCurve(base, overshoot) {
        const c = Array.isArray(base) && base.length === 6 ? base : [.38, 1, .22, 1, 1, 1];
        return [c[0], c[1] + (overshoot || 0) * effectiveMotionBounce, c[2], c[3], c[4], c[5]];
    }

    readonly property var spatialCurve: motionCurve(
        activeMotionPreset.spatialCurve,
        activeMotionPreset.spatialOvershoot
    )
    // Material expressive spatial/effects curves ported from DMS Anims.qml (MIT).
    // Copyright (c) 2025 Avenge Media LLC; notice: third_party/DankMaterialShell-LICENSE.
    readonly property var fastSpatialCurve: motionCurve(
        activeMotionPreset.fastSpatialCurve,
        activeMotionPreset.fastSpatialOvershoot
    )
    readonly property var effectsCurve: [.34, .8, .34, 1, 1, 1]
    readonly property var exitCurve: [.3, 0, .8, .15, 1, 1]
    readonly property real deformation: animations
        ? (activeMotionPreset.deformation || 0) * effectiveMotionBounce
        : 0

    function springStiffness(large) {
        return (large ? 560 : 880) * (activeMotionPreset.springStiffnessScale || 1) * motionSpeed * motionSpeed;
    }

    function springDamping(large) {
        const ratio = Math.max(
            .2,
            (activeMotionPreset.springDampingBase ?? 1)
                - (activeMotionPreset.springDampingBounce || 0) * effectiveMotionBounce
        );
        return 2 * Math.sqrt(springStiffness(large)) * ratio;
    }

    function alpha(color, opacity) {
        const c = Qt.color(color);
        return Qt.rgba(c.r, c.g, c.b, opacity * c.a);
    }

    function mix(a, b, amount) {
        const ca = Qt.color(a);
        const cb = Qt.color(b);
        return Qt.rgba(
            ca.r * (1 - amount) + cb.r * amount,
            ca.g * (1 - amount) + cb.g * amount,
            ca.b * (1 - amount) + cb.b * amount,
            1
        );
    }

    function readableOn(bg, dark, light) {
        const c = Qt.color(bg);
        const l = 0.2126 * c.r + 0.7152 * c.g + 0.0722 * c.b;
        return l > 0.45 ? (dark || "#151b23") : (light || "#f2f7fc");
    }

    function rawFontFamilies() {
        return NativeCache.cachedFontFamilies(() =>
            Qt.fontFamilies()
                .filter(f => !f.startsWith("."))
                .sort((a, b) => a < b ? -1 : a > b ? 1 : 0)
        );
    }

    function installedFontFamilies(includeVariants) {
        return includeVariants ? rawFontFamilies() : FontCatalog.cleanFamilies(rawFontFamilies());
    }

    function loadPalette() {
        try {
            const value = JSON.parse(palette.text());
            const valid = {};
            for (const key of [
                "background",
                "panel",
                "surface",
                "text",
                "muted",
                "purple",
                "pink",
                "cyan",
                "green",
                "yellow",
                "red",
                "border"
            ]) {
                if (typeof value[key] === "string" && /^#[0-9a-fA-F]{6}$/.test(value[key]))
                    valid[key] = value[key];
            }
            custom = valid;
        } catch (error) {
            root.themeProblem("Custom palette could not be loaded", error);
        }
    }

    property FileView palette: FileView {
        id: customPalette
        property bool settled: false
        path: (Quickshell.env("XDG_CONFIG_HOME") || Quickshell.env("HOME") + "/.config") + "/lme-shell/palette.json"
        watchChanges: true
        printErrors: false
        onLoaded: {
            root.loadPalette();
            settled = true;
        }
        onFileChanged: reload()
        onLoadFailed: error => {
            settled = true;
            if (error === FileViewError.FileNotFound)
                root.custom = {};
            else
                root.themeProblem("Custom palette could not be read", FileViewError.toString(error));
        }
    }
}
