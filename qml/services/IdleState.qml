// Role: IdleState.qml (shared layer) — native idle profiles (Q4 night-light/idle
// families; plan §5 Q4) with the Phase 2 native-lock rewiring.
// REL: scripts/idle_control.py::IdleControl.sync and idle_command – the swayidle
// ownership this ports: the AC/battery profile selection, the signature that restarts
// the child only on change, the availability gate over the profile's required tools,
// the exact swayidle argv (shlex-joined command strings — swayidle runs them through
// sh -c) and the close-time power-on-monitors restore. Also handles
// idleRefresh/idleInhibit messages. The lock/prepare-sleep/resume/client helpers stay
// in idle_control.py (flock + ready-fd + PDEATHSIG + lock-IPC polling are outside
// quickshell 0.3.2's API surface — the same infra-helper pattern as the pkexec charge
// helper). qml/services/LockState.qml – the `lock` IPC target the helper drives
// (before-sleep prepareSleep handshake, after-resume focus).
// INVARIANT: the section keeps {enabled, running, paused, source, profile, available,
// error}; a child that exits on its own is reported and not respawned, while a signature
// change during a run sets restartPending and the exit handler starts the new argv.
// GOTCHA: the availability probe runs through the helper asynchronously — an enable
// holds one sync round while it settles; its callback re-enters sync, so the install
// message stays exact. GOTCHA: the backend surfaces any swayidle stderr as the section
// error (its own behavior) — ported as-is.
pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Io

QtObject {
    id: root

    readonly property string helper: Quickshell.shellPath("scripts/idle_control.py")
    readonly property bool settingsApp: Quickshell.env("LME_SHELL_SETTINGS") === "1"
    readonly property bool inert: Quickshell.env("LME_SHELL_DEMO") === "1"
        || Quickshell.env("LME_SHELL_PREVIEW") === "1"
        || Quickshell.env("LME_SHELL_BACKEND_DEMO") === "1"

    property var section: ({enabled: false, running: false, paused: false, source: "ac",
                            profile: {}, available: true, error: ""})
    property string signature: ""
    property string error: ""
    property string tail: ""           // the last 400 characters of the child's stderr
    property bool paused: false
    property bool stopping: false
    property bool restartPending: false
    property bool probeSettled: false
    property var probeMissing: []
    property string probedNames: ""
    property var lastPreferences: ({})
    property bool lastAcOnline: true

    property CommandRunner tools: CommandRunner { id: runner }

    property Process client: Process {
        id: swayidle
        command: []
        stdinEnabled: false
        stderr: SplitParser { onRead: line => root.childStderr(line) }
        onExited: code => root.childExited()
        onRunningChanged: if (!running && !root.stopping && swayidle.command.length)
            root.childExited()
    }

    readonly property var handledActions: ["idleRefresh", "idleInhibit"]
    function handles(action) { return handledActions.includes(action); }
    function canRoute(action, payload, context) { return true; }

    function perform(action, request, done, context) {
        try {
            if (settingsApp) {
                if (action === "idleInhibit")
                    return done(false, "Idle inhibit is unavailable in Settings");
                const bin = Quickshell.env("LME_QS_BINARY") || "quickshell";
                const entry = Quickshell.env("LME_SHELL_ENTRY");
                const argv = [bin].concat(entry ? ["-p", entry] : ["-c", "lme-shell"], ["ipc", "call", "shell", "idleStatus"]);
                runner.dispatch(bin, argv, 3000, 1048576, (ok, text, err) => {
                    let parsed = null;
                    if (ok && text) {
                        try {
                            parsed = JSON.parse(String(text).trim());
                            if (typeof parsed === "string") parsed = JSON.parse(parsed);
                        } catch (_) { parsed = null; }
                    }
                    if (parsed && typeof parsed === "object" && !Array.isArray(parsed)) {
                        root.section = parsed;
                        return done(true, "Idle profile refreshed");
                    }
                    root.section = Object.assign({}, root.section, {
                        running: false,
                        available: false,
                        error: err || "Shell idle status is unavailable"
                    });
                    return done(true, "");
                });
                return;
            }
            if (inert) return done(false, "Idle control is unavailable in this mode");
            if (action === "idleInhibit") {
                if (!request || typeof request.value !== "boolean")
                    return done(false, "Idle inhibit must be boolean");
                syncPaused(lastPreferences, lastAcOnline, request.value);
                return done(true, request.value ? "Idle paused" : "Idle resumed");
            }
            const prefs = (context && context.preferences) ? context.preferences : lastPreferences;
            const profile = preferencesProfile(prefs, lastAcOnline);
            if (profile)
                ensureProbe(requiredNames(profile, (prefs || {}).idleLockBeforeSleep === true));
            done(true, "Idle profile refreshed");
        } catch (failure) { done(false, String(failure)); }
    }

    // The snapshot hook's entry point: IdleState.sync(preferences, acOnline).
    function sync(preferences, acOnline) { syncPaused(preferences, acOnline, paused); }

    function syncPaused(preferences, acOnline, pausedValue) {
        if (settingsApp || inert) return;
        paused = pausedValue === true;
        lastPreferences = preferences || {};
        lastAcOnline = acOnline === true;
        const profile = preferencesProfile(lastPreferences, lastAcOnline);
        const lockBeforeSleep = lastPreferences.idleLockBeforeSleep === true;
        if (!profile) return;  // a malformed profile keeps the previous section (the backend's loader validates)
        ensureProbe(requiredNames(profile, lockBeforeSleep));
        const signature = [lastPreferences.idleEnabled === true, paused, lastAcOnline ? "ac" : "battery",
                           profile.display, profile.lock, profile.suspend, lockBeforeSleep].join("\u0000");
        if (signature !== root.signature && !((lastPreferences.idleEnabled === true) && !paused && !probeSettled)) {
            // The first enable holds one sync round while the probe settles; its callback re-enters.
            root.signature = signature;
            error = "";
            if (lastPreferences.idleEnabled !== true || paused) {
                restartPending = false;
                close();
            } else if (probeMissing.length) {
                restartPending = false;
                close();
                error = "Install " + probeMissing.join(", ") + " to enable this idle profile.";
            } else if (swayidle.running || swayidle.command.length || restartPending) {
                // Serialize the restart behind the old child's exit: a childExited from the
                // previous command must never clear the command we just installed.
                restartPending = true;
                close();
            } else {
                startChild(profile, lockBeforeSleep);
            }
        }
        publish(profile);
    }

    function startChild(profile, lockBeforeSleep) {
        swayidle.command = ["python3", helper, "--parent", String(Quickshell.processId), "client"]
            .concat(idleCommand(profile, lockBeforeSleep));
        stopping = false;
        restartPending = false;
        error = "";
        swayidle.running = true;
    }

    function startCurrent() {
        const profile = preferencesProfile(lastPreferences, lastAcOnline);
        if (profile && lastPreferences.idleEnabled === true && !paused && !probeMissing.length)
            startChild(profile, lastPreferences.idleLockBeforeSleep === true);
        publish(profile);
    }

    function preferencesProfile(preferences, acOnline) {
        const profiles = (preferences || {}).idleProfiles;
        if (!profiles || typeof profiles !== "object") return null;
        const profile = profiles[acOnline ? "ac" : "battery"];
        return (profile && typeof profile === "object") ? profile : null;
    }

    function requiredNames(profile, lockBeforeSleep) {
        // The shell's native lock (LockState, the `lock` IPC target) is the primary
        // locker; swaylock is only its fail-closed fallback inside idle_control.py.
        const required = ["swayidle", "niri"];
        if (!profile || typeof profile !== "object") return required;
        if (profile.suspend) required.push("systemctl");
        return required;
    }

    // scripts/idle_control.py::idle_command — the swayidle argv. The timeout commands are
    // single shlex-joined strings (swayidle runs them through sh -c); shlex.quote's rule
    // (safe unless a character falls outside the portable set) is reproduced exactly.
    function shellQuote(words) {
        const safe = /^[A-Za-z0-9@%+=:,./_-]+$/;
        return words.map(word => safe.test(word) ? word : "'" + String(word).replace(/'/g, "'\\''") + "'").join(" ");
    }

    // iNiR Idle.qml: with suspend and lock-before-sleep on, the lock must engage before
    // the suspend timer fires — pull it 5 seconds earlier when the raw lock timeout is
    // disabled or would fire later than the suspend timeout.
    function effectiveLockSeconds(profile, lockBeforeSleep) {
        if (!profile.lock && !lockBeforeSleep) return 0;
        if (!profile.suspend || !lockBeforeSleep) return profile.lock * 60;
        const floor = Math.max(1, profile.suspend * 60 - 5);
        return (!profile.lock || profile.lock * 60 > floor) ? floor : profile.lock * 60;
    }

    function idleCommand(profile, lockBeforeSleep) {
        const argv = ["swayidle", "-w"];
        const lockSeconds = effectiveLockSeconds(profile, lockBeforeSleep);
        if (lockSeconds)
            argv.push("timeout", String(lockSeconds), shellQuote(["python3", helper, "lock"]));
        if (profile.display) {
            argv.push("timeout", String(profile.display * 60),
                      shellQuote(["niri", "msg", "action", "power-off-monitors"]),
                      "resume",
                      shellQuote(["niri", "msg", "action", "power-on-monitors"]));
        }
        if (profile.suspend)
            argv.push("timeout", String(profile.suspend * 60), shellQuote(["python3", helper, "sleep"]));
        if (lockBeforeSleep)
            argv.push("before-sleep", shellQuote(["python3", helper, "prepare-sleep"]));
        argv.push("after-resume", shellQuote(["python3", helper, "resume"]));
        return argv;
    }

    // The availability probe through the session helper; re-run when the profile's
    // required set changes (the backend re-checked each sync, caching only misses).
    function ensureProbe(names) {
        const key = names.join(" ");
        if (key === probedNames && (probeSettled || key === "")) return;
        probedNames = key;
        probeSettled = false;
        runner.dispatch("python3", ["python3", helper, "probe"].concat(names), 3000, 8388608, (ok, text, error) => {
            probeSettled = true;
            const missing = ok ? String(text || "").trim() : "?";
            probeMissing = missing ? missing.split(/\s+/).filter(Boolean) : [];
            if (preferencesProfile(lastPreferences, lastAcOnline))
                syncPaused(lastPreferences, lastAcOnline, paused);
            else if (section.source)
                publish(preferencesProfile(lastPreferences, lastAcOnline));
        });
    }

    function childStderr(line) {
        tail = (tail + line + "\n").slice(-400);
        error = tail.trim();
        if (section.source)
            publish(preferencesProfile(lastPreferences, lastAcOnline));
    }

    function childExited() {
        const restart = restartPending;
        if (swayidle.command.length) {
            swayidle.command = [];
            if (!restart && !stopping)
                error = "swayidle stopped: " + tail.trim();
        }
        stopping = false;
        restartPending = false;
        if (restart) Qt.callLater(startCurrent);
        publish(preferencesProfile(lastPreferences, lastAcOnline));
    }

    // IdleControl.close — stopping the child restores the displays (best-effort, like the
    // backend's swallowed RuntimeError/OSError).
    function close() {
        if (swayidle.running) {
            stopping = true;
            swayidle.command = [];
            swayidle.running = false;
            runner.dispatch("niri", ["niri", "msg", "action", "power-on-monitors"], 3000, 16777216, () => {});
        }
        swayidle.command = [];
        tail = "";
    }

    Component.onDestruction: if (!settingsApp && !inert) { restartPending = false; close(); }

    function publish(profile) {
        const source = lastAcOnline ? "ac" : "battery";
        const prof = profile || {};
        // running tracks the spawned command — close() clears it synchronously like the
        // backend's child = None (the QProcess property only flips on the actual exit).
        const next = {enabled: lastPreferences.idleEnabled === true, running: swayidle.command.length > 0,
                   paused: paused, source: source, profile: prof,
                   available: probeSettled ? probeMissing.length === 0 : true,
                   error: error};
        if (section && section.enabled === next.enabled && section.running === next.running
                && section.paused === next.paused && section.source === next.source
                && section.available === next.available && section.error === next.error
                && section.profile && section.profile.display === prof.display
                && section.profile.lock === prof.lock && section.profile.suspend === prof.suspend)
            return;
        section = next;
    }
}
