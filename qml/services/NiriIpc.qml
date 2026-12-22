pragma Singleton
pragma ComponentBehavior: Bound
import QtQuick
import Quickshell.Io
import "NiriModel.js" as NiriModel

QtObject {
    id: root

    readonly property string socketPath: SessionEnv.niriSocket
    property var queue: []
    property var current: null
    property var client: null

    // Quickshell 0.3.2 stalls or segfaults when reusing one Socket across requests; create one per request.
    property Component requestSocket: Component {
        Socket {
            id: sock
            property var entry: null
            property bool settled: false
            path: root.socketPath
            parser: SplitParser { onRead: line => root.lineRead(sock, line) }
            onError: error => root.failed(sock, "The niri action failed")
            onConnectedChanged: if (connected && sock.entry) {
                sock.write(sock.entry.line);
                sock.flush();
            }
        }
    }

    property Timer watchdog: Timer {
        interval: 3000
        onTriggered: if (root.client) root.failed(root.client, "timed out")
    }

    function act(action, done) {
        request(JSON.stringify({Action: action}) + "\n", (ok, value, error) => done(ok, error));
    }

    function readRows(reply, key) {
        if (Array.isArray(reply)) return reply;
        if (reply && Array.isArray(reply[key])) return reply[key];
        return null;
    }

    function reads(done) {
        request('"Workspaces"\n', (okWorkspaces, workspaces) => {
            request('"Windows"\n', (okWindows, windows) => {
                done(okWorkspaces && okWindows
                    ? NiriModel.fromReads(readRows(workspaces, "Workspaces"), readRows(windows, "Windows"))
                    : {available: false, workspaces: [], windows: []});
            });
        });
    }

    function request(line, done) {
        if (!socketPath) {
            done(false, null, "NIRI_SOCKET is unavailable. Run the shell inside the niri session.");
            return;
        }
        const entry = {line: line, done: done};
        if (current) { queue.push(entry); return; }
        start(entry);
    }

    function start(entry) {
        current = entry;
        const socket = requestSocket.createObject(root, {entry: entry});
        if (!socket) {
            current = null;
            entry.done(false, null, "The niri action failed");
            if (queue.length) start(queue.shift());
            return;
        }
        watchdog.restart();
        client = socket;
        socket.connected = true;
    }

    function lineRead(socket, line) {
        if (socket !== client || !socket.entry || socket.settled) return;
        socket.settled = true;
        if (line.length > 1048576) return finish(socket, false, null, "The niri reply was too large");
        let reply;
        try { reply = JSON.parse(line); }
        catch (error) { return finish(socket, false, null, "Invalid niri reply"); }
        if (!reply || typeof reply !== "object" || Array.isArray(reply)) return finish(socket, false, null, "Invalid niri reply");
        if (!("Ok" in reply))
            return finish(socket, false, null, typeof reply.Err === "string" ? reply.Err : "The niri action failed");
        finish(socket, true, reply.Ok, "");
    }

    function failed(socket, message) {
        if (socket !== client || !socket.entry || socket.settled) return;
        socket.settled = true;
        finish(socket, false, null, message);
    }

    function finish(socket, ok, value, error) {
        const entry = socket.entry;
        socket.entry = null;
        if (socket === client) { current = null; client = null; watchdog.stop(); }
        socket.connected = false;
        socket.destroy(1000);  // Deferred teardown avoids racing Quickshell 0.3.2's socket loop.
        if (entry) entry.done(ok, value, error);
        if (!current && queue.length) start(queue.shift());
    }
}
