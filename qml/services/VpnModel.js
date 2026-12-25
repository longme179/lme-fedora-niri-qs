.pragma library

var UUID_RE = /^[0-9a-fA-F]{8}(-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}$/;
var WG_BASENAME_RE = /^[A-Za-z0-9_-]{1,15}$/;
var DOMAIN_RE = /^[A-Za-z0-9]([A-Za-z0-9-]{0,61}[A-Za-z0-9])?(\.[A-Za-z0-9]([A-Za-z0-9-]{0,61}[A-Za-z0-9])?)*$/;
var IFACE_RE = /^[A-Za-z0-9_][A-Za-z0-9_.:-]{0,62}$/;

function _lines(raw) {
    const parts = String(raw || "").split(/\r\n|\n|\r/);
    if (parts.length && parts[parts.length - 1] === "") parts.pop();
    return parts;
}

function _splitNmcli(line) {
    const fields = [];
    let current = "";
    let escaped = false;
    const text = String(line || "");
    for (let i = 0; i < text.length; i++) {
        const ch = text[i];
        if (escaped) {
            current += ch;
            escaped = false;
        } else if (ch === "\\") {
            escaped = true;
        } else if (ch === ":") {
            fields.push(current);
            current = "";
        } else {
            current += ch;
        }
    }
    fields.push(current + (escaped ? "\\" : ""));
    return fields;
}

function _keyValue(line) {
    let cut = -1;
    for (let i = 0; i < line.length; i++) {
        if (line[i] !== ":") continue;
        let backslashes = 0;
        let probe = i - 1;
        while (probe >= 0 && line[probe] === "\\") {
            backslashes++;
            probe--;
        }
        if (backslashes % 2 === 0) {
            cut = i;
            break;
        }
    }
    if (cut < 0) return [line];
    let value = "";
    for (let i = cut + 1; i < line.length; i++) {
        if (line[i] === "\\" && i + 1 < line.length && line[i + 1] === ":") {
            value += ":";
            i++;
        } else {
            value += line[i];
        }
    }
    return [line.slice(0, cut), value];
}

function _blocks(raw, firstKey) {
    const result = [];
    const rows = _lines(raw);
    for (let i = 0; i < rows.length; i++) {
        const line = rows[i];
        if (!line.trim()) continue;
        const fields = _keyValue(line);
        if (fields.length !== 2) continue;
        const key = fields[0].trim();
        const val = fields[1] === "--" ? "" : fields[1];
        if (key === firstKey) result.push({});
        if (!result.length) continue;
        result[result.length - 1][key] = val;
    }
    return result;
}

function _isSecretKey(key) {
    const lower = String(key || "").toLowerCase();
    return lower.indexOf("private-key") >= 0
        || lower.indexOf("preshared-key") >= 0
        || lower.indexOf("vpn.secrets") >= 0
        || lower.indexOf("password") >= 0
        || lower.indexOf("secret") >= 0;
}

function _splitCsv(raw) {
    if (!raw || raw === "--") return [];
    return String(raw).split(/[,;]/).map(s => s.trim()).filter(Boolean);
}

function validateCidr(cidr) {
    const raw = String(cidr || "").trim();
    if (!raw || raw.length > 64) return {valid: false, value: "", family: "", error: "CIDR is empty or too long"};
    const slash = raw.indexOf("/");
    if (slash <= 0 || slash === raw.length - 1 || raw.indexOf("/", slash + 1) >= 0) {
        return {valid: false, value: "", family: "", error: "CIDR must include a prefix length"};
    }
    const addr = raw.slice(0, slash);
    const prefixStr = raw.slice(slash + 1);
    if (!/^[0-9]{1,3}$/.test(prefixStr)) return {valid: false, value: "", family: "", error: "Invalid CIDR prefix"};
    const prefix = parseInt(prefixStr, 10);

    if (addr.indexOf(":") < 0) {
        const octets = addr.split(".");
        if (octets.length !== 4) return {valid: false, value: "", family: "", error: "Invalid IPv4 address"};
        for (let i = 0; i < 4; i++) {
            if (!/^[0-9]{1,3}$/.test(octets[i])) return {valid: false, value: "", family: "", error: "Invalid IPv4 octet"};
            const n = parseInt(octets[i], 10);
            if (n < 0 || n > 255) return {valid: false, value: "", family: "", error: "IPv4 octet out of range"};
        }
        if (prefix < 0 || prefix > 32) return {valid: false, value: "", family: "", error: "IPv4 prefix must be 0..32"};
        return {valid: true, value: addr + "/" + prefix, family: "ipv4", error: ""};
    }

    if (prefix < 0 || prefix > 128) return {valid: false, value: "", family: "", error: "IPv6 prefix must be 0..128"};
    if (!/^[0-9a-fA-F:]+$/.test(addr) || addr.indexOf(":::") >= 0) {
        return {valid: false, value: "", family: "", error: "Invalid IPv6 address"};
    }
    const dbl = addr.split("::");
    if (dbl.length > 2) return {valid: false, value: "", family: "", error: "Invalid IPv6 compression"};
    const groups = addr.split(":").filter(g => g.length > 0);
    if (dbl.length === 1 && groups.length !== 8) return {valid: false, value: "", family: "", error: "Invalid IPv6 group count"};
    if (dbl.length === 2 && groups.length > 7) return {valid: false, value: "", family: "", error: "Invalid IPv6 group count"};
    for (let i = 0; i < groups.length; i++) {
        if (groups[i].length > 4) return {valid: false, value: "", family: "", error: "Invalid IPv6 group"};
    }
    return {valid: true, value: addr.toLowerCase() + "/" + prefix, family: "ipv6", error: ""};
}

function validateDomain(domain) {
    let clean = String(domain || "").trim();
    if (clean.indexOf("~") === 0) clean = clean.slice(1).trim();
    if (!clean) return {valid: false, value: "", error: "Domain cannot be empty"};
    if (clean === ".") return {valid: true, value: ".", error: ""};
    if (clean.length > 253 || !DOMAIN_RE.test(clean)) {
        return {valid: false, value: "", error: "Invalid domain name"};
    }
    return {valid: true, value: clean.toLowerCase(), error: ""};
}

function parseSplitConfig(profile) {
    const src = profile || {};
    const settings = src.settings || src;
    const neverDefaultRaw = settings["ipv4.never-default"] !== undefined
        ? settings["ipv4.never-default"]
        : src.ipv4NeverDefault;
    const isSplit = neverDefaultRaw === "yes" || neverDefaultRaw === true;

    const cidrs = [];
    const rawRoutes = settings["ipv4.routes"] !== undefined ? settings["ipv4.routes"] : src.ipv4Routes;
    const routeList = Array.isArray(rawRoutes) ? rawRoutes : _splitCsv(rawRoutes);
    for (let i = 0; i < routeList.length; i++) {
        const token = String(routeList[i]).trim().split(/\s+/)[0];
        if (!token) continue;
        const checked = validateCidr(token);
        if (checked.valid && cidrs.indexOf(checked.value) < 0) cidrs.push(checked.value);
    }

    const domains = [];
    const rawSearch = settings["ipv4.dns-search"] !== undefined ? settings["ipv4.dns-search"] : src.ipv4DnsSearch;
    const searchList = Array.isArray(rawSearch) ? rawSearch : _splitCsv(rawSearch);
    for (let i = 0; i < searchList.length; i++) {
        const checked = validateDomain(searchList[i]);
        if (checked.valid && checked.value !== "." && domains.indexOf(checked.value) < 0) {
            domains.push(checked.value);
        }
    }

    const ipv6Method = String(
        settings["ipv6.method"] !== undefined ? settings["ipv6.method"] : (src.ipv6Method || "")
    ).toLowerCase();

    return {
        mode: isSplit ? "split" : "full",
        cidrs: cidrs,
        domains: domains,
        blockIpv6: ipv6Method === "disabled"
    };
}

function detectIpv6Leak(profile, activeTunnel) {
    const p = profile || {};
    const active = activeTunnel === undefined ? !!p.active : !!activeTunnel;
    if (!active) return false;
    const split = p.split || parseSplitConfig(p);
    if (split.mode !== "full") return false;
    const settings = p.settings || p;
    const ipv6Method = String(
        settings["ipv6.method"] !== undefined ? settings["ipv6.method"] : (p.ipv6Method || "")
    ).toLowerCase();
    return ipv6Method === "ignore" || ipv6Method === "auto" || ipv6Method === "";
}

function parseNmProfiles(rawList, rawDetails) {
    const listRows = _lines(rawList);
    const activeByUuid = {};
    const listEntries = [];
    for (let i = 0; i < listRows.length; i++) {
        const fields = _splitNmcli(listRows[i]);
        if (fields.length < 5) continue;
        const uuid = String(fields[0] || "").trim().toLowerCase();
        const type = String(fields[1] || "").trim();
        const name = String(fields[2] || "").trim();
        const device = fields[3] === "--" ? "" : String(fields[3] || "").trim();
        const state = fields[4] === "--" ? "" : String(fields[4] || "").trim();
        const activePath = fields[5] && fields[5] !== "--" ? String(fields[5]).trim() : "";
        const slave = fields[6] && fields[6] !== "--" ? String(fields[6]).trim() : "";
        if (!UUID_RE.test(uuid)) continue;
        if (type !== "vpn" && type !== "wireguard") continue;
        if (slave) continue;
        const isActive = !!activePath || state === "activated" || state === "activating";
        if (isActive) {
            activeByUuid[uuid] = {device: device, state: state, activePath: activePath};
        }
        listEntries.push({
            uuid: uuid,
            kind: type,
            name: name,
            device: device,
            state: state,
            activePath: activePath,
            active: isActive
        });
    }

    const detailByUuid = {};
    const detailBlocks = _blocks(rawDetails, "connection.uuid");
    for (let i = 0; i < detailBlocks.length; i++) {
        const block = detailBlocks[i];
        const uuid = String(block["connection.uuid"] || "").trim().toLowerCase();
        if (!UUID_RE.test(uuid)) continue;
        const safeBlock = {};
        const keys = Object.keys(block);
        for (let k = 0; k < keys.length; k++) {
            const key = keys[k];
            if (_isSecretKey(key)) continue;
            safeBlock[key] = block[key];
        }
        detailByUuid[uuid] = safeBlock;
    }

    const profiles = [];
    const seen = {};
    for (let i = 0; i < listEntries.length; i++) {
        const entry = listEntries[i];
        if (seen[entry.uuid]) continue;
        seen[entry.uuid] = true;
        const d = detailByUuid[entry.uuid] || {};
        const act = activeByUuid[entry.uuid] || {device: entry.device, state: entry.state, activePath: entry.activePath};
        const boundIface = d["connection.interface-name"] || "";
        const iface = act.device || (IFACE_RE.test(boundIface) ? boundIface : "");
        const prioStr = d["ipv4.dns-priority"];
        const dnsPriority = prioStr !== undefined && prioStr !== "" && /^-?[0-9]+$/.test(prioStr)
            ? parseInt(prioStr, 10) : null;
        const activeIp4 = [];
        const activeDns = [];
        const dKeys = Object.keys(d);
        for (let dk = 0; dk < dKeys.length; dk++) {
            const k = dKeys[dk];
            if (k.indexOf("IP4.ADDRESS") === 0 && d[k]) activeIp4.push(d[k]);
            else if (k.indexOf("IP4.DNS") === 0 && d[k]) activeDns.push(d[k]);
        }
        const profile = {
            uuid: entry.uuid,
            name: d["connection.id"] || entry.name || entry.uuid,
            kind: entry.kind,
            serviceType: entry.kind === "wireguard" ? "wireguard" : (d["vpn.service-type"] || "vpn"),
            interface: iface,
            boundInterface: boundIface,
            activeIp4: activeIp4,
            activeDns: activeDns,
            autoconnect: d["connection.autoconnect"] === "yes",
            active: !!activeByUuid[entry.uuid],
            state: act.state,
            activePath: act.activePath,
            ipv4Method: d["ipv4.method"] || "",
            ipv4NeverDefault: d["ipv4.never-default"] === "yes",
            ipv4Routes: _splitCsv(d["ipv4.routes"]),
            ipv4Dns: _splitCsv(d["ipv4.dns"]),
            ipv4DnsSearch: _splitCsv(d["ipv4.dns-search"]),
            ipv4DnsPriority: dnsPriority,
            ipv6Method: d["ipv6.method"] || "",
            ipv6NeverDefault: d["ipv6.never-default"] === "yes",
            settings: d
        };
        profile.split = parseSplitConfig(profile);
        profile.ipv6Leak = detectIpv6Leak(profile, profile.active);
        profiles.push(profile);
    }
    return profiles;
}

function parseResolvectlDns(raw) {
    const result = {global: {dns: [], domains: []}, links: []};
    const rows = _lines(raw);
    let current = null;
    for (let i = 0; i < rows.length; i++) {
        const line = rows[i];
        const trimmed = line.trim();
        if (!trimmed) continue;
        if (trimmed === "Global") {
            current = result.global;
            continue;
        }
        const linkMatch = /^Link\s+([0-9]+)\s+\(([^)]+)\)/.exec(trimmed);
        if (linkMatch) {
            current = {
                linkIndex: parseInt(linkMatch[1], 10),
                interface: linkMatch[2],
                dns: [],
                domains: [],
                defaultRoute: false
            };
            result.links.push(current);
            continue;
        }
        if (!current) continue;
        if (trimmed.indexOf("Default Route:") === 0) {
            current.defaultRoute = trimmed.slice(14).trim() === "yes";
        } else if (trimmed.indexOf("DNS Servers:") === 0) {
            const servers = trimmed.slice(12).trim().split(/\s+/).filter(Boolean);
            for (let s = 0; s < servers.length; s++) {
                if (current.dns.indexOf(servers[s]) < 0) current.dns.push(servers[s]);
            }
        } else if (trimmed.indexOf("Current DNS Server:") === 0) {
            const server = trimmed.slice(19).trim();
            if (server && current.dns.indexOf(server) < 0) current.dns.push(server);
        } else if (trimmed.indexOf("DNS Domain:") === 0) {
            const doms = trimmed.slice(11).trim().split(/\s+/).filter(Boolean);
            for (let d = 0; d < doms.length; d++) {
                if (current.domains.indexOf(doms[d]) < 0) current.domains.push(doms[d]);
            }
        }
    }
    return result;
}

function parseSysfsBytes(rxRaw, txRaw) {
    const parseCount = (val) => {
        const s = String(val || "").trim();
        if (!/^[0-9]+$/.test(s)) return 0;
        const n = Number(s);
        return isFinite(n) && n >= 0 ? n : 0;
    };
    return {
        rxBytes: parseCount(rxRaw),
        txBytes: parseCount(txRaw)
    };
}

function inspectConfigText(filename, text) {
    const name = String(filename || "").split("/").pop().split("\\").pop();
    const lower = name.toLowerCase();
    const raw = String(text || "");
    if (!raw.trim()) {
        return {valid: false, kind: "", name: name, error: "Config file is empty"};
    }
    if (raw.length > 262144) {
        return {valid: false, kind: "", name: name, error: "Config file exceeds 256 KiB limit"};
    }

    if (lower.endsWith(".conf")) {
        const base = name.slice(0, -5);
        if (!WG_BASENAME_RE.test(base)) {
            return {
                valid: false,
                kind: "wireguard",
                name: base,
                error: "WireGuard filename must match ^[A-Za-z0-9_-]{1,15}$ (interface name limit)"
            };
        }
        const summary = {
            valid: true,
            kind: "wireguard",
            name: base,
            endpoint: "",
            endpoints: [],
            allowedIps: [],
            dns: [],
            listenPort: "",
            mtu: "",
            error: ""
        };
        let section = "";
        let hasInterface = false;
        const rows = _lines(raw);
        for (let i = 0; i < rows.length; i++) {
            const line = rows[i].replace(/#.*/, "").trim();
            if (!line) continue;
            const secMatch = /^\[([A-Za-z]+)\]$/.exec(line);
            if (secMatch) {
                section = secMatch[1].toLowerCase();
                if (section === "interface") hasInterface = true;
                continue;
            }
            const eq = line.indexOf("=");
            if (eq <= 0) continue;
            const k = line.slice(0, eq).trim().toLowerCase();
            const v = line.slice(eq + 1).trim();
            if (k === "privatekey" || k === "presharedkey") continue;
            if (section === "interface") {
                if (k === "dns") {
                    const items = _splitCsv(v);
                    for (let j = 0; j < items.length; j++) summary.dns.push(items[j]);
                } else if (k === "listenport") {
                    summary.listenPort = v;
                } else if (k === "mtu") {
                    summary.mtu = v;
                }
            } else if (section === "peer") {
                if (k === "endpoint") {
                    if (!summary.endpoint) summary.endpoint = v;
                    summary.endpoints.push(v);
                } else if (k === "allowedips") {
                    const items = _splitCsv(v);
                    for (let j = 0; j < items.length; j++) summary.allowedIps.push(items[j]);
                }
            }
        }
        if (!hasInterface) {
            summary.valid = false;
            summary.error = "Missing [Interface] section in WireGuard config";
        }
        return summary;
    }

    if (lower.endsWith(".ovpn")) {
        const base = name.slice(0, -5);
        const summary = {
            valid: true,
            kind: "openvpn",
            name: base,
            remote: [],
            proto: "",
            dns: [],
            dev: "",
            cipher: "",
            error: ""
        };
        let skipBlock = "";
        const rows = _lines(raw);
        for (let i = 0; i < rows.length; i++) {
            const line = rows[i].trim();
            if (!line || line.indexOf("#") === 0 || line.indexOf(";") === 0) continue;
            const openTag = /^<([A-Za-z0-9_-]+)>$/.exec(line);
            if (openTag) {
                skipBlock = openTag[1].toLowerCase();
                continue;
            }
            const closeTag = /^<\/([A-Za-z0-9_-]+)>$/.exec(line);
            if (closeTag) {
                skipBlock = "";
                continue;
            }
            if (skipBlock) continue;
            const parts = line.split(/\s+/);
            const directive = parts[0].toLowerCase();
            if (directive === "secret" || directive === "askpass" || directive === "auth-user-pass") continue;
            if (directive === "remote" && parts.length >= 2) {
                summary.remote.push(parts.slice(1, 4).join(" "));
            } else if (directive === "proto" && parts.length >= 2) {
                summary.proto = parts[1];
            } else if (directive === "dev" && parts.length >= 2) {
                summary.dev = parts[1];
            } else if ((directive === "cipher" || directive === "data-ciphers") && parts.length >= 2) {
                summary.cipher = parts[1];
            } else if (directive === "dhcp-option" && parts.length >= 3 && parts[1].toUpperCase() === "DNS") {
                summary.dns.push(parts[2]);
            }
        }
        if (!summary.remote.length) {
            summary.valid = false;
            summary.error = "Missing remote directive in OpenVPN config";
        }
        return summary;
    }

    return {valid: false, kind: "", name: name, error: "Unsupported config extension (expected .conf or .ovpn)"};
}

function parseTailscaleStatus(rawJson) {
    const empty = {
        installed: false,
        running: false,
        backendState: "Stopped",
        selfName: "",
        selfIps: [],
        magicDns: "",
        exitNodeId: "",
        exitNodes: [],
        allowLan: false,
        acceptRoutes: false,
        peerCount: 0
    };
    if (!rawJson) return empty;
    let data = rawJson;
    if (typeof rawJson === "string") {
        const trimmed = rawJson.trim();
        if (!trimmed) return empty;
        try {
            data = JSON.parse(trimmed);
        } catch (_) {
            return empty;
        }
    }
    if (!data || typeof data !== "object") return empty;

    const backendState = String(data.BackendState || "Stopped");
    const self = data.Self || {};
    const exitNodes = [];
    let activeExitId = "";
    const peers = data.Peer || {};
    const peerKeys = Object.keys(peers);
    for (let i = 0; i < peerKeys.length; i++) {
        const p = peers[peerKeys[i]] || {};
        if (p.ExitNode) activeExitId = String(p.ID || peerKeys[i]);
        if (p.ExitNodeOption || p.ExitNode) {
            exitNodes.push({
                id: String(p.ID || peerKeys[i]),
                name: String(p.DNSName || p.HostName || p.ID || peerKeys[i]).replace(/\.$/, ""),
                ips: Array.isArray(p.TailscaleIPs) ? p.TailscaleIPs.slice() : [],
                online: !!p.Online,
                active: !!p.ExitNode
            });
        }
    }
    if (!activeExitId && data.ExitNodeStatus && data.ExitNodeStatus.ID) {
        activeExitId = String(data.ExitNodeStatus.ID);
    }

    return {
        installed: true,
        running: backendState === "Running",
        backendState: backendState,
        selfName: String(self.DNSName || self.HostName || "").replace(/\.$/, ""),
        selfIps: Array.isArray(self.TailscaleIPs) ? self.TailscaleIPs.slice() : [],
        magicDns: data.MagicDNSSuffix ? String(data.MagicDNSSuffix) : "",
        exitNodeId: activeExitId,
        exitNodes: exitNodes,
        allowLan: !!(data.ExitNodeStatus && data.ExitNodeStatus.LANAccess),
        acceptRoutes: !!data.AcceptRoutes,
        peerCount: peerKeys.length
    };
}

function parseOptionalCliStatus(kind, rawText) {
    const raw = String(rawText || "").trim();
    if (!raw) return {kind: kind, installed: false, connected: false, state: "unavailable", detail: ""};
    const lower = raw.toLowerCase();
    if (kind === "mullvad") {
        const connected = lower.indexOf("connected") === 0 || lower.indexOf("\nconnected") >= 0;
        const connecting = lower.indexOf("connecting") >= 0;
        return {
            kind: "mullvad",
            installed: true,
            connected: connected,
            state: connected ? "connected" : (connecting ? "connecting" : "disconnected"),
            detail: _lines(raw)[0] || ""
        };
    }
    if (kind === "openvpn3") {
        const noSessions = lower.indexOf("no sessions available") >= 0;
        const connected = !noSessions && lower.indexOf("connection, client connected") >= 0;
        return {
            kind: "openvpn3",
            installed: true,
            connected: connected,
            state: connected ? "connected" : "disconnected",
            detail: _lines(raw)[0] || ""
        };
    }
    return {kind: kind, installed: true, connected: false, state: "unknown", detail: _lines(raw)[0] || ""};
}

var COUNTRY_NAMES = {
    AR: "Argentina", AT: "Austria", AU: "Australia", BE: "Belgium",
    BG: "Bulgaria", BR: "Brazil", CA: "Canada", CH: "Switzerland",
    CL: "Chile", CN: "China", CO: "Colombia", CZ: "Czechia",
    DE: "Germany", DK: "Denmark", EE: "Estonia", ES: "Spain",
    FI: "Finland", FR: "France", GB: "United Kingdom", GR: "Greece",
    HK: "Hong Kong", HR: "Croatia", HU: "Hungary", ID: "Indonesia",
    IE: "Ireland", IL: "Israel", IN: "India", IS: "Iceland",
    IT: "Italy", JP: "Japan", KR: "South Korea", LT: "Lithuania",
    LU: "Luxembourg", LV: "Latvia", MX: "Mexico", MY: "Malaysia",
    NL: "Netherlands", NO: "Norway", NZ: "New Zealand", PH: "Philippines",
    PL: "Poland", PT: "Portugal", RO: "Romania", RS: "Serbia",
    RU: "Russia", SE: "Sweden", SG: "Singapore", SI: "Slovenia",
    SK: "Slovakia", TH: "Thailand", TR: "Turkey", TW: "Taiwan",
    UA: "Ukraine", UK: "United Kingdom", US: "United States", VN: "Vietnam",
    ZA: "South Africa"
};

var COUNTRY_KEYWORDS = [
    ["japan", "JP"], ["tokyo", "JP"], ["osaka", "JP"],
    ["unitedstates", "US"], ["usa", "US"], ["miami", "US"], ["seattle", "US"], ["newyork", "US"],
    ["netherlands", "NL"], ["amsterdam", "NL"],
    ["germany", "DE"], ["frankfurt", "DE"], ["berlin", "DE"],
    ["france", "FR"], ["paris", "FR"],
    ["canada", "CA"], ["montreal", "CA"], ["toronto", "CA"],
    ["singapore", "SG"], ["korea", "KR"], ["seoul", "KR"],
    ["switzerland", "CH"], ["zurich", "CH"], ["sweden", "SE"],
    ["unitedkingdom", "GB"], ["london", "GB"], ["australia", "AU"],
    ["vietnam", "VN"], ["thailand", "TH"], ["hongkong", "HK"], ["taiwan", "TW"]
];

var AMBIGUOUS_ISO2 = {IN: true, IT: true, IS: true, AT: true, BE: true, ID: true, MY: true, NO: true, US: true};

function countryName(code) {
    let cc = String(code || "").trim().toUpperCase();
    if (cc === "UK") cc = "GB";
    return COUNTRY_NAMES[cc] || cc;
}

function countryFlag(code) {
    let cc = String(code || "").trim().toUpperCase();
    if (cc === "UK") cc = "GB";
    if (!/^[A-Z]{2}$/.test(cc)) return "🌐";
    const base = 0x1F1E6;
    return String.fromCodePoint(base + (cc.charCodeAt(0) - 65), base + (cc.charCodeAt(1) - 65));
}

function normalizeSlotKey(raw) {
    let s = String(raw || "").trim().toLowerCase();
    if (s.indexOf("country:") === 0) s = s.slice(8);
    if (s === "uk") s = "gb";
    s = s.replace(/[^a-z0-9_]/g, "");
    if (!s || !/^[a-z0-9]/.test(s)) return "default";
    return s.slice(0, 16);
}

function inferCountryCode(name) {
    const raw = String(name || "").replace(/\.(conf|ovpn)$/i, "");
    if (!raw) return "";
    const compact = raw.toLowerCase().replace(/[^a-z]+/g, "");
    for (let i = 0; i < COUNTRY_KEYWORDS.length; i++) {
        if (compact.indexOf(COUNTRY_KEYWORDS[i][0]) >= 0) return COUNTRY_KEYWORDS[i][1];
    }
    const tokens = raw.split(/[^A-Za-z0-9]+/).filter(Boolean);
    if (!tokens.length) return "";
    const first = tokens[0].toUpperCase();
    if (first.length === 2 && COUNTRY_NAMES[first]) return first === "UK" ? "GB" : first;
    for (let i = 1; i < tokens.length; i++) {
        const tok = tokens[i];
        const up = tok.toUpperCase();
        if (up.length === 2 && COUNTRY_NAMES[up]) {
            if (AMBIGUOUS_ISO2[up] && tok !== up) continue;
            return up === "UK" ? "GB" : up;
        }
    }
    return "";
}

function resolveAppSlice(appId, splitMode, appRoutes, legacySplitApps) {
    const id = String(appId || "").trim();
    const mode = String(splitMode || "off").trim();
    if (!id || mode === "off") return "";
    if (mode === "bypass") {
        const list = Array.isArray(legacySplitApps) ? legacySplitApps : [];
        return list.indexOf(id) >= 0 ? "app-lme_vpn_bypass.slice" : "";
    }
    if (mode === "inclusive" || mode === "vpn-only") {
        const routes = appRoutes && typeof appRoutes === "object" ? appRoutes : {};
        const entry = routes[id];
        if (entry && entry.enabled) {
            const key = normalizeSlotKey(entry.country || "default");
            return "app-lme_vpn_c_" + key + ".slice";
        }
        if (entry && entry.enabled === false) return "";
        const legacy = Array.isArray(legacySplitApps) ? legacySplitApps : [];
        if (legacy.indexOf(id) >= 0) return "app-lme_vpn_c_default.slice";
    }
    return "";
}

function isPhysicalUplink(iface) {
    const dev = String(iface || "").trim();
    if (!dev) return true;
    return dev === "lo"
        || /^(wl|en|eth|eno|ens|enp|br|virbr|docker|podman)/.test(dev);
}

function isIpv4Address(addr) {
    const s = String(addr || "").trim();
    const octets = s.split(".");
    if (octets.length !== 4) return false;
    for (let i = 0; i < 4; i++) {
        if (!/^[0-9]{1,3}$/.test(octets[i])) return false;
        const n = parseInt(octets[i], 10);
        if (n < 0 || n > 255) return false;
    }
    return true;
}

// NetworkManager reports the parent uplink (e.g. wlo1) as DEVICE for OpenVPN connections while assigning IP4.ADDRESS to a separate tun* device.
// Match by IP4 address first so multi-country tunnels map to their exact tun* interface.
function resolveTunnelInterface(profile, deviceIps, usedIfaces) {
    const p = profile || {};
    const devs = deviceIps && typeof deviceIps === "object" ? deviceIps : {};
    const used = usedIfaces && typeof usedIfaces === "object" ? usedIfaces : {};
    const cur = String(p.interface || "").trim();
    if (p.kind === "wireguard" && cur && !isPhysicalUplink(cur)) return cur;
    if (cur && !isPhysicalUplink(cur) && cur !== "tailscale0") return cur;

    const wantIps = Array.isArray(p.activeIp4) ? p.activeIp4 : [];
    const devNames = Object.keys(devs);
    if (wantIps.length) {
        for (let i = 0; i < devNames.length; i++) {
            const dev = devNames[i];
            if (isPhysicalUplink(dev) || dev === "tailscale0") continue;
            const ipList = (devs[dev] && Array.isArray(devs[dev].ip4)) ? devs[dev].ip4 : [];
            for (let w = 0; w < wantIps.length; w++) {
                const wantHost = String(wantIps[w]).split("/")[0];
                for (let j = 0; j < ipList.length; j++) {
                    if (ipList[j] === wantIps[w] || String(ipList[j]).split("/")[0] === wantHost) {
                        return dev;
                    }
                }
            }
        }
    }
    for (let i = 0; i < devNames.length; i++) {
        const dev = devNames[i];
        if (!used[dev] && /^(tun|tap|ppp|vpn)[0-9A-Za-z_-]*$/.test(dev)) return dev;
    }
    return isPhysicalUplink(cur) ? "" : cur;
}

function _pickIpv4Dns(dnsList) {
    const list = Array.isArray(dnsList) ? dnsList : [];
    for (let i = 0; i < list.length; i++) {
        const cand = String(list[i] || "").trim();
        if (isIpv4Address(cand) && cand.indexOf("127.") !== 0 && cand !== "0.0.0.0") return cand;
    }
    return "";
}

function buildActiveCountrySlots(activeTunnels, countryPresets, defaultCountry) {
    const tunnels = Array.isArray(activeTunnels) ? activeTunnels : [];
    const presets = Array.isArray(countryPresets) ? countryPresets : [];
    const presetByUuid = {};
    for (let i = 0; i < presets.length; i++) {
        const p = presets[i];
        if (p && p.profileUuid) presetByUuid[String(p.profileUuid).toLowerCase()] = p;
    }

    const slots = [];
    const seen = {};
    for (let i = 0; i < tunnels.length; i++) {
        const t = tunnels[i];
        if (!t || !t.interface || !IFACE_RE.test(t.interface) || isPhysicalUplink(t.interface)) continue;
        const uuid = String(t.uuid || "").toLowerCase();
        const preset = presetByUuid[uuid];
        const cc = preset && preset.countryCode ? preset.countryCode : inferCountryCode(t.name);
        if (!cc) continue;
        const key = normalizeSlotKey(cc);
        if (seen[key]) continue;
        seen[key] = true;
        slots.push({
            key: key,
            countryCode: cc,
            label: preset ? preset.label : (countryName(cc) + " · " + t.name),
            iface: t.interface,
            dns: _pickIpv4Dns(t.dns),
            uuid: t.uuid
        });
    }

    const defKey = normalizeSlotKey(defaultCountry || "");
    let defSlot = null;
    if (defKey && defKey !== "default") {
        for (let i = 0; i < slots.length; i++) {
            if (slots[i].key === defKey) { defSlot = slots[i]; break; }
        }
    }
    if (!defSlot && slots.length) defSlot = slots[0];
    if (!defSlot && tunnels.length && tunnels[0].interface && IFACE_RE.test(tunnels[0].interface) && !isPhysicalUplink(tunnels[0].interface)) {
        defSlot = {
            key: "default",
            countryCode: "",
            label: tunnels[0].name,
            iface: tunnels[0].interface,
            dns: _pickIpv4Dns(tunnels[0].dns),
            uuid: tunnels[0].uuid
        };
    }
    if (defSlot && !seen["default"]) {
        slots.push({
            key: "default",
            countryCode: defSlot.countryCode,
            label: "Default (" + (defSlot.countryCode || defSlot.label) + ")",
            iface: defSlot.iface,
            dns: defSlot.dns || "",
            uuid: defSlot.uuid
        });
    }
    return slots;
}

function formatBytes(bytes) {
    const n = Number(bytes || 0);
    if (n < 1024) return n + " B";
    if (n < 1024 * 1024) return (n / 1024).toFixed(1) + " KiB";
    if (n < 1024 * 1024 * 1024) return (n / (1024 * 1024)).toFixed(1) + " MiB";
    return (n / (1024 * 1024 * 1024)).toFixed(2) + " GiB";
}

function profileForUuid(profiles, uuid) {
    if (!uuid || !Array.isArray(profiles)) return null;
    return profiles.find(p => p && p.uuid === uuid) || null;
}

function activeSlotForCountry(activeSlots, countryKey) {
    const key = normalizeSlotKey(countryKey || "default");
    const slots = Array.isArray(activeSlots) ? activeSlots : [];
    return slots.find(s => s && s.key === key) || null;
}
