// SPDX-License-Identifier: AGPL-3.0-or-later
.pragma library

const DEFAULT_CLAUDE_THEMES = {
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
};

const DEFAULT_FONT_SIZES = [
    {key: "fontSize", title: "Body text size", default: 14, min: 10, max: 28, step: 1, unit: " px"},
    {key: "headingFontSize", title: "Headings and titles", default: 18, min: 14, max: 36, step: 1, unit: " px"},
    {key: "labelFontSize", title: "Captions and metadata", default: 12, min: 9, max: 22, step: 1, unit: " px"},
    {key: "buttonFontSize", title: "Buttons, tabs and inputs", default: 13, min: 10, max: 24, step: 1, unit: " px"},
    {key: "barFontSize", title: "Top bar text size", default: 13, min: 10, max: 26, step: 1, unit: " px"},
    {key: "monoFontSize", title: "Monospace and counters", default: 13, min: 10, max: 28, step: 1, unit: " px"},
    {key: "clockFontScale", title: "Lock and desktop clocks", default: 100, min: 70, max: 160, step: 5, unit: "%"},
    {key: "notificationTitleSize", title: "Notification title size", default: 14, min: 10, max: 32, step: 1, unit: " px"},
    {key: "notificationBodySize", title: "Notification body size", default: 13, min: 10, max: 28, step: 1, unit: " px"}
];

const DEFAULT_FONT_WEIGHT_CHOICES = [
    {value: 0, label: "Auto"},
    {value: 300, label: "Light (300)"},
    {value: 400, label: "Regular (400)"},
    {value: 500, label: "Medium (500)"},
    {value: 600, label: "SemiBold (600)"},
    {value: 700, label: "Bold (700)"},
    {value: 800, label: "ExtraBold (800)"}
];

const DEFAULT_FONT_WEIGHTS = [
    {key: "bodyFontWeight", role: "body", title: "Body text weight", default: 0, autoLabel: "Auto (Regular 400)"},
    {key: "headingFontWeight", role: "heading", title: "Headings weight", default: 0, autoLabel: "Auto (style default)"},
    {key: "barFontWeight", role: "bar", title: "Top bar weight", default: 0, autoLabel: "Auto (Medium 500)"},
    {key: "buttonFontWeight", role: "button", title: "Buttons and tabs weight", default: 0, autoLabel: "Auto (Medium 500)"},
    {key: "emphasisFontWeight", role: "emphasis", title: "Labels and emphasis", default: 0, autoLabel: "Auto (style default)"}
];

const DEFAULT_MOTION_PRESETS = [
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
];

const SOLID_BATTERY_KEYS = {
    background: true,
    panel: true,
    surface: true,
    primaryContainer: true,
    secondaryContainer: true,
    tertiaryContainer: true,
    surfaceContainer: true,
    surfaceContainerHigh: true
};

const PALETTE_KEYS = [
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
];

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

function mergeGlassDefaults(glassControls, overrides) {
    const controls = glassControls || {};
    const defaults = Object.keys(controls).reduce((values, key) => {
        values[key] = controls[key].default;
        return values;
    }, {});
    return Object.assign(defaults, overrides || {});
}

function fontSizeSpec(catalog, key) {
    const list = (catalog && Array.isArray(catalog.fontSizes) && catalog.fontSizes.length)
        ? catalog.fontSizes
        : DEFAULT_FONT_SIZES;
    return list.find(item => item && item.key === key)
        || DEFAULT_FONT_SIZES.find(item => item && item.key === key)
        || {key: key, title: key, default: 14, min: 10, max: 28, step: 1, unit: " px"};
}

function fontSizeValue(catalog, prefs, key) {
    const spec = fontSizeSpec(catalog, key);
    const raw = (prefs || {})[key];
    return typeof raw === "number" && Number.isFinite(raw) ? raw : spec.default;
}

function fontWeightPref(catalog, prefs, key) {
    const raw = (prefs || {})[key];
    const choices = (catalog && Array.isArray(catalog.fontWeightChoices) && catalog.fontWeightChoices.length)
        ? catalog.fontWeightChoices
        : DEFAULT_FONT_WEIGHT_CHOICES;
    if (typeof raw === "number" && Number.isInteger(raw) && choices.some(item => item && item.value === raw))
        return raw;
    return 0;
}

function fontWeightValue(catalog, prefs, key, autoWeight) {
    const pref = fontWeightPref(catalog, prefs, key);
    return pref > 0 ? pref : autoWeight;
}

function barCornerRadius(corners, corner, height, claudeStyle) {
    const value = (corners || {})[corner];
    const fallback = claudeStyle ? Math.min(10, height / 2) : height / 2;
    return Math.max(0, value === undefined || value < 0 ? fallback : Math.min(value, height / 2));
}

function motionCurve(base, overshoot, effectiveBounce) {
    const c = Array.isArray(base) && base.length === 6 ? base : [.38, 1, .22, 1, 1, 1];
    return [c[0], c[1] + (overshoot || 0) * effectiveBounce, c[2], c[3], c[4], c[5]];
}

function springStiffness(preset, motionSpeed, large) {
    return (large ? 560 : 880) * ((preset && preset.springStiffnessScale) || 1) * motionSpeed * motionSpeed;
}

function springDamping(preset, motionSpeed, effectiveBounce, large) {
    const p = preset || {};
    const ratio = Math.max(
        .2,
        (p.springDampingBase ?? 1) - (p.springDampingBounce || 0) * effectiveBounce
    );
    return 2 * Math.sqrt(springStiffness(p, motionSpeed, large)) * ratio;
}

function filterPaletteOverrides(value) {
    const valid = {};
    if (!value || typeof value !== "object")
        return valid;
    for (let i = 0; i < PALETTE_KEYS.length; i++) {
        const key = PALETTE_KEYS[i];
        if (typeof value[key] === "string" && /^#[0-9a-fA-F]{6}$/.test(value[key]))
            valid[key] = value[key];
    }
    return valid;
}
