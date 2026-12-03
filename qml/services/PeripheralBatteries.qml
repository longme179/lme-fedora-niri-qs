// Role: PeripheralBatteries.qml (peripherals layer, fan-in 2).
// Shared component/helper; keep API stable for wide QML reuse.
pragma Singleton
import QtQuick

QtObject {
    // Keep low-battery latches across disconnects and backend reconnects, within this shell session.
    property var alerts: ({})

    function check(devices, enabled, threshold) {
        if (!devices || !devices.length) return [];
        const next = Object.assign({}, alerts);
        let mutated = false;
        const low = [];
        const limit = Math.max(5, Math.min(50, Number(threshold) || 20));
        for (const device of devices) {
            if (!device.id || device.connected === false) continue;
            const existed = device.id in next;
            const previous = existed ? next[device.id] : {warned: false};
            const beforeWarned = previous.warned;
            if (device.charging === true) previous.warned = false;
            const percent = device.percentage;
            if (typeof percent === "number" && Number.isFinite(percent) && percent >= 0 && percent <= 100) {
                if (percent > limit + 5) previous.warned = false;
                if (enabled && device.charging !== true && percent <= limit && !previous.warned) {
                    previous.warned = true;
                    low.push(device);
                }
            }
            if (!existed || previous.warned !== beforeWarned) mutated = true;
            // Refresh insertion order, so old disconnected identities cannot grow the ledger indefinitely.
            delete next[device.id];
            next[device.id] = previous;
        }
        const keys = Object.keys(next);
        if (keys.length > 128) {
            for (const key of keys.slice(0, keys.length - 128)) delete next[key];
            mutated = true;
        }
        if (mutated) alerts = next;
        return low;
    }
}
