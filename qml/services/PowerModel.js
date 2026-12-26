// SPDX-License-Identifier: AGPL-3.0-or-later
.pragma library

var ORDER = ["power-saver", "balanced", "performance"];

function enumToProfile(value) {
    if (value === 0) return "power-saver";
    if (value === 1) return "balanced";
    if (value === 2) return "performance";
    return "";
}

function degradationText(reasonEnum, probeDegraded) {
    if (reasonEnum === 1) return "lap-detected";
    if (reasonEnum === 2) return "high-temperature";
    return typeof probeDegraded === "string" ? probeDegraded.trim() : "";
}

function normalizeProfiles(list) {
    if (!Array.isArray(list) || !list.length) return [];
    return ORDER.filter(p => list.indexOf(p) >= 0);
}

function resolvePowerState(dbus, probe) {
    const d = dbus || {};
    const p = probe || {};
    const dbusSynced = d.synced === true;
    const dbusProfile = ORDER.indexOf(d.profile) >= 0 ? d.profile : "";
    const dbusAt = typeof d.updatedAt === "number" ? d.updatedAt : 0;
    const dbusProfiles = d.hasPerformance ? ORDER.slice() : ["power-saver", "balanced"];
    const dbusDegraded = typeof d.degraded === "string" ? d.degraded.trim() : "";

    const probeAvail = p.available === true;
    const probeProfile = ORDER.indexOf(p.profile) >= 0 ? p.profile : "";
    const probeAt = typeof p.updatedAt === "number" ? p.updatedAt : 0;
    const probeProfiles = normalizeProfiles(p.profiles);
    const probeDegraded = typeof p.degraded === "string" ? p.degraded.trim() : "";

    if (probeAvail && probeProfile && (!dbusSynced || probeAt > dbusAt)) {
        return {
            available: true,
            profile: probeProfile,
            profiles: probeProfiles.length ? probeProfiles : dbusProfiles,
            degraded: probeDegraded || dbusDegraded
        };
    }
    if (dbusSynced && dbusProfile) {
        return {
            available: true,
            profile: dbusProfile,
            profiles: dbusProfiles,
            degraded: dbusDegraded || probeDegraded
        };
    }
    if (probeAvail && probeProfile) {
        return {
            available: true,
            profile: probeProfile,
            profiles: probeProfiles.length ? probeProfiles : ORDER.slice(),
            degraded: probeDegraded
        };
    }
    return {available: false, profile: "", profiles: [], degraded: ""};
}

function nextProfile(current, profiles) {
    const list = normalizeProfiles(profiles);
    if (!list.length) return "";
    const idx = list.indexOf(current);
    if (idx >= 0) return list[(idx + 1) % list.length];
    if (list.indexOf("balanced") >= 0) return "balanced";
    return list[0];
}
