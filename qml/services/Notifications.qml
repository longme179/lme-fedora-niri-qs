// Role: Notifications.qml (notifications layer) — notification server state, history, DND and toast coordination.
// REL: qml/panels/NotificationToasts.qml, NotificationCenter.qml – presentation; qml/services/LocalOpsState.qml – persistence.
pragma Singleton
pragma ComponentBehavior: Bound

import QtQuick
import Quickshell
import Quickshell.Services.Notifications

// Keep immutable, plain-text snapshots after expiry. Expired history has no
// actionable references to the destroyed native notification object.
Singleton {
    id: root

    property bool started: false
    function start() { started = true; }
    readonly property bool enabled: !ShellState.backendReady || ShellState.featureEnabled("notifications")
        || ShellState.settingsPageAvailable("notifications")
    property var history: []
    property var live: ({})
    property real localSequence: 0
    property int unreadCount: 0
    property real now: Date.now()
    readonly property real dndUntil: ShellState.preferences.dndUntil || 0
    readonly property bool dnd: dndUntil === -1 || dndUntil > now
    readonly property bool sharingDnd: ShellState.preferences.dndWhileSharing !== false && PrivacyState.sharing
    readonly property bool effectiveDnd: dnd || sharingDnd
    // Quiet hours: a recurring daily window that suppresses popups only —
    // notifications still arrive and land in history. Manual DND stays the
    // user's explicit act; this is derived policy (the iNiR pattern, rewritten).
    readonly property bool quietHoursActive: {
        if (ShellState.preferences.notificationQuietHours !== true) return false
        const start = parseHourMinute(ShellState.preferences.notificationQuietStart || "22:00")
        const end = parseHourMinute(ShellState.preferences.notificationQuietEnd || "08:00")
        if (start < 0 || end < 0 || start === end) return false
        const clock = new Date(now)
        const minutes = clock.getHours() * 60 + clock.getMinutes()
        // A window whose end is before its start wraps past midnight.
        return start < end ? (minutes >= start && minutes < end) : (minutes >= start || minutes < end)
    }
    function parseHourMinute(value): int {
        const parts = String(value ?? "").match(/^(\d{1,2}):(\d{2})$/)
        if (!parts) return -1
        const hours = parseInt(parts[1], 10)
        const minutes = parseInt(parts[2], 10)
        if (hours > 23 || minutes > 59) return -1
        return hours * 60 + minutes
    }
    property bool historyLoaded: false
    property int historyRevision: 0
    property int savedRevision: 0
    property int submittedRevision: -1
    property string persistedFingerprint: ""
    property string saveError: ""
    readonly property bool historyDirty: historyRevision > savedRevision
    readonly property bool saving: submittedRevision >= 0
    readonly property var mutedApps: ShellState.preferences.notificationMutedApps || []
    readonly property var blockedApps: ShellState.preferences.notificationBlockedApps || []
    // Ingress rate limit: one global 20/s window; critical urgency always passes.
    // Excess never lands in history, unread or popups (the iNiR pattern, rewritten).
    property double _lastIngressSec: 0
    property int _ingressCountThisSec: 0
    readonly property int maxIngressPerSecond: 20
    function ingressAllowed(urgency): bool {
        const seconds = Date.now() / 1000
        if (seconds - _lastIngressSec >= 1.0) { _lastIngressSec = seconds; _ingressCountThisSec = 0 }
        _ingressCountThisSec += 1
        if (urgency === NotificationUrgency.Critical) return true
        return _ingressCountThisSec <= maxIngressPerSecond
    }
    readonly property var popups: !enabled || ShellState.preferences.notificationPopups === false || effectiveDnd || quietHoursActive ? [] : history.filter(entry => entry.popup && entry.active && !mutedApps.includes(entry.appName)).slice(0, 3)
    readonly property int count: history.length
    function setDnd(minutes) { if (!enabled) return; ShellState.run("setting", {key: "dndUntil", value: minutes < 0 ? -1 : minutes === 0 ? 0 : Math.round(Date.now() + minutes * 60000)}); }
    function muteApp(name, mute) { if (!enabled) return; ShellState.run("setting", {key: "notificationMutedApps", value: mute ? [...new Set([...mutedApps, name])] : mutedApps.filter(n => n !== name)}); }
    function blockApp(name, block) { if (!enabled) return; ShellState.run("setting", {key: "notificationBlockedApps", value: block ? [...new Set([...blockedApps, name])] : blockedApps.filter(n => n !== name)}); }

    function nextBoundaryDelayMs() {
        const current = Date.now();
        let best = Infinity;
        if (dndUntil > current) best = Math.min(best, dndUntil - current + 150);
        if (ShellState.preferences.notificationQuietHours === true) {
            const start = parseHourMinute(ShellState.preferences.notificationQuietStart || "22:00");
            const end = parseHourMinute(ShellState.preferences.notificationQuietEnd || "08:00");
            if (start >= 0 && end >= 0 && start !== end) {
                const clock = new Date(current);
                const msToday = ((clock.getHours() * 60 + clock.getMinutes()) * 60 + clock.getSeconds()) * 1000 + clock.getMilliseconds();
                const targets = [start * 60000, end * 60000];
                for (let i = 0; i < targets.length; i++) {
                    let delta = targets[i] - msToday;
                    if (delta <= 0) delta += 86400000;
                    if (delta + 250 < best) best = delta + 250;
                }
            }
        }
        return Number.isFinite(best) ? Math.max(500, Math.min(900000, Math.ceil(best))) : 0;
    }

    function armBoundaryTimer() {
        const delay = nextBoundaryDelayMs();
        if (delay > 0) {
            boundaryTimer.interval = delay;
            boundaryTimer.restart();
        } else {
            boundaryTimer.stop();
        }
    }

    Timer {
        id: boundaryTimer
        repeat: false
        onTriggered: {
            root.now = Date.now();
            root.armBoundaryTimer();
        }
    }

    onDndUntilChanged: { now = Date.now(); armBoundaryTimer(); }
    readonly property string quietScheduleKey: (ShellState.preferences.notificationQuietHours === true) + "|"
        + (ShellState.preferences.notificationQuietStart || "22:00") + "|"
        + (ShellState.preferences.notificationQuietEnd || "08:00")
    onQuietScheduleKeyChanged: { now = Date.now(); armBoundaryTimer(); }

    function restoreHistory() {
        if (!root.enabled || root.historyLoaded) return;
        if (ShellState.backendDemo) {
            if (!ShellState.backendReady) return;
        } else if (!LocalOpsState.historyLoaded) {
            return;
        }
        root.historyLoaded = true;
        const restored = (ShellState.notificationHistory || []).filter(e => !root.history.some(liveEntry => String(liveEntry.id) === String(e.id))).map(e => Object.assign({}, e, {id: String(e.id).startsWith("saved-") ? e.id : "saved-" + e.timestamp + "-" + e.id, active: false, popup: false, actions: []}));
        if (restored.length) root.history = trimHistory([...root.history, ...restored]);
        persistedFingerprint = persistedProjection();
    }

    Component.onCompleted: {
        restoreHistory();
        armBoundaryTimer();
    }

    Connections {
        target: LocalOpsState
        function onHistoryLoadedChanged() { root.restoreHistory(); }
    }

    Connections {
        target: ShellState
        function onBackendReadyChanged() {
            if (!ShellState.backendReady) {
                if (root.saving) root.saveError = "The backend stopped before notification history could be saved.";
                root.submittedRevision = -1;
            } else {
                root.restoreHistory();
                if (root.enabled && root.historyLoaded && root.historyDirty) persistDelay.restart();
            }
        }
        function onLastResultChanged() {
            const result = ShellState.lastResult;
            if (!root.saving || !result || result.action !== "notificationSave" || result.pending) return;
            const attempted = root.submittedRevision;
            root.submittedRevision = -1;
            if (result.ok) {
                root.savedRevision = attempted;
                root.persistedFingerprint = root.submittedFingerprint;
                root.saveError = "";
            } else root.saveError = result.message || "Notification history could not be saved.";
            if (root.historyRevision > attempted) persistDelay.restart();
        }
        function onSnapshotChanged() {
            root.restoreHistory();
        }
        function onNotificationMarkReadRequested() {
            root.markRead();
        }
        function onLocalNotificationRequested(title, body) {
            root.local(title, body);
        }
    }
    property string submittedFingerprint: ""
    function schedulePersist() {
        if (!enabled || !historyLoaded || ShellState.demo || ShellState.settingsApp) return;
        historyRevision++;
        if (!saving) persistDelay.restart();
    }
    onEnabledChanged: if (!enabled) { persistDelay.stop(); submittedRevision = -1; }
    function savedEntry(entry) {
        return {id: String(entry.id), appName: entry.appName, appIcon: entry.appIcon || "", imagePath: entry.imagePath || "",
            summary: String(entry.summary || "").substring(0, 512), body: String(entry.body || "").substring(0, 4096),
            timestamp: entry.timestamp, urgency: entry.urgency, transient: false};
    }
    function persistedProjection() {
        return JSON.stringify(history.filter(entry => !entry.transient).map(savedEntry));
    }
    function trimHistory(list) {
        if (list.length <= 200) return list;
        const kept = list.slice(0, 200);
        const evicted = list.slice(200);
        let nextLive = null;
        for (let i = 0; i < evicted.length; i++) {
            const id = evicted[i].id;
            const wrapper = (nextLive || live)[id];
            if (!wrapper) continue;
            if (!nextLive) nextLive = Object.assign({}, live);
            delete nextLive[id];
            if (wrapper.notification) wrapper.notification.tracked = false;
            Qt.callLater(() => wrapper.destroy());
        }
        if (nextLive) live = nextLive;
        return kept;
    }
    function saveHistory() {
        if (!enabled || !historyLoaded || !historyDirty || saving || !ShellState.backendReady || ShellState.demo || ShellState.settingsApp) return;
        const entries = history.filter(entry => !entry.transient).map(savedEntry);
        const projection = JSON.stringify(entries);
        if (projection === persistedFingerprint) {
            savedRevision = historyRevision;
            return;
        }
        submittedRevision = historyRevision;
        submittedFingerprint = projection;
        if (!ShellState.run("notificationSave", {entries: entries})) {
            submittedRevision = -1;
        }
    }
    function retrySave() { persistDelay.stop(); saveHistory(); }
    Timer {
        id: persistDelay; interval: 500
        onTriggered: root.saveHistory()
    }

    function screenshotImage(notification) {
        const hints = notification.hints || {};
        if (!((notification.appName || "").toLowerCase() === "niri" && (notification.summary || "").toLowerCase().includes("screenshot")) && hints.category !== "screenshot") return "";
        // niri sends its screenshot URI as app_icon, with no native notification action.
        return [hints["image-path"], hints.image_path, notification.appIcon, notification.image].find(value => typeof value === "string" && (value.startsWith("/") || value.startsWith("file://"))) || "";
    }

    function snapshot(notification, timestamp, popup) {
        return {
            id: notification.id,
            appName: notification.appName || "Application",
            appIcon: notification.appIcon || "",
            imagePath: screenshotImage(notification),
            summary: notification.summary || "Notification",
            body: notification.body || "",
            timestamp: timestamp,
            urgency: notification.urgency,
            actions: notification.actions.map(action => ({ identifier: action.identifier, text: action.text })),
            active: true,
            popup: popup,
            transient: notification.transient
        };
    }

    function receive(notification) {
        // Ingress policies, in order: a blocked sender never enters history,
        // unread or popups; then the global rate window (critical passes).
        if (blockedApps.includes(notification.appName)) return
        if (!ingressAllowed(notification.urgency)) return
        notification.tracked = true;
        const wrapper = watcherComponent.createObject(root, { notification: notification });
        const next = Object.assign({}, live);
        const previousWrapper = next[notification.id];
        next[notification.id] = wrapper;
        live = next;
        if (previousWrapper) Qt.callLater(() => previousWrapper.destroy());
        history = trimHistory([snapshot(notification, Date.now(), !effectiveDnd && !quietHoursActive && !mutedApps.includes(notification.appName) && !notification.lastGeneration && !ShellState.notificationsOpen), ...history.filter(entry => entry.id !== notification.id)]);
        if (!notification.lastGeneration && !ShellState.notificationsOpen) unreadCount++;
        schedulePersist();
    }

    function refresh(notification) {
        const previous = history.find(entry => entry.id === notification.id);
        if (!previous) return;
        history = history.map(entry => entry.id === notification.id ? snapshot(notification, previous.timestamp, previous.popup) : entry);
        schedulePersist();
    }

    function closed(target, reason) {
        const isWatcher = target && typeof target === "object";
        const id = isWatcher ? target.notificationId : target;
        if (isWatcher && live[id] !== target) return;
        const next = Object.assign({}, live);
        const wrapper = next[id];
        delete next[id];
        live = next;
        const beforeCount = history.length;
        history = history.filter(entry => entry.id !== id || (!entry.transient && reason !== NotificationCloseReason.CloseRequested)).map(entry => {
            if (entry.id !== id) return entry;
            return Object.assign({}, entry, { active: false, popup: false, actions: [] });
        });
        if (history.length !== beforeCount) schedulePersist();
        if (wrapper) Qt.callLater(() => wrapper.destroy());
    }

    function hidePopup(id) {
        if (!history.some(entry => entry.id === id && entry.popup)) return;
        history = history.map(entry => entry.id === id ? Object.assign({}, entry, { popup: false }) : entry);
    }

    function dismiss(id) {
        const wrapper = live[id];
        if (wrapper && wrapper.notification) wrapper.notification.dismiss();
        const beforeCount = history.length;
        history = history.filter(entry => entry.id !== id);
        if (history.length === 0) unreadCount = 0;
        if (history.length !== beforeCount) schedulePersist();
    }

    function dismissAll() {
        Object.keys(live).forEach(id => {
            const wrapper = live[id];
            if (wrapper && wrapper.notification) wrapper.notification.dismiss();
        });
        const hadItems = history.length > 0;
        history = [];
        unreadCount = 0;
        if (hadItems) schedulePersist();
    }

    function clearPopups() {
        if (!history.some(entry => entry.popup)) return;
        history = history.map(entry => entry.popup ? Object.assign({}, entry, { popup: false }) : entry);
    }

    function markRead() {
        unreadCount = 0;
        clearPopups();
    }
    function local(summary, body) {
        if (!enabled) return;
        const timestamp = Date.now();
        history = trimHistory([{id: "local-" + timestamp + "-" + (++localSequence), appName: ShellState.shellName, appIcon: "", summary: summary, body: body,
                    timestamp: timestamp, urgency: 1, actions: [], active: true, popup: !effectiveDnd && !quietHoursActive && !ShellState.notificationsOpen,
                    transient: false, local: true}, ...history]);
        if (!ShellState.notificationsOpen) unreadCount++;
        schedulePersist();
    }
    function armLocalExpiryTimer() {
        const now = Date.now();
        let earliest = Infinity;
        for (let i = 0; i < history.length; i++) {
            const entry = history[i];
            if (entry.local && entry.active) {
                const expiresAt = entry.timestamp + 7000;
                if (expiresAt < earliest) earliest = expiresAt;
            }
        }
        if (Number.isFinite(earliest)) {
            localExpiryTimer.interval = Math.max(10, Math.ceil(earliest - now));
            localExpiryTimer.restart();
        } else {
            localExpiryTimer.stop();
        }
    }
    onHistoryChanged: armLocalExpiryTimer()
    Timer {
        id: localExpiryTimer
        repeat: false
        onTriggered: {
            const now = Date.now();
            const expired = entry => entry.local && entry.active && now - entry.timestamp >= 7000;
            if (root.history.some(expired)) root.history = root.history.map(entry => expired(entry)
                ? Object.assign({}, entry, {active: false, popup: false}) : entry);
            root.armLocalExpiryTimer();
        }
    }

    function invokeAction(id, identifier) {
        const wrapper = live[id];
        if (!wrapper || !wrapper.notification) return;
        const action = wrapper.notification.actions.find(candidate => candidate.identifier === identifier);
        if (action) action.invoke();
        hidePopup(id);
    }

    onEffectiveDndChanged: {
        if (effectiveDnd) clearPopups();
    }

    // Entering the quiet window dismisses popups already on screen; the
    // notifications stay in history (popups, not history, is what it quiets).
    onQuietHoursActiveChanged: {
        if (quietHoursActive) clearPopups();
    }

    LazyLoader {
        active: root.started && root.enabled && !ShellState.demo && !ShellState.settingsApp
        component: NotificationServer {
            keepOnReload: true
            persistenceSupported: true
            bodySupported: true
            bodyMarkupSupported: false
            bodyHyperlinksSupported: false
            bodyImagesSupported: false
            actionsSupported: true
            imageSupported: false
            onNotification: notification => root.receive(notification)
        }
    }

    Component {
        id: watcherComponent
        QtObject {
            id: watcher
            required property var notification
            property int notificationId: notification ? notification.id : 0
            Component.onCompleted: resetTimeout()

            function resetTimeout() {
                expiry.stop();
                if (!notification || notification.expireTimeout === 0) return;
                // The freedesktop protocol and Quickshell use milliseconds.
                // Critical notifications with a default timeout stay until dismissed.
                if (notification.expireTimeout < 0 && notification.urgency === NotificationUrgency.Critical) return;
                expiry.interval = notification.expireTimeout < 0 ? 7000 : Math.max(1, notification.expireTimeout);
                expiry.start();
            }

            property Timer expiry: Timer {
                onTriggered: {
                    if (watcher.notification) watcher.notification.expire();
                }
            }

            property Connections changes: Connections {
                target: watcher.notification
                function onClosed(reason) { root.closed(watcher, reason); }
                function onSummaryChanged() { root.refresh(watcher.notification); watcher.resetTimeout(); }
                function onBodyChanged() { root.refresh(watcher.notification); watcher.resetTimeout(); }
                function onAppNameChanged() { root.refresh(watcher.notification); }
                function onAppIconChanged() { root.refresh(watcher.notification); }
                function onActionsChanged() { root.refresh(watcher.notification); }
                function onUrgencyChanged() { root.refresh(watcher.notification); watcher.resetTimeout(); }
                function onExpireTimeoutChanged() { watcher.resetTimeout(); }
            }
        }
    }
}
