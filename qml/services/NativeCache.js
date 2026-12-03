// SPDX-License-Identifier: AGPL-3.0-or-later
// Role: NativeCache.js (shared layer) — non-reactive identity caches for NativeState and NetworkState.
// Stored in a .pragma library module rather than QML `property var` fields so reading and updating
// the cache inside declarative bindings never registers a QML property dependency or triggers binding loops.
.pragma library

var sectionCache = {};
var sectionsPrevious = null;
var networkPublished = null;

function stable(key, value) {
    const previous = sectionCache[key];
    if (previous !== undefined && JSON.stringify(previous) === JSON.stringify(value)) return previous;
    sectionCache[key] = value;
    return value;
}

function sameBase(next) {
    const previous = sectionsPrevious;
    if (previous) {
        let same = true;
        for (const key in next) if (next[key] !== previous[key]) { same = false; break; }
        if (same) return previous;
    }
    sectionsPrevious = next;
    return next;
}

function dedupeNetwork(section) {
    const previous = networkPublished;
    if (previous) {
        const sameStrength = typeof previous.strength !== "number" || typeof section.strength !== "number"
            ? previous.strength === section.strength
            : Math.abs(previous.strength - section.strength) <= 8;
        if (previous.available === section.available && previous.enabled === section.enabled
                && previous.connected === section.connected
                && previous.wifiConnected === section.wifiConnected
                && previous.ssid === section.ssid && previous.device === section.device
                && sameStrength
                && (previous.networks === section.networks
                    || JSON.stringify(previous.networks) === JSON.stringify(section.networks))
                && (previous.saved === section.saved
                    || JSON.stringify(previous.saved) === JSON.stringify(section.saved)))
            return previous;
    }
    networkPublished = section;
    return section;
}
