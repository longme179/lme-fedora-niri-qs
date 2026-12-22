// Role: NativeState.qml (shared layer, fan-in 1) — Q1/Q2 native-section composition for the merged system.
// REL: AudioState/PowerState/BluetoothState/NetworkState – Q1 native sections; MonitorState – Q2 file-sourced
// system fields; LauncherState – Q2 apps/usage; NativeCache.js – reference-stable caching.
// INVARIANT: fixture modes (demo/preview, standalone Settings) pass the demo snapshot through unchanged;
// native sections engage only in the real session.
pragma Singleton
import QtQuick
import Quickshell
import "PeripheralIdentity.js" as Peripheral
import "NativeCache.js" as NativeCache

QtObject {
    id: root

    // Env-derived context, mirroring ShellState's flags (env is the per-process source of truth;
    // reading it here avoids a ShellState -> NativeState -> ShellState singleton creation cycle).
    readonly property bool settingsApp: Quickshell.env("LME_SHELL_SETTINGS") === "1"
    readonly property bool demo: Quickshell.env("LME_SHELL_DEMO") === "1" || Quickshell.env("LME_SHELL_PREVIEW") === "1"

    // The backend-independent section set; null in every fixture mode so the native services
    // are never even referenced there (no service connections in demo/Settings).
    // Identity-stable: every source section keeps its reference while its consumed fields are
    // unchanged, and NativeCache.sameBase reuses the previous container when every value is
    // reference-equal so ShellState.system-derived bindings stay quiet.
    property string bluetoothAdapter: ""

    readonly property var baseSections: {
        if (demo || settingsApp) return null;
        const bluetooth = BluetoothState.sectionFor(bluetoothAdapter);
        const rfkill = PlatformState.rfkill || {};
        const btWithRfkill = Object.assign({}, bluetooth, {
            softBlocked: rfkill.softBlocked === true,
            hardBlocked: rfkill.hardBlocked === true});
        // MonitorState.systemFields (2 s CPU/RAM ticks) is bound directly by its
        // UI consumers so idle telemetry ticks do not churn ShellState.system.
        const next = {audio: stable("audio", AudioState.state), microphone: stable("microphone", AudioState.microphone),
                battery: stable("battery", PowerState.battery), powerProfile: stable("powerProfile", PowerState.profile),
                powerProfiles: stable("powerProfiles", PowerState.profiles),
                bluetooth: stable("bluetooth", btWithRfkill), peripheralBatteries: stable("peripheralBatteries", mergePeripherals(bluetooth.batteries)),
                network: stable("network", NetworkState.state),
                tempC: PlatformState.tempC,
                brightness: stable("brightness", PlatformState.brightness),
                charging: stable("charging", PlatformState.charging),
                recording: stable("recording", PlatformState.recording)};
        return NativeCache.sameBase(next);
    }

    // Keeps the last value per key and returns it while the source value compares equal by
    // content, so equal-but-fresh section objects (AudioState/PowerState/BluetoothState build
    // new objects per re-evaluation) don't ripple identity into baseSections. Stored in
    // NativeCache.js (non-reactive .pragma library) so reading/updating inside a binding never
    // triggers QML binding loops.
    function stable(key, value) {
        return NativeCache.stable(key, value);
    }

    // Q2 top-level keys: the app list and usage scores come from LauncherState in real sessions;
    // fixture modes pass the demo snapshot values through.
    function apps(backendApps) {
        if (demo || settingsApp) return backendApps || [];
        return LauncherState.apps || [];
    }

    function usage(backendUsage, rankingEnabled) {
        if (demo || settingsApp) return backendUsage || {};
        return LauncherState.usage(rankingEnabled);
    }

    // Q2 monitor section: native cores/interfaces/history over PlatformState's process table.
    function monitor(backendMonitor) {
        if (demo || settingsApp) return backendMonitor || {};
        return Object.assign({}, MonitorState.section, {
            processes: PlatformState.processes || [], processCount: PlatformState.processCount || 0});
    }

    function audioDevices(backendSection) {
        if (demo || settingsApp) return backendSection || {};
        return AudioDeviceState.section || backendSection || {};
    }

    function networkConnections(backendSection) {
        if (demo || settingsApp) return backendSection || {};
        return NetworkInventoryState.projection;
    }

    function keybinds(backendSection) {
        if (demo) return backendSection || {path: "", bindings: [], errors: []};
        return KeybindsState.section || backendSection || {path: "", bindings: [], errors: []};
    }

    property var lastNiri: null
    function niri(backendNiri, dragging) {
        if (demo || settingsApp) return backendNiri || {available: false, windows: [], workspaces: []};
        const fallback = backendNiri || {available: false, windows: [], workspaces: []};
        if (dragging) return lastNiri || fallback;
        const native = NiriState.section;
        if (native && native.available === true) { lastNiri = native; return native; }
        return fallback;
    }

    function displays(backendSection) {
        if (demo) return backendSection || {outputs: [], preview: {}};
        return DisplayState.section || backendSection || {outputs: [], preview: {}};
    }

    function mirror(backendSection) {
        if (demo) return backendSection || {};
        return MirrorState.section || backendSection || {};
    }

    function nightLight(backendSection) {
        if (demo) return backendSection || {};
        return NightLightState.section || backendSection || {};
    }

    function weather(backendSection) {
        if (demo) return backendSection || {};
        return WeatherState.section || backendSection || {};
    }

    function fileSearch(backendSection) {
        if (demo || settingsApp) return backendSection || {query: "", entries: [], truncated: false};
        return FileSearchState.section || backendSection || {};
    }

    function idle(backendSection) {
        if (demo) return backendSection || {};
        return IdleState.section || backendSection || {};
    }

    function vpn(fallback) {
        if (demo) return fallback || {ready: false, activeCount: 0, activeNames: [], profiles: [], activeTunnels: [], plugins: [], tailscale: {}, optionalProviders: {}, helperInstalled: false, killSwitchActive: false, appSplitActive: false, wgStats: {}, error: ""};
        return VpnState.section || fallback || {ready: false, activeCount: 0, activeNames: [], profiles: [], activeTunnels: [], plugins: [], tailscale: {}, optionalProviders: {}, helperInstalled: false, killSwitchActive: false, appSplitActive: false, wgStats: {}, error: ""};
    }

    // Port of scripts/peripheral_battery.py::merge_batteries over the native inputs.
    function mergePeripherals(bluetooth) {
        const result = {};
        const disconnected = {};
        for (const device of bluetooth) {
            if (!device.connected) { disconnected[device.id] = true; continue; }
            const pct = Peripheral.percentage(device.percentage);
            result[device.id] = pct === null
                ? Object.assign({}, device) : Object.assign({}, device, {percentage: pct});
        }
        for (const device of PowerState.upowerPeripherals) {
            if (disconnected[device.id] && !(device.id in result)) continue; // lingering HID node after disconnect
            if (!(device.id in result)) result[device.id] = Object.assign({}, device);
            else for (const key of ["percentage", "charging"])
                if (result[device.id][key] === null && device[key] !== null) result[device.id][key] = device[key];
        }
        return Object.values(result).sort((a, b) => a.name.toLowerCase().localeCompare(b.name.toLowerCase())
            || a.id.localeCompare(b.id));
    }
}
