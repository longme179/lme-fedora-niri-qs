// SPDX-License-Identifier: AGPL-3.0-or-later
.pragma library

var UUID_RE = /^[0-9a-fA-F]{8}(-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}$/;

function splitNmcli(line) {
    const fields = [];
    let current = "", escaped = false;
    for (let i = 0; i < line.length; i++) {
        const ch = line.charAt(i);
        if (escaped) {
            current += ch;
            escaped = false;
        } else if (ch === "\\") {
            escaped = true;
        } else if (ch === ":") {
            fields.push(current);
            current = "";
        } else {
            current += ch;
        }
    }
    fields.push(current + (escaped ? "\\" : ""));
    return fields;
}

function parseSavedWifiProfiles(raw) {
    const lines = String(raw || "").split(/\r\n|\n|\r/);
    const seen = {};
    const out = [];
    for (let i = 0; i < lines.length; i++) {
        const line = lines[i];
        if (!line) continue;
        const parts = splitNmcli(line);
        if (parts.length < 3) continue;
        const uuid = String(parts[0] || "").trim().toLowerCase();
        const name = String(parts[1] || "").trim();
        const type = String(parts[2] || "").trim();
        if (type !== "802-11-wireless" && type !== "wifi") continue;
        if (!UUID_RE.test(uuid) || !name || seen[uuid]) continue;
        seen[uuid] = true;
        out.push({uuid: uuid, name: name});
    }
    out.sort((a, b) => a.name.toLowerCase().localeCompare(b.name.toLowerCase()) || a.uuid.localeCompare(b.uuid));
    return out;
}

function parseActiveWifiDetails(raw) {
    const lines = String(raw || "").split(/\r\n|\n|\r/);
    let ip4 = "", gateway4 = "";
    for (let i = 0; i < lines.length; i++) {
        const line = lines[i];
        if (!line) continue;
        const cut = line.indexOf(":");
        if (cut < 0) continue;
        const key = line.slice(0, cut).trim();
        const val = line.slice(cut + 1).replace(/\\:/g, ":").trim();
        if (!val || val === "--") continue;
        if (!ip4 && key.indexOf("IP4.ADDRESS") === 0) ip4 = val;
        else if (!gateway4 && key === "IP4.GATEWAY") gateway4 = val;
    }
    return {ip4: ip4, gateway4: gateway4};
}

function partitionNetworks(networks, allSaved, query) {
    const q = String(query || "").trim().toLowerCase();
    const list = Array.isArray(networks) ? networks : [];
    const savedProfiles = Array.isArray(allSaved) ? allSaved : [];
    const savedByName = {};
    for (let i = 0; i < savedProfiles.length; i++) {
        const p = savedProfiles[i];
        if (p && p.name && !savedByName[p.name]) savedByName[p.name] = p;
    }

    let connected = null;
    const savedNearby = [];
    const available = [];
    const visibleNames = {};
    const visibleUuids = {};

    for (let i = 0; i < list.length; i++) {
        const ap = list[i];
        if (!ap || !ap.ssid) continue;
        visibleNames[ap.ssid] = true;
        const matched = savedByName[ap.ssid] || null;
        const savedUuid = ap.savedUuid || (matched ? matched.uuid : "");
        const isSaved = ap.saved === true || !!savedUuid;
        if (savedUuid) visibleUuids[String(savedUuid).toLowerCase()] = true;
        const enriched = Object.assign({}, ap, {saved: isSaved, savedUuid: savedUuid});
        if (enriched.connected) {
            connected = enriched;
            continue;
        }
        if (q && enriched.ssid.toLowerCase().indexOf(q) < 0) continue;
        if (isSaved) savedNearby.push(enriched);
        else available.push(enriched);
    }

    savedNearby.sort((a, b) => (b.strength || 0) - (a.strength || 0) || a.ssid.localeCompare(b.ssid));
    available.sort((a, b) => (b.strength || 0) - (a.strength || 0) || a.ssid.localeCompare(b.ssid));

    const otherSaved = [];
    for (let i = 0; i < savedProfiles.length; i++) {
        const p = savedProfiles[i];
        if (!p || !p.uuid || !p.name) continue;
        if (visibleUuids[String(p.uuid).toLowerCase()] || visibleNames[p.name]) continue;
        if (q && p.name.toLowerCase().indexOf(q) < 0) continue;
        otherSaved.push(p);
    }

    return {
        connected: connected,
        savedNearby: savedNearby,
        available: available,
        otherSaved: otherSaved
    };
}
