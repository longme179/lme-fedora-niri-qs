// SPDX-License-Identifier: AGPL-3.0-or-later
// REL: scripts/file_search.py
pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Io

QtObject {
    id: root

    readonly property bool inert: !SessionEnv.liveSession

    property var section: ({query: "", entries: [], truncated: false})
    property bool opening: false

    readonly property var handledActions: ["fileSearch", "fileOpen"]
    function handles(action) { return handledActions.includes(action); }

    function perform(action, request, done, context) {
        if (inert) return done(false, "File search is unavailable in this mode");
        if (action === "fileSearch") return search(request || {}, done, context);
        if (action === "fileOpen") return open(request || {}, done);
        return done(false, "Unknown file search action");
    }

    function search(request, done, context) {
        const preferences = (context && context.preferences) || {};
        if (!preferences.fileSearchEnabled) return done(false, "File search is disabled");
        const query = request.query;
        if (typeof query !== "string" || query.trim().length < 2 || query.trim().length > 160)
            return done(false, "File search needs 2\u2013160 characters");
        const folders = preferences.fileSearchRoots || [];
        const trimmedQuery = query.trim();
        const encodedFolders = JSON.stringify(folders);
        section = {query: trimmedQuery, entries: [], truncated: false};
        if (!worker.running && !worker.restartPending) {
            worker.query = trimmedQuery;
            worker.folders = encodedFolders;
            worker.running = true;
            return done(true, "File search completed");
        }
        worker.restartPending = true;
        worker.pendingQuery = trimmedQuery;
        worker.pendingFolders = encodedFolders;
        if (worker.running) worker.running = false;
        return done(true, "File search completed");
    }

    function open(request, done) {
        const path = request.path;
        if (typeof path !== "string" || !path)
            return done(false, "Search again before opening this file");
        const found = section.entries.some(entry => entry.path === path);
        if (!found) return done(false, "Search again before opening this file");
        if (opener.running) return done(false, "A file is already opening");
        opening = true;
        opener.command = ["gio", "open", path];
        opener.running = true;
        return done(true, "Opened file");
    }

    // Quickshell has no directory-traversal API; delegate recursive search to scripts/file_search.py.
    property Process worker: Process {
        id: searchWorker
        property string query: ""
        property string folders: "[]"
        property bool restartPending: false
        property string pendingQuery: ""
        property string pendingFolders: "[]"
        command: ["python3", "-u", Quickshell.shellPath("scripts/file_search.py"), "--worker"]
        stdinEnabled: true
        stdout: SplitParser { onRead: line => {
            if (searchWorker.restartPending) return;
            try {
                const value = JSON.parse(line);
                if (value && Array.isArray(value.entries) && value.query === searchWorker.query)
                    root.section = value;
            } catch (error) { console.warn("Invalid file search result"); }
        } }
        stderr: SplitParser { onRead: line => console.warn("[file-search]", line) }
        onStarted: write(JSON.stringify({query: query, folders: JSON.parse(folders)}) + "\n")
        onExited: (code, status) => {
            if (searchWorker.restartPending) {
                Qt.callLater(() => {
                    if (!searchWorker.restartPending) return;
                    searchWorker.restartPending = false;
                    searchWorker.query = searchWorker.pendingQuery;
                    searchWorker.folders = searchWorker.pendingFolders;
                    if (!searchWorker.running) searchWorker.running = true;
                });
                return;
            }
            if (code !== 0) console.warn("[file-search] worker exited", code);
        }
    }

    property Process opener: Process {
        id: fileOpener
        command: []
        stdinEnabled: false
        onExited: (code, status) => { root.opening = false; if (code !== 0) console.warn("[file-open] gio exited", code); }
    }
}
