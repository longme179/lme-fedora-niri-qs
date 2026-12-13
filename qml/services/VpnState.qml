// Role: VpnState.qml (vpn layer, fan-in 1) — native VPN & split-tunneling state and actions.
// REL: qml/services/VpnModel.js – pure parsers/validators; qml/services/VpnPlans.js – argv builders;
// qml/services/CommandRunner.qml – queued one-shot CLI runner.
// INVARIANT: ZERO ShellState imports or references (cycleEdges: []).
pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Io
import "VpnModel.js" as VpnModel
import "VpnPlans.js" as VpnPlans

QtObject {
    id: root

    property bool demo: false
    property bool settingsApp: false
    property var preferences: ({})
    property bool initialized: false
    property int userUid: 0

    property CommandRunner tools: CommandRunner { id: runner }
    property CommandRunner actionTools: CommandRunner { id: actionRunner }
    property bool refreshing: false
    property var pendingRefreshCallbacks: []
    property string _lastAppSyncSig: ""
    property bool _autoReconcileBusy: false

    signal presetsMerged(var items)

    property var section: ({
        ready: false,
        activeCount: 0,
        activeNames: [],
        profiles: [],
        activeTunnels: [],
        plugins: [],
        tailscale: VpnModel.parseTailscaleStatus(""),
        optionalProviders: {
            mullvad: VpnModel.parseOptionalCliStatus("mullvad", ""),
            openvpn3: VpnModel.parseOptionalCliStatus("openvpn3", "")
        },
        helperInstalled: false,
        helperVersion: 0,
        expectedHelperVersion: 4,
        helperOutdated: false,
        killSwitchActive: false,
        killSwitchMode: "off",
        allowTailscale: true,
        appSplitActive: false,
        appSplitMode: "off",
        appSplitFailClosed: false,
        activeSlots: [],
        catalog: {vpngate: [], riseup: [], folderFiles: [], folderDir: "", loading: false, error: ""},
        wgStats: ({}),
        error: ""
    })

    readonly property var handledActions: [
        "vpnRefresh", "vpnConnect", "vpnDisconnect", "vpnDisconnectAll",
        "vpnImport", "vpnDelete", "vpnSetAutoconnect", "vpnApplySplit",
        "vpnTailscaleToggle", "vpnTailscaleExitNode", "vpnTailscaleOptions",
        "vpnKillSwitch", "vpnAppSplitApply", "vpnAppSplitClear", "vpnWgStats",
        "vpnPresetsFetch", "vpnPresetImport", "vpnPresetRefresh", "vpnFolderScan", "vpnFolderImport",
        "vpnCountryConnect", "vpnMultiSplitApply", "vpnSyncApps", "vpnReconcile", "vpnInstallHelper"
    ]

    function handles(action) {
        return handledActions.indexOf(action) >= 0;
    }

    function canRoute(action, payload, context) {
        return handles(action);
    }

    property Process nmMonitor: Process {
        command: ["nmcli", "monitor"]
        running: root.initialized && !root.demo && !root.settingsApp && !nmMonitorRestart.running
        stdout: SplitParser {
            onRead: line => {
                const text = String(line || "").trim().toLowerCase();
                if (!text) return;
                if (text.indexOf("connected") >= 0 || text.indexOf("disconnected") >= 0
                        || text.indexOf("unavailable") >= 0 || text.indexOf("using connection") >= 0
                        || text.indexOf("vpn") >= 0) {
                    refreshDebounce.restart();
                }
            }
        }
        onExited: {
            if (root.initialized && !root.demo && !root.settingsApp) {
                nmMonitorRestart.restart();
            }
        }
    }

    property Timer nmMonitorRestart: Timer {
        interval: 3000
        repeat: false
    }

    property Timer refreshDebounce: Timer {
        interval: 600
        repeat: false
        onTriggered: root.refresh()
    }

    property Timer autoSyncTimer: Timer {
        interval: 450
        repeat: false
        onTriggered: root.autoSyncNow()
    }

    property string _lastAutoReconcileSig: ""
    property double _autoReconcileBlockedUntil: 0

    onPreferencesChanged: {
        _autoReconcileBlockedUntil = 0;
        if (initialized && !demo) autoSyncTimer.restart();
    }

    function autoSyncNow() {
        if (!initialized || demo) return;
        const mode = String(preferences.vpnSplitMode || "off");
        const routes = preferences.vpnAppRoutes || ({});
        const sig = JSON.stringify({m: mode, r: routes});
        if (sig !== _lastAppSyncSig) {
            _lastAppSyncSig = sig;
            runAppSync(mode, routes, null);
        }
        // Live shell auto-reconciles kernel rules silently when v5 helper (with hardened Polkit rule) is installed.
        if (!settingsApp && section.ready && section.helperInstalled && !section.helperOutdated && !_autoReconcileBusy) {
            const desired = (mode === "inclusive" || mode === "vpn-only")
                ? VpnModel.buildActiveCountrySlots(
                    section.activeTunnels || [],
                    preferences.vpnCountryPresets || [],
                    preferences.vpnDefaultCountry || ""
                )
                : [];
            const active = Array.isArray(section.activeSlots) ? section.activeSlots : [];
            const desiredFailClosed = !!preferences.vpnSplitFailClosed;
            const keepingFailClosed = desired.length === 0 && desiredFailClosed
                && (mode === "inclusive" || mode === "vpn-only") && !!section.appSplitFailClosed;
            let mismatch = (desired.length > 0 && !section.appSplitActive)
                || (desired.length === 0 && !keepingFailClosed && section.appSplitActive && section.appSplitMode === "inclusive")
                || (!keepingFailClosed && desired.length !== active.length)
                || (desired.length > 0 && !!section.appSplitFailClosed !== desiredFailClosed);
            if (!mismatch && desired.length > 0) {
                for (let i = 0; i < desired.length; i++) {
                    const want = desired[i];
                    const found = active.find(a => a && a.key === want.key && a.iface === want.iface);
                    if (!found) { mismatch = true; break; }
                }
            }
            if (mismatch) {
                const desiredSig = JSON.stringify({d: desired, f: desiredFailClosed, m: mode});
                if (desiredSig === _lastAutoReconcileSig && Date.now() < _autoReconcileBlockedUntil)
                    return;
                _autoReconcileBusy = true;
                _lastAutoReconcileSig = desiredSig;
                const argv = VpnPlans.helperCommand("reconcile", {uid: root.userUid});
                actionRunner.dispatch("pkexec", argv, 25000, 65536, ok => {
                    _autoReconcileBusy = false;
                    if (!ok) {
                        // Back off for 60s on failure/denial to avoid a 500ms pkexec storm.
                        _autoReconcileBlockedUntil = Date.now() + 60000;
                        return;
                    }
                    _autoReconcileBlockedUntil = Date.now() + 5000;
                    refresh();
                });
            }
        }
    }

    onInitializedChanged: {
        if (initialized && !demo && !settingsApp) refresh();
    }

    Component.onCompleted: {
        if (initialized && !demo && !settingsApp) refresh();
    }

    function perform(action, request, done, context) {
        const req = request || {};
        if (action === "vpnRefresh") {
            refresh(done);
            return;
        }
        if (action === "vpnConnect") {
            const uuid = String(req.uuid || "").trim();
            if (!uuid) { done(false, "Missing VPN profile UUID"); return; }
            const allowMulti = req.allowMulti !== undefined ? !!req.allowMulti : !!preferences.vpnAllowMultiple;
            const activeFull = (section.profiles || [])
                .filter(p => p.active && (!p.split || p.split.mode === "full"))
                .map(p => p.uuid);
            const plan = VpnPlans.connectArgs(uuid, activeFull, allowMulti);
            runSequence("nmcli", plan.commands, 20000, (ok, err) => {
                refresh(() => done(ok, ok ? "VPN connected" : (err || "Failed to connect VPN")));
            });
            return;
        }
        if (action === "vpnDisconnect") {
            const target = String(req.activePath || req.uuid || "").trim();
            if (!target) { done(false, "Missing VPN target"); return; }
            actionRunner.dispatch("nmcli", VpnPlans.disconnectArgs(target), 15000, 65536, (ok, _out, err) => {
                refresh(() => done(ok, ok ? "VPN disconnected" : (err || "Failed to disconnect VPN")));
            });
            return;
        }
        if (action === "vpnDisconnectAll") {
            const cmds = (section.profiles || [])
                .filter(p => p.active)
                .map(p => VpnPlans.disconnectArgs(p.activePath || p.uuid));
            if (!cmds.length) {
                refresh(() => done(true, "No active NetworkManager VPN tunnels"));
                return;
            }
            runSequence("nmcli", cmds, 15000, (ok, err) => {
                refresh(() => done(ok, ok ? "All VPN tunnels disconnected" : (err || "Failed to disconnect all tunnels")));
            });
            return;
        }
        if (action === "vpnImport") {
            const filePath = String(req.filePath || "").trim();
            if (!filePath) { done(false, "No config file selected"); return; }
            const argv = VpnPlans.importArgs(req.kind, filePath);
            actionRunner.dispatch("nmcli", argv, 15000, 65536, (ok, _out, err) => {
                refresh(() => done(ok, ok ? "VPN profile imported" : (err || "Failed to import VPN profile")));
            });
            return;
        }
        if (action === "vpnDelete") {
            const uuid = String(req.uuid || "").trim();
            if (!uuid) { done(false, "Missing VPN profile UUID"); return; }
            actionRunner.dispatch("nmcli", VpnPlans.deleteArgs(uuid), 15000, 65536, (ok, _out, err) => {
                refresh(() => done(ok, ok ? "VPN profile deleted" : (err || "Failed to delete VPN profile")));
            });
            return;
        }
        if (action === "vpnSetAutoconnect") {
            const uuid = String(req.uuid || "").trim();
            if (!uuid) { done(false, "Missing VPN profile UUID"); return; }
            actionRunner.dispatch("nmcli", VpnPlans.autoconnectArgs(uuid, !!req.enabled), 15000, 65536, (ok, _out, err) => {
                refresh(() => done(ok, ok ? "Autoconnect updated" : (err || "Failed to update autoconnect")));
            });
            return;
        }
        if (action === "vpnApplySplit") {
            const uuid = String(req.uuid || "").trim();
            if (!uuid) { done(false, "Missing VPN profile UUID"); return; }
            const argv = VpnPlans.splitModifyArgs(uuid, req.kind, req.config || req);
            actionRunner.dispatch("nmcli", argv, 15000, 65536, (ok, _out, err) => {
                refresh(() => done(ok, ok ? "Split tunneling saved (reconnect tunnel to apply)" : (err || "Failed to update split tunneling")));
            });
            return;
        }
        if (action === "vpnTailscaleToggle") {
            const up = req.up !== undefined ? !!req.up : !(section.tailscale && section.tailscale.running);
            actionRunner.dispatch("tailscale", VpnPlans.tailscaleToggleArgs(up), 20000, 65536, (ok, _out, err) => {
                refresh(() => done(ok, ok ? (up ? "Tailscale connected" : "Tailscale disconnected") : (err || "Tailscale command failed")));
            });
            return;
        }
        if (action === "vpnTailscaleExitNode" || action === "vpnTailscaleOptions") {
            const nodeId = req.nodeId !== undefined ? String(req.nodeId) : String((section.tailscale || {}).exitNodeId || "");
            const allowLan = req.allowLan !== undefined ? !!req.allowLan : !!(section.tailscale || {}).allowLan;
            const acceptRoutes = req.acceptRoutes !== undefined ? !!req.acceptRoutes : !!(section.tailscale || {}).acceptRoutes;
            const argv = VpnPlans.tailscaleExitNodeArgs(nodeId, allowLan, acceptRoutes);
            actionRunner.dispatch("tailscale", argv, 15000, 65536, (ok, _out, err) => {
                refresh(() => done(ok, ok ? "Tailscale settings updated" : (err || "Failed to update Tailscale")));
            });
            return;
        }
        if (action === "vpnKillSwitch") {
            const mode = String(req.mode || "off");
            if (mode === "off") {
                const argvOff = VpnPlans.helperCommand("killswitch-off", []);
                actionRunner.dispatch("pkexec", argvOff, 30000, 65536, (ok, _out, err) => {
                    if (ok) section = Object.assign({}, section, {killSwitchMode: "off"});
                    refresh(() => done(ok, ok ? "Kill switch disabled" : (err || "Kill switch update failed")));
                });
                return;
            }
            const firstTunnel = (section.activeTunnels || [])[0];
            const iface = String(req.iface || (firstTunnel ? firstTunnel.interface : "") || "wg0");
            const allowTs = req.allowTailscale !== false;
            const args = ["--iface", iface, mode === "strict" ? "--no-allow-lan" : "--allow-lan"];
            args.push(allowTs ? "--allow-tailscale" : "--no-allow-tailscale");
            let endpointIp = String(req.endpointIp || (firstTunnel && firstTunnel.endpointIp) || "").trim();
            let endpointPort = Number(req.endpointPort || (firstTunnel && firstTunnel.endpointPort) || 0);
            if (!endpointIp && section.wgStats && Array.isArray(section.wgStats.peers)) {
                for (let i = 0; i < section.wgStats.peers.length; i++) {
                    const ep = String((section.wgStats.peers[i] || {}).endpoint || "").trim();
                    if (!ep) continue;
                    const m = /^\[([^\]]+)\]:([0-9]+)$/.exec(ep) || /^([^:]+):([0-9]+)$/.exec(ep);
                    if (m) {
                        endpointIp = m[1];
                        if (!endpointPort) endpointPort = parseInt(m[2], 10) || 0;
                        break;
                    }
                }
            }
            if (endpointIp) {
                args.push("--endpoint-ip", endpointIp);
                if (endpointPort > 0) args.push("--endpoint-port", String(endpointPort));
            }
            const argvOn = VpnPlans.helperCommand("killswitch-on", args);
            actionRunner.dispatch("pkexec", argvOn, 30000, 65536, (ok, _out, err) => {
                if (ok) section = Object.assign({}, section, {killSwitchMode: mode, allowTailscale: allowTs});
                refresh(() => done(ok, ok ? ("Kill switch enabled (" + mode + ")") : (err || "Kill switch update failed")));
            });
            return;
        }
        if (action === "vpnAppSplitApply") {
            const rawMode = String(req.mode || "bypass");
            const mode = rawMode === "vpn-only" || rawMode === "include" || rawMode === "inclusive" ? "vpn-only" : "bypass";
            const uid = req.uid !== undefined ? Number(req.uid) : root.userUid;
            const args = ["--mode", mode];
            if (uid > 0) args.push("--uid", String(uid));
            if (req.iface) args.push("--iface", String(req.iface));
            else if (mode === "vpn-only" && (section.activeTunnels || []).length) {
                args.push("--iface", String(section.activeTunnels[0].interface || ""));
            }
            const argv = VpnPlans.helperCommand("split-apply", args);
            actionRunner.dispatch("pkexec", argv, 30000, 65536, (ok, _out, err) => {
                if (ok) section = Object.assign({}, section, {appSplitMode: mode});
                refresh(() => done(ok, ok ? "Per-app split rules applied" : (err || "Failed to apply per-app split rules")));
            });
            return;
        }
        if (action === "vpnMultiSplitApply") {
            const slots = Array.isArray(req.slots) && req.slots.length
                ? req.slots
                : VpnModel.buildActiveCountrySlots(
                    section.activeTunnels || [],
                    preferences.vpnCountryPresets || [],
                    preferences.vpnDefaultCountry || ""
                );
            if (!slots.length) {
                done(false, "Connect at least one country VPN tunnel before applying multi-country app rules");
                return;
            }
            const uid = req.uid !== undefined ? Number(req.uid) : root.userUid;
            const failClosed = req.failClosed !== undefined ? !!req.failClosed : !!preferences.vpnSplitFailClosed;
            const argv = VpnPlans.helperCommand("multi-split-apply", {
                slots: slots,
                uid: uid,
                failClosed: failClosed,
                blockIpv6: true
            });
            actionRunner.dispatch("pkexec", argv, 30000, 65536, (ok, _out, err) => {
                if (ok) {
                    section = Object.assign({}, section, {appSplitMode: "inclusive", appSplitFailClosed: failClosed, activeSlots: slots});
                    runAppSync("inclusive", preferences.vpnAppRoutes || ({}), (_okSync, syncMsg) => {
                        refresh(() => done(true, "Multi-country app routing applied (" + slots.length + " slots)" + (syncMsg ? " · " + syncMsg : "")));
                    });
                } else {
                    refresh(() => done(false, err || "Failed to apply multi-country app rules"));
                }
            });
            return;
        }
        if (action === "vpnSyncApps") {
            const mode = req.mode !== undefined ? String(req.mode) : String(preferences.vpnSplitMode || "off");
            const routes = req.routes !== undefined ? req.routes : (preferences.vpnAppRoutes || ({}));
            _lastAppSyncSig = JSON.stringify({m: mode, r: routes});
            runAppSync(mode, routes, (ok, msg) => done(ok, msg));
            return;
        }
        if (action === "vpnReconcile") {
            const argv = VpnPlans.helperCommand("reconcile", {uid: root.userUid});
            actionRunner.dispatch("pkexec", argv, 30000, 65536, (ok, _out, err) => {
                runAppSync(String(preferences.vpnSplitMode || "off"), preferences.vpnAppRoutes || ({}), (_okSync, syncMsg) => {
                    refresh(() => done(ok, ok ? ("VPN routes synced" + (syncMsg ? " · " + syncMsg : "")) : (err || "Failed to reconcile VPN routes")));
                });
            });
            return;
        }
        if (action === "vpnInstallHelper") {
            const script = Quickshell.shellPath("scripts/install-vpn-helper.sh");
            actionRunner.dispatch("pkexec", ["pkexec", "bash", script, "--install"], 60000, 65536, (ok, _out, err) => {
                refresh(() => done(ok, ok ? "VPN helper v4 installed and configured" : (err || "Helper installation cancelled or failed")));
            });
            return;
        }
        if (action === "vpnPresetRefresh") {
            const provider = String(req.provider || "vpngate").toLowerCase();
            const oldUuid = String(req.oldUuid || "").trim();
            const oldId = String(req.id || "").trim();
            const oldProf = (section.profiles || []).find(p => p && p.uuid === oldUuid);
            let excludeHost = String(req.excludeHost || "").trim();
            if (!excludeHost && oldProf && oldProf.name) {
                const m = /^lme-vpngate-[a-z]{2}-(.+)$/i.exec(oldProf.name);
                if (m) excludeHost = m[1];
            }
            const argv = VpnPlans.presetCommand(Quickshell.shellPath("scripts/vpn_presets.py"), "import-preset", {
                provider: provider,
                country: req.country || "",
                excludeHost: excludeHost,
                location: req.location || ""
            });
            actionRunner.dispatch("python3", argv, 40000, 131072, (ok, out, err) => {
                if (!ok || !out) {
                    refresh(() => done(false, err || "Failed to fetch a fresh relay"));
                    return;
                }
                let imported = null;
                try {
                    const parsed = JSON.parse(String(out));
                    if (parsed && parsed.uuid) {
                        imported = {
                            id: oldId || (provider + "-" + String(parsed.countryCode || "xx").toLowerCase() + "-" + parsed.uuid.slice(0, 8)),
                            countryCode: parsed.countryCode || "",
                            countryName: parsed.countryName || parsed.countryCode || "",
                            label: parsed.label || parsed.name || parsed.countryCode,
                            source: provider,
                            profileUuid: parsed.uuid,
                            pinned: req.pinned !== false
                        };
                        presetsMerged([imported]);
                    }
                } catch (e) {
                    refresh(() => done(false, "Invalid relay refresh response: " + e));
                    return;
                }
                const afterDelete = () => {
                    if (imported && imported.profileUuid) {
                        actionRunner.dispatch("nmcli", ["nmcli", "connection", "up", "uuid", imported.profileUuid], 25000, 65536, (okUp, _uOut, uErr) => {
                            refresh(() => done(okUp, okUp ? ("Refreshed & connected: " + imported.label) : ("Refreshed preset, connect failed: " + (uErr || "timeout"))));
                        });
                    } else {
                        refresh(() => done(true, "Refreshed relay"));
                    }
                };
                if (oldUuid && (!imported || oldUuid !== imported.profileUuid)) {
                    actionRunner.dispatch("nmcli", VpnPlans.deleteArgs(oldUuid), 15000, 65536, () => afterDelete());
                } else {
                    afterDelete();
                }
            });
            return;
        }
        if (action === "vpnCountryConnect") {
            const uuid = String(req.uuid || "").trim();
            if (!uuid) { done(false, "Missing country preset VPN UUID"); return; }
            const prof = (section.profiles || []).find(p => p.uuid === uuid);
            const cmds = [];
            // In inclusive mode (or when connecting a country preset), never let it hijack host table main.
            if (!prof || !prof.ipv4NeverDefault) {
                cmds.push(VpnPlans.inclusiveHardenArgs(uuid));
            }
            cmds.push(["nmcli", "connection", "up", "uuid", uuid]);
            runSequence("nmcli", cmds, 25000, (ok, err) => {
                refresh(() => done(ok, ok ? "Country VPN connected (host-safe)" : (err || "Failed to connect country VPN")));
            });
            return;
        }
        if (action === "vpnPresetsFetch") {
            const provider = String(req.provider || "riseup").toLowerCase();
            const cat = Object.assign({}, section.catalog || {}, {loading: true, error: ""});
            section = Object.assign({}, section, {catalog: cat});
            const argv = VpnPlans.presetCommand(Quickshell.shellPath("scripts/vpn_presets.py"), "fetch", {
                provider: provider,
                country: req.country || "",
                limit: req.limit || 40
            });
            actionRunner.dispatch("python3", argv, 25000, 524288, (ok, out, err) => {
                let nextCat = Object.assign({}, section.catalog || {}, {loading: false, error: ""});
                if (ok && out) {
                    try {
                        const parsed = JSON.parse(String(out));
                        if (provider === "vpngate") {
                            nextCat.vpngate = Array.isArray(parsed.countries) ? parsed.countries : [];
                        } else {
                            nextCat.riseup = Array.isArray(parsed.locations) ? parsed.locations : [];
                        }
                    } catch (e) {
                        ok = false;
                        err = "Invalid catalog JSON: " + e;
                    }
                }
                if (!ok) nextCat.error = err || "Failed to fetch VPN presets";
                section = Object.assign({}, section, {catalog: nextCat});
                done(ok, ok ? ("Loaded " + provider + " country catalog") : nextCat.error);
            });
            return;
        }
        if (action === "vpnPresetImport") {
            const provider = String(req.provider || "riseup").toLowerCase();
            const argv = VpnPlans.presetCommand(Quickshell.shellPath("scripts/vpn_presets.py"), "import-preset", {
                provider: provider,
                country: req.country || "",
                host: req.host || "",
                location: req.location || ""
            });
            actionRunner.dispatch("python3", argv, 35000, 131072, (ok, out, err) => {
                let imported = null;
                if (ok && out) {
                    try {
                        const parsed = JSON.parse(String(out));
                        if (parsed && parsed.uuid) {
                            imported = {
                                id: provider + "-" + String(parsed.countryCode || "xx").toLowerCase() + "-" + parsed.uuid.slice(0, 8),
                                countryCode: parsed.countryCode || "",
                                countryName: parsed.countryName || parsed.countryCode || "",
                                label: parsed.label || parsed.name || parsed.countryCode,
                                source: provider,
                                profileUuid: parsed.uuid,
                                pinned: true
                            };
                            presetsMerged([imported]);
                        }
                    } catch (e) {
                        ok = false;
                        err = "Invalid import response: " + e;
                    }
                }
                refresh(() => done(ok, ok ? ("Imported preset: " + (imported ? imported.label : provider)) : (err || "Failed to import country preset")));
            });
            return;
        }
        if (action === "vpnFolderScan") {
            const dir = String(req.dir || "").trim();
            if (!dir) { done(false, "Missing folder path"); return; }
            const argv = VpnPlans.presetCommand(Quickshell.shellPath("scripts/vpn_presets.py"), "scan-folder", {dir: dir});
            actionRunner.dispatch("python3", argv, 10000, 262144, (ok, out, err) => {
                let nextCat = Object.assign({}, section.catalog || {}, {loading: false, error: ""});
                if (ok && out) {
                    try {
                        const parsed = JSON.parse(String(out));
                        nextCat.folderDir = parsed.dir || dir;
                        nextCat.folderFiles = Array.isArray(parsed.files) ? parsed.files : [];
                    } catch (e) {
                        ok = false;
                        err = "Invalid folder scan JSON: " + e;
                    }
                }
                if (!ok) nextCat.error = err || "Failed to scan config folder";
                section = Object.assign({}, section, {catalog: nextCat});
                done(ok, ok ? ("Found " + nextCat.folderFiles.length + " VPN config files") : nextCat.error);
            });
            return;
        }
        if (action === "vpnFolderImport") {
            const dir = String(req.dir || "").trim();
            if (!dir) { done(false, "Missing folder path"); return; }
            const argv = VpnPlans.presetCommand(Quickshell.shellPath("scripts/vpn_presets.py"), "import-folder", {
                dir: dir,
                files: Array.isArray(req.files) ? req.files : []
            });
            actionRunner.dispatch("python3", argv, 45000, 262144, (ok, out, err) => {
                const items = [];
                let errCount = 0;
                if (ok && out) {
                    try {
                        const parsed = JSON.parse(String(out));
                        const list = Array.isArray(parsed.imported) ? parsed.imported : [];
                        errCount = Array.isArray(parsed.errors) ? parsed.errors.length : 0;
                        for (let i = 0; i < list.length; i++) {
                            const it = list[i];
                            if (!it || !it.uuid) continue;
                            items.push({
                                id: "byo-" + String(it.countryCode || "xx").toLowerCase() + "-" + it.uuid.slice(0, 8),
                                countryCode: it.countryCode || "",
                                countryName: it.countryName || it.name || "",
                                label: it.name || it.countryName || it.file,
                                source: "byo",
                                profileUuid: it.uuid,
                                pinned: true
                            });
                        }
                        if (items.length) presetsMerged(items);
                    } catch (e) {
                        ok = false;
                        err = "Invalid folder import JSON: " + e;
                    }
                }
                refresh(() => done(ok, ok ? ("Imported " + items.length + " country configs" + (errCount ? (" (" + errCount + " skipped)") : "")) : (err || "Failed to import folder")));
            });
            return;
        }
        if (action === "vpnAppSplitClear") {
            const argv = VpnPlans.helperCommand("split-clear", []);
            actionRunner.dispatch("pkexec", argv, 30000, 65536, (ok, _out, err) => {
                if (ok) {
                    section = Object.assign({}, section, {appSplitMode: "off", activeSlots: []});
                    runAppSync("off", ({}), () => refresh(() => done(true, "Per-app split rules cleared")));
                } else {
                    refresh(() => done(false, err || "Failed to clear per-app split rules"));
                }
            });
            return;
        }
        if (action === "vpnWgStats") {
            const args = req.iface ? ["--iface", String(req.iface)] : [];
            const argv = VpnPlans.helperCommand("wg-stats", args);
            actionRunner.dispatch("pkexec", argv, 20000, 131072, (ok, out, err) => {
                if (ok) {
                    let parsed = {};
                    try { parsed = JSON.parse(String(out || "{}")); } catch (_) { parsed = {raw: String(out || "")}; }
                    section = Object.assign({}, section, {wgStats: parsed});
                }
                done(ok, ok ? "WireGuard stats updated" : (err || "Failed to read WireGuard stats"));
            });
            return;
        }
        done(false, "Unknown VPN action: " + action);
    }

    function runAppSync(mode, appRoutes, finish) {
        const argv = VpnPlans.appSyncCommand(
            Quickshell.shellPath("scripts/vpn_app_sync.py"),
            Quickshell.shellPath("scripts/lme-vpn-run"),
            mode,
            appRoutes
        );
        actionRunner.dispatch("python3", argv, 10000, 65536, (ok, out, err) => {
            if (!ok) {
                if (finish) finish(false, err || "App sync failed");
                return;
            }
            let summary = "Apps synced";
            try {
                const d = JSON.parse(String(out || "{}"));
                const w = Array.isArray(d.wrapped) ? d.wrapped.length : 0;
                const a = d.adopted && typeof d.adopted === "object" ? Object.keys(d.adopted).length : 0;
                summary = "Synced " + w + " launcher(s), adopted " + a + " running app(s)";
            } catch (_) {}
            if (finish) finish(true, summary);
        });
    }

    function runSequence(name, commands, timeoutMs, finish) {
        if (!commands || !commands.length) { finish(true, ""); return; }
        let idx = 0;
        function next() {
            if (idx >= commands.length) { finish(true, ""); return; }
            const argv = commands[idx++];
            actionRunner.dispatch(name, argv, timeoutMs, 65536, (ok, _out, err) => {
                if (!ok) { finish(false, err); return; }
                next();
            });
        }
        next();
    }

    function refresh(done) {
        if (done) pendingRefreshCallbacks.push(done);
        if (refreshing) return;
        if (demo) {
            flushRefreshCallbacks(true, "Demo mode");
            return;
        }
        refreshing = true;
        const state = {
            profiles: [],
            deviceIps: {},
            resolvectl: {global: {dns: [], domains: []}, links: []},
            plugins: [],
            tailscale: VpnModel.parseTailscaleStatus(""),
            mullvad: VpnModel.parseOptionalCliStatus("mullvad", ""),
            openvpn3: VpnModel.parseOptionalCliStatus("openvpn3", ""),
            helperStatus: {},
            sysfsStats: {},
            error: ""
        };

        const listFields = "UUID,TYPE,NAME,DEVICE,STATE,ACTIVE-PATH,SLAVE";
        const detailFields = "connection.uuid,connection.id,connection.interface-name,connection.autoconnect,vpn.service-type,ipv4.method,ipv4.never-default,ipv4.routes,ipv4.dns,ipv4.dns-search,ipv4.dns-priority,ipv6.method,ipv6.never-default,IP4.ADDRESS,IP4.DNS";

        runner.dispatch("nmcli", ["nmcli", "-t", "-f", listFields, "connection", "show"], 4000, 524288, (ok, rawList, err) => {
            if (!ok) {
                state.error = err || "nmcli unavailable";
                finishRefresh(state);
                return;
            }
            let candidates = [];
            try {
                const parsedQuick = VpnModel.parseNmProfiles(rawList, "");
                candidates = parsedQuick.map(p => p.uuid);
            } catch (_) {
                candidates = [];
            }

            function afterDetails(rawDetails) {
                state.profiles = VpnModel.parseNmProfiles(rawList, rawDetails);
                readDevicesAndResolvectl(state);
            }

            if (!candidates.length) {
                afterDetails("");
            } else {
                const argv = ["nmcli", "-t", "-m", "multiline", "-f", detailFields, "connection", "show"];
                for (let i = 0; i < candidates.length; i++) {
                    argv.push("uuid");
                    argv.push(candidates[i]);
                }
                runner.dispatch("nmcli", argv, 4000, 524288, (okDet, rawDet) => {
                    afterDetails(okDet ? rawDet : "");
                });
            }
        });
    }

    function readDevicesAndResolvectl(state) {
        runner.dispatch("nmcli", ["nmcli", "-t", "-m", "multiline", "-f", "GENERAL.DEVICE,IP4.ADDRESS,IP6.ADDRESS", "device", "show"], 3000, 262144, (okDev, rawDev) => {
            if (okDev && rawDev) state.deviceIps = parseDeviceIps(rawDev);
            const activeIfaces = [];
            const used = {};
            for (let i = 0; i < state.profiles.length; i++) {
                const p = state.profiles[i];
                if (!p.active) continue;
                const resolved = VpnModel.resolveTunnelInterface(p, state.deviceIps, used);
                if (resolved) {
                    p.interface = resolved;
                    used[resolved] = true;
                    if (VpnModel.IFACE_RE.test(resolved) && activeIfaces.indexOf(resolved) < 0) {
                        activeIfaces.push(resolved);
                    }
                }
            }
            runner.dispatch("resolvectl", ["resolvectl", "status"], 3000, 262144, (okRes, rawRes) => {
                if (okRes && rawRes) state.resolvectl = VpnModel.parseResolvectlDns(rawRes);
                readSysfsForInterfaces(state, activeIfaces, 0, () => readPluginsAndProviders(state));
            });
        });
    }

    function parseDeviceIps(rawDev) {
        const out = {};
        const lines = String(rawDev || "").split(/\r\n|\n|\r/);
        let cur = "";
        for (let i = 0; i < lines.length; i++) {
            const line = lines[i].trim();
            if (!line) continue;
            if (line.indexOf("GENERAL.DEVICE:") === 0) {
                cur = line.slice(15).trim();
                if (cur && !out[cur]) out[cur] = {ip4: [], ip6: []};
            } else if (cur && line.indexOf("IP4.ADDRESS") === 0) {
                const idx = line.indexOf(":");
                if (idx >= 0) {
                    const val = line.slice(idx + 1).trim();
                    if (val) out[cur].ip4.push(val);
                }
            } else if (cur && line.indexOf("IP6.ADDRESS") === 0) {
                const idx = line.indexOf(":");
                if (idx >= 0) {
                    const val = line.slice(idx + 1).trim();
                    if (val) out[cur].ip6.push(val);
                }
            }
        }
        return out;
    }

    function readSysfsForInterfaces(state, ifaces, index, done) {
        if (index >= ifaces.length) { done(); return; }
        const iface = ifaces[index];
        runner.dispatch("cat", ["cat", "/sys/class/net/" + iface + "/statistics/rx_bytes", "/sys/class/net/" + iface + "/statistics/tx_bytes"], 1500, 4096, (ok, out) => {
            if (ok && out) {
                const parts = String(out).trim().split(/\s+/);
                state.sysfsStats[iface] = VpnModel.parseSysfsBytes(parts[0] || "0", parts[1] || "0");
            }
            readSysfsForInterfaces(state, ifaces, index + 1, done);
        });
    }

    function readPluginsAndProviders(state) {
        function nextAfterUid() {
            runner.dispatch("ls", ["ls", "-1", "/usr/lib/NetworkManager/VPN/"], 1500, 32768, (okPlg, rawPlg) => {
                if (okPlg && rawPlg) {
                    state.plugins = String(rawPlg).split(/\r\n|\n|\r/)
                        .map(s => s.trim())
                        .filter(s => s.length > 0 && s.endsWith(".name"))
                        .map(s => s.replace(/^nm-/, "").replace(/-service\.name$/, ""));
                }
                runner.dispatch("sh", ["sh", "-c", "for b in tailscale mullvad openvpn3; do command -v \"$b\" >/dev/null 2>&1 && echo \"$b\"; done; true"], 1500, 4096, (okProbe, rawProbe) => {
                    const bins = okProbe && rawProbe
                        ? String(rawProbe).split(/\r\n|\n|\r/).map(s => s.trim()).filter(s => s.length > 0)
                        : [];
                    const hasTailscale = bins.indexOf("tailscale") >= 0;
                    const hasMullvad = bins.indexOf("mullvad") >= 0;
                    const hasOpenvpn3 = bins.indexOf("openvpn3") >= 0;

                    function readHelperStatus() {
                        runner.dispatch("python3", ["python3", Quickshell.shellPath("scripts/vpn_control.py"), "status"], 3000, 65536, (okHelper, rawHelper) => {
                            if (okHelper && rawHelper) {
                                try { state.helperStatus = JSON.parse(String(rawHelper)); } catch (_) {}
                            }
                            finishRefresh(state);
                        });
                    }
                    function readOpenvpn3() {
                        if (!hasOpenvpn3) {
                            state.openvpn3 = VpnModel.parseOptionalCliStatus("openvpn3", "");
                            readHelperStatus();
                            return;
                        }
                        runner.dispatch("openvpn3", ["openvpn3", "sessions-list"], 2000, 32768, (okO3, rawO3) => {
                            state.openvpn3 = okO3 ? VpnModel.parseOptionalCliStatus("openvpn3", rawO3) : VpnModel.parseOptionalCliStatus("openvpn3", "");
                            readHelperStatus();
                        });
                    }
                    function readMullvad() {
                        if (!hasMullvad) {
                            state.mullvad = VpnModel.parseOptionalCliStatus("mullvad", "");
                            readOpenvpn3();
                            return;
                        }
                        runner.dispatch("mullvad", ["mullvad", "status"], 2000, 32768, (okMv, rawMv) => {
                            state.mullvad = okMv ? VpnModel.parseOptionalCliStatus("mullvad", rawMv) : VpnModel.parseOptionalCliStatus("mullvad", "");
                            readOpenvpn3();
                        });
                    }
                    if (!hasTailscale) {
                        state.tailscale = VpnModel.parseTailscaleStatus("");
                        readMullvad();
                    } else {
                        runner.dispatch("tailscale", ["tailscale", "status", "--json"], 2500, 524288, (okTs, rawTs) => {
                            state.tailscale = okTs ? VpnModel.parseTailscaleStatus(rawTs) : VpnModel.parseTailscaleStatus("");
                            readMullvad();
                        });
                    }
                });
            });
        }
        if (root.userUid === 0) {
            runner.dispatch("id", ["id", "-u"], 1500, 1024, (okUid, rawUid) => {
                if (okUid && rawUid) {
                    const parsed = parseInt(String(rawUid).trim(), 10);
                    if (!isNaN(parsed) && parsed > 0) root.userUid = parsed;
                }
                nextAfterUid();
            });
        } else {
            nextAfterUid();
        }
    }

    function finishRefresh(state) {
        const activeTunnels = [];
        const activeNames = [];
        for (let i = 0; i < state.profiles.length; i++) {
            const p = state.profiles[i];
            if (!p.active) continue;
            activeNames.push(p.name);
            const devIp = state.deviceIps[p.interface] || {ip4: [], ip6: []};
            const stats = state.sysfsStats[p.interface] || {rxBytes: 0, txBytes: 0};
            const linkDns = (state.resolvectl.links || []).find(l => l.interface === p.interface);
            activeTunnels.push({
                uuid: p.uuid,
                name: p.name,
                kind: p.kind,
                serviceType: p.serviceType,
                interface: p.interface,
                activePath: p.activePath,
                ip4: (devIp.ip4 && devIp.ip4.length) ? devIp.ip4 : (p.activeIp4 || []),
                ip6: devIp.ip6 || [],
                dns: (linkDns && linkDns.dns && linkDns.dns.length) ? linkDns.dns : ((p.activeDns && p.activeDns.length) ? p.activeDns : (p.ipv4Dns || [])),
                domains: linkDns ? linkDns.domains : (p.ipv4DnsSearch || []),
                rxBytes: stats.rxBytes,
                txBytes: stats.txBytes,
                ipv6Leak: !!p.ipv6Leak,
                split: p.split
            });
        }
        if (state.tailscale && state.tailscale.running) {
            activeNames.push("Tailscale");
        }
        const hs = state.helperStatus || {};
        section = {
            ready: !state.error,
            activeCount: activeTunnels.length,
            activeNames: activeNames,
            profiles: state.profiles,
            activeTunnels: activeTunnels,
            plugins: state.plugins,
            tailscale: state.tailscale,
            optionalProviders: {
                mullvad: state.mullvad,
                openvpn3: state.openvpn3
            },
            helperInstalled: !!hs.helperInstalled,
            helperVersion: Number(hs.helperVersion || 0),
            expectedHelperVersion: Number(hs.expectedHelperVersion || 4),
            helperOutdated: !!hs.helperOutdated,
            killSwitchActive: !!hs.killSwitchActive,
            killSwitchMode: hs.killSwitchMode || (hs.killSwitchActive ? (section.killSwitchMode !== "off" ? section.killSwitchMode : "allow-lan") : "off"),
            allowTailscale: hs.allowTailscale !== undefined ? !!hs.allowTailscale : section.allowTailscale,
            appSplitActive: !!hs.appSplitActive,
            appSplitMode: hs.appSplitMode || (hs.appSplitActive ? (section.appSplitMode !== "off" ? section.appSplitMode : "bypass") : "off"),
            appSplitFailClosed: hs.appSplitFailClosed !== undefined ? !!hs.appSplitFailClosed : !!section.appSplitFailClosed,
            activeSlots: Array.isArray(hs.appSplitSlots) ? hs.appSplitSlots : [],
            catalog: section.catalog || {vpngate: [], riseup: [], folderFiles: [], folderDir: "", loading: false, error: ""},
            wgStats: section.wgStats || ({}),
            error: state.error
        };
        refreshing = false;
        flushRefreshCallbacks(!state.error, state.error || "VPN status refreshed");
        if (initialized && !demo) autoSyncTimer.restart();
    }

    function flushRefreshCallbacks(ok, message) {
        const cbs = pendingRefreshCallbacks.slice();
        pendingRefreshCallbacks = [];
        for (let i = 0; i < cbs.length; i++) {
            cbs[i](ok, message);
        }
    }
}
