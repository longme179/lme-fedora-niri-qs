// Role: DemoSnapshot.js — pure in-memory demo snapshot and mutation handler for demo/preview/backendDemo modes.
.pragma library

function initial() {
    return {
        apps: [
            {id: "org.mozilla.firefox.desktop", name: "Firefox", icon: "firefox", path: "", terminal: false},
            {id: "kitty.desktop", name: "Kitty", icon: "kitty", path: "", terminal: false},
            {id: "org.gnome.Nautilus.desktop", name: "Files", icon: "org.gnome.Nautilus", path: "", terminal: false}
        ],
        niri: {
            available: true,
            workspaces: [
                {id: 1, idx: 1, name: null, output: "eDP-1", is_focused: true, is_active: true},
                {id: 2, idx: 2, name: null, output: "eDP-1", is_focused: false, is_active: false},
                {id: 3, idx: 3, name: null, output: "eDP-1", is_focused: false, is_active: false},
                {id: 4, idx: 4, name: null, output: "eDP-1", is_focused: false, is_active: false}
            ],
            windows: [
                {id: 1, title: "Desktop preview", app_id: "firefox", workspace_id: 1, is_focused: true},
                {id: 2, title: "Terminal · project", app_id: "kitty", workspace_id: 1, is_focused: false},
                {id: 3, title: "Documents", app_id: "org.gnome.Nautilus", workspace_id: 2, is_focused: false}
            ]
        },
        system: {
            cpu: 12.4, memoryPercent: 34.2, memoryUsedGiB: 5.47, memoryTotalGiB: 16, tempC: 47,
            battery: {available: true, percent: 82, charging: false, acOnline: false},
            network: {
                available: true, enabled: true, connected: true, ssid: "Home Wi-Fi", strength: 88, device: "wlp1s0",
                saved: [{uuid: "demo-home", name: "Home Wi-Fi"}],
                networks: [
                    {ssid: "Home Wi-Fi", strength: 88, connected: true, secured: true, security: "WPA2", bssid: "AA:BB:CC:DD:EE:01"},
                    {ssid: "Guest", strength: 62, connected: false, secured: true, security: "WPA2", bssid: "AA:BB:CC:DD:EE:02"}
                ]
            },
            bluetooth: {
                available: true, enabled: true, softBlocked: false, hardBlocked: false, adapter: "/org/bluez/hci0",
                adapters: [{path: "/org/bluez/hci0", name: "Laptop Bluetooth", enabled: true}],
                devices: [{path: "/org/bluez/hci0/dev_AA_BB_CC_DD_EE_FF", id: "bluetooth:AA:BB:CC:DD:EE:FF", name: "Headphones", kind: "headphones", connected: true, percentage: 58, charging: null}]
            },
            peripheralBatteries: [
                {id: "bluetooth:AA:BB:CC:DD:EE:FF", name: "Headphones", kind: "headphones", connected: true, percentage: 58, charging: null},
                {id: "power_supply:demo-keyboard", name: "Wireless keyboard", kind: "keyboard", connected: true, percentage: 18, charging: false}
            ],
            audio: {available: true, volume: 42, muted: false},
            microphone: {available: true, volume: 60, muted: false},
            brightness: {available: true, percent: 65},
            powerProfile: "balanced",
            powerProfiles: ["power-saver", "balanced", "performance"],
            charging: {available: true, canSet: true, kind: "threshold", mode: "conservation", limitPercent: 85, supports85: true, reason: "", busy: false}
        },
        preferences: {
            language: "en", animations: true, opacity: 0.90, accent: "#9580ff",
            weatherUnit: "celsius", weatherAutoLocation: true, launcherRanking: true,
            surfaceStyle: "glass", popupBlur: true, barBlur: true, reducedTransparency: false
        },
        displays: {
            outputs: [{name: "eDP-1", make: "Demo", model: "Panel", currentMode: "1920x1080@60", modes: ["1920x1080@60"], scale: 1, transform: "normal", x: 0, y: 0, enabled: true}],
            preview: {}
        },
        weather: {
            available: true, configured: true, automatic: true, loading: false, stale: false, error: "",
            location: {name: "Ho Chi Minh City", country: "Vietnam", latitude: 10.82, longitude: 106.63},
            temperature: 29, feelsLike: 32, humidity: 76, wind: 10, windUnit: "km/h", unit: "°C",
            condition: "Partly cloudy", icon: "weather-cloud", updatedAt: Date.now() / 1000,
            daily: [
                {date: "2026-10-11", min: 25, max: 31, rainChance: 30},
                {date: "2026-10-12", min: 24, max: 30, rainChance: 65},
                {date: "2026-10-13", min: 25, max: 32, rainChance: 20}
            ],
            search: {query: "", loading: false, results: [], error: ""}
        },
        monitor: {
            cores: [{name: "CPU0", percent: 14.2}, {name: "CPU1", percent: 10.6}],
            interfaces: [{name: "wlp1s0", download: 124000, upload: 18500}],
            history: [],
            processes: [{pid: 101, name: "firefox", cpu: 5.4, memory: 420.5}],
            processCount: 1,
            sampledAt: Date.now() / 1000,
            error: ""
        },
        wallpaperTransitions: ["fade", "wipe", "grow", "outer", "none"],
        platform: {niriVersion: "Demo", popupBlurSupported: true},
        batterySaver: {active: false, busy: false, error: "", warnings: []},
        wallpaperLibrary: {entries: []},
        palettePreview: {colors: {}, path: ""},
        paletteSinks: {},
        imageUtilities: {themes: [], images: [], colors: []},
        launchpadJobs: {}
    };
}

function clamp(v, lo, hi) { return Math.min(hi, Math.max(lo, Math.round(Number(v)))); }

function apply(snapshot, action, payload) {
    const req = payload || {};
    const next = JSON.parse(JSON.stringify(snapshot || initial()));
    const sys = next.system || (next.system = {});
    let ok = true;
    let message = "";

    if (action === "setting") {
        if (req.key) next.preferences[req.key] = req.value;
    } else if (action === "volume") {
        const cur = sys.audio.volume || 0;
        sys.audio.volume = clamp("delta" in req ? cur + Number(req.delta) : req.value, 0, 100);
        message = "Volume " + sys.audio.volume + "%";
    } else if (action === "mute") {
        sys.audio.muted = !sys.audio.muted;
        message = "Mute toggled";
    } else if (action === "micVolume") {
        sys.microphone.volume = clamp(req.value, 0, 100);
        message = "Microphone " + sys.microphone.volume + "%";
    } else if (action === "micMute") {
        sys.microphone.muted = !sys.microphone.muted;
        message = "Microphone mute toggled";
    } else if (action === "brightness") {
        sys.brightness.percent = clamp(req.value, 1, 100);
        message = "Brightness " + sys.brightness.percent + "%";
    } else if (action === "wifiToggle") {
        sys.network.enabled = !sys.network.enabled;
        if (!sys.network.enabled) sys.network.connected = false;
        message = sys.network.enabled ? "Wi-Fi enabled" : "Wi-Fi disabled";
    } else if (action === "powerProfile") {
        sys.powerProfile = req.value || "balanced";
        message = "Power profile: " + sys.powerProfile;
    } else if (action === "batterySaver") {
        next.batterySaver = Object.assign({}, next.batterySaver || {}, {active: !!req.enabled, busy: false, error: ""});
        message = next.batterySaver.active ? "Battery saver enabled" : "Battery saver disabled";
    } else if (action === "appearanceSave" || action === "appearanceApply" || action === "appearanceDelete") {
        message = "Demo mode: " + action;
    } else if (action === "palettePreset" || action === "paletteReset") {
        message = "Demo mode: " + action;
    } else if (action === "displayApply") {
        next.displays = Object.assign({}, next.displays || {}, {preview: {status: "pending"}});
        message = "Display changes previewed";
    } else if (action === "displayConfirm" || action === "displayRevert") {
        next.displays = Object.assign({}, next.displays || {}, {preview: {}});
        message = action === "displayConfirm" ? "Display settings confirmed" : "Display settings reverted";
    } else if (action === "monitor") {
        if (next.monitor) next.monitor.sampledAt = Date.now() / 1000;
    } else if (action === "calculate") {
        const expr = String(req.query !== undefined ? req.query : (req.expression || "")).trim();
        let answer = "";
        try {
            if (/^[0-9+\-*/().\s]+$/.test(expr) && expr.length > 0) answer = String(Function("\"use strict\";return (" + expr + ")")());
            else { ok = false; message = "Invalid expression"; }
        } catch (_) { ok = false; message = "Invalid expression"; }
        next.calculator = {expression: expr, result: answer, error: ok ? "" : message};
    } else if (["openSettings", "lock", "logout", "suspend", "reboot", "poweroff", "launch"].includes(action)) {
        message = "Demo mode: " + action;
    } else if (action === "refresh" || action === "controlsRefresh") {
        message = "";
    }

    return {
        snapshot: next,
        result: {action: action, ok: ok, message: message, pending: false}
    };
}
