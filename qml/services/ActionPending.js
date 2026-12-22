// Role: ActionPending.js (shared layer, fan-in 1).
// Shared component/helper; keep API stable for wide QML reuse.
.pragma library

function initial() {
    return {serial: 0, local: {}, pending: {}};
}

function sent(state, action) {
    const serial = state.serial + 1;
    if (!Number.isSafeInteger(serial)) throw new Error("Desktop request counter exhausted. Restart the shell.");
    return Object.assign({}, state, {serial, local: Object.assign({}, state.local, {[action]: serial}),
        pending: Object.assign({}, state.pending, {[action]: true})});
}

function settled(state, action, serial) {
    if (!(action in state.local) && !(action in state.pending)) return state;
    if (serial !== undefined && state.local[action] !== undefined && state.local[action] > serial) return state;
    const local = Object.assign({}, state.local), pending = Object.assign({}, state.pending);
    delete local[action]; delete pending[action];
    return Object.assign({}, state, {local, pending});
}
