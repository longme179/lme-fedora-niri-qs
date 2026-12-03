// Role: LauncherSearch.js (launcher layer, fan-in 4).
// Shared component/helper; keep API stable for wide QML reuse.
.pragma library
// Rank exact names, prefixes and keywords before subsequences and small typos.
function distance(a, b) {
    if (Math.abs(a.length - b.length) > 2) return 3;
    let previous = [];
    for (let i = 0; i <= b.length; i++) previous.push(i);
    for (let i = 1; i <= a.length; i++) {
        const row = [i];
        for (let j = 1; j <= b.length; j++) row.push(Math.min(row[j - 1] + 1, previous[j] + 1, previous[j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1)));
        previous = row;
    }
    return previous[b.length];
}
function score(term, name, other, words) {
    if (name === term) return 100;
    if (name.startsWith(term)) return 85;
    if (name.includes(term)) return 70;
    if (other.includes(term)) return 55;
    let cursor = 0;
    for (let i = 0; i < name.length && cursor < term.length; i++)
        if (name.charCodeAt(i) === term.charCodeAt(cursor)) cursor++;
    if (cursor === term.length) return 40 - Math.min(20, name.length - term.length);
    if (term.length >= 3 && term.length <= 40) {
        const limit = Math.min(2, Math.floor(term.length / 3));
        const list = words || name.split(/\s+/);
        for (let i = 0; i < list.length; i++)
            if (distance(term, list[i]) <= limit) return 20;
    }
    return -1;
}
function apps(query, apps, usage) {
    usage = usage || {};
    function byUsage(a, b) {
        const x = usage[a.id] || {}, y = usage[b.id] || {};
        const ds = (y.score || 0) - (x.score || 0);
        if (ds !== 0) return ds;
        const dl = (y.last || 0) - (x.last || 0);
        if (dl !== 0) return dl;
        const na = a._nameLower || a.name.toLowerCase(), nb = b._nameLower || b.name.toLowerCase();
        return na < nb ? -1 : na > nb ? 1 : 0;
    }
    const phrase = query.toLowerCase().trim();
    const terms = phrase.split(/\s+/).filter(Boolean).slice(0, 8);
    if (!terms.length) return apps.slice().sort(byUsage);
    const matched = [];
    for (let i = 0; i < apps.length; i++) {
        const app = apps[i];
        const name = app._nameLower !== undefined ? app._nameLower : app.name.toLowerCase();
        const other = app._otherLower !== undefined ? app._otherLower : [app.genericName || "", app.comment || "", ...(app.keywords || [])].join(" ").toLowerCase();
        let total = 0, failed = false;
        for (let t = 0; t < terms.length; t++) {
            const s = score(terms[t], name, other, app._words);
            if (s < 0) { failed = true; break; }
            total += s;
        }
        if (!failed) matched.push({app: app, exact: name === phrase, score: total});
    }
    matched.sort((a, b) => Number(b.exact) - Number(a.exact) || b.score - a.score || byUsage(a.app, b.app));
    return matched.map(item => item.app);
}
