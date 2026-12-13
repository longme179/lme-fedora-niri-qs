// Role: NativeState.qml (shared layer, fan-in 1) — Q1/Q2 native-section composition for the merged system.
// REL: AudioState/PowerState/BluetoothState/NetworkState – Q1 native sections; MonitorState – Q2 file-sourced
// system fields; LauncherState – Q2 apps/usage; SystemMerge.js – reference-stable merge.
// INVARIANT: fixture modes (demo/preview, LME_SHELL_BACKEND_DEMO, standalone Settings) pass the backend
// system through unchanged — the demo backend is STATEFUL (audio/power/network actions mutate its
// snapshot) and development tests inject hardware state through it; native sections engage only in the
// real session (tests/test_native_state.py + tests/test_native_files.py freeze the shapes both sides keep).
// Q1 A/B window: the backend keeps emitting the migrated sections; compareSections() warns on drift
// (rate-limited) so the owner can validate native values against backend values for a day (plan §5 Q1).
pragma Singleton
import QtQuick
import Quickshell
import "SystemMerge.js" as SystemMerge
import "PeripheralIdentity.js" as Peripheral
import "NativeCache.js" as NativeCache

QtObject {
    id: root

    // Env-derived context, mirroring ShellState's flags (env is the per-process source of truth;
    // reading it here avoids a ShellState -> NativeState -> ShellState singleton creation cycle).
    // backendDemo includes demo/preview; settingsApp is the standalone Settings entry.
    readonly property bool settingsApp: Quickshell.env("LME_SHELL_SETTINGS") === "1"
    readonly property bool backendDemo: Quickshell.env("LME_SHELL_DEMO") === "1" || Quickshell.env("LME_SHELL_PREVIEW") === "1"
        || Quickshell.env("LME_SHELL_BACKEND_DEMO") === "1"

    // The backend-independent section set; null in every fixture mode so the native services
    // are never even referenced there (no service connections in demo/tests/Settings).
    // Identity-stable: every source section is now an object whose binding keeps its reference
    // while its consumed fields are unchanged (NetworkState since the stall fix; the others via
    // the sectionCache below), and the container reuses the previous object when every value is
    // reference-equal. Without this the container was a fresh object on every MonitorState tick,
    // SystemMerge.sameSections failed by reference, and `system` changed identity — re-running
    // every ShellState.system-derived binding, including the Repeater models whose VDM rebuilds
    // were the multi-second GUI stalls of runs s1-n10-b/fix/fix2.
    property string bluetoothAdapter: ""

    readonly property var baseSections: {
        if (backendDemo || settingsApp) return null;
        const bluetooth = BluetoothState.sectionFor(bluetoothAdapter);
        const rfkill = PlatformState.rfkill || {};
        const btWithRfkill = Object.assign({}, bluetooth, {
            softBlocked: rfkill.softBlocked === true,
            hardBlocked: rfkill.hardBlocked === true});
        const fields = MonitorState.systemFields; // Q2: reading it here keys the merge cache to the monitor tick
        const next = {audio: stable("audio", AudioState.state), microphone: stable("microphone", AudioState.microphone),
                battery: stable("battery", PowerState.battery), powerProfile: stable("powerProfile", PowerState.profile),
                powerProfiles: stable("powerProfiles", PowerState.profiles),
                bluetooth: stable("bluetooth", btWithRfkill), peripheralBatteries: stable("peripheralBatteries", mergePeripherals(bluetooth.batteries)),
                network: stable("network", NetworkState.state),
                tempC: PlatformState.tempC,
                brightness: stable("brightness", PlatformState.brightness),
                charging: stable("charging", PlatformState.charging),
                cpu: fields.cpu, memoryPercent: fields.memoryPercent,
                memoryUsedGiB: fields.memoryUsedGiB, memoryTotalGiB: fields.memoryTotalGiB};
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

    function merge(backend) {
        if (backendDemo || settingsApp) return SystemMerge.merge(backend, null, passthrough);
        return SystemMerge.merge(backend, baseSections, compose);
    }

    function passthrough(backend, base) { return {}; }

    // PlatformState hardware keys are folded into baseSections above so SystemMerge
    // cache keys always invalidate when PlatformState changes (and QML never drops
    // the reactive dependencies on cache hits).
    function compose(backend, base) {
        return base || {};
    }

    // Q2 top-level keys: the app list and usage scores come from LauncherState in real sessions;
    // fixture modes pass the backend values through (the demo backend owns the demo apps).
    function apps(backendApps) {
        if (backendDemo || settingsApp) return backendApps || [];
        return LauncherState.apps || [];
    }

    function usage(backendUsage, rankingEnabled) {
        if (backendDemo || settingsApp) return backendUsage || {};
        return LauncherState.usage(rankingEnabled);
    }

    // Q2 monitor section: native cores/interfaces/history over PlatformState's process table.
    function monitor(backendMonitor) {
        if (backendDemo || settingsApp) return backendMonitor || {};
        return Object.assign({}, MonitorState.section, {
            processes: PlatformState.processes || [], processCount: PlatformState.processCount || 0});
    }

    // Q3 inventory families: the on-demand sections ride natively after their first dispatch;
    // fixture modes pass the backend through (the demo registry owns its state). No A/B count
    // compare — these sections only populate on dispatch, so the backend copy stays empty
    // while native serves (documented deviation; the owner's panel checklist is the signal).
    function audioDevices(backendSection) {
        if (backendDemo || settingsApp) return backendSection || {};
        return AudioDeviceState.section || backendSection || {};
    }

    function networkConnections(backendSection) {
        if (backendDemo || settingsApp) return backendSection || {};
        return NetworkInventoryState.projection;
    }

    // Q4 keybinds: the on-demand viewer section rides natively after keybindRefresh;
    // fixture modes pass the backend through (the demo registry reads the bundled config).
    function keybinds(backendSection) {
        if (backendDemo) return backendSection || {path: "", bindings: [], errors: []};
        return KeybindsState.section || backendSection || {path: "", bindings: [], errors: []};
    }

    // Q4 niri: the event-stream section (NiriState.qml) serves once it is available; until
    // then the backend's poll copy stands in (exactly the snapshot() || niri_state() shape).
    // The drag pin freezes the last served reference like Identity.keep did, so a drag never
    // re-renders delegates; reference stability otherwise comes from NiriState.publish.
    property var lastNiri: null
    function niri(backendNiri, dragging) {
        if (backendDemo || settingsApp) return backendNiri || {available: false, windows: [], workspaces: []};
        const fallback = backendNiri || {available: false, windows: [], workspaces: []};
        if (dragging) return lastNiri || fallback;
        const native = NiriState.section;
        if (native && native.available === true) { lastNiri = native; return native; }
        return fallback;
    }

    // Q4 display/mirror + night-light/idle legs: the same gating pattern — fixture modes
    // pass the backend section through (the Settings preview flow and the demo registry
    // own their state there); real sessions serve the native section with the backend copy
    // as the stand-in until the first dispatch/sync populates it. No A/B compare entries
    // for these sections: like the Q3/Q4 on-demand families, the backend copy stays empty
    // while native serves — the owner's panel checklist is the parity signal.
    function displays(backendSection) {
        if (backendDemo) return backendSection || {outputs: [], preview: {}};
        return DisplayState.section || backendSection || {outputs: [], preview: {}};
    }

    function mirror(backendSection) {
        if (backendDemo) return backendSection || {};
        return MirrorState.section || backendSection || {};
    }

    function nightLight(backendSection) {
        if (backendDemo) return backendSection || {};
        return NightLightState.section || backendSection || {};
    }

    function weather(backendSection) {
        if (backendDemo) return backendSection || {};
        return WeatherState.section || backendSection || {};  // Q5: native weather; backend stays the A/B window
    }

    function fileSearch(backendSection) {
        if (backendDemo || settingsApp) return backendSection || {query: "", entries: [], truncated: false};
        return FileSearchState.section || backendSection || {};  // Q5 leg 3: native search results
    }

    function idle(backendSection) {
        if (backendDemo) return backendSection || {};
        return IdleState.section || backendSection || {};
    }

    function vpn(fallback) {
        if (backendDemo) return fallback || {ready: false, activeCount: 0, activeNames: [], profiles: [], activeTunnels: [], plugins: [], tailscale: {}, optionalProviders: {}, helperInstalled: false, killSwitchActive: false, appSplitActive: false, wgStats: {}, error: ""};
        return VpnState.section || fallback || {ready: false, activeCount: 0, activeNames: [], profiles: [], activeTunnels: [], plugins: [], tailscale: {}, optionalProviders: {}, helperInstalled: false, killSwitchActive: false, appSplitActive: false, wgStats: {}, error: ""};
    }

    // Port of scripts/peripheral_battery.py::merge_batteries over the native inputs.
    function mergePeripherals(bluetooth) {
        const result = {};
        const disconnected = {};
        for (const device of bluetooth) {
            if (!device.connected) { disconnected[device.id] = true; continue; }
            result[device.id] = Peripheral.percentage(device.percentage) === null
                ? device : Object.assign({}, device, {percentage: Peripheral.percentage(device.percentage)});
        }
        for (const device of PowerState.upowerPeripherals) {
            if (disconnected[device.id] && !(device.id in result)) continue; // lingering HID node after disconnect
            if (!(device.id in result)) result[device.id] = device;
            else for (const key of ["percentage", "charging"])
                if (result[device.id][key] === null && device[key] !== null) result[device.id][key] = device[key];
        }
        return Object.values(result).sort((a, b) => a.name.toLowerCase().localeCompare(b.name.toLowerCase())
            || a.id.localeCompare(b.id));
    }
}
