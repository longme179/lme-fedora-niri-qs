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
                available: true, enabled: true, connected: true, wifiConnected: true, ssid: "Home Wi-Fi", strength: 88, device: "wlp1s0", activeIp4: "192.168.1.42/24",
                saved: [
                    {uuid: "11111111-1111-4111-8111-111111111101", name: "Home Wi-Fi"},
                    {uuid: "11111111-1111-4111-8111-111111111102", name: "Studio 5G"},
                    {uuid: "11111111-1111-4111-8111-111111111103", name: "Cafe Downtown"}
                ],
                allSaved: [
                    {uuid: "11111111-1111-4111-8111-111111111101", name: "Home Wi-Fi"},
                    {uuid: "11111111-1111-4111-8111-111111111102", name: "Studio 5G"},
                    {uuid: "11111111-1111-4111-8111-111111111103", name: "Cafe Downtown"}
                ],
                networks: [
                    {ssid: "Home Wi-Fi", strength: 88, connected: true, saved: true, savedUuid: "11111111-1111-4111-8111-111111111101", secured: true, security: "WPA3", bssid: "AA:BB:CC:DD:EE:01"},
                    {ssid: "Studio 5G", strength: 76, connected: false, saved: true, savedUuid: "11111111-1111-4111-8111-111111111102", secured: true, security: "WPA2", bssid: "AA:BB:CC:DD:EE:03"},
                    {ssid: "Guest", strength: 62, connected: false, saved: false, savedUuid: "", secured: true, security: "WPA2", bssid: "AA:BB:CC:DD:EE:02"}
                ]
            },
            bluetooth: {
                available: true, enabled: true, softBlocked: false, hardBlocked: false, adapter: "/org/bluez/hci0",
                adapters: [{path: "/org/bluez/hci0", name: "Laptop Bluetooth", enabled: true}],
                devices: [
                    {path: "/org/bluez/hci0/dev_AA_BB_CC_DD_EE_FF", id: "bluetooth:AA:BB:CC:DD:EE:FF", name: "Headphones", kind: "headphones", paired: true, connected: true, percentage: 58, charging: null},
                    {path: "/org/bluez/hci0/dev_11_22_33_44_55_66", id: "bluetooth:11:22:33:44:55:66", name: "MX Master Mouse", kind: "mouse", paired: true, connected: false, percentage: null, charging: null}
                ]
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
        launchpadJobs: {},
        vpn: {
            ready: true,
            activeCount: 1,
            activeNames: ["wg-work"],
            profiles: [
                {
                    uuid: "11111111-1111-4111-8111-111111111111",
                    name: "wg-work",
                    kind: "wireguard",
                    serviceType: "wireguard",
                    interface: "wg-work",
                    boundInterface: "wg-work",
                    autoconnect: true,
                    active: true,
                    state: "activated",
                    activePath: "/org/freedesktop/NetworkManager/ActiveConnection/10",
                    ipv4Method: "manual",
                    ipv4NeverDefault: true,
                    ipv4Routes: ["10.42.0.0/16"],
                    ipv4Dns: ["10.42.0.1"],
                    ipv4DnsSearch: ["~corp.internal"],
                    ipv4DnsPriority: 50,
                    ipv6Method: "disabled",
                    split: {mode: "split", cidrs: ["10.42.0.0/16"], domains: ["corp.internal"], blockIpv6: true},
                    ipv6Leak: false
                },
                {
                    uuid: "22222222-2222-4222-8222-222222222222",
                    name: "ovpn-lab",
                    kind: "vpn",
                    serviceType: "org.freedesktop.NetworkManager.openvpn",
                    interface: "tun0",
                    boundInterface: "",
                    autoconnect: false,
                    active: false,
                    state: "",
                    activePath: "",
                    ipv4Method: "auto",
                    ipv4NeverDefault: false,
                    ipv4Routes: [],
                    ipv4Dns: ["1.1.1.1"],
                    ipv4DnsSearch: ["~."],
                    ipv4DnsPriority: -50,
                    ipv6Method: "ignore",
                    split: {mode: "full", cidrs: [], domains: [], blockIpv6: false},
                    ipv6Leak: false
                }
            ],
            activeTunnels: [
                {
                    uuid: "11111111-1111-4111-8111-111111111111",
                    name: "wg-work",
                    kind: "wireguard",
                    interface: "wg-work",
                    ip4: ["10.42.10.2/24"],
                    dns: ["10.42.0.1"],
                    rxBytes: 18432000,
                    txBytes: 4296000,
                    ipv6Leak: false
                }
            ],
            plugins: ["wireguard", "openvpn", "openconnect"],
            tailscale: {
                installed: true,
                running: true,
                backendState: "Running",
                selfName: "fedora-workstation.tailnet.ts.net",
                selfIps: ["100.64.0.12"],
                magicDns: "tailnet.ts.net",
                exitNodeId: "",
                exitNodes: [
                    {id: "node-1", name: "exit-sgp.tailnet.ts.net", ips: ["100.64.0.2"], online: true, active: false},
                    {id: "node-2", name: "exit-nyc.tailnet.ts.net", ips: ["100.64.0.3"], online: true, active: false}
                ],
                allowLan: true,
                acceptRoutes: true,
                peerCount: 2
            },
            optionalProviders: {
                mullvad: {kind: "mullvad", installed: false, connected: false, state: "unavailable", detail: ""},
                openvpn3: {kind: "openvpn3", installed: false, connected: false, state: "unavailable", detail: ""}
            },
            helperInstalled: true,
            killSwitchActive: false,
            killSwitchMode: "off",
            appSplitActive: false,
            wgStats: null,
            error: ""
        }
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
    } else if (action === "refresh" || action === "controlsRefresh" || action === "vpnRefresh") {
        message = "";
    } else if (action === "vpnConnect" || action === "vpnDisconnect" || action === "vpnDisconnectAll") {
        const vpn = next.vpn || (next.vpn = initial().vpn);
        const targetUuid = String(req.uuid || "");
        const allowMulti = !!req.allowMultiple;
        if (action === "vpnDisconnectAll") {
            for (const p of vpn.profiles) { p.active = false; p.state = ""; }
            vpn.activeTunnels = [];
            message = "All VPN tunnels disconnected";
        } else if (action === "vpnConnect") {
            for (const p of vpn.profiles) {
                if (p.uuid === targetUuid) { p.active = true; p.state = "activated"; }
                else if (!allowMulti) { p.active = false; p.state = ""; }
            }
            vpn.activeTunnels = vpn.profiles.filter(p => p.active).map(p => ({
                uuid: p.uuid, name: p.name, kind: p.kind, interface: p.interface || "wg0",
                ip4: ["10.42.10.2/24"], dns: p.ipv4Dns || ["10.42.0.1"], rxBytes: 1024, txBytes: 512, ipv6Leak: false
            }));
            message = "VPN connected";
        } else {
            for (const p of vpn.profiles) {
                if (p.uuid === targetUuid || p.activePath === req.target) { p.active = false; p.state = ""; }
            }
            vpn.activeTunnels = vpn.profiles.filter(p => p.active).map(p => ({
                uuid: p.uuid, name: p.name, kind: p.kind, interface: p.interface || "wg0",
                ip4: ["10.42.10.2/24"], dns: p.ipv4Dns || ["10.42.0.1"], rxBytes: 1024, txBytes: 512, ipv6Leak: false
            }));
            message = "VPN disconnected";
        }
        vpn.activeCount = vpn.activeTunnels.length;
        vpn.activeNames = vpn.activeTunnels.map(t => t.name);
    } else if (action === "vpnImport") {
        message = "Demo mode: VPN profile imported";
    } else if (action === "vpnDelete") {
        const vpn = next.vpn || (next.vpn = initial().vpn);
        vpn.profiles = vpn.profiles.filter(p => p.uuid !== req.uuid);
        vpn.activeTunnels = vpn.activeTunnels.filter(t => t.uuid !== req.uuid);
        vpn.activeCount = vpn.activeTunnels.length;
        vpn.activeNames = vpn.activeTunnels.map(t => t.name);
        message = "VPN profile removed";
    } else if (action === "vpnSetAutoconnect") {
        const vpn = next.vpn || (next.vpn = initial().vpn);
        for (const p of vpn.profiles) if (p.uuid === req.uuid) p.autoconnect = !!req.enabled;
        message = "Autoconnect updated";
    } else if (action === "vpnApplySplit") {
        const vpn = next.vpn || (next.vpn = initial().vpn);
        for (const p of vpn.profiles) {
            if (p.uuid === req.uuid) {
                p.split = {
                    mode: req.mode === "split" ? "split" : "full",
                    cidrs: Array.isArray(req.cidrs) ? req.cidrs.slice() : [],
                    domains: Array.isArray(req.domains) ? req.domains.slice() : [],
                    blockIpv6: !!req.blockIpv6
                };
            }
        }
        message = "Split tunneling updated";
    } else if (action === "vpnTailscaleToggle") {
        const vpn = next.vpn || (next.vpn = initial().vpn);
        vpn.tailscale.running = req.up !== undefined ? !!req.up : !vpn.tailscale.running;
        vpn.tailscale.backendState = vpn.tailscale.running ? "Running" : "Stopped";
        message = vpn.tailscale.running ? "Tailscale connected" : "Tailscale disconnected";
    } else if (action === "vpnTailscaleExitNode" || action === "vpnTailscaleOptions") {
        const vpn = next.vpn || (next.vpn = initial().vpn);
        if (req.nodeId !== undefined) vpn.tailscale.exitNodeId = String(req.nodeId || "");
        if (req.allowLan !== undefined) vpn.tailscale.allowLan = !!req.allowLan;
        if (req.acceptRoutes !== undefined) vpn.tailscale.acceptRoutes = !!req.acceptRoutes;
        for (const node of vpn.tailscale.exitNodes) node.active = node.id === vpn.tailscale.exitNodeId;
        message = "Tailscale options updated";
    } else if (action === "vpnKillSwitch") {
        const vpn = next.vpn || (next.vpn = initial().vpn);
        const mode = req.mode || (req.enabled ? "allow-lan" : "off");
        vpn.killSwitchMode = mode;
        vpn.killSwitchActive = mode !== "off";
        message = vpn.killSwitchActive ? "Kill switch enabled (" + mode + ")" : "Kill switch disabled";
    } else if (action === "vpnAppSplitApply" || action === "vpnAppSplitClear") {
        const vpn = next.vpn || (next.vpn = initial().vpn);
        vpn.appSplitActive = action === "vpnAppSplitApply" && req.mode !== "off";
        message = vpn.appSplitActive ? "App split rules applied" : "App split rules cleared";
    } else if (action === "vpnWgStats") {
        const vpn = next.vpn || (next.vpn = initial().vpn);
        vpn.wgStats = {interface: req.iface || "wg-work", listenPort: 51820, peers: []};
        message = "WireGuard stats refreshed";
    }

    return {
        snapshot: next,
        result: {action: action, ok: ok, message: message, pending: false}
    };
}
