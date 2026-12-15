// Role: LauncherState.qml (launcher layer, fan-in 3) — native app list, launch history store, app launch (plan Q2).
// REL: Quickshell.DesktopEntries – applications/byId/execute(); Quickshell.Io.FileView – launcher.json store.
// INVARIANT: the apps list and usage scores mirror the backend's apps/launcherUsage sections
// (scripts/launcher_history.py; tests/test_native_files.py
// freezes the shapes and decay). Known fidelity edges (A/B window catches both): quickshell exposes no
// OnlyShowIn/NotShowIn/TryExec, so the native list can be a small superset of the backend's; Exec field
// codes are stripped rather than expanded; ids keep the backend's ".desktop" suffix for history continuity.
pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Io
import "NativeCache.js" as NativeCache

QtObject {
    id: root

    // Env-derived context, mirroring NativeState's flags (reading env here avoids a
    // ShellState -> LauncherState -> ShellState singleton creation cycle).
    readonly property bool settingsApp: Quickshell.env("LME_SHELL_SETTINGS") === "1"
    readonly property bool backendDemo: Quickshell.env("LME_SHELL_DEMO") === "1" || Quickshell.env("LME_SHELL_PREVIEW") === "1"
        || Quickshell.env("LME_SHELL_BACKEND_DEMO") === "1"
    readonly property bool nativeMode: !settingsApp && !backendDemo  // 'native' is a reserved QML keyword

    // scripts/launcher_history.py constants (launch-score decay adapted from Serpantinum; THIRD_PARTY.md).
    readonly property real halfLifeDays: 7
    readonly property real launchSecondsPerEvent: 90
    readonly property int retentionDays: 60
    readonly property int maxApps: 256

    property var store: ({})   // validated {app: {last, days}} from the history file
    property string error: ""  // mirrors the backend launcherHistoryError surface
    property var recordQueue: [] // launches awaiting the next fresh read (read-modify-write, like the flock'd Python)
    property bool writingSelf: false
    property double lastSelfWriteMs: 0

    readonly property string storePath: (Quickshell.env("XDG_STATE_HOME") || Quickshell.env("HOME") + "/.local/state") + "/lme-shell/launcher.json"

    // The native app list; null in every fixture mode so DesktopEntries is never even
    // referenced there (no desktop scan in demo/tests/Settings).
    readonly property var apps: {
        if (!nativeMode) return null;
        return mapApplications(DesktopEntries.applications.values);
    }

    // Port of Applications.scan's output shape and ordering (name casefold, then id).
    function mapApplications(values) {
        const apps = [];
        for (let index = 0; index < values.length; index++) {
            const entry = values[index];
            if (!entry.name || !entry.command || !entry.command.length) continue; // backend drops nameless/no-exec entries
            const id = entry.id + ".desktop";
            const genericName = entry.genericName || "";
            const comment = entry.comment || "";
            const keywords = Array.from(entry.keywords || []);
            const nameLower = entry.name.toLowerCase();
            const otherLower = [genericName, comment, id, keywords.join(" ")].join(" ").toLowerCase();
            apps.push({id: id, name: entry.name, icon: entry.icon || "",
                       terminal: entry.runInTerminal === true, genericName: genericName,
                       comment: comment, keywords: keywords,
                       _nameLower: nameLower, _otherLower: otherLower,
                       _words: nameLower.split(/[^a-z0-9]+/).filter(Boolean)});
        }
        apps.sort((a, b) => (a._nameLower < b._nameLower ? -1 : a._nameLower > b._nameLower ? 1 : (a.id < b.id ? -1 : a.id > b.id ? 1 : 0)));
        return apps;
    }

    // Port of launcher_history.py::snapshot — decayed scores over the validated store, cached per (store, UTC day).
    function usage(rankingEnabled) {
        if (!nativeMode || rankingEnabled === false) return {};
        const now = Date.now() / 1000;
        const today = utcDay(now);
        return NativeCache.cachedUsage(store, today, rankingEnabled !== false, () => {
            const scores = {};
            for (const app in store) {
                const item = store[app];
                let weight = 0;
                for (const day in item.days) {
                    const age = Math.max(0, Math.round((today - daySeconds(day)) / 86400));
                    weight += item.days[day] * Math.pow(0.5, age / halfLifeDays);
                }
                scores[app] = {score: weight * launchSecondsPerEvent, last: Math.min(now, item.last)};
            }
            return scores;
        });
    }

    // Port of launcher_history.py::record — bounded, validated, atomic store update.
    // The write waits for a fresh read (the Python side held an flock around read+write).
    function record(app) {
        if (!nativeMode || !validAppId(app)) return;
        recordQueue.push(app);
        storeView.reload();
    }

    function clear() {
        if (!nativeMode) return;
        recordQueue = [];
        store = {};
        writingSelf = true;
        lastSelfWriteMs = Date.now();
        storeView.setText('{"schema":1,"apps":{}}');
    }

    property string terminal: "kitty"
    property bool launcherRanking: true
    property string vpnSplitMode: "off"
    property var vpnSplitApps: []
    property var vpnAppRoutes: ({})
    signal launchRequested(string id)
    signal launchError(string message)

    function resolveVpnSlice(appId) {
        const mode = String(vpnSplitMode || "off");
        if (mode === "off") return "";
        if (mode === "bypass") {
            return Array.isArray(vpnSplitApps) && vpnSplitApps.includes(appId) ? "app-lme_vpn_bypass.slice" : "";
        }
        if (mode === "inclusive" || mode === "vpn-only") {
            const routes = vpnAppRoutes && typeof vpnAppRoutes === "object" ? vpnAppRoutes : {};
            const entry = routes[appId];
            if (entry && entry.enabled) {
                let key = String(entry.country || "default").trim().toLowerCase().replace(/^country:/, "").replace(/[^a-z0-9_]/g, "");
                if (!key || !/^[a-z0-9]/.test(key)) key = "default";
                return "app-lme_vpn_c_" + key.slice(0, 16) + ".slice";
            }
            if (entry && entry.enabled === false) return "";
            if (Array.isArray(vpnSplitApps) && vpnSplitApps.includes(appId)) return "app-lme_vpn_c_default.slice";
        }
        return "";
    }

    function launchEntryFallback(entry) {
        if (entry.runInTerminal === true) {
            // Wrap with the configured terminal plus the entry command.
            terminalProcess.command = [terminal || "kitty", "-e"].concat(Array.from(entry.command));
            terminalProcess.startDetached();
        } else {
            entry.execute(); // Quickshell execDetached: survives the shell (no SIGKILL-on-destroy trap)
        }
    }

    // Native launch: fixture modes keep the backend round-trip (demo preview, pending UX);
    // real sessions resolve the entry by id and detach it from the shell process.
    function launch(id) {
        if (!nativeMode) { launchRequested(id); return; }
        const entry = DesktopEntries.byId(String(id || "").replace(/\.desktop$/, ""));
        if (!entry || !entry.name) {
            launchError("Application is no longer available; refresh the launcher");
            return;
        }
        const sliceName = resolveVpnSlice(id);
        if (sliceName && entry.command && entry.command.length) {
            const cmd = entry.runInTerminal === true
                ? [terminal || "kitty", "-e"].concat(Array.from(entry.command))
                : Array.from(entry.command);
            vpnSliceProcess.command = [
                "sh", "-c",
                "if command -v systemd-run >/dev/null 2>&1; then exec systemd-run --user --scope --slice=\"$1\" -- \"${@:2}\"; else shift; exec \"$@\"; fi",
                "_", sliceName
            ].concat(cmd);
            vpnSliceProcess.startDetached();
        } else {
            launchEntryFallback(entry);
        }
        if (launcherRanking) record(id);
    }

    property Process terminalProcess: Process { command: [] }
    property Process vpnSliceProcess: Process { command: [] }

    property FileView storeView: FileView {
        path: root.nativeMode ? root.storePath : ""
        atomicWrites: true; blockWrites: true; watchChanges: true; printErrors: false
        onFileChanged: {
            if (root.writingSelf || (Date.now() - root.lastSelfWriteMs) < 750) return;
            reload();
        }
        onLoaded: {
            root.error = "";
            const next = root.parseStore(text());
            root.store = next;
            if (root.recordQueue.length) root.applyRecords(next, root.recordQueue);
        }
        onLoadFailed: error => {
            if (error === FileViewError.FileNotFound) { // first launch on a machine
                root.store = {};
                if (root.recordQueue.length) root.applyRecords({}, root.recordQueue);
            } else if (root.nativeMode) root.error = "Usage history could not be read: " + FileViewError.toString(error);
        }
        onSaved: { root.writingSelf = false; root.lastSelfWriteMs = Date.now(); }
        onSaveFailed: error => { root.writingSelf = false; root.lastSelfWriteMs = 0; root.error = "Usage history could not be saved: " + FileViewError.toString(error); }
    }

    // Object.fromEntries is ES2019 — quickshell 0.3.2's V4 engine lacks it (real-machine Q2 verify, round 2).
    function fromPairs(pairs) {
        const out = {};
        for (let i = 0; i < pairs.length; i++) out[pairs[i][0]] = pairs[i][1];
        return out;
    }

    // Port of launcher_history.py::read — every bound and cap the Python side enforces.
    function parseStore(text) {
        let raw;
        try { raw = JSON.parse(text); } catch (error) { return {}; }
        if (!raw || raw.schema !== 1 || typeof raw !== "object" || !raw.apps || typeof raw.apps !== "object") return {};
        const today = utcDay(Date.now() / 1000);
        const result = {};
        let count = 0;
        for (const app in raw.apps) {
            if (count >= maxApps * 2) break;
            count++;
            const item = raw.apps[app];
            if (!validAppId(app) || !item || typeof item !== "object") continue;
            const last = item.last, days = item.days;
            if (typeof last !== "number" || !(last >= 0) || last > 253402300799 || !days || typeof days !== "object") continue;
            const valid = {};
            for (const day in days) {
                const dayCount = days[day];
                if (!/^\d{4}-\d{2}-\d{2}$/.test(day) || !Number.isInteger(dayCount) || dayCount < 1 || dayCount > 1000000) continue;
                const age = Math.round((today - daySeconds(day)) / 86400);
                if (age < retentionDays) valid[day] = dayCount; // python keeps future-stamped days too (age < 60); NaN fails the test
            }
            const keys = Object.keys(valid).sort().reverse().slice(0, retentionDays);
            if (keys.length) result[app] = {last: last, days: fromPairs(keys.map(key => [key, valid[key]]))};
        }
        const ordered = Object.keys(result).sort((a, b) => result[b].last - result[a].last).slice(0, maxApps);
        return fromPairs(ordered.map(app => [app, result[app]]));
    }

    // Port of launcher_history.py::record's mutation — read-fresh, stamp every queued launch, re-cap, write.
    function applyRecords(current, queue) {
        const now = Date.now() / 1000;
        const today = dayKey(now);
        const apps = Object.assign({}, current);
        for (const app of queue) {
            const item = apps[app] || {last: now, days: {}};
            const days = Object.assign({}, item.days);
            days[today] = Math.min(1000000, (days[today] || 0) + 1);
            apps[app] = {last: now, days: days};
        }
        recordQueue = [];
        const ordered = Object.keys(apps).sort((a, b) => apps[b].last - apps[a].last).slice(0, maxApps);
        const capped = fromPairs(ordered.map(app => [app, apps[app]]));
        store = capped;
        writingSelf = true;
        lastSelfWriteMs = Date.now();
        storeView.setText(JSON.stringify({schema: 1, apps: capped}));
    }

    function validAppId(app) {
        return typeof app === "string" && app.length >= 1 && app.length <= 512
            && !Array.from(app).some(character => character.charCodeAt(0) < 32
                || (character.charCodeAt(0) >= 0xd800 && character.charCodeAt(0) <= 0xdfff));
    }

    function utcDay(seconds) {
        return Math.floor(seconds / 86400) * 86400;
    }

    function daySeconds(day) {
        return Date.parse(day + "T00:00:00Z") / 1000;  // NaN for invalid keys (python's fromisoformat ValueError)
    }

    function dayKey(seconds) {
        return new Date(seconds * 1000).toISOString().slice(0, 10);
    }
}
