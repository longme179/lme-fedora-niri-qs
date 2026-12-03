// Role: SystemMerge.js (shared layer, fan-in 1) — reference-stable merge of backend and native system sections.
// Shared component/helper; keep API stable for wide QML reuse.
// INVARIANT: content-equal backend snapshots and unchanged section references return the SAME merged object,
// so bar and panel bindings do not re-evaluate on every backend poll (replaces the system Identity.keep line).
.pragma library

var cache = {backend: null, rawCache: "", base: null, merged: null};

function backendKey(backend, base) {
    if (!base || !backend) return JSON.stringify(backend);
    // In native sessions, compose() overwrites every key present in `base`; only the
    // transitional file-gap keys from `backend` can change the merged object.
    const bt = backend.bluetooth || {};
    return JSON.stringify([backend.tempC, backend.brightness, backend.charging,
        backend.recording, backend.privacy, bt.softBlocked === true, bt.hardBlocked === true]);
}

function merge(backend, base, compose) {
    // Reference fast path first: equal references answer before any stringify;
    // key comparison remains for polls delivering a fresh-but-content-equal object.
    if (cache.merged && cache.backend === backend && sameSections(cache.base, base)) return cache.merged;
    const raw = backendKey(backend, base);
    if (cache.merged && cache.rawCache === raw && sameSections(cache.base, base)) return cache.merged;
    cache = {backend: backend, rawCache: raw, base: base, merged: Object.assign({}, backend, compose(backend, base))};
    return cache.merged;
}

function sameSections(a, b) {
    if (a === b) return true; // both null in fixture modes: the pass-through still caches
    if (!a || !b || Object.keys(a).length !== Object.keys(b).length) return false;
    for (const key in a) if (a[key] !== b[key]) return false;
    return true;
}
