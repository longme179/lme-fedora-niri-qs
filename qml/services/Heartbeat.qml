// SPDX-License-Identifier: AGPL-3.0-or-later
// REL: qml/components/PageHost.qml
pragma Singleton

import QtQuick
import Quickshell

QtObject {
    id: root
    readonly property bool enabled: Quickshell.env("LME_SHELL_WATCHDOG") === "1"
    readonly property int intervalMs: 4
    readonly property int thresholdMs: 30
    readonly property bool hires: typeof performance !== "undefined" && typeof performance.now === "function"
    property int beats: 0
    property int stalls: 0
    property real worstMs: 0
    property var marks: []
    property real last: 0
    signal stalled(real lateMs, real epochMs, string marks)

    function now() { return hires ? performance.now() : Date.now() }
    function mark(name) { if (enabled) marks.push({n: ("" + name).replace(/[;|\s]+/g, "_"), t: now()}) }
    function beat() {
        const t = now();
        if (last > 0) {
            const late = t - last - intervalMs;
            if (late > thresholdMs) {
                stalls++;
                if (late > worstMs) worstMs = late;
                const names = marks.map(m => m.n + "+" + Math.max(0, m.t - last).toFixed(1)).join(";");
                stalled(late, Date.now(), names);
            }
        }
        last = t;
        if (marks.length) marks = [];
        beats++;
    }
    onStalled: (late, epoch, names) => {
        console.warn("@@HEARTBEAT stall late=" + late.toFixed(1) + " at=" + epoch + " beats=" + beats
            + " marks=" + (names || "-"));
    }
    property Timer timer: Timer { interval: root.intervalMs; repeat: true; running: root.enabled; onTriggered: root.beat() }
}
