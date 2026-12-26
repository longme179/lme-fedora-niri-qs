// SPDX-License-Identifier: AGPL-3.0-or-later
// Keep mutable caches in .pragma library so binding reads/writes never register QML dependencies or binding loops.
.pragma library

var sectionCache = {};
var sectionsPrevious = null;
var networkPublished = null;
var iconCache = {};
var iconCacheCount = 0;
var windowAppsRef = null;
var windowExactMap = null;
var windowIconCache = {};
var windowIconCacheCount = 0;
var usageStoreRef = null;
var usageToday = -1;
var usageEnabled = null;
var usageResult = {};
var fontFamiliesCache = null;

function cachedFontFamilies(loaderFn) {
    if (fontFamiliesCache !== null) return fontFamiliesCache;
    fontFamiliesCache = loaderFn();
    return fontFamiliesCache;
}

function stable(key, value) {
    const previous = sectionCache[key];
    if (previous === value) return previous;
    if (previous !== undefined && JSON.stringify(previous) === JSON.stringify(value)) return previous;
    sectionCache[key] = value;
    return value;
}

function cachedAppIcon(icon, resolver) {
    if (!icon) return "";
    if (icon in iconCache) return iconCache[icon];
    const resolved = resolver(icon);
    if (iconCacheCount >= 512) { iconCache = {}; iconCacheCount = 0; }
    iconCache[icon] = resolved;
    iconCacheCount++;
    return resolved;
}

function cachedWindowIcon(appIdRaw, apps, appIconFn) {
    if (apps !== windowAppsRef) {
        windowAppsRef = apps;
        windowExactMap = {};
        windowIconCache = {};
        windowIconCacheCount = 0;
        if (Array.isArray(apps)) {
            for (let i = 0; i < apps.length; i++) {
                const item = apps[i];
                if (!item || !item.id) continue;
                const key = item.id.replace(/\.desktop$/, "").toLowerCase();
                if (!(key in windowExactMap)) windowExactMap[key] = item;
            }
        }
    }
    const appId = String(appIdRaw || "").toLowerCase();
    if (appId in windowIconCache) return windowIconCache[appId];
    let app = windowExactMap ? windowExactMap[appId] : null;
    if (!app && appId.length > 0 && Array.isArray(apps)) {
        for (let i = 0; i < apps.length; i++) {
            const item = apps[i];
            if (item && item.id && item.id.toLowerCase().indexOf(appId) >= 0) { app = item; break; }
        }
    }
    const resolved = appIconFn(app ? app.icon : appIdRaw);
    if (windowIconCacheCount >= 256) { windowIconCache = {}; windowIconCacheCount = 0; }
    windowIconCache[appId] = resolved;
    windowIconCacheCount++;
    return resolved;
}

function cachedUsage(store, today, rankingEnabled, computeFn) {
    if (store === usageStoreRef && today === usageToday && rankingEnabled === usageEnabled)
        return usageResult;
    usageStoreRef = store;
    usageToday = today;
    usageEnabled = rankingEnabled;
    usageResult = computeFn();
    return usageResult;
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
                && previous.activeIp4 === section.activeIp4
                && sameStrength
                && (previous.networks === section.networks
                    || JSON.stringify(previous.networks) === JSON.stringify(section.networks))
                && (previous.saved === section.saved
                    || JSON.stringify(previous.saved) === JSON.stringify(section.saved))
                && (previous.allSaved === section.allSaved
                    || JSON.stringify(previous.allSaved) === JSON.stringify(section.allSaved)))
            return previous;
    }
    networkPublished = section;
    return section;
}
