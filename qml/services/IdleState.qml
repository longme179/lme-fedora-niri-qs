// REL: scripts/idle_control.py, qml/services/LockState.qml
pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Io

QtObject {
    id: root

    readonly property string helper: Quickshell.shellPath("scripts/idle_control.py")
    readonly property bool settingsApp: SessionEnv.settingsApp
    readonly property bool inert: SessionEnv.demo

    property var section: ({enabled: false, running: false, paused: false, source: "ac",
                            profile: {}, available: true, error: ""})
    property string signature: ""
    property string error: ""
    property string tail: ""
    property bool paused: false
    property bool processActive: false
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
        onRunningChanged: if (!running && !root.stopping && root.processActive)
            root.childExited()
    }

    readonly property var handledActions: ["idleRefresh", "idleInhibit"]
    function handles(action) { return handledActions.includes(action); }

    function perform(action, request, done, context) {
        try {
            if (settingsApp) {
                if (action === "idleInhibit")
                    return done(false, "Idle inhibit is unavailable in Settings");
                runner.callShellIpc("idleStatus", [], (_ok, parsed, _text, err) => {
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

    function sync(preferences, acOnline) { syncPaused(preferences, acOnline, paused); }

    function syncPaused(preferences, acOnline, pausedValue) {
        if (settingsApp || inert) return;
        paused = pausedValue === true;
        lastPreferences = preferences || {};
        lastAcOnline = acOnline === true;
        const profile = preferencesProfile(lastPreferences, lastAcOnline);
        const lockBeforeSleep = lastPreferences.idleLockBeforeSleep === true;
        if (!profile) return;
        ensureProbe(requiredNames(profile, lockBeforeSleep));
        const signature = [lastPreferences.idleEnabled === true, paused, lastAcOnline ? "ac" : "battery",
                           profile.display, profile.lock, profile.suspend, lockBeforeSleep].join("\u0000");
        if (signature !== root.signature && !((lastPreferences.idleEnabled === true) && !paused && !probeSettled)) {
            root.signature = signature;
            error = "";
            if (lastPreferences.idleEnabled !== true || paused) {
                restartPending = false;
                close();
            } else if (probeMissing.length) {
                restartPending = false;
                close();
                error = "Install " + probeMissing.join(", ") + " to enable this idle profile.";
            } else if (swayidle.running || processActive || restartPending) {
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
        processActive = true;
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
        const required = ["swayidle", "niri"];
        if (!profile || typeof profile !== "object") return required;
        if (profile.suspend) required.push("systemctl");
        return required;
    }

    // swayidle passes timeout commands to sh -c, so arguments require POSIX shell quoting.
    function shellQuote(words) {
        const safe = /^[A-Za-z0-9@%+=:,./_-]+$/;
        return words.map(word => safe.test(word) ? word : "'" + String(word).replace(/'/g, "'\\''") + "'").join(" ");
    }

    // Adapted from iNiR Idle.qml: engage lock 5s before suspend when lock-before-sleep is enabled.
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
        if (processActive) {
            processActive = false;
            if (!restart && !stopping)
                error = "swayidle stopped: " + tail.trim();
        }
        stopping = false;
        restartPending = false;
        if (restart) Qt.callLater(startCurrent);
        publish(preferencesProfile(lastPreferences, lastAcOnline));
    }

    function close() {
        processActive = false;
        if (swayidle.running) {
            stopping = true;
            swayidle.running = false;
            runner.dispatch("niri", ["niri", "msg", "action", "power-on-monitors"], 3000, 16777216, () => {});
        }
        tail = "";
    }

    Component.onDestruction: if (!settingsApp && !inert) { restartPending = false; close(); }

    function publish(profile) {
        const source = lastAcOnline ? "ac" : "battery";
        const prof = profile || {};
        const next = {enabled: lastPreferences.idleEnabled === true, running: processActive,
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
