// Role: PrivacyState.qml (privacy layer, fan-in 4).
// Shared component/helper; keep API stable for wide QML reuse.
pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Services.Pipewire
Singleton {
    id: root
    readonly property bool liveNative: !ShellState.backendDemo && !ShellState.settingsApp
    readonly property bool watching: !ShellState.demo && !ShellState.settingsApp
        && (ShellState.preferences.privacyIndicators !== false || ShellState.preferences.dndWhileSharing !== false)
    readonly property var casts: liveNative && watching ? (NiriState.casts || []) : []

    // Bind only PipeWire nodes participating in an active capture link (0 tracked objects at idle).
    readonly property var activeCaptureNodes: {
        if (!liveNative || !watching || !Pipewire.ready) return [];
        const seen = {};
        const nodes = [];
        const groups = Pipewire.linkGroups.values;
        for (let i = 0; i < groups.length; i++) {
            const group = groups[i];
            if (!group || group.state !== PwLinkState.Active) continue;
            const endpoints = [group.source, group.target];
            for (let j = 0; j < endpoints.length; j++) {
                const node = endpoints[j];
                if (!node || seen[node.id]) continue;
                const t = node.type;
                if (t === PwNodeType.AudioInStream || (t & PwNodeType.Video) !== 0 || t === PwNodeType.Untracked) {
                    seen[node.id] = true;
                    nodes.push(node);
                }
            }
        }
        return nodes;
    }

    PwObjectTracker {
        objects: root.activeCaptureNodes
    }

    function pwFlag(value) {
        return value === true || value === "true" || value === "1" || value === 1;
    }

    readonly property var captures: {
        if (!watching) return [];
        if (!liveNative || !Pipewire.ready) return (ShellState.system.privacy || {}).captures || [];
        const nodes = activeCaptureNodes;
        const active = [];
        for (let i = 0; i < nodes.length; i++) {
            const node = nodes[i];
            if (!node || !node.ready) continue;
            const props = node.properties || {};
            const media = String(props["media.class"] || "");
            const name = String(props["application.name"] || props["node.description"] || props["node.name"]
                || node.description || node.name || "Unknown application").slice(0, 160);
            const identity = [props["node.name"] || node.name || "", props["media.name"] || "",
                props["node.description"] || node.description || ""].join(" ").toLowerCase();
            const screen = identity.indexOf("screencast") >= 0 || identity.indexOf("screen-cast") >= 0
                || identity.indexOf("screen capture") >= 0 || identity.indexOf("xdg-desktop-portal") >= 0
                || identity.indexOf("niri") >= 0;
            let kind = "";
            if (media === "Stream/Input/Audio") {
                if (props["node.link-group"] || pwFlag(props["node.passive"]) || pwFlag(props["stream.capture.sink"])) continue;
                if (node.audio && node.audio.muted === true) continue;
                if (identity.indexOf("cava") >= 0 || identity.indexOf(".monitor") >= 0 || identity.indexOf("loopback") >= 0) continue;
                kind = "microphone";
            } else if (media === "Video/Source" || media === "Stream/Input/Video" || media === "Stream/Output/Video") {
                kind = screen ? "screen" : "camera";
            } else {
                continue;
            }
            active.push({kind: kind, name: name, id: node.id});
        }
        return active;
    }

    readonly property bool micActive: captures.some(c => c.kind === "microphone")
    readonly property bool cameraActive: captures.some(c => c.kind === "camera")
    readonly property bool sharing: !!(ShellState.mirror || {}).active
        || casts.some(c => c.is_active)
        || captures.some(c => c.kind === "screen")
        || !!(ShellState.system.recording || {}).owned

    readonly property var indicators: {
        const list = [];
        if (micActive) list.push({icon: "microphone", title: "Microphone in use", active: true, kind: "microphone"});
        if (cameraActive) list.push({icon: "camera", title: "Camera in use", active: true, kind: "camera"});
        if (sharing) list.push({icon: "screen-share", title: "Screen sharing", active: true, kind: "screen"});
        return list;
    }
}
