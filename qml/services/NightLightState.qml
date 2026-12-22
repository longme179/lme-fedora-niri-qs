// Role: NightLightState.qml (shared layer) — native Night Light (Q4 night-light/idle
// families; plan §5 Q4).
// REL: qml/services/NightLightModel.js – the wlsunset ownership: the
// signature (wanted, temperature) that restarts the child only on change, the argv
// (-T temperature+1, -t temperature, the fixed 06:00/18:00 so manual mode never leaves a
// midnight gap), the exit/stderr error surfaces and the section shape. The sync is driven
// by the shell's snapshot hook (ShellState.accept) at the backend's 2 s poll cadence with
// the resolved weather place; the retry path maps to
// the nightLightRefresh action (signature invalidation + resync).
// INVARIANT: the section keeps {enabled, active, running, available, temperature, mode,
// start, end, error}; an exited child is never respawned until the signature changes
// (the backend's own rule — retryNightLight is the explicit escape hatch). GOTCHA:
// quickshell 0.3.2 has no which() — availability comes from the idle_control.py probe
// helper, settled asynchronously before the first spawn decision (the enable holds one
// sync round at most); GOTCHA: the child goes through the same helper's client path so
// PDEATHSIG tracks the shell (crash-orphan safety), exactly like the backend's spawn.
pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Io
import "NightLightModel.js" as NightLightModel

QtObject {
    id: root

    readonly property string helper: Quickshell.shellPath("scripts/idle_control.py")
    readonly property bool settingsApp: SessionEnv.settingsApp
    readonly property bool inert: SessionEnv.demo

    property var section: ({enabled: false, active: false, running: false, available: true,
                            temperature: 0, mode: "manual", start: "", end: "", error: ""})
    property string signature: ""
    property string error: ""
    property string tail: ""           // the last 2048 characters of the child's stderr
    property bool processActive: false
    property bool stopping: false
    property bool pendingRestart: false
    property bool probeSettled: false
    property bool probeAvailable: true

    property var lastPreferences: ({})
    property var lastPlace: null

    property CommandRunner tools: CommandRunner { id: runner }

    property Process client: Process {
        id: wlsunset
        command: []
        stdinEnabled: false
        stderr: SplitParser { onRead: line => root.childStderr(line) }
        onExited: code => root.childExited()
        onRunningChanged: if (!running && !root.stopping && root.processActive)
            root.childExited()
    }

    Component.onCompleted: if (!settingsApp && !inert) probe()

    readonly property var handledActions: ["nightLightRefresh"]
    function handles(action) { return handledActions.includes(action); }

    function perform(action, request, done, context) {
        if (request && "retry" in request && typeof request.retry !== "boolean")
            return done(false, "Night Light retry must be boolean");
        if (settingsApp) {
            const wantRetry = !!(request && request.retry === true);
            const fetchStatus = () => {
                runner.callShellIpc("nightLightStatus", [], (_ok, parsed, _text, err) => {
                    if (parsed && typeof parsed === "object" && !Array.isArray(parsed)) {
                        root.section = parsed;
                        return done(true, wantRetry ? "Night Light retried" : "Night Light refreshed");
                    }
                    root.section = Object.assign({}, root.section, {
                        active: false,
                        running: false,
                        available: false,
                        error: err || "Shell Night Light status is unavailable"
                    });
                    return wantRetry
                        ? done(false, err || "Failed to reach running shell for Night Light")
                        : done(true, "");
                });
            };
            if (wantRetry) {
                runner.callShellIpc("retryNightLight", [], (ok, _parsed, _text, err) => {
                    if (!ok) {
                        root.section = Object.assign({}, root.section, {
                            active: false,
                            running: false,
                            available: false,
                            error: err || "Failed to reach running shell for Night Light"
                        });
                        return done(false, err || "Failed to reach running shell for Night Light");
                    }
                    fetchStatus();
                });
                return;
            }
            fetchStatus();
            return;
        }
        if (inert) return done(false, "Night Light is unavailable in this mode");
        // Invalidate so the next sync restarts the child,
        // then resync immediately (the backend waited for its 2 s poll).
        signature = "";
        sync(context && context.preferences ? context.preferences : lastPreferences, lastPlace);
        done(true, "Night Light refreshed");
    }

    property Timer scheduleTimer: Timer {
        interval: 60000; repeat: true
        running: !root.inert && !root.settingsApp && root.lastPreferences.nightLightEnabled === true && root.lastPreferences.nightLightMode !== "manual"
        onTriggered: root.sync(root.lastPreferences, root.lastPlace)
    }

    // The snapshot hook's entry point: NightLightState.sync(preferences, place).
    function sync(preferences, place) {
        if (inert || settingsApp) return;
        lastPreferences = preferences || {};
        lastPlace = place || null;
        let active = false, start = "", end = "", scheduleError = "";
        if (lastPreferences.nightLightEnabled === true) {
            try {
                const result = NightLightModel.desiredState(lastPreferences, place || null, new Date());
                active = result[0]; start = result[1]; end = result[2];
            } catch (schedule) {
                scheduleError = String(schedule);
            }
        }
        const rawTemp = Number(lastPreferences.nightLightTemperature);
        const temperature = Number.isFinite(rawTemp) && rawTemp > 0 ? Math.round(rawTemp) : 4500;
        const signature = active + "\u0000" + temperature;
        if (signature !== root.signature && !(active && !probeSettled)) {
            // If wlsunset is currently running, stop it first and respawn in childExited()
            // so the old process's async onExited can never clear the new command.
            if (active && probeAvailable && wlsunset.running) {
                pendingRestart = true;
                close();
                publish(scheduleError, start, end);
                return;
            }
            // The enable decision holds one sync round while the probe settles; the
            // signature only commits once the spawn decision is final.
            pendingRestart = false;
            close();
            root.signature = signature;
            error = "";
            if (active) {
                if (!probeAvailable) {
                    error = "Install wlsunset, then restart the shell to enable Night Light.";
                } else {
                    wlsunset.command = ["python3", helper, "--parent", String(Quickshell.processId), "client",
                                         "wlsunset", "-T", String(temperature + 1), "-t", String(temperature),
                                         "-S", "06:00", "-s", "18:00"];
                    processActive = true;
                    stopping = false;
                    wlsunset.running = true;
                }
            }
        }
        publish(scheduleError, start, end);
    }

    // The availability probe through the session helper — cached, like the backend's
    // runner which re-checked only a missing command.
    function probe() {
        if (inert || settingsApp) return;
        runner.dispatch("python3", ["python3", helper, "probe", "wlsunset"], 3000, 8388608, (ok, text, error) => {
            probeSettled = true;
            probeAvailable = ok && String(text || "").trim() === "";
            sync(lastPreferences, lastPlace);
        });
    }

    function childStderr(line) {
        tail = (tail + line + "\n").slice(-2048);
        if (/fail|not supported|not available|no gamma/i.test(line)) {
            error = "Gamma control failed. Check compositor/driver support and stop any other gamma controller. "
                + tail.slice(-240).trim();
            publish("", section.start, section.end);
        }
    }

    function childExited() {
        const shouldRestart = pendingRestart;
        pendingRestart = false;
        if (processActive) {
            processActive = false;
            if (!stopping)
                error = "wlsunset stopped. Gamma control may be unavailable or owned by another app.";
        }
        stopping = false;
        if (shouldRestart) {
            sync(lastPreferences, lastPlace);
            return;
        }
        publish("", section.start, section.end);
    }

    function close() {
        processActive = false;
        if (wlsunset.running) { stopping = true; wlsunset.running = false; }
        tail = "";
    }

    function publish(scheduleError, start, end) {
        const running = processActive;
        const rawTemp = Number(lastPreferences.nightLightTemperature);
        const safeTemp = Number.isFinite(rawTemp) && rawTemp > 0 ? Math.round(rawTemp) : 4500;
        const next = {enabled: lastPreferences.nightLightEnabled === true,
                   active: running && !error, running: running,
                   available: probeSettled ? probeAvailable : true,
                   temperature: safeTemp,
                   mode: lastPreferences.nightLightMode || "manual", start: start, end: end,
                   error: scheduleError || error};
        if (section && section.enabled === next.enabled && section.active === next.active
                && section.running === next.running && section.available === next.available
                && section.temperature === next.temperature && section.mode === next.mode
                && section.start === next.start && section.end === next.end && section.error === next.error)
            return;
        section = next;
    }
}
