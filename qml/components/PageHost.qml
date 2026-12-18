// SPDX-License-Identifier: AGPL-3.0-or-later
// Hosts settings/control pages and the overlay panels with one retained Loader per key.
// REL: qml/settings/SettingsView.qml, qml/panels/ControlCenter.qml, shell.qml – keys/resolve; qml/services/Heartbeat.qml – build marks.
pragma ComponentBehavior: Bound
import QtQuick
import "../services"
import "../theme"

// By default a page the user asks for builds synchronously: Quickshell incubates asynchronous
// work for ~1/3 frame per frame while anything animates, several times slower than the raw
// build. asyncPages trades that latency for a surface that never blocks.
// Every built page stays built (hidden pages park past the right edge, and root.active stops
// their visible-bound timers), so a revisit is the next frame. maxPages bounds the retained
// set; the least recently shown page is destroyed first.
Item {
    id: root
    clip: true
    property string key: ""
    // key => Component; a null result leaves the shown page in place.
    property var resolve: null
    property bool animate: true
    // Opt-in fast monotonic opacity crossfade for continuous morph swaps (parks outgoing page on finish).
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
    // false hides the shown page as well (a closed window keeps no page timers alive).
    property bool active: true
    // Decoupled presentation gate: defaults to `active`, or bound separately by overlay hosts
    // (PanelStage, ControlCenter) so parked panels set `presented: false` without toggling
    // Item.visible (which costs ~500-800 ms of visibility propagation on reopen).
    property bool hostPresented: active
    readonly property var item: shown ? shown.item : null
    property Loader shown: null
    property var entries: ({})
    // Number of built pages. `entries` is a var object: element assignment emits no
    // change signal, so bindings cannot watch it (PanelStage's prewarm timer used to
    // bind on `entries["control"] !== undefined` and never re-evaluated -> dead timer).
    property int pageCount: 0
    // Least recently shown first. 0 keeps every page (owner lifted the RAM cap 2026-11-24).
    property int maxPages: 0
    property var order: []
    property real enter: 1
    // True while the shown page slides in (prewarm() gates use it to stay out of the way).
    readonly property bool entering: enterMotion.running
    signal pageLoaded(var item)
    // The item that just became the shown page (CPU plan P2a). Parked pages have no
    // observable "I am presented" state of their own — parking is an x offset, visible
    // stays true for the whole retained tree — so pages doing background work subscribe
    // through this hook and unsubscribe when another page is presented instead.
    signal pagePresented(var item)

    function touch(pageKey) {
        const i = order.indexOf(pageKey);
        if (i >= 0) order.splice(i, 1);
        order.push(pageKey);
    }
    function trim() {
        if (maxPages <= 0) return;
        for (let i = 0; order.length > maxPages && i < order.length;) {
            const victim = order[i];
            const page = entries[victim];
            if (!page || page === shown || page === fadingOut || page === prewarming || page === pending || victim === key) { i++; continue; }
            order.splice(i, 1);
            delete entries[victim];
            pageCount--;
            page.destroy();
        }
    }
    // `incubate` hands the build to Quickshell's incubator instead of running it here.
    function entry(pageKey, incubate) {
        let page = entries[pageKey];
        if (page) { touch(pageKey); return page; }
        const content = pageKey && resolve ? resolve(pageKey) : null;
        if (!content) return null;
        page = pageLoader.createObject(root, {pageKey: pageKey, asynchronous: incubate === true});
        entries[pageKey] = page;
        pageCount++;
        touch(pageKey);
        const started = Heartbeat.enabled ? Heartbeat.now() : 0;
        page.sourceComponent = content;
        // A synchronous build completes inside the assignment above; an incubated one has only started.
        if (Heartbeat.enabled) Heartbeat.mark("build " + pageKey + (incubate === true ? " start" : " " + (Heartbeat.now() - started).toFixed(1) + "ms"));
        trim();
        return page;
    }
    // Start a first visit before the click; it builds synchronously here, so callers
    // stagger calls (see ControlCenter's warm-up timer). With asyncPages on, preload
    // incubates instead (the walk may only START builds, never block a frame for one).
    function preload(keys) {
        for (const pageKey of keys) {
            if (pageKey === key || entries[pageKey]) continue;
            const page = entry(pageKey, root.asyncPages);
            if (root.asyncPages && page && page.status === Loader.Loading) prewarming = page;
        }
    }
    // Background walk over every page this host can resolve, one page at a time.
    // asyncPages off (default): one synchronous build per tick; `gate` (false while the
    // surface is in use) is checked on every tick so a live panel never shares its frame
    // budget with a build.
    // asyncPages on: a page is only STARTED while `gate` reports the surface quiet, because
    // an incubation in flight cannot be paused; the next one waits for it (or for a requested
    // page) to finish. The walk also stops while the host is hidden (root.active false).
    property bool asyncPages: false
    property var prewarmQueue: []
    property var prewarmSource: null // () => array of keys
    property var prewarmGate: null // () => bool, true = quiet enough to build
    property Loader prewarming: null // page of the background walk still incubating
    property Loader pending: null // requested page still incubating
    Timer {
        id: prewarmTimer
        interval: root.asyncPages ? 100 : 350; repeat: true
        running: root.active && root.prewarmQueue.length > 0 && !root.prewarming && !root.pending
        onTriggered: {
            if (!root.active) return; // a hidden window shows nothing new by building
            if (root.prewarmGate && !root.prewarmGate()) return;
            while (root.prewarmQueue.length) {
                const next = root.prewarmQueue[0];
                root.prewarmQueue = root.prewarmQueue.slice(1);
                if (next === root.key || root.entries[next]) continue;
                if (!root.entry(next, root.asyncPages)) continue; // unresolvable keys drop silently
                const page = root.entries[next];
                root.prewarming = root.asyncPages && page.status === Loader.Loading ? page : null;
                break; // one build at a time
            }
        }
    }
    function prewarm(source, gate) {
        prewarmSource = source; prewarmGate = gate;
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
        touch(page.pageKey);
        const hadFocus = !!shown && shown.activeFocus;
        shown = page;
        pagePresented(page.item || null);   // parked pages learn they are no longer it
        syncPresented(shown, null);
        page.focus = true;
        if (hadFocus) page.forceActiveFocus();
        if (doCrossfade) { enter = 1; crossfadeMotion.restart(); }
        else if (animate && Theme.animations) { enter = 0; enterMotion.restart(); }
        else enter = 1;
    }
    // Keeps every built page's `presented` flag truthful (P2b): exactly the shown page
    // of a presented host is presented. Called from present(), onHostPresentedChanged and
    // the page delegate's onLoaded — the only places the truth can change.
    function syncPresented(page, skip) {
        for (const key in entries) {
            const other = entries[key];
            if (other === page) continue;
            if (other.item && "presented" in other.item && other.item.presented) other.item.presented = false;
        }
        if (page && page.item && "presented" in page.item) page.item.presented = root.hostPresented && root.shown === page;
    }
    onHostPresentedChanged: {
        // A closed panel or window keeps no page timers/watchers alive: presented follows
        // hostPresented down, and reopening the same page re-presents it without a switch.
        if (!hostPresented) { crossfadeMotion.stop(); fadingOut = null; crossfadeProgress = 1; }
        if (shown && shown.item && "presented" in shown.item) shown.item.presented = hostPresented;
    }
    // Cancels an incubating page and forgets it; a background page goes back to the queue.
    function drop(page) {
        if (!page || page.status !== Loader.Loading) return;
        if (prewarming === page) { prewarming = null; root.prewarmQueue = [page.pageKey].concat(root.prewarmQueue); }
        if (pending === page) pending = null;
        delete entries[page.pageKey];
        pageCount--;
        const i = order.indexOf(page.pageKey);
        if (i >= 0) order.splice(i, 1);
        page.destroy();
    }
    function show() {
        if (shown && shown.pageKey === key) {
            // Back to the page still shown while another was incubating for this host: the
            // request is dropped like any superseded one and the recede it caused is undone.
            // Neither used to happen; the page finished building for a key nobody asked for
            // any more, nothing presented it, and the shown page stayed receded (45%) until
            // the next click.
            drop(pending);
            unrecede();
            return;
        }
        // A request gets the incubator to itself: a superseded request is dropped and a
        // background build steps aside (back to the front of the queue). The FIRST page is
        // synchronous on purpose: it builds while the host window is still hidden, and the
        // incubator would pace it to a fraction of a frame per frame, showing an empty
        // window for seconds instead.
        drop(pending);
        if (asyncPages && !entries[key]) drop(prewarming);
        const page = entry(key, asyncPages && order.length > 0);
        if (page && page.status === Loader.Ready) present(page);
        else if (asyncPages && page && page.status === Loader.Loading) { pending = page; recede(); }
        else unrecede(); // nothing to show for this key: the shown page stays, at full strength
    }
    function recede() {
        if (animate && Theme.animations) { leaving = 0; leaveMotion.restart(); }
        else leaving = 1;
    }
    // Undoes recede(): the shown page is the one that was asked for. The motion is stopped
    // before the write: a running animation owns the property and writes its end value over
    // this one (a page that built faster than the recede lasts was presented, then receded
    // again and left at 45%).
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
            // Freeze outgoing geometry during morph crossfade so fading text never reflows.
            property real frozenWidth: 0
            property real frozenHeight: 0
            // Explicit geometry, not anchors.fill: anchors override the parking x binding.
            y: 0
            width: isFadingOut && frozenWidth > 0 ? frozenWidth : root.width
            height: isFadingOut && frozenHeight > 0 ? frozenHeight : root.height
            asynchronous: false
            // Park out of view instead of toggling Item.visible: visibility propagation through a
            // large built tree costs ~0.5 s in LME, while an offset change is free.
            readonly property bool isPageHostSlot: true
            readonly property bool isShown: root.shown === page
            readonly property bool isFadingOut: root.fadingOut === page && root.crossfadeProgress < 1
            readonly property bool pageParked: !root.hostPresented || (!isShown && !isFadingOut)
            visible: root.active
            enabled: isShown
            x: isShown || isFadingOut ? 0 : root.width + 8
            z: isShown ? 2 : isFadingOut ? 1 : 0
            // Staggered shared-axis crossfade (outgoing clears first, incoming emerges cleanly with zero text collision).
            opacity: isFadingOut ? Math.max(0, 1 - root.crossfadeProgress / 0.45)
                : (isShown && root.crossfading ? Math.max(0.01, Math.min(1, (root.crossfadeProgress - 0.25) / 0.75)) : 1)
            onStatusChanged: {
                if (status === Loader.Loading) return;
                // The walk resumes / the request settles once an incubated page is ready or has failed.
                if (root.prewarming === page) root.prewarming = null;
                if (root.pending === page) { root.pending = null; if (status === Loader.Error) root.unrecede(); }
            }
            onLoaded: {
                root.pageLoaded(item);
                if (item && "suppressVisual" in item) item.suppressVisual = root.suppressChildBackdrop;
                if (pageKey === root.key) root.present(page);
                // Presentation gate (CPU plan P2b): the page root may declare a bool
                // `presented` (the same opt-in pattern as `embedded` in NotificationCenter).
                // It is true only while this page is the shown page of an ACTIVE host —
                // parking keeps `visible` true (an x offset is free, visibility toggling
                // is not), so `visible` cannot stop a retained page's timers; `presented`
                // can, and it also goes false when the whole window closes.
                if (item && "presented" in item) item.presented = root.hostPresented && root.shown === page;
            }
        }
    }

    transform: Translate { y: (1 - root.enter) * 28 }
    // leaving runs to 1 while a requested page is still incubating, so the outgoing page
    // recedes under the new title instead of sitting there as if the click had missed.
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
