pragma Singleton
import QtQuick
import Quickshell.Io
import "NiriModel.js" as NiriModel

QtObject {
    id: root

    readonly property bool settingsApp: SessionEnv.settingsApp
    readonly property bool demo: SessionEnv.demo
    readonly property string socketPath: SessionEnv.niriSocket
    readonly property bool live: SessionEnv.liveSession && socketPath !== ""

    property var cache: NiriModel.initial()
    property var section: ({available: false, workspaces: [], windows: []})
    property var workspaces: []
    property var casts: []
    property var lastRead: null
    property var published: null
    property int publishedRevision: -1
    property int publishedWorkspacesRevision: -1
    property int publishedCastsRevision: -1
    property bool publishQueued: false
    property bool streamWanted: false
    property bool acknowledged: false
    property bool reseeding: false

    property Socket stream: Socket {
        id: streamSocket
        path: root.socketPath
        connected: false
        parser: SplitParser { onRead: line => root.streamLine(line) }
        onConnectedChanged: {
            if (connected && root.streamWanted) {
                // Niri IPC stays silent until requested; send EventStream once connected.
                streamSocket.write('"EventStream"\n');
                streamSocket.flush();
            } else if (!connected) {
                root.streamDown();
            }
        }
        onError: error => root.streamDown()
    }

    property Timer reseed: Timer {
        interval: 2000; repeat: true
        running: root.live && !root.reseeding && !(root.acknowledged && root.cache.valid && root.cache.streaming)
        onTriggered: root.reseedNow()
    }
    property Timer retry: Timer {
        interval: 5000
        onTriggered: root.startStream()
    }

    Component.onCompleted: if (live) startStream()

    function startStream() {
        if (!live || streamWanted) return;
        acknowledged = false;
        cache = NiriModel.connect(cache);
        publish();
        streamWanted = true;
        stream.connected = true;
    }

    function streamDown() {
        if (!streamWanted) return;
        streamWanted = false;
        stream.connected = false;
        cache = NiriModel.close(cache);
        publish();
        reseedNow();
        retry.restart();
    }

    function streamLine(line) {
        if (!streamWanted) return;
        if (!acknowledged) {
            acknowledged = true;
            let reply = null;
            try { reply = JSON.parse(line); } catch (error) {}
            if (!reply || typeof reply !== "object" || Array.isArray(reply) || !("Ok" in reply)) return streamDown();
            reseedNow();
            return;
        }
        const next = NiriModel.applyLine(cache, line);
        if (next === cache) return;
        cache = next;
        schedulePublish();
    }

    function schedulePublish() {
        if (publishQueued) return;
        publishQueued = true;
        Qt.callLater(flushPublish);
    }

    function flushPublish() {
        publishQueued = false;
        publish();
    }

    function reseedNow() {
        if (reseeding || !live) return;
        reseeding = true;
        NiriIpc.reads(model => {
            reseeding = false;
            lastRead = model;
            if (model.available === true) cache = NiriModel.seed(cache, model);
            publish();
        });
    }

    function publish() {
        if (cache.castsRevision !== publishedCastsRevision) {
            publishedCastsRevision = cache.castsRevision;
            casts = cache.casts || [];
        }
        const fresh = NiriModel.snapshot(cache);
        const chosen = fresh || lastRead || {available: false, workspaces: [], windows: []};
        if (chosen === published) return;
        if (fresh && cache.revision === publishedRevision) return;
        published = chosen;
        publishedRevision = fresh ? cache.revision : -1;
        section = chosen;
        if (fresh) {
            if (cache.workspacesRevision !== publishedWorkspacesRevision) {
                publishedWorkspacesRevision = cache.workspacesRevision;
                workspaces = chosen.workspaces || [];
            }
        } else {
            publishedWorkspacesRevision = -1;
            workspaces = chosen.workspaces || [];
        }
    }
}
