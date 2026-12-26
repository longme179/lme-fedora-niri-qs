pragma Singleton
import QtQuick
import Quickshell.Services.UPower
import "PeripheralIdentity.js" as Peripheral
import "PowerModel.js" as PowerModel

QtObject {
    id: root

    property bool dbusSynced: false
    property double dbusUpdatedAt: 0

    property Connections powerProfilesWatch: Connections {
        target: PowerProfiles
        function onProfileChanged() {
            root.dbusSynced = true;
            root.dbusUpdatedAt = Date.now();
        }
        function onHasPerformanceProfileChanged() {
            root.dbusSynced = true;
            root.dbusUpdatedAt = Date.now();
        }
        function onDegradationReasonChanged() {
            root.dbusSynced = true;
            root.dbusUpdatedAt = Date.now();
        }
    }

    readonly property var powerState: PowerModel.resolvePowerState(
        {
            synced: dbusSynced,
            profile: PowerModel.enumToProfile(PowerProfiles.profile),
            hasPerformance: PowerProfiles.hasPerformanceProfile,
            degraded: PowerModel.degradationText(PowerProfiles.degradationReason, ""),
            updatedAt: dbusUpdatedAt
        },
        {
            available: PlatformState.powerProfileAvailable,
            profile: PlatformState.powerProfile,
            profiles: PlatformState.powerProfiles,
            degraded: PlatformState.powerProfileDegraded,
            updatedAt: PlatformState.powerProfileUpdatedAt
        }
    )

    readonly property var battery: {
        const device = UPower.displayDevice;
        if (!device || !device.isLaptopBattery || !device.isPresent)
            return {available: false, percent: null, charging: false, acOnline: !UPower.onBattery,
                    devices: [], health: null, powerW: null, secondsRemaining: null};
        const devices = laptopBatteries().map(batteryDetails);
        const health = devices.map(item => item.health).filter(value => value !== null);
        const power = devices.filter(item => item.powerW !== null);
        return {available: true, percent: percent100(device.percentage),
                charging: device.state === UPowerDeviceState.Charging, acOnline: !UPower.onBattery,
                devices: devices,
                health: health.length ? round1(health.reduce((sum, value) => sum + value, 0) / health.length) : null,
                powerW: devices.length && power.length === devices.length ? round2(power.reduce((sum, item) => sum + item.powerW, 0)) : null,
                secondsRemaining: devices.length === 1 ? devices[0].secondsRemaining : null};
    }

    readonly property string profile: powerState.profile

    readonly property var profiles: powerState.profiles

    readonly property string degraded: powerState.degraded

    readonly property var upowerPeripherals: UPower.devices.values.filter(device => device.isPresent && !device.isLaptopBattery).map(device => ({
        id: "power_supply:" + String(device.nativePath || "").split("/").filter(Boolean).pop(),
        name: device.model || String(device.nativePath || "").split("/").filter(Boolean).pop() || "Peripheral",
        kind: device.type === UPowerDeviceType.Mouse || device.type === UPowerDeviceType.Keyboard
              ? (device.type === UPowerDeviceType.Mouse ? "mouse" : "keyboard") : Peripheral.kind(device.model || device.nativePath),
        percentage: Peripheral.percentage(percent100(device.percentage)),
        connected: true,
        charging: device.state === UPowerDeviceState.Charging ? true
            : device.state === UPowerDeviceState.Discharging || device.state === UPowerDeviceState.FullyCharged ? false : null
    }))

    function laptopBatteries() {
        return UPower.devices.values.filter(device => device.isLaptopBattery && device.isPresent);
    }

    // Quickshell normalizes UPower D-Bus Percentage (0-100) into a 0-1 fraction.
    function percent100(value) {
        return typeof value === "number" && isFinite(value) ? Math.round(value * 100) : null;
    }

    function batteryDetails(device) {
        const charging = device.state === UPowerDeviceState.Charging;
        const remaining = charging ? device.timeToFull : device.timeToEmpty;
        return {name: String(device.nativePath || "").split("/").filter(Boolean).pop() || "BAT",
                status: statusText(device.state),
                health: device.healthSupported ? round1(Math.min(100, device.healthPercentage)) : null,
                // UPower reports negative changeRate while discharging; normalize to magnitude.
                powerW: round2(Math.abs(device.changeRate)),
                secondsRemaining: remaining > 0 ? Math.round(remaining) : null};
    }

    function statusText(state) {
        return ["Unknown", "Charging", "Discharging", "Empty", "Fully charged", "Pending charge", "Pending discharge"][state] || "Unknown";
    }

    function round1(value) { return Math.round(value * 10) / 10; }
    function round2(value) { return Math.round(value * 100) / 100; }

    readonly property var handledActions: ["chargeMode"]
    function handles(action) { return handledActions.includes(action); }

    property bool chargeBusy: false

    function chargeProblem(request, charging, busy) {
        if (busy) return "A charge-mode change is already running.";
        const limit = request && request.value;
        if (typeof limit !== "number" || !Number.isInteger(limit) || (limit !== 85 && limit !== 100))
            return "Choose conservation (85) or maximum charge (100).";
        if (!charging || charging.canSet !== true)
            return (charging && charging.reason) || "Install the administrator charge helper. See docs/CHARGING.md.";
        return "";
    }

    function perform(action, request, done, context) {
        const charging = context && context.system ? context.system.charging : null;
        const problem = chargeProblem(request, charging, chargeBusy);
        if (problem) return done(false, problem);
        if (context && context.status)
            context.status("Changing charge mode; administrator authentication may be required");
        const limit = request.value;
        chargeBusy = true;
        chargeTool.dispatch("pkexec",
            ["pkexec", "--disable-internal-agent", "/usr/bin/python3", "-I", "/usr/local/libexec/lme-shell-charge", String(limit)],
            90000, 0, (ok, text, error) => {
                root.chargeBusy = false;
                if (!ok) return done(false, error);
                const outcome = evaluateCharge(limit, text);
                done(outcome[0], outcome[1]);
            });
    }

    function evaluateCharge(limit, text) {
        let state = null;
        try { state = JSON.parse(String(text)); } catch (error) { state = null; }
        const desired = limit === 85 ? "conservation" : "max";
        if (!state || state.available !== true || state.mode !== desired
                || (state.supports85 === true && state.limitPercent !== limit))
            return [false, "The kernel did not confirm the requested charge mode."];
        return [true, "Charge mode updated" + (state.supports85 === true ? " · " + limit + "%" : " · firmware limit")];
    }

    property CommandRunner chargeTool: CommandRunner {}
}
