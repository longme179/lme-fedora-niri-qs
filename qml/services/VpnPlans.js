// Role: VpnPlans.js (vpn layer) — pure argv and privileged helper command builders for NetworkManager,
// Tailscale, and the lme-shell-vpn privileged helper.
.pragma library
.import "VpnModel.js" as VpnModel

var HELPER_PATH = "/usr/local/libexec/lme-shell-vpn";

function connectArgs(uuid, activeFullTunnelUuids, allowMulti) {
    const target = String(uuid || "").trim();
    const active = Array.isArray(activeFullTunnelUuids) ? activeFullTunnelUuids : [];
    const disconnectUuids = [];
    const commands = [];
    if (!allowMulti) {
        for (let i = 0; i < active.length; i++) {
            const other = String(active[i] || "").trim();
            if (other && other !== target && disconnectUuids.indexOf(other) < 0) {
                disconnectUuids.push(other);
                commands.push(["nmcli", "connection", "down", "uuid", other]);
            }
        }
    }
    const connectArgv = ["nmcli", "connection", "up", "uuid", target];
    commands.push(connectArgv);
    return {
        disconnectUuids: disconnectUuids,
        argv: connectArgv,
        commands: commands
    };
}

function disconnectArgs(target) {
    const value = String(target || "").trim();
    if (value.indexOf("/org/freedesktop/NetworkManager/ActiveConnection/") === 0) {
        return ["nmcli", "connection", "down", "apath", value];
    }
    return ["nmcli", "connection", "down", "uuid", value];
}

function importArgs(kind, filePath) {
    const raw = String(filePath || "").trim();
    if (!raw || raw.charAt(0) === "-" || /[\x00-\x1f\x7f]/.test(raw)) return [];
    const normalized = String(kind || "").toLowerCase() === "wireguard" ? "wireguard" : "openvpn";
    return ["nmcli", "connection", "import", "type", normalized, "file", raw];
}

function deleteArgs(uuid) {
    return ["nmcli", "connection", "delete", "uuid", String(uuid || "").trim()];
}

function autoconnectArgs(uuid, enabled) {
    return ["nmcli", "connection", "modify", "uuid", String(uuid || "").trim(),
        "connection.autoconnect", enabled ? "yes" : "no"];
}

function splitModifyArgs(uuid, kind, config) {
    const cfg = config || {};
    const mode = cfg.mode === "split" ? "split" : "full";
    const argv = ["nmcli", "connection", "modify", "uuid", String(uuid || "").trim()];

    if (mode === "full") {
        argv.push(
            "ipv4.never-default", "no",
            "ipv4.routes", "",
            "ipv4.dns-search", "~.",
            "ipv4.dns-priority", "-50"
        );
        if (cfg.blockIpv6) {
            argv.push("ipv6.method", "disabled");
        } else if (cfg.blockIpv6 === false) {
            argv.push("ipv6.method", "auto");
        }
        return argv;
    }

    const validCidrs = [];
    const rawCidrs = Array.isArray(cfg.cidrs) ? cfg.cidrs : [];
    for (let i = 0; i < rawCidrs.length; i++) {
        const checked = VpnModel.validateCidr(rawCidrs[i]);
        if (checked.valid && checked.family === "ipv4" && validCidrs.indexOf(checked.value) < 0) {
            validCidrs.push(checked.value);
        }
    }

    const validDomains = [];
    const rawDomains = Array.isArray(cfg.domains) ? cfg.domains : [];
    for (let i = 0; i < rawDomains.length; i++) {
        const checked = VpnModel.validateDomain(rawDomains[i]);
        if (checked.valid && checked.value !== ".") {
            const prefixed = "~" + checked.value;
            if (validDomains.indexOf(prefixed) < 0) validDomains.push(prefixed);
        }
    }

    argv.push(
        "ipv4.never-default", "yes",
        "ipv4.routes", validCidrs.join(","),
        "ipv4.dns-search", validDomains.join(","),
        "ipv4.dns-priority", "50"
    );
    if (cfg.blockIpv6 !== undefined) {
        argv.push("ipv6.method", cfg.blockIpv6 ? "disabled" : "auto");
    }
    return argv;
}

function tailscaleToggleArgs(up) {
    return up ? ["tailscale", "up"] : ["tailscale", "down"];
}

function tailscaleExitNodeArgs(nodeId, allowLan, acceptRoutes) {
    return [
        "tailscale", "set",
        "--exit-node=" + String(nodeId || "").trim(),
        "--exit-node-allow-lan-access=" + (allowLan ? "true" : "false"),
        "--accept-routes=" + (acceptRoutes ? "true" : "false")
    ];
}

function helperCommand(subcmd, args) {
    const cmd = String(subcmd || "");
    let extra = [];
    if (Array.isArray(args)) {
        extra = args.map(a => String(a));
    } else if (args && typeof args === "object") {
        if (cmd === "split-apply") {
            extra.push("--mode", String(args.mode || "bypass").trim());
            const uid = parseInt(args.uid, 10);
            if (isFinite(uid) && uid > 0) extra.push("--uid", String(uid));
            const iface = String(args.iface || "").trim();
            if (iface) extra.push("--iface", iface);
        } else if (cmd === "killswitch-on") {
            const iface = String(args.iface || "").trim();
            if (iface) extra.push("--iface", iface);
            if (args.allowLan !== undefined) extra.push(args.allowLan ? "--allow-lan" : "--no-allow-lan");
            if (args.allowTailscale !== undefined) extra.push(args.allowTailscale ? "--allow-tailscale" : "--no-allow-tailscale");
            const epIp = String(args.endpointIp !== undefined ? args.endpointIp : (args.endpoint_ip || "")).trim();
            if (epIp) extra.push("--endpoint-ip", epIp);
            const epPortRaw = args.endpointPort !== undefined ? args.endpointPort : args.endpoint_port;
            if (epPortRaw !== undefined && epPortRaw !== null && String(epPortRaw).trim() !== "") {
                const epPort = parseInt(epPortRaw, 10);
                if (isFinite(epPort) && epPort > 0) extra.push("--endpoint-port", String(epPort));
            }
            const epProto = String(args.endpointProto !== undefined ? args.endpointProto : (args.endpoint_proto || "")).trim();
            if (epProto) extra.push("--endpoint-proto", epProto);
        } else if (cmd === "multi-split-apply") {
            const slots = Array.isArray(args.slots) ? args.slots : [];
            for (let i = 0; i < slots.length; i++) {
                const s = slots[i];
                if (!s) continue;
                const key = String(s.key || "").trim().toLowerCase();
                const iface = String(s.iface || "").trim();
                const dns = String(s.dns || "").trim();
                if (key && iface) {
                    extra.push("--slot", dns && VpnModel.isIpv4Address(dns) ? (key + ":" + iface + "@" + dns) : (key + ":" + iface));
                }
            }
            const uid = parseInt(args.uid, 10);
            if (isFinite(uid) && uid > 0) extra.push("--uid", String(uid));
            if (args.failClosed !== undefined) extra.push(args.failClosed ? "--fail-closed" : "--no-fail-closed");
            if (args.blockIpv6 !== undefined) extra.push(args.blockIpv6 ? "--block-ipv6" : "--no-block-ipv6");
        } else if (cmd === "reconcile") {
            const uid = parseInt(args.uid, 10);
            if (isFinite(uid) && uid > 0) extra.push("--uid", String(uid));
        } else if (cmd === "wg-stats") {
            const iface = String(args.iface || "").trim();
            if (iface) extra.push("--iface", iface);
        }
    }
    return ["pkexec", "--disable-internal-agent", "/usr/bin/python3", "-I", HELPER_PATH, cmd].concat(extra);
}

// Build a copyable shell command targeting the resolved installer script path so
// users who cloned the repo anywhere (including paths with spaces or quotes) can run it directly.
function helperInstallCommand(scriptPath) {
    const raw = String(scriptPath || "").trim() || "scripts/install-vpn-helper.sh";
    const safe = /^[A-Za-z0-9_./~+-]+$/.test(raw)
        ? raw
        : ("'" + raw.replace(/'/g, "'\\''") + "'");
    return "sudo bash " + safe + " --install";
}

function presetCommand(scriptPath, subcmd, args) {
    const argv = ["python3", String(scriptPath || "scripts/vpn_presets.py"), String(subcmd || "fetch")];
    const a = args || {};
    if (subcmd === "fetch") {
        argv.push("--provider", String(a.provider || "riseup"));
        if (a.country) argv.push("--country", String(a.country));
        if (a.limit) argv.push("--limit", String(a.limit));
    } else if (subcmd === "import-preset") {
        argv.push("--provider", String(a.provider || "riseup"));
        if (a.country) argv.push("--country", String(a.country));
        if (a.host) argv.push("--host", String(a.host));
        if (a.excludeHost) argv.push("--exclude-host", String(a.excludeHost));
        if (a.location) argv.push("--location", String(a.location));
    } else if (subcmd === "scan-folder") {
        argv.push("--dir", String(a.dir || ""));
    } else if (subcmd === "import-folder") {
        argv.push("--dir", String(a.dir || ""));
        const files = Array.isArray(a.files) ? a.files : [];
        for (let i = 0; i < files.length; i++) {
            if (files[i]) argv.push("--file", String(files[i]));
        }
    } else if (subcmd === "import-file") {
        const normalized = String(a.kind || "").toLowerCase() === "wireguard" ? "wireguard" : "openvpn";
        argv.push("--kind", normalized, "--file", String(a.filePath || ""));
        if (a.inclusive) argv.push("--inclusive");
    }
    return argv;
}

function inclusiveHardenArgs(uuid) {
    return [
        "nmcli", "connection", "modify", "uuid", String(uuid || "").trim(),
        "ipv4.never-default", "yes",
        "ipv4.dns-priority", "50",
        "ipv6.method", "disabled",
        "connection.autoconnect", "no"
    ];
}

function appSyncCommand(scriptPath, lmeVpnRunPath, mode, appRoutes) {
    return [
        "python3",
        String(scriptPath || "scripts/vpn_app_sync.py"),
        "sync",
        "--mode", String(mode || "off"),
        "--routes-json", JSON.stringify(appRoutes && typeof appRoutes === "object" ? appRoutes : {}),
        "--lme-vpn-run", String(lmeVpnRunPath || "scripts/lme-vpn-run")
    ];
}
