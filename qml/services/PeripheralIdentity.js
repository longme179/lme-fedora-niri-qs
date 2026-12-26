.pragma library

function percentage(value) {
    return typeof value === "number" && isFinite(value) && value >= 0 && value <= 100 ? value : null;
}

function identity(address, fallback) {
    address = typeof address === "string" ? address.toUpperCase().replace(/_/g, ":").replace(/-/g, ":") : "";
    return /^(?:[0-9A-F]{2}:){5}[0-9A-F]{2}$/.test(address) ? "bluetooth:" + address : fallback;
}

function kind(value) {
    value = String(value || "").toLowerCase();
    if (value.indexOf("head") >= 0 || value.indexOf("earbud") >= 0) return "headphones";
    if (value.indexOf("mouse") >= 0) return "mouse";
    if (value.indexOf("keyboard") >= 0) return "keyboard";
    return "device";
}

function groupBluetoothDevices(devices, peripherals) {
    const list = Array.isArray(devices) ? devices : [];
    const batteryMap = {};
    const extras = Array.isArray(peripherals) ? peripherals : [];
    for (let i = 0; i < extras.length; i++) {
        const p = extras[i];
        if (!p || !p.id) continue;
        const pct = percentage(p.percentage);
        if (pct !== null && !(p.id in batteryMap)) batteryMap[p.id] = Math.round(pct);
    }

    const connected = [];
    const paired = [];
    const available = [];
    for (let i = 0; i < list.length; i++) {
        const d = list[i];
        if (!d || !d.path) continue;
        const ownPct = percentage(d.percentage);
        const pct = ownPct !== null ? Math.round(ownPct) : (d.id && d.id in batteryMap ? batteryMap[d.id] : null);
        const row = Object.assign({}, d, {percentage: pct});
        if (row.connected) connected.push(row);
        else if (row.paired !== false) paired.push(row);
        else available.push(row);
    }
    const byName = (a, b) => String(a.name || "").localeCompare(String(b.name || ""));
    connected.sort(byName);
    paired.sort(byName);
    available.sort(byName);
    return {connected: connected, paired: paired, available: available};
}
