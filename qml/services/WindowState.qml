// REL: qml/services/NiriIpc.qml
pragma Singleton
import QtQuick

QtObject {
    id: root

    readonly property var handledActions: ["focusWindow", "moveWindow", "nativeOverview", "workspace"]
    function handles(action) { return handledActions.includes(action); }

    function perform(action, request, done, context) {
        try {
            if (action === "focusWindow") return focus(request, done);
            if (action === "nativeOverview") return overview(done);
            if (action === "moveWindow") return move(request, done);
            if (action === "workspace") return workspace(request, done, context);
            done(false, "Unknown window action");
        } catch (error) { done(false, String(error)); }
    }

    function identifier(value) {
        if (typeof value !== "number" || !Number.isInteger(value) || value < 0)
            throw "A non-negative numeric ID is required";
        return String(value);
    }

    function focus(request, done) {
        const id = Number(identifier(request && request.id));
        NiriIpc.act({FocusWindow: {id: id}},
            (ok, error) => done(ok, ok ? "Window focused" : error));
    }

    function overview(done) {
        NiriIpc.act({ToggleOverview: {}},
            (ok, error) => done(ok, ok ? "Native overview toggled" : error));
    }

    function move(request, done) {
        const windowId = Number(identifier(request && request.id));
        const workspaceId = Number(identifier(request && request.workspaceId));
        refresh(niri => {
            if (!niri.windows.some(item => item.id === windowId)
                    || !niri.workspaces.some(item => item.id === workspaceId))
                return done(false, "Window or workspace is no longer available");
            NiriIpc.act({MoveWindowToWorkspace: {window_id: windowId, reference: {Id: workspaceId}, focus: false}},
                (ok, error) => done(ok, ok ? "Window moved to workspace" : error));
        });
    }

    function workspace(request, done, context) {
        const id = identifier(request && request.id);
        const current = context && context.niri ? context.niri : {workspaces: []};
        if (current.workspaces.some(item => String(item.id) === id))
            return activate(id, done);
        refresh(niri => {
            if (niri.workspaces.some(item => String(item.id) === id)) activate(id, done);
            else done(false, "Workspace is no longer available");
        });
    }

    function activate(id, done) {
        NiriIpc.act({FocusWorkspace: {reference: {Id: Number(id)}}},
            (ok, error) => done(ok, ok ? "Workspace focused" : error));
    }

    function refresh(ok) {
        NiriIpc.reads(model => ok(model || {available: false, workspaces: [], windows: []}));
    }
}
