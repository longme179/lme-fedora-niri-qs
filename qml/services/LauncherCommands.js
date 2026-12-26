// SPDX-License-Identifier: AGPL-3.0-or-later
.pragma library

function buildCommands(ctx, settingsPages) {
    const state = ctx || {};
    const prefs = state.preferences || {};
    const sys = state.system || {};
    const style = prefs.surfaceStyle || "smoked";
    const claudeDark = prefs.claudeTheme === "dark";
    const wifiOn = !!(sys.network && sys.network.enabled);
    const btOn = !!(sys.bluetooth && sys.bluetooth.enabled);
    const dndOn = !!state.dnd;
    const nightOn = !!prefs.nightLightEnabled;
    const saverOn = !!state.batterySaverActive;
    const stayOn = !!state.stayAwake;
    const reducedOn = prefs.reducedTransparency === true;
    const animOn = prefs.animations !== false;
    const vpnEnabled = state.vpnEnabled !== false;
    const clipboardEnabled = state.clipboardEnabled !== false;

    const commands = [
        {
            id: "cmd-style-claude-dark",
            group: "Appearance",
            name: "Surface: Claude Editorial Dark",
            detail: style === "claude" && claudeDark ? "Appearance · Active" : "Appearance · Warm charcoal matte serif",
            keywords: "theme dark claude editorial matte serif style surface",
            shellIcon: "settings",
            command: {type: "multiSetting", items: [{key: "surfaceStyle", value: "claude"}, {key: "claudeTheme", value: "dark"}]}
        },
        {
            id: "cmd-style-claude-light",
            group: "Appearance",
            name: "Surface: Claude Editorial Light",
            detail: style === "claude" && !claudeDark ? "Appearance · Active" : "Appearance · Warm cream matte serif",
            keywords: "theme light claude editorial cream serif style surface",
            shellIcon: "settings",
            command: {type: "multiSetting", items: [{key: "surfaceStyle", value: "claude"}, {key: "claudeTheme", value: "light"}]}
        },
        {
            id: "cmd-style-liquid",
            group: "Appearance",
            name: "Surface: Liquid Glass",
            detail: style === "liquid" ? "Appearance · Active" : "Appearance · Translucent optical refraction",
            keywords: "theme liquid glass blur style surface",
            shellIcon: "settings",
            command: {type: "setting", key: "surfaceStyle", value: "liquid"}
        },
        {
            id: "cmd-style-smoked",
            group: "Appearance",
            name: "Surface: Smoked",
            detail: style === "smoked" ? "Appearance · Active" : "Appearance · Tonal Material palette",
            keywords: "theme smoked dracula material palette style surface",
            shellIcon: "settings",
            command: {type: "setting", key: "surfaceStyle", value: "smoked"}
        },
        {
            id: "cmd-toggle-transparency",
            group: "Appearance",
            name: "Toggle reduced transparency",
            detail: "Appearance · Currently " + (reducedOn ? "On" : "Off"),
            keywords: "opacity solid blur transparency performance",
            shellIcon: "settings",
            command: {type: "setting", key: "reducedTransparency", value: !reducedOn}
        },
        {
            id: "cmd-toggle-animations",
            group: "Appearance",
            name: "Toggle animations",
            detail: "Appearance · Currently " + (animOn ? "On" : "Off"),
            keywords: "motion spring reduced animations performance",
            shellIcon: "settings",
            command: {type: "setting", key: "animations", value: !animOn}
        },
        {
            id: "cmd-wallpaper-next",
            group: "Appearance",
            name: "Next wallpaper",
            detail: "Appearance · Advance wallpaper playlist",
            keywords: "wallpaper background image next awww",
            shellIcon: "image",
            command: {type: "run", action: "wallpaperNext", payload: {output: prefs.wallpaperPlaylistOutput || ""}}
        },
        {
            id: "cmd-wifi-open",
            group: "Connectivity",
            name: "Open Wi-Fi networks",
            detail: "Connectivity · " + (sys.network && sys.network.wifiConnected ? ("Connected to " + sys.network.ssid) : wifiOn ? "Wi-Fi on" : "Wi-Fi off"),
            keywords: "wifi network internet wireless saved connect",
            shellIcon: "wifi",
            command: {type: "panel", panel: "wifi"}
        },
        {
            id: "cmd-wifi-toggle",
            group: "Connectivity",
            name: "Toggle Wi-Fi",
            detail: "Connectivity · Currently " + (wifiOn ? "On" : "Off"),
            keywords: "wifi radio wireless airplane toggle",
            shellIcon: "wifi",
            command: {type: "run", action: "wifiToggle"}
        },
        {
            id: "cmd-wifi-scan",
            group: "Connectivity",
            name: "Scan Wi-Fi networks",
            detail: "Connectivity · Refresh nearby access points",
            keywords: "wifi scan refresh wireless",
            shellIcon: "wifi",
            command: {type: "run", action: "wifiScan"}
        },
        {
            id: "cmd-bluetooth-toggle",
            group: "Connectivity",
            name: "Toggle Bluetooth",
            detail: "Connectivity · Currently " + (btOn ? "On" : "Off"),
            keywords: "bluetooth bt headphones mouse keyboard toggle",
            shellIcon: "bluetooth",
            command: {type: "run", action: "bluetoothToggle"}
        },
        {
            id: "cmd-dnd-toggle",
            group: "Connectivity",
            name: "Toggle Do Not Disturb",
            detail: "Notifications · Currently " + (dndOn ? "On" : "Off"),
            keywords: "dnd do not disturb silence mute notifications",
            shellIcon: "bell-off",
            command: {type: "dnd", value: dndOn ? 0 : -1}
        },
        {
            id: "cmd-nightlight-toggle",
            group: "Connectivity",
            name: "Toggle Night Light",
            detail: "Display · Currently " + (nightOn ? "On" : "Off"),
            keywords: "night light warm blue filter wlsunset",
            shellIcon: "weather-sun",
            command: {type: "setting", key: "nightLightEnabled", value: !nightOn}
        },
        {
            id: "cmd-batterysaver-toggle",
            group: "Connectivity",
            name: "Toggle Battery Saver",
            detail: "Power · Currently " + (saverOn ? "On" : "Off"),
            keywords: "battery saver power eco low power",
            shellIcon: "battery",
            command: {type: "run", action: "batterySaver", payload: {enabled: !saverOn}}
        },
        {
            id: "cmd-stayawake-toggle",
            group: "Connectivity",
            name: "Toggle Stay Awake",
            detail: "Power · Currently " + (stayOn ? "On" : "Off"),
            keywords: "stay awake caffeine inhibit idle sleep",
            shellIcon: "clock",
            command: {type: "stayAwake", value: !stayOn}
        },
        {
            id: "cmd-shot-area",
            group: "Capture & Session",
            name: "Screenshot: Select area",
            detail: "Capture · Draw a region to capture",
            keywords: "screenshot capture region area flameshot print",
            shellIcon: "camera",
            command: {type: "screenshot", mode: "area"}
        },
        {
            id: "cmd-shot-screen",
            group: "Capture & Session",
            name: "Screenshot: Full screen",
            detail: "Capture · Capture entire display",
            keywords: "screenshot capture screen full display flameshot",
            shellIcon: "camera",
            command: {type: "screenshot", mode: "screen"}
        },
        {
            id: "cmd-shot-window",
            group: "Capture & Session",
            name: "Screenshot: Focused window",
            detail: "Capture · Capture active window via Niri",
            keywords: "screenshot capture window active niri",
            shellIcon: "camera",
            command: {type: "screenshot", mode: "window"}
        },
        {
            id: "cmd-control-open",
            group: "Capture & Session",
            name: "Open Control Center",
            detail: "Session · Quick tiles, audio, devices & agenda",
            keywords: "control center dashboard audio devices agenda",
            shellIcon: "overview",
            command: {type: "panel", panel: "control"}
        },
        {
            id: "cmd-overview-open",
            group: "Capture & Session",
            name: "Open Workspace overview",
            detail: "Session · View open workspaces and windows",
            keywords: "overview workspaces windows board",
            shellIcon: "overview",
            command: {type: "panel", panel: "overview"}
        },
        {
            id: "cmd-lock",
            group: "Capture & Session",
            name: "Lock screen",
            detail: "Session · Activate native session lock",
            keywords: "lock screen security pam password",
            shellIcon: "lock",
            command: {type: "run", action: "lock"}
        },
        {
            id: "cmd-power-open",
            group: "Capture & Session",
            name: "Open Power menu",
            detail: "Session · Suspend, reboot, log out or shut down",
            keywords: "power menu suspend sleep reboot shutdown logout",
            shellIcon: "power",
            command: {type: "panel", panel: "power"}
        },
        {
            id: "cmd-refresh",
            group: "Capture & Session",
            name: "Refresh shell state",
            detail: "Session · Reload hardware & network state",
            keywords: "refresh reload resync shell",
            shellIcon: "settings",
            command: {type: "run", action: "refresh"}
        }
    ];

    if (vpnEnabled) {
        const btIdx = commands.findIndex(c => c.id === "cmd-bluetooth-toggle");
        commands.splice(btIdx >= 0 ? btIdx + 1 : commands.length, 0, {
            id: "cmd-vpn-open",
            group: "Connectivity",
            name: "Open VPN panel",
            detail: "Connectivity · Tunnels, countries & split routing",
            keywords: "vpn wireguard openvpn tailscale country split",
            shellIcon: "shield",
            command: {type: "panel", panel: "vpn"}
        });
    }
    if (clipboardEnabled) {
        const shotIdx = commands.findIndex(c => c.id === "cmd-shot-window");
        commands.splice(shotIdx >= 0 ? shotIdx + 1 : commands.length, 0, {
            id: "cmd-clipboard-open",
            group: "Capture & Session",
            name: "Open Clipboard history",
            detail: "Session · Search copied text and images",
            keywords: "clipboard history copy paste images",
            shellIcon: "clipboard",
            command: {type: "panel", panel: "clipboard"}
        });
    }

    const pages = Array.isArray(settingsPages) ? settingsPages : [];
    for (let i = 0; i < pages.length; i++) {
        const page = pages[i];
        if (!page || !page.key || !page.title) continue;
        commands.push({
            id: "cmd-settings-" + page.key,
            group: "Settings",
            name: "Settings · " + page.title,
            detail: "Settings · " + (page.description || page.title),
            keywords: ("settings preferences " + page.key + " " + page.title + " " + (page.keywords || "")).toLowerCase(),
            shellIcon: page.icon || "settings",
            command: {type: "settings", page: page.key}
        });
    }

    return commands;
}

function filterCommands(commands, rawQuery) {
    const list = Array.isArray(commands) ? commands : [];
    const q = String(rawQuery || "").trim().toLowerCase();
    if (!q) {
        return list.map(c => ({
            kind: "command",
            id: c.id,
            name: c.name,
            detail: c.detail,
            shellIcon: c.shellIcon || "settings",
            command: c.command
        }));
    }
    const tokens = q.split(/\s+/).filter(Boolean);
    const scored = [];
    for (let i = 0; i < list.length; i++) {
        const c = list[i];
        const nameLower = String(c.name || "").toLowerCase();
        const hay = (nameLower + " " + String(c.group || "") + " " + String(c.detail || "") + " " + String(c.keywords || "")).toLowerCase();
        let allMatch = true;
        for (let t = 0; t < tokens.length; t++) {
            if (hay.indexOf(tokens[t]) < 0) {
                allMatch = false;
                break;
            }
        }
        if (!allMatch) continue;
        let score = 10;
        if (nameLower === q) score = 100;
        else if (nameLower.indexOf(q) === 0) score = 80;
        else if (nameLower.indexOf(q) >= 0) score = 60;
        else if (tokens.every(tok => nameLower.indexOf(tok) >= 0)) score = 45;
        scored.push({score: score, order: i, item: c});
    }
    scored.sort((a, b) => b.score - a.score || a.order - b.order);
    return scored.map(entry => ({
        kind: "command",
        id: entry.item.id,
        name: entry.item.name,
        detail: entry.item.detail,
        shellIcon: entry.item.shellIcon || "settings",
        command: entry.item.command
    }));
}
