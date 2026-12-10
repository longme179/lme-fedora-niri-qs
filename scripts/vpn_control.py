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
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time

HELPER_PATH = Path('/usr/local/libexec/lme-shell-vpn')
STATE_DIR = Path('/run/lme-shell-vpn')
STATE_PATH = STATE_DIR / 'state.json'
_HELPER_TRUST_CACHE = {}
_IFACE_RE = re.compile(r'^[A-Za-z0-9_][A-Za-z0-9_.:-]{0,14}$')
_FWMARK = 0x1e000
_RULE_PRIO = 5190
_ROUTE_TABLE = 51822
_EXCLUDED_UPLINK_EXACT = frozenset({'lo', 'tailscale0'})
_EXCLUDED_UPLINK_PREFIXES = ('tun', 'tap', 'wg')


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
        '        ct state established,related accept',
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
    iface_fields = lines[0].split('\t')
    if len(iface_fields) >= 3 and iface_fields[2].isdigit():
        result['listenPort'] = int(iface_fields[2])
    for row in lines[1:]:
        fields = row.split('\t')
        if len(fields) < 7:
            continue
        pub = fields[0].strip()
        endpoint = '' if fields[2] == '(none)' else fields[2].strip()
        allowed = [] if fields[3] == '(none)' else [item.strip() for item in fields[3].split(',') if item.strip()]
        handshake = int(fields[4]) if fields[4].isdigit() else 0
        rx_bytes = int(fields[5]) if fields[5].isdigit() else 0
        tx_bytes = int(fields[6]) if fields[6].isdigit() else 0
        # Never emit privateKey or presharedKey.
        result['peers'].append({
            'publicKeyPrefix': pub[:12],
            'endpoint': endpoint,
            'allowedIps': allowed,
            'latestHandshake': handshake,
            'rxBytes': rx_bytes,
            'txBytes': tx_bytes,
        })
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
    if cli_uid is not None:
        if type(cli_uid) is not int or not 0 <= cli_uid <= 2147483647:
            raise ValueError(f'Invalid uid: {cli_uid!r}')
        return cli_uid

    environ = os.environ if env is None else env
    pkexec_raw = str(environ.get('PKEXEC_UID') or '').strip()
    if pkexec_raw:
        try:
            pkexec_uid = int(pkexec_raw)
        except ValueError as exc:
            raise ValueError(f'Invalid PKEXEC_UID: {pkexec_raw!r}') from exc
        if not 0 < pkexec_uid <= 2147483647:
            raise ValueError(f'PKEXEC_UID must be a positive integer: {pkexec_raw!r}')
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


def _run(argv, *, stdin_text=None):
    return subprocess.run(argv, input=stdin_text, capture_output=True, text=True, timeout=15)


def _table_exists(nft_bin, table_name):
    if not nft_bin:
        return False
    try:
        res = _run([nft_bin, 'list', 'table', 'inet', table_name])
        return res.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def _status():
    nft_bin = shutil.which('nft')
    wg_bin = shutil.which('wg')
    state = _read_state()
    return {
        'helperPath': str(HELPER_PATH),
        'helperInstalled': trusted_helper(),
        'killSwitchActive': _table_exists(nft_bin, 'lme_vpn'),
        'killSwitchMode': state['killSwitchMode'],
        'allowTailscale': bool(state['allowTailscale']),
        'appSplitActive': _table_exists(nft_bin, 'lme_vpn_split'),
        'appSplitMode': state['appSplitMode'],
        'appSplitIface': state['appSplitIface'],
        'nftAvailable': bool(nft_bin),
        'wgAvailable': bool(wg_bin),
    }


def _require_root():
    if os.geteuid() != 0:
        raise PermissionError('This VPN kernel operation requires administrator privileges.')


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


def _clear_ip_rule():
    ip_bin = shutil.which('ip')
    if not ip_bin:
        return
    _run([ip_bin, 'rule', 'del', 'prio', str(_RULE_PRIO)])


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
    rule_cmd = ['ip', 'rule', 'replace', 'prio', str(_RULE_PRIO), 'fwmark', f'0x{_FWMARK:x}', 'lookup', str(_ROUTE_TABLE)]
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
    _apply_nft(nft_script)
    try:
        for cmd in v4_cmds:
            res = _run([ip_bin, *cmd[1:]])
            if res.returncode != 0:
                raise RuntimeError(res.stderr.strip() or f'Failed to populate route table {_ROUTE_TABLE}')
        for cmd in v6_cmds:
            _run([ip_bin, *cmd[1:]])
        res = _run([ip_bin, *rule_cmd[1:]])
        if res.returncode != 0:
            raise RuntimeError(res.stderr.strip() or 'Failed to add fwmark ip rule')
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
    _write_state({'appSplitMode': mode, 'appSplitIface': iface_clean})
    return {'ok': True, 'dryRun': False, 'mode': mode, 'uid': uid, 'iface': iface_clean, 'appSplitActive': True}


def _clear_split(dry_run):
    flush_cmds = [
        ['ip', 'route', 'flush', 'table', str(_ROUTE_TABLE)],
        ['ip', '-6', 'route', 'flush', 'table', str(_ROUTE_TABLE)],
    ]
    if dry_run:
        return {
            'ok': True,
            'dryRun': True,
            'routes': flush_cmds,
            'commands': [['nft', 'delete', 'table', 'inet', 'lme_vpn_split'], ['ip', 'rule', 'del', 'prio', str(_RULE_PRIO)], *flush_cmds],
        }
    _require_root()
    _delete_table('lme_vpn_split')
    _clear_ip_rule()
    _flush_route_table(_ROUTE_TABLE)
    _write_state({'appSplitMode': 'off', 'appSplitIface': ''})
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

    wg = sub.add_parser('wg-stats')
    wg.add_argument('--iface', default='')
    wg.add_argument('--dry-run', action='store_true')

    return parser


def main():
    parser = build_parser()
    args = parser.parse_args()
    try:
        if args.cmd == 'status':
            result = _status()
        elif args.cmd == 'killswitch-on':
            script = build_killswitch_nft(
                args.iface,
                endpoint_ip=args.endpoint_ip,
                endpoint_port=args.endpoint_port,
                endpoint_proto=args.endpoint_proto,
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
