// REL: qml/services/KeybindsState.qml, qml/services/KeybindsKdl.js
.pragma library
.import "KeybindsKdl.js" as KeybindsKdl

function start(rootPath, home) {
    const root = normalize(expandHome(String(rootPath || ""), home || ""));
    return {root: root, home: home || "", pending: root, stack: [], visited: [],
        bindings: [], errors: [], total: 0};
}

function nextRead(state) {
    while (true) {
        if (state.pending !== null) return state.pending;
        const frame = state.stack.length ? state.stack[state.stack.length - 1] : null;
        if (!frame) return null;
        if (frame.index >= frame.nodes.length) { state.stack.pop(); continue; }
        const node = frame.nodes[frame.index++];
        if (node.disabled) continue;
        if (node.name === "include" && node.args.length) {
            const raw = node.args[0];
            const expanded = expandHome(raw, state.home);
            const path = normalize(expanded.charAt(0) === "/" ? expanded : dirname(frame.path) + "/" + expanded);
            if (state.visited.indexOf(path) >= 0) continue;
            if (state.stack.length > 12 || state.visited.length >= 32) {
                state.errors.push("Include limit reached (32 files / 12 levels).");
                continue;
            }
            state.pending = path;
            return path;
        }
        if (node.name === "binds") collectBinds(state, node, frame.path);
    }
}

function ingest(state, text) {
    const path = state.pending;
    state.pending = null;
    state.visited.push(path);
    if (text.length > 512 * 1024) { state.errors.push(basename(path) + ": Config exceeds 512 KiB"); return state; }
    state.total += text.length;
    if (state.total > 2 * 1024 * 1024) { state.errors.push(basename(path) + ": Included configs exceed 2 MiB"); return state; }
    let nodes;
    try { nodes = KeybindsKdl.nodes(text); }
    catch (error) { state.errors.push(basename(path) + ": " + error); return state; }
    state.stack.push({path: path, nodes: nodes, index: 0});
    return state;
}

function ingestError(state, reason) {
    const path = state.pending;
    state.pending = null;
    if (state.stack.length === 0 && path === state.root) {
        state.visited.push(path);
        state.errors.push("Niri config not found. Set its path below if you use --config.");
        return state;
    }
    state.visited.push(path);
    state.errors.push(basename(path) + ": File could not be read");
    return state;
}

function finish(state) {
    return {path: state.root, bindings: state.bindings, errors: state.errors};
}

function collectBinds(state, node, path) {
    for (const bind of node.children) {
        if (bind.disabled) continue;
        const actions = bind.children.filter(child => !child.disabled);
        const command = actions.map(actionNode => {
            let text = actionNode.name;
            if (actionNode.args.length) text += " " + actionNode.args.join(" ");
            for (const key of Object.keys(actionNode.props)) text += " " + key + "=" + actionNode.props[key];
            return text;
        }).join("; ");
        const title = bind.props["hotkey-overlay-title"] || command || "No action";
        state.bindings.push({key: bind.name, title: title, action: command, source: path, line: bind.line});
    }
}

function expandHome(path, home) {
    if (!home) return path;
    if (path === "~") return home;
    if (path.slice(0, 2) === "~/") return home + path.slice(1);
    return path;
}

function normalize(path) {
    const absolute = path.charAt(0) === "/";
    const out = [];
    for (const part of path.split("/")) {
        if (part === "" || part === ".") continue;
        if (part === "..") {
            if (out.length && out[out.length - 1] !== "..") { out.pop(); continue; }
            if (!absolute) out.push("..");
            continue;
        }
        out.push(part);
    }
    return (absolute ? "/" : "") + out.join("/");
}

function basename(path) {
    const cut = path.lastIndexOf("/");
    return cut < 0 ? path : path.slice(cut + 1);
}

function dirname(path) {
    const cut = path.lastIndexOf("/");
    if (cut < 0) return "";
    if (cut === 0) return "/";
    return path.slice(0, cut);
}
