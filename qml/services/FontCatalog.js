// SPDX-License-Identifier: AGPL-3.0-or-later
.pragma library

const SUBWEIGHT_RE = /^(.*?)\s+(?:Thin|Hairline|Extra\s*Light|Ultra\s*Light|Light|Regular|Book|Medium|Semi\s*Bold|Demi\s*Bold|Extra\s*Bold|Ultra\s*Bold|Bold|Black|Heavy|(?:Condensed|Semi\s*Condensed|Extra\s*Condensed)(?:\s+(?:Thin|Light|Regular|Medium|Semi\s*Bold|Bold|Extra\s*Bold|Black))?)$/i;

const MONO_CANDIDATES = [
    "JetBrains Mono",
    "JetBrainsMono Nerd Font Mono",
    "JetBrainsMono Nerd Font",
    "Adwaita Mono",
    "Liberation Mono",
    "Noto Sans Mono",
    "DejaVu Sans Mono",
    "monospace"
];

const BODY_CANDIDATES = [
    "Roboto",
    "Inter Variable",
    "Inter",
    "Cantarell",
    "Adwaita Sans",
    "Noto Sans",
    "sans-serif"
];

const EDITORIAL_SERIF_CANDIDATES = [
    "Anthropic Serif",
    "Copernicus",
    "Tiempos Text",
    "Tiempos Headline",
    "Newsreader",
    "Source Serif 4 Variable",
    "Source Serif 4",
    "Source Serif 4 Text",
    "Literata",
    "Source Serif Pro",
    "Lora",
    "IBM Plex Serif",
    "Merriweather",
    "EB Garamond",
    "Noto Serif",
    "Aptos Serif",
    "Georgia",
    "Liberation Serif",
    "FreeSerif",
    "serif"
];

const EDITORIAL_SANS_CANDIDATES = [
    "Anthropic Sans",
    "StyreneB",
    "Styrene B",
    "Inter Variable",
    "Inter",
    "Adwaita Sans",
    "Roboto",
    "Cantarell",
    "Noto Sans",
    "sans-serif"
];

const GENERIC_FAMILIES = {"sans-serif": true, "serif": true, "monospace": true, "system-ui": true};

function _lowerMap(rawFamilies) {
    const map = {};
    const list = Array.isArray(rawFamilies) ? rawFamilies : [];
    for (let i = 0; i < list.length; i++) {
        const item = typeof list[i] === "string" ? list[i].trim() : "";
        if (!item || item.startsWith(".")) continue;
        const key = item.toLowerCase();
        if (!map[key]) map[key] = item;
    }
    return map;
}

function baseFamily(name, rawSetOrList) {
    const trimmed = typeof name === "string" ? name.trim() : "";
    if (!trimmed) return "";
    const match = SUBWEIGHT_RE.exec(trimmed);
    if (!match) return "";
    const candidate = match[1].trim();
    if (!candidate) return "";
    const map = Array.isArray(rawSetOrList) ? _lowerMap(rawSetOrList) : (rawSetOrList || {});
    return map[candidate.toLowerCase()] || "";
}

function cleanFamilies(rawFamilies) {
    const map = _lowerMap(rawFamilies);
    const out = [];
    const keys = Object.keys(map);
    for (let i = 0; i < keys.length; i++) {
        const canonical = map[keys[i]];
        if (baseFamily(canonical, map)) continue;
        out.push(canonical);
    }
    out.sort((a, b) => a < b ? -1 : a > b ? 1 : 0);
    return out;
}

function defaultMono(rawFamilies) {
    const map = _lowerMap(rawFamilies);
    for (let i = 0; i < MONO_CANDIDATES.length; i++) {
        const hit = map[MONO_CANDIDATES[i].toLowerCase()];
        if (hit) return hit;
    }
    return "monospace";
}

function defaultBody(rawFamilies) {
    const map = _lowerMap(rawFamilies);
    for (let i = 0; i < BODY_CANDIDATES.length; i++) {
        const hit = map[BODY_CANDIDATES[i].toLowerCase()];
        if (hit) return hit;
    }
    return "sans-serif";
}

function defaultEditorialSerif(rawFamilies) {
    const map = _lowerMap(rawFamilies);
    for (let i = 0; i < EDITORIAL_SERIF_CANDIDATES.length; i++) {
        const hit = map[EDITORIAL_SERIF_CANDIDATES[i].toLowerCase()];
        if (hit) return hit;
    }
    return "serif";
}

function defaultEditorialSans(rawFamilies) {
    const map = _lowerMap(rawFamilies);
    for (let i = 0; i < EDITORIAL_SANS_CANDIDATES.length; i++) {
        const hit = map[EDITORIAL_SANS_CANDIDATES[i].toLowerCase()];
        if (hit) return hit;
    }
    return "sans-serif";
}

function isInstalled(name, rawFamilies) {
    const trimmed = typeof name === "string" ? name.trim() : "";
    if (!trimmed) return true;
    const lower = trimmed.toLowerCase();
    if (GENERIC_FAMILIES[lower]) return true;
    const map = _lowerMap(rawFamilies);
    return !!map[lower];
}

function subWeightReplacement(name, rawFamilies) {
    return baseFamily(name, rawFamilies);
}
