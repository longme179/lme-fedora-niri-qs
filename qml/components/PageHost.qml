// SPDX-License-Identifier: AGPL-3.0-or-later
// REL: qml/settings/SettingsView.qml, qml/panels/ControlCenter.qml, shell.qml – keys/resolve; qml/services/Heartbeat.qml – build marks.
pragma ComponentBehavior: Bound
import QtQuick
import "../services"
import "../theme"

// Sync default: Quickshell paces async incubation to ~1/3 frame while animating.
Item {
    id: root
    clip: true
    property string key: ""
    property var resolve: null
    property bool animate: true
    property bool crossfade: false
    property bool suppressChildBackdrop: false
    property int crossfadeMs: 135
    property Loader fadingOut: null
    property real crossfadeProgress: 1
    readonly property bool crossfading: fadingOut !== null && crossfadeProgress < 1
    function syncChildBackdrop() {
        for (const k in entries) {
            const p = entries[k];
            if (p && p.item && "suppressVisual" in p.item) p.item.suppressVisual = root.suppressChildBackdrop;
        }
    }
    onSuppressChildBackdropChanged: syncChildBackdrop()
    property bool active: true
    property bool hostPresented: active
    readonly property var item: shown ? shown.item : null
    property Loader shown: null
    property var entries: ({})
    // Qt `property var` element assignment emits no change signal, so bindings watch pageCount.
    property int pageCount: 0
    property real enter: 1
    readonly property bool entering: enterMotion.running
    signal pageLoaded(var item)

    function entry(pageKey, incubate) {
        let page = entries[pageKey];
        if (page) return page;
        const content = pageKey && resolve ? resolve(pageKey) : null;
        if (!content) return null;
        page = pageLoader.createObject(root, {pageKey: pageKey, asynchronous: incubate === true});
        entries[pageKey] = page;
        pageCount++;
        const started = Heartbeat.enabled ? Heartbeat.now() : 0;
        page.sourceComponent = content;
        if (Heartbeat.enabled) Heartbeat.mark("build " + pageKey + (incubate === true ? " start" : " " + (Heartbeat.now() - started).toFixed(1) + "ms"));
        return page;
    }
    property bool asyncPages: false
    property var prewarmQueue: []
    property var prewarmGate: null
    property Loader prewarming: null
    property Loader pending: null
    Timer {
        id: prewarmTimer
        interval: root.asyncPages ? 100 : 350; repeat: true
        running: root.active && root.prewarmQueue.length > 0 && !root.prewarming && !root.pending
        onTriggered: {
            if (!root.active) return;
            if (root.prewarmGate && !root.prewarmGate()) return;
            while (root.prewarmQueue.length) {
                const next = root.prewarmQueue[0];
                root.prewarmQueue = root.prewarmQueue.slice(1);
                if (next === root.key || root.entries[next]) continue;
                if (!root.entry(next, root.asyncPages)) continue;
                const page = root.entries[next];
                root.prewarming = root.asyncPages && page.status === Loader.Loading ? page : null;
                break;
            }
        }
    }
    function prewarm(source, gate) {
        prewarmGate = gate;
        prewarmQueue = source ? source() : [];
    }
    function present(page) {
        unrecede();
        if (shown === page) return;
        const prev = shown;
        const doCrossfade = crossfade && Theme.animations && hostPresented && prev && prev !== page;
        if (doCrossfade) {
            crossfadeMotion.stop();
            prev.frozenWidth = prev.width;
            prev.frozenHeight = prev.height;
            fadingOut = prev;
            crossfadeProgress = 0;
        } else {
            crossfadeMotion.stop();
            fadingOut = null;
            crossfadeProgress = 1;
        }
        const hadFocus = !!shown && shown.activeFocus;
        shown = page;
        syncPresented(shown);
        page.focus = true;
        if (hadFocus) page.forceActiveFocus();
        if (doCrossfade) { enter = 1; crossfadeMotion.restart(); }
        else if (animate && Theme.animations) { enter = 0; enterMotion.restart(); }
        else enter = 1;
    }
    function syncPresented(page) {
        for (const key in entries) {
            const other = entries[key];
            if (other === page) continue;
            if (other.item && "presented" in other.item && other.item.presented) other.item.presented = false;
        }
        if (page && page.item && "presented" in page.item) page.item.presented = root.hostPresented && root.shown === page;
    }
    onHostPresentedChanged: {
        if (!hostPresented) {
            crossfadeMotion.stop(); fadingOut = null; crossfadeProgress = 1;
            drop(pending);
            drop(prewarming);
            unrecede();
        }
        if (shown && shown.item && "presented" in shown.item) shown.item.presented = hostPresented;
    }
    function drop(page) {
        if (!page || page.status !== Loader.Loading) return;
        if (prewarming === page) { prewarming = null; root.prewarmQueue = [page.pageKey].concat(root.prewarmQueue); }
        if (pending === page) pending = null;
        delete entries[page.pageKey];
        pageCount--;
        page.destroy();
    }
    function show() {
        if (shown && shown.pageKey === key) {
            drop(pending);
            unrecede();
            return;
        }
        drop(pending);
        if (asyncPages && !entries[key]) drop(prewarming);
        const page = entry(key, asyncPages && hostPresented && pageCount > 0);
        if (page && page.status === Loader.Ready) present(page);
        else if (asyncPages && page && page.status === Loader.Loading) { pending = page; recede(); }
        else unrecede();
    }
    function recede() {
        if (animate && Theme.animations) { leaving = 0; leaveMotion.restart(); }
        else leaving = 1;
    }
    function unrecede() {
        leaveMotion.stop();
        leaving = 0;
    }
    onKeyChanged: show()
    onActiveFocusChanged: if (activeFocus && shown) shown.forceActiveFocus()
    Component.onCompleted: show()

    Component {
        id: pageLoader
        Loader {
            id: page
            required property string pageKey
            property real frozenWidth: 0
            property real frozenHeight: 0
            y: 0
            width: isFadingOut && frozenWidth > 0 ? frozenWidth : root.width
            height: isFadingOut && frozenHeight > 0 ? frozenHeight : root.height
            asynchronous: false
            // Park off-screen instead of toggling Item.visible (~500ms Qt visibility propagation on large trees).
            readonly property bool isPageHostSlot: true
            readonly property bool isShown: root.shown === page
            readonly property bool isFadingOut: root.fadingOut === page && root.crossfadeProgress < 1
            readonly property bool pageParked: !root.hostPresented || (!isShown && !isFadingOut)
            visible: root.active
            enabled: isShown
            x: isShown || isFadingOut ? 0 : root.width + 8
            z: isShown ? 2 : isFadingOut ? 1 : 0
            opacity: isFadingOut ? Math.max(0, 1 - root.crossfadeProgress / 0.45)
                : (isShown && root.crossfading ? Math.max(0.01, Math.min(1, (root.crossfadeProgress - 0.25) / 0.75)) : 1)
            onStatusChanged: {
                if (status === Loader.Loading) return;
                if (root.prewarming === page) root.prewarming = null;
                if (root.pending === page) { root.pending = null; if (status === Loader.Error) root.unrecede(); }
            }
            onLoaded: {
                root.pageLoaded(item);
                if (item && "suppressVisual" in item) item.suppressVisual = root.suppressChildBackdrop;
                if (pageKey === root.key) root.present(page);
                if (item && "presented" in item) item.presented = root.hostPresented && root.shown === page;
            }
        }
    }

    transform: Translate { y: (1 - root.enter) * 28 }
    property real leaving: 0
    opacity: (.35 + .65 * root.enter) * (1 - .55 * root.leaving)
    MotionAnimation { id: enterMotion; target: root; property: "enter"; to: 1; easing.bezierCurve: Theme.effectsCurve }
    MotionAnimation { id: leaveMotion; target: root; property: "leaving"; to: 1; easing.bezierCurve: Theme.effectsCurve }
    NumberAnimation {
        id: crossfadeMotion
        target: root; property: "crossfadeProgress"; to: 1
        duration: Motion.scaled(root.crossfadeMs)
        easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.effectsCurve
        onFinished: { root.fadingOut = null; root.crossfadeProgress = 1; }
    }
}
