#!/usr/bin/python3 -I
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Privileged VPN helper for nftables kill switch, cgroupv2 app split, and WireGuard stats.

Owned by feature `vpn` (config/vpn.json). Stdlib-only; safe for pkexec invocation.
"""
import argparse
import ipaddress
import json
import os
from pathlib import Path
import pwd
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time

HELPER_PATH = Path('/usr/local/libexec/lme-shell-vpn')
HELPER_VERSION = 5
STATE_DIR = Path('/run/lme-shell-vpn')
STATE_PATH = STATE_DIR / 'state.json'
_HELPER_TRUST_CACHE = {}
_IFACE_RE = re.compile(r'^[A-Za-z0-9_][A-Za-z0-9_.:-]{0,14}$')
_SLOT_KEY_RE = re.compile(r'^[a-z0-9][a-z0-9_]{0,15}$')
_DEFAULT_DNS = '1.1.1.1'
_FWMARK = 0x1e000
_RULE_PRIO = 4790
_ROUTE_TABLE = 51822
_MAX_SLOTS = 16
_MULTI_FWMARK_BASE = 0x1e100
_MULTI_RULE_PRIO_BASE = 4800
_MULTI_TABLE_BASE = 51830
_EXCLUDED_UPLINK_EXACT = frozenset({'lo', 'tailscale0'})
_EXCLUDED_UPLINK_PREFIXES = ('tun', 'tap', 'wg')
_PHYSICAL_IFACE_RE = re.compile(r'^(lo|wl|en|eth|eno|ens|enp|br|virbr|docker|podman)')
_CC_TOKEN_RE = re.compile(r'^[A-Z]{2}$')


def trusted_helper(path=HELPER_PATH, *, fresh=False):
    key = Path(path)
    now = time.monotonic()
    if not fresh:
        cached = _HELPER_TRUST_CACHE.get(key)
        if cached is not None and now - cached[1] < 30.0:
            return cached[0]
    trusted = False
    try:
        if not key.is_symlink() and stat.S_ISREG(key.stat().st_mode):
            trusted = True
            for item in (key, *key.parents):
                info = item.stat()
                if info.st_uid != 0 or info.st_mode & 0o022:
                    trusted = False
                    break
    except OSError:
        trusted = False
    _HELPER_TRUST_CACHE[key] = (trusted, now)
    return trusted


def validate_iface(iface):
    value = str(iface or '').strip()
    if not _IFACE_RE.fullmatch(value):
        raise ValueError(f'Invalid network interface name: {iface!r}')
    return value


def validate_slot_key(key):
    value = str(key or '').strip()
    if not _SLOT_KEY_RE.fullmatch(value):
        raise ValueError(f'Invalid VPN slot key: {key!r}')
    return value


def parse_slot_specs(raw_specs):
    """Parse repeatable `<slot_key>:<iface>[@<dns_ipv4>]` specs into deterministic multi-country slots."""
    if not raw_specs or not isinstance(raw_specs, (list, tuple)):
        raise ValueError('At least one --slot <key>:<iface> is required.')
    if len(raw_specs) > _MAX_SLOTS:
        raise ValueError(f'At most {_MAX_SLOTS} simultaneous country slots are supported.')
    slots = []
    seen_keys = set()
    for idx, spec in enumerate(raw_specs):
        text = str(spec or '').strip()
        if ':' not in text:
            raise ValueError(f'Invalid slot spec (expected <key>:<iface>[@<dns>]): {spec!r}')
        raw_key, raw_rhs = text.split(':', 1)
        if '@' in raw_rhs:
            raw_iface, raw_dns = raw_rhs.split('@', 1)
        else:
            raw_iface, raw_dns = raw_rhs, ''
        key = validate_slot_key(raw_key)
        iface = validate_iface(raw_iface)
        if _is_physical_uplink(iface) or iface == 'tailscale0':
            raise ValueError(f'Refusing physical or tailscale interface as VPN slot target: {iface!r}')
        dns = _DEFAULT_DNS
        if raw_dns.strip():
            dns_addr = ipaddress.IPv4Address(raw_dns.strip())
            if dns_addr.is_loopback or dns_addr.is_unspecified:
                raise ValueError(f'Invalid VPN slot DNS address: {raw_dns!r}')
            dns = str(dns_addr)
        if key in seen_keys:
            raise ValueError(f'Duplicate VPN slot key: {key!r}')
        seen_keys.add(key)
        slots.append({
            'key': key,
            'iface': iface,
            'dns': dns,
            'fwmark': _MULTI_FWMARK_BASE + idx,
            'prio': _MULTI_RULE_PRIO_BASE + idx,
            'table': _MULTI_TABLE_BASE + idx,
        })
    return slots


def build_multi_split_nft(slots, uid, *, block_ipv6=True):
    if not slots:
        raise ValueError('At least one country slot is required.')
    if type(uid) is not int or not 1 <= uid <= 2147483647:
        raise ValueError(f'Invalid uid (must be positive non-root user id): {uid!r}')

    output_rules = []
    dns_nat_rules = []
    ipv6_rules = []
    nat_rules = []
    for slot in slots:
        key = validate_slot_key(slot['key'])
        is_down = bool(slot.get('down'))
        iface = '' if is_down else validate_iface(slot['iface'])
        dns = str(ipaddress.IPv4Address(slot.get('dns') or _DEFAULT_DNS))
        fwmark = int(slot['fwmark'])
        if not 0 < fwmark <= 0xffffffff:
            raise ValueError(f'Invalid fwmark: {fwmark!r}')
        slice_path = f'user.slice/user-{uid}.slice/user@{uid}.service/app.slice/app-lme_vpn_c_{key}.slice'
        mark_hex = f'0x{fwmark:x}'
        output_rules.append(f'        socket cgroupv2 level 5 "{slice_path}" meta mark set {mark_hex}')
        dns_nat_rules.append(
            f'        socket cgroupv2 level 5 "{slice_path}" ip daddr 127.0.0.53 udp dport 53 dnat ip to {dns}:53'
        )
        dns_nat_rules.append(
            f'        socket cgroupv2 level 5 "{slice_path}" ip daddr 127.0.0.53 tcp dport 53 dnat ip to {dns}:53'
        )
        if block_ipv6:
            ipv6_rules.append(
                f'        socket cgroupv2 level 5 "{slice_path}" meta nfproto ipv6 ip6 daddr != {{ ::1, fe80::/10, fc00::/7 }} reject'
            )
        if not is_down:
            nat_rules.append(f'        meta mark {mark_hex} oifname "{iface}" masquerade')

    lines = [
        'add table inet lme_vpn_split',
        'flush table inet lme_vpn_split',
        'table inet lme_vpn_split {',
        '    chain output {',
        '        type route hook output priority mangle; policy accept;',
        *output_rules,
        '    }',
        '    chain output_nat {',
        '        type nat hook output priority dstnat; policy accept;',
        *dns_nat_rules,
        '    }',
    ]
    if ipv6_rules:
        lines.extend([
            '    chain filter_ipv6 {',
            '        type filter hook output priority 0; policy accept;',
            *ipv6_rules,
            '    }',
        ])
    lines.extend([
        '    chain postrouting {',
        '        type nat hook postrouting priority srcnat; policy accept;',
        *nat_rules,
        '    }',
        '}',
    ])
    return '\n'.join(lines) + '\n'


def build_multi_split_route_commands(slots, *, fail_closed=False):
    """Build isolated per-country routing table, ip rule, and sysctl commands (never touches table main)."""
    routes = []
    rules = []
    sysctls = []
    seen_ifaces = set()
    for slot in slots:
        is_down = bool(slot.get('down'))
        table = int(slot['table'])
        prio = int(slot['prio'])
        fwmark = int(slot['fwmark'])
        if is_down:
            routes.append(['ip', 'route', 'replace', 'blackhole', 'default', 'metric', '10000', 'table', str(table)])
            rules.append(['ip', 'rule', 'add', 'prio', str(prio), 'fwmark', f'0x{fwmark:x}', 'lookup', str(table)])
            continue
        iface = validate_iface(slot['iface'])
        routes.append(['ip', 'route', 'replace', 'default', 'dev', iface, 'table', str(table)])
        if fail_closed:
            routes.append(['ip', 'route', 'replace', 'blackhole', 'default', 'metric', '10000', 'table', str(table)])
        rules.append(['ip', 'rule', 'add', 'prio', str(prio), 'fwmark', f'0x{fwmark:x}', 'lookup', str(table)])
        if iface not in seen_ifaces:
            seen_ifaces.add(iface)
            sysctls.append(['sysctl', '-w', f'net.ipv4.conf.{iface}.rp_filter=2'])
            sysctls.append(['sysctl', '-w', f'net.ipv4.conf.{iface}.src_valid_mark=1'])
            sysctls.append(['sysctl', '-w', f'net.ipv4.conf.{iface}.route_localnet=1'])
    return {
        'routes': routes,
        'rules': rules,
        'sysctls': sysctls,
        'commands': [*routes, *rules, *sysctls],
    }


def build_killswitch_nft(
    iface,
    endpoint_ip='',
    endpoint_port=0,
    endpoint_proto='udp',
    allow_lan=True,
    allow_tailscale=True,
):
    iface_clean = validate_iface(iface)
    proto = str(endpoint_proto or 'udp').lower()
    if proto not in ('udp', 'tcp'):
        raise ValueError(f'Unsupported endpoint protocol: {endpoint_proto!r}')
    port = int(endpoint_port or 0)
    if not 0 <= port <= 65535:
        raise ValueError(f'Invalid endpoint port: {endpoint_port!r}')

    endpoint_rule = ''
    ep = str(endpoint_ip or '').strip()
    if ep:
        addr = ipaddress.ip_address(ep)
        family = 'ip' if addr.version == 4 else 'ip6'
        port_part = f' {proto} dport {port}' if port > 0 else ''
        endpoint_rule = f'        {family} daddr {addr}{port_part} accept'

    lines = [
        'add table inet lme_vpn',
        'flush table inet lme_vpn',
        'table inet lme_vpn {',
        '    chain output {',
        '        type filter hook output priority 0; policy drop;',
        '        oifname "lo" accept',
    ]
    if allow_lan:
        lines.extend([
            '        ip daddr { 10.0.0.0/8, 172.16.0.0/12, 192.168.0.0/16, 169.254.0.0/16 } accept',
            '        ip6 daddr { fc00::/7, fe80::/10 } accept',
            '        udp sport 68 udp dport 67 accept',
            '        udp sport 546 udp dport 547 accept',
        ])
    if allow_tailscale:
        lines.extend([
            '        oifname "tailscale0" accept',
            '        ip daddr 100.64.0.0/10 accept',
        ])
    if endpoint_rule:
        lines.append(endpoint_rule)
    lines.extend([
        f'        oifname "{iface_clean}" accept',
        '    }',
        '}',
    ])
    return '\n'.join(lines) + '\n'


def build_app_split_nft(mode, uid, fwmark=_FWMARK):
    mode_clean = str(mode or '').strip()
    if mode_clean not in ('bypass', 'vpn-only'):
        raise ValueError(f'Unsupported app split mode: {mode!r}')
    if type(uid) is not int or not 0 <= uid <= 2147483647:
        raise ValueError(f'Invalid uid: {uid!r}')
    if type(fwmark) is not int or not 0 < fwmark <= 0xffffffff:
        raise ValueError(f'Invalid fwmark: {fwmark!r}')

    slice_path = f'user.slice/user-{uid}.slice/user@{uid}.service/app.slice/app-lme_vpn_{mode_clean}.slice'
    mark_hex = f'0x{fwmark:x}'
    lines = [
        'add table inet lme_vpn_split',
        'flush table inet lme_vpn_split',
        'table inet lme_vpn_split {',
        '    chain output {',
        '        type route hook output priority mangle; policy accept;',
        f'        socket cgroupv2 level 5 "{slice_path}" meta mark set {mark_hex}',
        '    }',
        '}',
    ]
    return '\n'.join(lines) + '\n'


def parse_wg_dump(text, iface=''):
    lines = [line for line in str(text or '').splitlines() if line.strip()]
    result = {'interface': iface, 'listenPort': 0, 'peers': []}
    if not lines:
        return result
    # `wg show all dump` prepends the interface column: 5-col iface rows, 9-col peer rows.
    # `wg show <iface> dump` omits it: 4-col iface rows, 8-col peer rows.
    for row in lines:
        fields = row.split('\t')
        if len(fields) == 5:
            if not result['listenPort'] and fields[3].isdigit():
                result['listenPort'] = int(fields[3])
            continue
        if len(fields) == 4:
            if not result['listenPort'] and fields[2].isdigit():
                result['listenPort'] = int(fields[2])
            continue
        if len(fields) == 9:
            peer_iface = fields[0].strip()
            offset = 1
        elif len(fields) == 8:
            peer_iface = iface
            offset = 0
        else:
            continue
        pub = fields[offset].strip()
        # fields[offset + 1] is preshared-key — NEVER read or emit it.
        endpoint = '' if fields[offset + 2] == '(none)' else fields[offset + 2].strip()
        allowed = [] if fields[offset + 3] == '(none)' else [item.strip() for item in fields[offset + 3].split(',') if item.strip()]
        handshake = int(fields[offset + 4]) if fields[offset + 4].isdigit() else 0
        rx_bytes = int(fields[offset + 5]) if fields[offset + 5].isdigit() else 0
        tx_bytes = int(fields[offset + 6]) if fields[offset + 6].isdigit() else 0
        peer_entry = {
            'publicKeyPrefix': pub[:12],
            'endpoint': endpoint,
            'allowedIps': allowed,
            'latestHandshake': handshake,
            'rxBytes': rx_bytes,
            'txBytes': tx_bytes,
        }
        if peer_iface:
            peer_entry['interface'] = peer_iface
        result['peers'].append(peer_entry)
    return result


def select_uplink_route(routes_json, vpn_iface=''):
    """Select the lowest-metric default route on a physical uplink interface."""
    if isinstance(routes_json, str):
        raw = routes_json.strip()
        if not raw:
            return None
        try:
            routes = json.loads(raw)
        except json.JSONDecodeError:
            return None
    elif isinstance(routes_json, list):
        routes = routes_json
    else:
        return None
    if not isinstance(routes, list):
        return None

    vpn_clean = str(vpn_iface or '').strip()
    candidates = []
    for idx, entry in enumerate(routes):
        if not isinstance(entry, dict):
            continue
        dst = entry.get('dst')
        if dst is not None and dst not in ('default', '0.0.0.0/0', '::/0'):
            continue
        dev = str(entry.get('dev') or '').strip()
        if not dev:
            continue
        if vpn_clean and dev == vpn_clean:
            continue
        if dev in _EXCLUDED_UPLINK_EXACT or dev.startswith(_EXCLUDED_UPLINK_PREFIXES):
            continue
        metric_raw = entry.get('metric', 0)
        try:
            metric = int(metric_raw) if metric_raw is not None else 0
        except (TypeError, ValueError):
            metric = 0
        gateway = str(entry.get('gateway') or '').strip()
        candidates.append((metric, idx, {'dev': dev, 'gateway': gateway}))

    if not candidates:
        return None
    candidates.sort(key=lambda item: (item[0], item[1]))
    return candidates[0][2]


def resolve_uid(cli_uid=None, env=None):
    """Resolve target UID for split-tunneling, honoring PKEXEC_UID when --uid is omitted."""
    environ = os.environ if env is None else env
    pkexec_raw = str(environ.get('PKEXEC_UID') or '').strip()
    pkexec_uid = None
    if pkexec_raw:
        try:
            pkexec_uid = int(pkexec_raw)
        except ValueError as exc:
            raise ValueError(f'Invalid PKEXEC_UID: {pkexec_raw!r}') from exc
        if not 0 < pkexec_uid <= 2147483647:
            raise ValueError(f'PKEXEC_UID must be a positive integer: {pkexec_raw!r}')

    if cli_uid is not None:
        if type(cli_uid) is not int or not 0 <= cli_uid <= 2147483647:
            raise ValueError(f'Invalid uid: {cli_uid!r}')
        if pkexec_uid is not None and cli_uid != pkexec_uid:
            raise ValueError(f'Refusing mismatched --uid {cli_uid} under PKEXEC_UID={pkexec_uid}')
        return cli_uid

    if pkexec_uid is not None:
        return pkexec_uid

    uid = os.getuid()
    if uid <= 0:
        raise ValueError('Refusing to apply split-tunneling for uid <= 0 without explicit --uid 0')
    return uid


def _default_state():
    return {
        'killSwitchMode': 'off',
        'allowTailscale': True,
        'killSwitchIface': '',
        'appSplitMode': 'off',
        'appSplitIface': '',
        'appSplitUid': 0,
        'appSplitSlots': [],
        'appSplitDownSlots': [],
        'appSplitFailClosed': False,
        'appSplitBlockIpv6': True,
    }


def _read_state(path=None):
    state = _default_state()
    target = Path(STATE_PATH if path is None else path)
    try:
        data = json.loads(target.read_text(encoding='utf-8'))
    except (OSError, json.JSONDecodeError):
        return state
    if not isinstance(data, dict):
        return state
    for key in state:
        if key in data:
            state[key] = data[key]
    return state


def _write_state(updates, path=None):
    target = Path(STATE_PATH if path is None else path)
    state = _read_state(target)
    state.update(updates)
    target.parent.mkdir(parents=True, exist_ok=True)
    os.chmod(target.parent, 0o755)
    fd, tmp_name = tempfile.mkstemp(dir=target.parent, prefix='.state-', suffix='.tmp')
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as fh:
            json.dump(state, fh)
            fh.write('\n')
        os.chmod(tmp_name, 0o644)
        os.replace(tmp_name, target)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise
    return state


def _run(argv, *, stdin_text=None, timeout=15):
    return subprocess.run(argv, input=stdin_text, capture_output=True, text=True, timeout=timeout)


def _table_exists(nft_bin, table_name):
    if not nft_bin:
        return False
    try:
        res = _run([nft_bin, 'list', 'table', 'inet', table_name])
        return res.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def _read_installed_helper_version(path=HELPER_PATH):
    try:
        head = Path(path).read_text(encoding='utf-8', errors='replace')[:4096]
    except OSError:
        return 0
    match = re.search(r'^HELPER_VERSION\s*=\s*([0-9]+)', head, re.M)
    return int(match.group(1)) if match else 0


def _ip_rule_has_split_mark():
    ip_bin = shutil.which('ip')
    if not ip_bin:
        return False
    try:
        res = _run([ip_bin, 'rule', 'show'])
    except (OSError, subprocess.SubprocessError):
        return False
    if res.returncode != 0:
        return False
    return bool(re.search(r'\bfwmark\s+0x1e(?:000|10[0-9a-f])\b', res.stdout, re.I))


def _status():
    nft_bin = shutil.which('nft')
    wg_bin = shutil.which('wg')
    state = _read_state()
    installed = trusted_helper()
    installed_ver = _read_installed_helper_version() if installed else 0
    if os.geteuid() == 0:
        ks_active = _table_exists(nft_bin, 'lme_vpn')
        split_active = _table_exists(nft_bin, 'lme_vpn_split')
    else:
        # `nft list table` requires CAP_NET_ADMIN; unprivileged callers check root-owned state.json
        # plus world-readable `ip rule show` so UI status is accurate without root.
        ks_active = state['killSwitchMode'] != 'off'
        split_active = state['appSplitMode'] != 'off' and _ip_rule_has_split_mark()
    return {
        'helperPath': str(HELPER_PATH),
        'helperInstalled': installed,
        'helperVersion': installed_ver,
        'expectedHelperVersion': HELPER_VERSION,
        'helperOutdated': bool(installed and installed_ver < HELPER_VERSION),
        'killSwitchActive': ks_active,
        'killSwitchMode': state['killSwitchMode'],
        'allowTailscale': bool(state['allowTailscale']),
        'appSplitActive': split_active,
        'appSplitMode': state['appSplitMode'],
        'appSplitIface': state['appSplitIface'],
        'appSplitSlots': state['appSplitSlots'] if isinstance(state['appSplitSlots'], list) else [],
        'appSplitFailClosed': bool(state['appSplitFailClosed']),
        'nftAvailable': bool(nft_bin),
        'wgAvailable': bool(wg_bin),
    }


_NM_LIST_FIELDS = 'UUID,TYPE,NAME,DEVICE,STATE,ACTIVE-PATH,SLAVE'
_NM_DETAIL_FIELDS = (
    'connection.uuid,connection.id,connection.interface-name,connection.autoconnect,'
    'vpn.service-type,ipv4.method,ipv4.never-default,ipv4.routes,ipv4.dns,'
    'ipv4.dns-search,ipv4.dns-priority,ipv6.method,ipv6.never-default,IP4.ADDRESS,IP4.DNS'
)
_NM_DEVICE_FIELDS = 'GENERAL.DEVICE,IP4.ADDRESS,IP6.ADDRESS'


def _read_optional_cmd(argv, timeout=3):
    try:
        res = _run(argv, timeout=timeout)
        return res.stdout if res.returncode == 0 else ''
    except (OSError, subprocess.SubprocessError):
        return ''


def _read_sysfs_iface_stats(ifaces):
    stats = {}
    for iface in ifaces:
        if not _IFACE_RE.fullmatch(iface):
            continue
        base = Path('/sys/class/net') / iface / 'statistics'
        try:
            rx = int((base / 'rx_bytes').read_text(encoding='utf-8').strip())
            tx = int((base / 'tx_bytes').read_text(encoding='utf-8').strip())
            stats[iface] = {'rxBytes': rx, 'txBytes': tx}
        except (OSError, ValueError):
            continue
    return stats


def _list_nm_vpn_plugins():
    plugin_dir = Path('/usr/lib/NetworkManager/VPN')
    try:
        names = sorted(p.name for p in plugin_dir.iterdir() if p.name.endswith('.name'))
    except OSError:
        return []
    out = []
    for name in names:
        cleaned = re.sub(r'^nm-', '', name)
        cleaned = re.sub(r'-service\.name$', '', cleaned)
        if cleaned:
            out.append(cleaned)
    return out


def _snapshot(include_static=False, providers=None):
    """Collect VPN profiles, device IPs, DNS, sysfs counters, providers, and helper status in one call."""
    import concurrent.futures

    nmcli_bin = shutil.which('nmcli')
    if not nmcli_bin:
        return {'ok': False, 'error': 'nmcli unavailable', 'helperStatus': _status()}

    resolvectl_bin = shutil.which('resolvectl')
    static_info = {}
    if include_static:
        has_ts = bool(shutil.which('tailscale'))
        has_mv = bool(shutil.which('mullvad'))
        has_o3 = bool(shutil.which('openvpn3'))
        static_info = {
            'uid': os.getuid(),
            'plugins': _list_nm_vpn_plugins(),
            'hasTailscale': has_ts,
            'hasMullvad': has_mv,
            'hasOpenvpn3': has_o3,
        }
        active_providers = {
            name for name, present in (('tailscale', has_ts), ('mullvad', has_mv), ('openvpn3', has_o3)) if present
        }
    else:
        active_providers = set(providers or ())

    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        f_list = pool.submit(_run, [nmcli_bin, '-t', '-f', _NM_LIST_FIELDS, 'connection', 'show'])
        f_dev = pool.submit(_run, [nmcli_bin, '-t', '-m', 'multiline', '-f', _NM_DEVICE_FIELDS, 'device', 'show'])
        f_res = pool.submit(_read_optional_cmd, [resolvectl_bin, 'status']) if resolvectl_bin else None
        f_status = pool.submit(_status)
        f_ts = pool.submit(_read_optional_cmd, ['tailscale', 'status', '--json']) if 'tailscale' in active_providers else None
        f_mv = pool.submit(_read_optional_cmd, ['mullvad', 'status']) if 'mullvad' in active_providers else None
        f_o3 = pool.submit(_read_optional_cmd, ['openvpn3', 'sessions-list']) if 'openvpn3' in active_providers else None

        list_res = f_list.result()
        if list_res.returncode != 0:
            err = (list_res.stderr or list_res.stdout or 'nmcli unavailable').strip()
            return {'ok': False, 'error': err, 'helperStatus': f_status.result(), **static_info}

        raw_list = list_res.stdout or ''
        vpn_uuids = []
        active_ifaces = []
        for line in raw_list.splitlines():
            parts = _split_nmcli_terse(line)
            if len(parts) < 5:
                continue
            uuid, kind, _name, dev, st = parts[0], parts[1].lower(), parts[2], parts[3], parts[4].lower()
            if kind in ('vpn', 'wireguard') and uuid:
                vpn_uuids.append(uuid)
                if st in ('activated', 'activating') and dev and dev != '--' and dev not in active_ifaces:
                    active_ifaces.append(dev)

        raw_details = ''
        if vpn_uuids:
            det_argv = [nmcli_bin, '-t', '-m', 'multiline', '-f', _NM_DETAIL_FIELDS, 'connection', 'show']
            for u in vpn_uuids:
                det_argv.extend(['uuid', u])
            det_res = _run(det_argv)
            if det_res.returncode == 0:
                raw_details = det_res.stdout or ''

        dev_res = f_dev.result()
        raw_dev = dev_res.stdout if dev_res.returncode == 0 else ''
        for line in raw_dev.splitlines():
            if line.startswith('GENERAL.DEVICE:'):
                dev = line.split(':', 1)[1].strip()
                if dev and dev not in active_ifaces and re.match(r'^(?:wg|tun|tap)', dev):
                    active_ifaces.append(dev)

        result = {
            'ok': True,
            'rawList': raw_list,
            'rawDetails': raw_details,
            'rawDev': raw_dev,
            'rawResolvectl': f_res.result() if f_res else '',
            'sysfsStats': _read_sysfs_iface_stats(active_ifaces),
            'tailscaleRaw': f_ts.result() if f_ts else '',
            'mullvadRaw': f_mv.result() if f_mv else '',
            'openvpn3Raw': f_o3.result() if f_o3 else '',
            'helperStatus': f_status.result(),
        }
        result.update(static_info)
        return result


def _require_root():
    if os.geteuid() != 0:
        raise PermissionError('This VPN kernel operation requires administrator privileges.')


def _ensure_slice_cgroups(slice_paths, *, cgroup_root=Path('/sys/fs/cgroup')):
    """Pre-create user cgroupv2 slice directories before loading nft `socket cgroupv2` rules.

    nftables resolves cgroupv2 paths to kernel inodes at load time; systemd reuses the same
    directory and inode when `systemd-run --user --scope --slice=...` later attaches scopes.
    """
    for rel in slice_paths:
        target = Path(cgroup_root) / rel
        parent = target.parent
        if parent.is_symlink() or not parent.is_dir():
            raise RuntimeError(f'User cgroupv2 parent slice not found: {parent}')
        if target.is_symlink():
            raise RuntimeError(f'Refusing symlink cgroupv2 slice path: {target}')
        if not target.exists():
            target.mkdir(mode=0o755, exist_ok=True)
            try:
                pstat = parent.stat()
                os.chown(target, pstat.st_uid, pstat.st_gid, follow_symlinks=False)
            except OSError:
                pass


def _apply_nft(script):
    nft_bin = shutil.which('nft')
    if not nft_bin:
        raise FileNotFoundError('nftables (nft) is not installed.')
    res = _run([nft_bin, '-f', '-'], stdin_text=script)
    if res.returncode != 0:
        raise RuntimeError(res.stderr.strip() or 'nftables failed to apply rules')


def _delete_table(table_name):
    nft_bin = shutil.which('nft')
    if not nft_bin:
        return
    if _table_exists(nft_bin, table_name):
        res = _run([nft_bin, 'delete', 'table', 'inet', table_name])
        if res.returncode != 0:
            raise RuntimeError(res.stderr.strip() or f'Failed to delete table {table_name}')


_SHADOW_PRIO_OFFSET = 32


def _clear_ip_rule(*, include_shadow=True):
    ip_bin = shutil.which('ip')
    if not ip_bin:
        return
    # Clean current rules + legacy 5190/5200..5209 without ever touching Tailscale's 5210..5270.
    lines = [f'rule del prio {prio}' for prio in (_RULE_PRIO, 5190, *range(5200, 5210))]
    lines.extend(f'rule del prio {_MULTI_RULE_PRIO_BASE + idx}' for idx in range(_MAX_SLOTS))
    if include_shadow:
        lines.append(f'rule del prio {_RULE_PRIO + _SHADOW_PRIO_OFFSET}')
        lines.extend(
            f'rule del prio {_MULTI_RULE_PRIO_BASE + _SHADOW_PRIO_OFFSET + idx}'
            for idx in range(_MAX_SLOTS)
        )
    _run([ip_bin, '-force', '-batch', '-'], stdin_text='\n'.join(lines) + '\n')


def _clear_shadow_rules():
    ip_bin = shutil.which('ip')
    if not ip_bin:
        return
    lines = [f'rule del prio {_RULE_PRIO + _SHADOW_PRIO_OFFSET}']
    lines.extend(
        f'rule del prio {_MULTI_RULE_PRIO_BASE + _SHADOW_PRIO_OFFSET + idx}'
        for idx in range(_MAX_SLOTS)
    )
    _run([ip_bin, '-force', '-batch', '-'], stdin_text='\n'.join(lines) + '\n')


def _flush_route_table(table_id=_ROUTE_TABLE):
    ip_bin = shutil.which('ip')
    if not ip_bin:
        return
    for family_args in ([], ['-6']):
        res = _run([ip_bin, *family_args, 'route', 'flush', 'table', str(table_id)])
        if res.returncode != 0:
            err = (res.stderr or '').strip()
            if 'No such' not in err and 'does not exist' not in err:
                raise RuntimeError(err or f'Failed to flush route table {table_id}')


def _flush_all_split_tables():
    ip_bin = shutil.which('ip')
    if not ip_bin:
        return
    tables = [_ROUTE_TABLE, *(_MULTI_TABLE_BASE + idx for idx in range(_MAX_SLOTS))]
    v4_lines = [f'route flush table {tid}' for tid in tables]
    v6_lines = [f'route flush table {tid}' for tid in tables]
    _run([ip_bin, '-force', '-batch', '-'], stdin_text='\n'.join(v4_lines) + '\n')
    _run([ip_bin, '-6', '-force', '-batch', '-'], stdin_text='\n'.join(v6_lines) + '\n')


def _query_default_uplink(ip_bin, vpn_iface='', *, ipv6=False):
    if not ip_bin:
        return None
    argv = [ip_bin, '-6', '-j', 'route', 'show', 'default'] if ipv6 else [ip_bin, '-j', 'route', 'show', 'default']
    try:
        res = _run(argv)
    except (OSError, subprocess.SubprocessError):
        return None
    if res.returncode != 0:
        return None
    return select_uplink_route(res.stdout, vpn_iface=vpn_iface)


def _format_default_route_cmd(dev, gateway='', *, ipv6=False):
    cmd = ['ip', '-6'] if ipv6 else ['ip']
    cmd.extend(['route', 'replace', 'default'])
    if gateway:
        cmd.extend(['via', gateway])
    cmd.extend(['dev', dev, 'table', str(_ROUTE_TABLE)])
    return cmd


def _build_split_route_commands(mode, iface_clean, ip_bin, *, dry_run=False):
    if mode == 'vpn-only':
        return (
            [_format_default_route_cmd(iface_clean, ipv6=False)],
            [_format_default_route_cmd(iface_clean, ipv6=True)],
        )

    uplink4 = _query_default_uplink(ip_bin, vpn_iface=iface_clean, ipv6=False)
    if uplink4 is None:
        if not dry_run:
            raise RuntimeError('No physical uplink default route found for bypass mode.')
        v4_cmds = [_format_default_route_cmd('<uplink>', ipv6=False)]
    else:
        v4_cmds = [_format_default_route_cmd(uplink4['dev'], uplink4['gateway'], ipv6=False)]

    v6_cmds = []
    uplink6 = _query_default_uplink(ip_bin, vpn_iface=iface_clean, ipv6=True)
    if uplink6 is not None:
        v6_cmds.append(_format_default_route_cmd(uplink6['dev'], uplink6['gateway'], ipv6=True))
    return v4_cmds, v6_cmds


def _apply_split(mode, uid, iface='', dry_run=False):
    iface_clean = validate_iface(iface) if str(iface or '').strip() else ''
    if mode == 'vpn-only' and not iface_clean:
        raise ValueError('--iface is required when --mode vpn-only')

    nft_script = build_app_split_nft(mode, uid, _FWMARK)
    rule_cmd = ['ip', 'rule', 'add', 'prio', str(_RULE_PRIO), 'fwmark', f'0x{_FWMARK:x}', 'lookup', str(_ROUTE_TABLE)]
    ip_bin = shutil.which('ip')

    if dry_run:
        v4_cmds, v6_cmds = _build_split_route_commands(mode, iface_clean, ip_bin, dry_run=True)
        route_cmds = v4_cmds + v6_cmds
        return {
            'ok': True,
            'dryRun': True,
            'mode': mode,
            'uid': uid,
            'iface': iface_clean,
            'nft': nft_script,
            'ip_rule': rule_cmd,
            'routes': route_cmds,
            'commands': [rule_cmd, *route_cmds],
        }

    _require_root()
    if not ip_bin:
        raise FileNotFoundError('iproute2 (ip) is not installed.')
    v4_cmds, v6_cmds = _build_split_route_commands(mode, iface_clean, ip_bin, dry_run=False)
    slice_path = f'user.slice/user-{uid}.slice/user@{uid}.service/app.slice/app-lme_vpn_{mode}.slice'
    _ensure_slice_cgroups([slice_path])
    _apply_nft(nft_script)
    try:
        for cmd in v4_cmds:
            res = _run([ip_bin, *cmd[1:]])
            if res.returncode != 0:
                raise RuntimeError(res.stderr.strip() or f'Failed to populate route table {_ROUTE_TABLE}')
        for cmd in v6_cmds:
            _run([ip_bin, *cmd[1:]])
        # Insert shadow rule first so marked traffic never fails open while canonical rules swap.
        shadow_rule = ['rule', 'add', 'prio', str(_RULE_PRIO + _SHADOW_PRIO_OFFSET), 'fwmark', f'0x{_FWMARK:x}', 'lookup', str(_ROUTE_TABLE)]
        res = _run([ip_bin, *shadow_rule])
        if res.returncode != 0:
            raise RuntimeError(res.stderr.strip() or 'Failed to add shadow fwmark ip rule')
        _clear_ip_rule(include_shadow=False)
        res = _run([ip_bin, *rule_cmd[1:]])
        if res.returncode != 0:
            raise RuntimeError(res.stderr.strip() or 'Failed to add fwmark ip rule')
        _clear_shadow_rules()
    except Exception:
        try:
            _clear_ip_rule()
        except Exception:
            pass
        try:
            _flush_route_table(_ROUTE_TABLE)
        except Exception:
            pass
        try:
            _delete_table('lme_vpn_split')
        except Exception:
            pass
        raise
    _write_state({
        'appSplitMode': mode,
        'appSplitIface': iface_clean,
        'appSplitUid': uid,
        'appSplitSlots': [],
        'appSplitDownSlots': [],
        'appSplitFailClosed': False,
    })
    return {'ok': True, 'dryRun': False, 'mode': mode, 'uid': uid, 'iface': iface_clean, 'appSplitActive': True}


def _apply_multi_split(
    raw_specs,
    uid,
    *,
    fail_closed=False,
    block_ipv6=True,
    auto_revert_seconds=0,
    dry_run=False,
    preserved_down_slots=None,
):
    slots = parse_slot_specs(raw_specs)
    active_keys = {s['key'] for s in slots}
    down_keys = []
    for raw_down in (preserved_down_slots or []):
        key = validate_slot_key((raw_down or {}).get('key', ''))
        if key in active_keys or key in down_keys:
            continue
        idx = len(slots)
        if idx >= _MAX_SLOTS:
            break
        down_keys.append(key)
        slots.append({
            'key': key,
            'iface': str((raw_down or {}).get('iface') or '').strip(),
            'dns': str((raw_down or {}).get('dns') or _DEFAULT_DNS),
            'fwmark': _MULTI_FWMARK_BASE + idx,
            'prio': _MULTI_RULE_PRIO_BASE + idx,
            'table': _MULTI_TABLE_BASE + idx,
            'down': True,
        })
    if fail_closed and not block_ipv6:
        raise ValueError('--fail-closed requires IPv6 blocking (--block-ipv6)')
    if auto_revert_seconds and not (5 <= int(auto_revert_seconds) <= 300):
        raise ValueError('--auto-revert-seconds must be between 5 and 300')
    nft_script = build_multi_split_nft(slots, uid, block_ipv6=block_ipv6)
    plan = build_multi_split_route_commands(slots, fail_closed=fail_closed)

    if dry_run:
        return {
            'ok': True,
            'dryRun': True,
            'mode': 'inclusive',
            'uid': uid,
            'failClosed': bool(fail_closed),
            'blockIpv6': bool(block_ipv6),
            'slots': slots,
            'nft': nft_script,
            'routes': plan['routes'],
            'rules': plan['rules'],
            'sysctls': plan['sysctls'],
            'commands': plan['commands'],
        }

    _require_root()
    ip_bin = shutil.which('ip')
    if not ip_bin:
        raise FileNotFoundError('iproute2 (ip) is not installed.')
    sysctl_bin = shutil.which('sysctl')

    # Apply target routes & nftables BEFORE removing stale rules/tables to avoid a fail-open window.
    slice_paths = [
        f'user.slice/user-{uid}.slice/user@{uid}.service/app.slice/app-lme_vpn_c_{slot["key"]}.slice'
        for slot in slots
    ]
    _ensure_slice_cgroups(slice_paths)
    active_tables = {int(slot['table']) for slot in slots}
    try:
        for cmd in plan['routes']:
            res = _run([ip_bin, *cmd[1:]])
            if res.returncode != 0:
                raise RuntimeError(res.stderr.strip() or f'Failed to populate route: {" ".join(cmd)}')
        _apply_nft(nft_script)
        # Insert shadow rules before deleting canonical rules so live marked packets never fail open to table main.
        for slot in slots:
            shadow_cmd = [
                ip_bin, 'rule', 'add', 'prio', str(int(slot['prio']) + _SHADOW_PRIO_OFFSET),
                'fwmark', f"0x{int(slot['fwmark']):x}", 'lookup', str(int(slot['table'])),
            ]
            res = _run(shadow_cmd)
            if res.returncode != 0:
                raise RuntimeError(res.stderr.strip() or f'Failed to add shadow ip rule: {" ".join(shadow_cmd)}')
        _clear_ip_rule(include_shadow=False)
        for cmd in plan['rules']:
            res = _run([ip_bin, *cmd[1:]])
            if res.returncode != 0:
                raise RuntimeError(res.stderr.strip() or f'Failed to add ip rule: {" ".join(cmd)}')
        _clear_shadow_rules()
        for table in range(_MULTI_TABLE_BASE, _MULTI_TABLE_BASE + _MAX_SLOTS):
            if table not in active_tables:
                _flush_route_table(table)
        _flush_route_table(_ROUTE_TABLE)
        if sysctl_bin:
            for cmd in plan['sysctls']:
                _run([sysctl_bin, *cmd[1:]])
    except Exception:
        if fail_closed:
            # Fail closed on error: keep nftables, ensure every slot table has a blackhole fallback,
            # and re-install fwmark rules so marked traffic cannot fall through to table main.
            for slot in slots:
                try:
                    _run([ip_bin, 'route', 'replace', 'blackhole', 'default', 'metric', '10000', 'table', str(slot['table'])])
                except Exception:
                    pass
            for cmd in plan['rules']:
                try:
                    _run([ip_bin, *cmd[1:]])
                except Exception:
                    pass
        else:
            for fn in (_clear_ip_rule, _flush_all_split_tables, lambda: _delete_table('lme_vpn_split')):
                try:
                    fn()
                except Exception:
                    pass
        raise

    _write_state({
        'appSplitMode': 'inclusive',
        'appSplitIface': slots[0]['iface'],
        'appSplitUid': uid,
        'appSplitSlots': slots,
        'appSplitDownSlots': sorted(down_keys),
        'appSplitFailClosed': bool(fail_closed),
        'appSplitBlockIpv6': bool(block_ipv6),
    })
    if auto_revert_seconds:
        # Optional dead-man switch for safe manual live testing.
        subprocess.Popen(
            ['/bin/sh', '-c', f'sleep {int(auto_revert_seconds)} && /usr/bin/python3 -I {HELPER_PATH} split-clear >/dev/null 2>&1 || true'],
            start_new_session=True,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    return {
        'ok': True,
        'dryRun': False,
        'mode': 'inclusive',
        'uid': uid,
        'failClosed': bool(fail_closed),
        'slots': slots,
        'appSplitActive': True,
    }


def _is_physical_uplink(iface):
    dev = str(iface or '').strip()
    return not dev or bool(_PHYSICAL_IFACE_RE.match(dev))


def _resolve_vpn_iface(vpn, dev_ips, used):
    cur = str(vpn.get('interface') or '').strip()
    if vpn.get('kind') == 'wireguard' and cur and not _is_physical_uplink(cur):
        return cur
    if cur and not _is_physical_uplink(cur) and cur != 'tailscale0':
        return cur
    want_ips = [str(ip).split('/')[0] for ip in (vpn.get('activeIp4') or []) if ip]
    for dev, ip_list in (dev_ips or {}).items():
        if _is_physical_uplink(dev) or dev == 'tailscale0':
            continue
        dev_hosts = {str(ip).split('/')[0] for ip in (ip_list or [])}
        if any(w in dev_hosts for w in want_ips):
            return dev
    for dev in (dev_ips or {}):
        if dev not in used and re.match(r'^(tun|tap|ppp|vpn)[0-9A-Za-z_-]*$', dev):
            return dev
    return ''


def _pick_ipv4_dns(dns_list):
    for raw in dns_list or []:
        try:
            addr = ipaddress.IPv4Address(str(raw).strip())
            if not addr.is_loopback and not addr.is_unspecified:
                return str(addr)
        except ValueError:
            continue
    return _DEFAULT_DNS


def _infer_cc_from_vpn_name(name):
    tokens = [t for t in re.split(r'[^A-Za-z0-9]+', str(name or '')) if t]
    for tok in tokens:
        up = tok.upper()
        if _CC_TOKEN_RE.fullmatch(up) and up not in ('WG', 'NM', 'IP', 'UP', 'TO'):
            return 'gb' if up == 'UK' else up.lower()
    return ''


def compute_reconcile_slot_specs(settings, active_vpns, dev_ips):
    """Compute deterministic `<key>:<iface>@<dns>` slot specs from user settings and active NM tunnels."""
    if not isinstance(settings, dict):
        return []
    mode = str(settings.get('vpnSplitMode') or 'off').strip()
    if mode not in ('inclusive', 'vpn-only'):
        return []

    presets = settings.get('vpnCountryPresets')
    preset_by_uuid = {}
    if isinstance(presets, list):
        for p in presets:
            if isinstance(p, dict) and p.get('profileUuid'):
                preset_by_uuid[str(p['profileUuid']).strip().lower()] = p

    slots = []
    seen_keys = set()
    used_ifaces = set()
    for vpn in active_vpns or []:
        if not isinstance(vpn, dict):
            continue
        iface = _resolve_vpn_iface(vpn, dev_ips, used_ifaces)
        if not iface or _is_physical_uplink(iface) or not _IFACE_RE.fullmatch(iface):
            continue
        used_ifaces.add(iface)
        uuid = str(vpn.get('uuid') or '').strip().lower()
        preset = preset_by_uuid.get(uuid)
        cc = str((preset or {}).get('countryCode') or '').strip().lower()
        if not cc:
            cc = _infer_cc_from_vpn_name(vpn.get('name') or '')
        if not cc or not _SLOT_KEY_RE.fullmatch(cc) or cc in seen_keys:
            continue
        seen_keys.add(cc)
        dns = _pick_ipv4_dns(vpn.get('activeDns') or [])
        slots.append((cc, iface, dns))

    if not slots:
        return []

    def_cc = str(settings.get('vpnDefaultCountry') or '').strip().lower()
    def_entry = next((s for s in slots if s[0] == def_cc), None) or slots[0]
    if 'default' not in seen_keys:
        slots.append(('default', def_entry[1], def_entry[2]))
    return [f'{k}:{iface}@{dns}' for k, iface, dns in slots]


def _discover_reconcile_uid(cli_uid=None):
    if cli_uid is not None:
        return resolve_uid(cli_uid)
    pkexec_raw = str(os.environ.get('PKEXEC_UID') or '').strip()
    if pkexec_raw.isdigit() and int(pkexec_raw) > 0:
        return int(pkexec_raw)
    state = _read_state()
    if int(state.get('appSplitUid') or 0) > 0:
        return int(state['appSplitUid'])
    # Scan desktop user accounts (uid >= 1000) for an lme-shell settings.json with inclusive mode.
    for entry in pwd.getpwall():
        if entry.pw_uid < 1000 or entry.pw_uid >= 65534:
            continue
        cfg = Path(entry.pw_dir) / '.config/lme-shell/settings.json'
        try:
            if cfg.is_symlink():
                continue
            fd = os.open(cfg, os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0))
            try:
                st = os.fstat(fd)
                if not stat.S_ISREG(st.st_mode) or st.st_size > 1048576:
                    continue
                if os.geteuid() == 0 and st.st_uid != entry.pw_uid:
                    continue
                with os.fdopen(fd, 'r', encoding='utf-8') as stream:
                    fd = -1
                    data = json.load(stream)
            finally:
                if fd >= 0:
                    os.close(fd)
            if isinstance(data, dict) and data.get('vpnSplitMode') in ('inclusive', 'vpn-only'):
                return entry.pw_uid
        except (OSError, UnicodeError, json.JSONDecodeError):
            continue
    return 0


def _query_live_nm_vpns_and_devs():
    nmcli = shutil.which('nmcli')
    ip_bin = shutil.which('ip')
    dev_ips = {}
    if ip_bin:
        res = _run([ip_bin, '-j', '-4', 'addr', 'show'])
        if res.returncode == 0 and res.stdout.strip():
            try:
                for item in json.loads(res.stdout):
                    name = str(item.get('ifname') or '').strip()
                    if not name:
                        continue
                    ips = [
                        f"{ai['local']}/{ai.get('prefixlen', 32)}"
                        for ai in (item.get('addr_info') or [])
                        if ai.get('family') == 'inet' and ai.get('local')
                    ]
                    if ips:
                        dev_ips[name] = ips
            except json.JSONDecodeError:
                pass
    active_vpns = []
    if nmcli:
        res = _run([nmcli, '-t', '-f', 'UUID,TYPE,NAME,DEVICE,STATE', 'connection', 'show', '--active'])
        if res.returncode == 0:
            for line in res.stdout.splitlines():
                parts = _split_nmcli_terse(line)
                if len(parts) < 5:
                    continue
                uuid, ctype, cname, dev, state = parts[0].strip(), parts[1].strip(), parts[2].strip(), parts[3].strip(), parts[4].strip()
                if ctype not in ('vpn', 'wireguard') or state != 'activated':
                    continue
                det = _run([nmcli, '-t', '-m', 'multiline', '-f', 'IP4.ADDRESS,IP4.DNS', 'connection', 'show', 'uuid', uuid])
                act_ips = []
                act_dns = []
                if det.returncode == 0:
                    for dline in det.stdout.splitlines():
                        if ':' not in dline:
                            continue
                        k, v = dline.split(':', 1)
                        v = v.strip()
                        if not v:
                            continue
                        if k.startswith('IP4.ADDRESS'):
                            act_ips.append(v)
                        elif k.startswith('IP4.DNS'):
                            act_dns.append(v)
                active_vpns.append({
                    'uuid': uuid,
                    'name': cname,
                    'kind': ctype,
                    'interface': '' if dev == '--' else dev,
                    'activeIp4': act_ips,
                    'activeDns': act_dns,
                })
    return active_vpns, dev_ips


def _split_nmcli_terse(line):
    """Split a `nmcli -t` colon-delimited line, respecting `\\:` and `\\\\` escapes."""
    fields = []
    buf = []
    escaped = False
    for ch in str(line or ''):
        if escaped:
            buf.append(ch)
            escaped = False
        elif ch == '\\':
            escaped = True
        elif ch == ':':
            fields.append(''.join(buf))
            buf = []
        else:
            buf.append(ch)
    if escaped:
        buf.append('\\')
    fields.append(''.join(buf))
    return fields


def _read_user_settings_safe(uid, settings_path=None):
    """Read a user's lme-shell settings.json safely (restricting root callers to uid's config dir)."""
    try:
        pw_dir = Path(pwd.getpwuid(uid).pw_dir)
    except KeyError:
        if os.geteuid() == 0:
            raise PermissionError(f'Unknown user uid {uid} for settings access')
        pw_dir = None

    if settings_path:
        cfg_path = Path(settings_path)
        if os.geteuid() == 0:
            allowed_dir = (pw_dir / '.config/lme-shell').resolve()
            resolved = cfg_path.resolve()
            if resolved.parent != allowed_dir or resolved.name != 'settings.json':
                raise PermissionError('Refusing --settings-path outside user lme-shell config directory')
    else:
        if pw_dir is None:
            return {}
        cfg_path = pw_dir / '.config/lme-shell/settings.json'

    settings = {}
    try:
        if cfg_path.is_symlink():
            return {}
        fd = os.open(cfg_path, os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0))
        try:
            st = os.fstat(fd)
            if not stat.S_ISREG(st.st_mode) or st.st_size > 1048576:
                return {}
            if os.geteuid() == 0 and st.st_uid != uid:
                return {}
            with os.fdopen(fd, 'r', encoding='utf-8') as stream:
                fd = -1
                parsed = json.load(stream)
            if isinstance(parsed, dict):
                settings = parsed
        finally:
            if fd >= 0:
                os.close(fd)
    except (OSError, UnicodeError, json.JSONDecodeError):
        settings = {}
    return settings
def _reconcile(cli_uid=None, settings_path=None, dry_run=False):
    uid = _discover_reconcile_uid(cli_uid)
    if uid <= 0:
        return {'ok': True, 'dryRun': bool(dry_run), 'action': 'noop', 'reason': 'no_inclusive_user'}

    settings = _read_user_settings_safe(uid, settings_path=settings_path)

    active_vpns, dev_ips = _query_live_nm_vpns_and_devs()
    specs = compute_reconcile_slot_specs(settings, active_vpns, dev_ips)
    fail_closed = bool(settings.get('vpnSplitFailClosed', False))
    mode = str(settings.get('vpnSplitMode') or 'off').strip()

    if not specs:
        state = _read_state()
        nft_bin = shutil.which('nft')
        if (
            fail_closed
            and mode in ('inclusive', 'vpn-only')
            and state.get('appSplitFailClosed')
            and (dry_run or _table_exists(nft_bin, 'lme_vpn_split'))
        ):
            # Preserve active fail-closed blackhole routes when the last VPN tunnel drops.
            return {'ok': True, 'dryRun': bool(dry_run), 'action': 'preserved_fail_closed', 'uid': uid, 'specs': []}
        if state.get('appSplitMode') != 'off' or _table_exists(nft_bin, 'lme_vpn_split'):
            if dry_run:
                return {'ok': True, 'dryRun': True, 'action': 'clear', 'uid': uid, 'specs': []}
            res = _clear_split(dry_run=False)
            return {**res, 'action': 'cleared', 'uid': uid}
        return {'ok': True, 'dryRun': bool(dry_run), 'action': 'noop', 'uid': uid, 'specs': []}

    # Fast no-op when already in exact sync.
    state = _read_state()
    nft_bin = shutil.which('nft')
    cur_slots = state.get('appSplitSlots') if isinstance(state.get('appSplitSlots'), list) else []
    active_keys = {s.split(':', 1)[0] for s in specs}
    preserved_down = []
    if fail_closed and state.get('appSplitFailClosed') and mode in ('inclusive', 'vpn-only'):
        # Keep previously active fail-closed slots blackholed when only a subset of tunnels dropped.
        for prev in cur_slots:
            pkey = str((prev or {}).get('key') or '').strip()
            if pkey and pkey not in active_keys:
                preserved_down.append(prev)
    cur_active_specs = [
        f"{s.get('key')}:{s.get('iface')}@{s.get('dns') or _DEFAULT_DNS}"
        for s in cur_slots if not s.get('down')
    ]
    down_slots = state.get('appSplitDownSlots') if isinstance(state.get('appSplitDownSlots'), list) else []
    want_down_keys = sorted(str(s.get('key') or '') for s in preserved_down if s.get('key'))
    routes_healthy = sorted(down_slots) == want_down_keys
    if routes_healthy and not dry_run and fail_closed and cur_slots:
        ip_bin = shutil.which('ip')
        if ip_bin:
            for slot in cur_slots:
                if slot.get('down'):
                    continue
                r = _run([ip_bin, 'route', 'show', 'table', str(slot.get('table', ''))])
                if r.returncode == 0 and 'blackhole' in (r.stdout or '') and f"dev {slot.get('iface', '')}" not in (r.stdout or ''):
                    routes_healthy = False
                    break
    if (
        not dry_run
        and routes_healthy
        and _table_exists(nft_bin, 'lme_vpn_split')
        and cur_active_specs == specs
        and int(state.get('appSplitUid') or 0) == uid
        and bool(state.get('appSplitFailClosed')) == fail_closed
    ):
        return {'ok': True, 'dryRun': False, 'action': 'noop', 'uid': uid, 'slots': cur_slots, 'appSplitActive': True}

    res = _apply_multi_split(
        specs,
        uid,
        fail_closed=fail_closed,
        block_ipv6=True,
        dry_run=dry_run,
        preserved_down_slots=preserved_down,
    )
    return {**res, 'action': 'applied'}


def _iface_down(iface, dry_run=False):
    iface_clean = validate_iface(iface)
    state = _read_state()
    slots = state.get('appSplitSlots') if isinstance(state.get('appSplitSlots'), list) else []
    mode = state.get('appSplitMode', 'off')

    if slots:
        removed = [s for s in slots if s.get('iface') == iface_clean]
        remaining = [s for s in slots if s.get('iface') != iface_clean]
        if not removed:
            return {'ok': True, 'dryRun': bool(dry_run), 'iface': iface_clean, 'matched': False, 'remainingSlots': slots, 'removedSlots': []}
        fail_closed = bool(state.get('appSplitFailClosed'))
        if dry_run:
            return {
                'ok': True,
                'dryRun': True,
                'iface': iface_clean,
                'matched': True,
                'failClosed': fail_closed,
                'removedSlots': removed,
                'remainingSlots': remaining,
            }
        _require_root()
        if fail_closed:
            # Keep blackhole fallback routes active for downed slots; only remove default dev <iface>.
            ip_bin = shutil.which('ip')
            if ip_bin:
                for slot in removed:
                    _run([ip_bin, 'route', 'del', 'default', 'dev', iface_clean, 'table', str(slot['table'])])
            prev_down = state.get('appSplitDownSlots') if isinstance(state.get('appSplitDownSlots'), list) else []
            down_keys = sorted(set(prev_down) | {str(s.get('key') or '') for s in removed if s.get('key')})
            _write_state({**state, 'appSplitDownSlots': down_keys})
            return {'ok': True, 'dryRun': False, 'iface': iface_clean, 'matched': True, 'failClosed': True, 'removedSlots': removed, 'remainingSlots': remaining}
        if not remaining:
            return _clear_split(dry_run=False)
        uid = int(state.get('appSplitUid') or 0)
        if uid <= 0:
            return _clear_split(dry_run=False)
        specs = [f"{s['key']}:{s['iface']}@{s.get('dns') or _DEFAULT_DNS}" for s in remaining]
        return _apply_multi_split(
            specs,
            uid,
            fail_closed=False,
            block_ipv6=bool(state.get('appSplitBlockIpv6', True)),
            dry_run=False,
        )

    # Legacy single-interface split rule cleanup: only clear if matching iface went down.
    legacy_iface = str(state.get('appSplitIface') or '').strip()
    if mode != 'off' and legacy_iface and legacy_iface == iface_clean:
        if dry_run:
            return {'ok': True, 'dryRun': True, 'iface': iface_clean, 'matched': True, 'removedSlots': [], 'remainingSlots': []}
        return _clear_split(dry_run=False)
    return {'ok': True, 'dryRun': bool(dry_run), 'iface': iface_clean, 'matched': False, 'removedSlots': [], 'remainingSlots': []}


def _clear_split(dry_run):
    flush_cmds = [
        ['ip', 'route', 'flush', 'table', str(_ROUTE_TABLE)],
        ['ip', '-6', 'route', 'flush', 'table', str(_ROUTE_TABLE)],
    ]
    for idx in range(_MAX_SLOTS):
        flush_cmds.append(['ip', 'route', 'flush', 'table', str(_MULTI_TABLE_BASE + idx)])
    if dry_run:
        rule_dels = [['ip', 'rule', 'del', 'prio', str(_RULE_PRIO)]] + [
            ['ip', 'rule', 'del', 'prio', str(_MULTI_RULE_PRIO_BASE + idx)] for idx in range(_MAX_SLOTS)
        ]
        return {
            'ok': True,
            'dryRun': True,
            'routes': flush_cmds,
            'commands': [['nft', 'delete', 'table', 'inet', 'lme_vpn_split'], *rule_dels, *flush_cmds],
        }
    _require_root()
    prev_state = _read_state()
    prev_slots = prev_state.get('appSplitSlots') if isinstance(prev_state.get('appSplitSlots'), list) else []
    _delete_table('lme_vpn_split')
    _clear_ip_rule()
    _flush_all_split_tables()
    sysctl_bin = shutil.which('sysctl')
    if sysctl_bin:
        for slot in prev_slots:
            iface = str((slot or {}).get('iface') or '').strip()
            if iface and _IFACE_RE.fullmatch(iface) and not _is_physical_uplink(iface):
                _run([sysctl_bin, '-w', f'net.ipv4.conf.{iface}.route_localnet=0'])
    _write_state({
        'appSplitMode': 'off',
        'appSplitIface': '',
        'appSplitUid': 0,
        'appSplitSlots': [],
        'appSplitDownSlots': [],
        'appSplitFailClosed': False,
    })
    return {'ok': True, 'dryRun': False, 'appSplitActive': False}


def _wg_stats(iface, dry_run):
    if iface:
        validate_iface(iface)
    target = iface or 'all'
    if dry_run:
        return {'ok': True, 'dryRun': True, 'command': ['wg', 'show', target, 'dump']}
    _require_root()
    wg_bin = shutil.which('wg')
    if not wg_bin:
        raise FileNotFoundError('wireguard-tools (wg) is not installed.')
    res = _run([wg_bin, 'show', target, 'dump'])
    if res.returncode != 0:
        raise RuntimeError(res.stderr.strip() or 'wg show failed')
    return {'ok': True, 'dryRun': False, **parse_wg_dump(res.stdout, iface=iface)}


def build_parser():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='cmd', required=True)

    sub.add_parser('status')

    ks_on = sub.add_parser('killswitch-on')
    ks_on.add_argument('--iface', required=True)
    ks_on.add_argument('--endpoint-ip', default='')
    ks_on.add_argument('--endpoint-port', type=int, default=0)
    ks_on.add_argument('--endpoint-proto', choices=('udp', 'tcp'), default='udp')
    ks_on.add_argument('--allow-lan', action=argparse.BooleanOptionalAction, default=True)
    ks_on.add_argument('--allow-tailscale', action=argparse.BooleanOptionalAction, default=True)
    ks_on.add_argument('--dry-run', action='store_true')

    ks_off = sub.add_parser('killswitch-off')
    ks_off.add_argument('--dry-run', action='store_true')

    sp_on = sub.add_parser('split-apply')
    sp_on.add_argument('--mode', choices=('bypass', 'vpn-only'), required=True)
    sp_on.add_argument('--uid', type=int, default=None)
    sp_on.add_argument('--iface', default='')
    sp_on.add_argument('--dry-run', action='store_true')

    sp_off = sub.add_parser('split-clear')
    sp_off.add_argument('--dry-run', action='store_true')

    ms_on = sub.add_parser('multi-split-apply')
    ms_on.add_argument('--slot', action='append', required=True, help='Repeatable <slot_key>:<iface> binding')
    ms_on.add_argument('--uid', type=int, default=None)
    ms_on.add_argument('--fail-closed', action=argparse.BooleanOptionalAction, default=False)
    ms_on.add_argument('--block-ipv6', action=argparse.BooleanOptionalAction, default=True)
    ms_on.add_argument('--auto-revert-seconds', type=int, default=0)
    ms_on.add_argument('--dry-run', action='store_true')

    sp_down = sub.add_parser('split-iface-down')
    sp_down.add_argument('--iface', required=True)
    sp_down.add_argument('--dry-run', action='store_true')

    rec = sub.add_parser('reconcile')
    rec.add_argument('--uid', type=int, default=None)
    rec.add_argument('--settings-path', default='')
    rec.add_argument('--dry-run', action='store_true')

    wg = sub.add_parser('wg-stats')
    wg.add_argument('--iface', default='')
    wg.add_argument('--dry-run', action='store_true')

    snap = sub.add_parser('snapshot')
    snap.add_argument('--include-static', action='store_true')
    snap.add_argument('--providers', default='')

    return parser


def _discover_tunnel_endpoint(iface):
    """Best-effort live endpoint discovery for killswitch-on when caller omits --endpoint-ip."""
    iface_clean = validate_iface(iface)
    wg_bin = shutil.which('wg')
    if wg_bin:
        try:
            res = _run([wg_bin, 'show', iface_clean, 'endpoints'])
            if res.returncode == 0:
                for line in (res.stdout or '').splitlines():
                    parts = line.split()
                    if len(parts) < 2 or parts[1] == '(none)':
                        continue
                    m = re.fullmatch(r'\[([^\]]+)\]:(\d+)', parts[1]) or re.fullmatch(r'([^:]+):(\d+)', parts[1])
                    if m:
                        ipaddress.ip_address(m.group(1))
                        return m.group(1), int(m.group(2)), 'udp'
        except (OSError, ValueError, subprocess.SubprocessError):
            pass
    nmcli_bin = shutil.which('nmcli')
    if nmcli_bin:
        try:
            res = _run([nmcli_bin, '-t', '-f', 'UUID,TYPE,DEVICE,STATE', 'connection', 'show', '--active'])
            if res.returncode == 0:
                for line in (res.stdout or '').splitlines():
                    parts = _split_nmcli_terse(line)
                    if len(parts) < 4:
                        continue
                    uuid, ctype, dev, state = parts[0].strip(), parts[1].strip(), parts[2].strip(), parts[3].strip()
                    if ctype != 'vpn' or state != 'activated' or (dev != iface_clean and dev != '--'):
                        continue
                    det = _run([nmcli_bin, '-t', '-m', 'multiline', '-f', 'vpn.data', 'connection', 'show', 'uuid', uuid])
                    if det.returncode != 0:
                        continue
                    blob = det.stdout or ''
                    rm = re.search(r'\bremote\s*=\s*([^\s,]+)', blob)
                    if not rm:
                        continue
                    raw_remote = rm.group(1).strip()
                    host, port = raw_remote, 0
                    pm = re.fullmatch(r'\[([^\]]+)\]:(\d+)', raw_remote) or re.fullmatch(r'([^:]+):(\d+)', raw_remote)
                    if pm:
                        host, port = pm.group(1), int(pm.group(2))
                    if not port:
                        pm2 = re.search(r'\bport\s*=\s*(\d+)', blob)
                        if pm2:
                            port = int(pm2.group(1))
                    proto = 'tcp' if re.search(r'\bproto-tcp\s*=\s*yes\b', blob) else 'udp'
                    ipaddress.ip_address(host)
                    return host, port, proto
        except (OSError, ValueError, subprocess.SubprocessError):
            pass
    return '', 0, 'udp'


def main():
    parser = build_parser()
    args = parser.parse_args()
    try:
        if args.cmd == 'status':
            result = _status()
        elif args.cmd == 'snapshot':
            provs = [p.strip() for p in (args.providers or '').split(',') if p.strip()]
            result = _snapshot(include_static=args.include_static, providers=provs)
        elif args.cmd == 'killswitch-on':
            ep_ip, ep_port, ep_proto = args.endpoint_ip, args.endpoint_port, args.endpoint_proto
            if not args.dry_run and not str(ep_ip or '').strip():
                d_ip, d_port, d_proto = _discover_tunnel_endpoint(args.iface)
                if d_ip:
                    ep_ip = d_ip
                    if not ep_port:
                        ep_port = d_port
                    ep_proto = d_proto
            script = build_killswitch_nft(
                args.iface,
                endpoint_ip=ep_ip,
                endpoint_port=ep_port,
                endpoint_proto=ep_proto,
                allow_lan=args.allow_lan,
                allow_tailscale=args.allow_tailscale,
            )
            if args.dry_run:
                result = {'ok': True, 'dryRun': True, 'iface': args.iface, 'nft': script}
            else:
                _require_root()
                _apply_nft(script)
                ks_mode = 'allow-lan' if args.allow_lan else 'strict'
                _write_state({
                    'killSwitchMode': ks_mode,
                    'allowTailscale': bool(args.allow_tailscale),
                    'killSwitchIface': validate_iface(args.iface),
                })
                result = {'ok': True, 'dryRun': False, 'iface': args.iface, 'killSwitchActive': True}
        elif args.cmd == 'killswitch-off':
            if args.dry_run:
                result = {'ok': True, 'dryRun': True, 'commands': [['nft', 'delete', 'table', 'inet', 'lme_vpn']]}
            else:
                _require_root()
                _delete_table('lme_vpn')
                _write_state({'killSwitchMode': 'off', 'killSwitchIface': ''})
                result = {'ok': True, 'dryRun': False, 'killSwitchActive': False}
        elif args.cmd == 'split-apply':
            uid = resolve_uid(args.uid)
            result = _apply_split(args.mode, uid, iface=args.iface, dry_run=args.dry_run)
        elif args.cmd == 'split-clear':
            result = _clear_split(args.dry_run)
        elif args.cmd == 'multi-split-apply':
            uid = resolve_uid(args.uid)
            result = _apply_multi_split(
                args.slot,
                uid,
                fail_closed=args.fail_closed,
                block_ipv6=args.block_ipv6,
                auto_revert_seconds=args.auto_revert_seconds,
                dry_run=args.dry_run,
            )
        elif args.cmd == 'split-iface-down':
            result = _iface_down(args.iface, dry_run=args.dry_run)
        elif args.cmd == 'reconcile':
            result = _reconcile(cli_uid=args.uid, settings_path=args.settings_path or None, dry_run=args.dry_run)
        elif args.cmd == 'wg-stats':
            result = _wg_stats(args.iface, args.dry_run)
        else:
            raise ValueError(f'Unknown subcommand: {args.cmd}')
        print(json.dumps(result))
        return 0
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        parser.exit(1, f'VPN control: {error}\n')


if __name__ == '__main__':
    raise SystemExit(main())
