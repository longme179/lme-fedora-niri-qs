#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""One-shot multi-country VPN preset fetcher, sanitizer, and NetworkManager importer.

Owned by feature `vpn` (config/vpn.json). Stdlib-only; never stores secrets in stdout/logs.
Supports:
  - VPNGate public academic OpenVPN relay API (https://www.vpngate.net/api/iphone/)
  - RiseupVPN / LEAP non-profit OpenVPN gateways (https://api.black.riseup.net/3/config/eip-service.json)
  - BYO Country Pack bulk folder scanner/importer (.conf WireGuard & .ovpn OpenVPN)
"""
import argparse
import base64
import csv
import io
import ipaddress
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import socket
import stat
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request

VPNGATE_API_URL = 'https://www.vpngate.net/api/iphone/'
RISEUP_EIP_URL = 'https://api.black.riseup.net/3/config/eip-service.json'
RISEUP_CA_URL = 'https://black.riseup.net/ca.crt'
RISEUP_CERT_URL = 'https://api.black.riseup.net/3/cert'
USER_AGENT = 'lme-shell-vpn-presets/1.0'
MAX_CONFIG_BYTES = 262144
MAX_FOLDER_FILES = 100

_UUID_RE = re.compile(r'[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}')
_WG_BASENAME_RE = re.compile(r'^[A-Za-z0-9_-]{1,15}$')
_SAFE_NAME_RE = re.compile(r'[^A-Za-z0-9_.-]+')
_CIPHER_TOKEN_RE = re.compile(r'^[A-Za-z0-9_.:-]{1,128}$')
_TLS_VER_RE = re.compile(r'^[0-9]+(?:\.[0-9]+)?$')

_FORBIDDEN_OVPN_DIRECTIVES = frozenset({
    'script-security',
    'up',
    'down',
    'route-up',
    'route-pre-down',
    'ipchange',
    'client-connect',
    'client-disconnect',
    'learn-address',
    'auth-user-pass-verify',
    'tls-verify',
    'plugin',
    'setenv',
    'setenv-safe',
    'management',
    'redirect-gateway',
    'route',
    'route-ipv6',
    'ifconfig-ipv6',
    'route-delay',
    'up-restart',
    'chroot',
    'user',
    'group',
    'crl-verify',
    'askpass',
    'http-proxy',
    'http-proxy-option',
    'http-proxy-user-pass',
    'socks-proxy',
    'dhcp-option',
    'log',
    'log-append',
    'status',
    'config',
    'cd',
    'writepid',
    'redirect-private',
    'pull-filter',
    'dns',
    'ifconfig',
})

_ALLOWED_OVPN_DIRECTIVES = frozenset({
    'client',
    'tls-client',
    'dev',
    'dev-type',
    'proto',
    'remote',
    'remote-random',
    'remote-random-hostname',
    'float',
    'nobind',
    'resolv-retry',
    'persist-key',
    'persist-tun',
    'explicit-exit-notify',
    'connect-retry',
    'connect-retry-max',
    'connect-timeout',
    'server-poll-timeout',
    'hand-window',
    'tran-window',
    'inactive',
    'ping',
    'ping-restart',
    'ping-exit',
    'keepalive',
    'fast-io',
    'sndbuf',
    'rcvbuf',
    'tun-mtu',
    'tun-mtu-extra',
    'link-mtu',
    'mssfix',
    'fragment',
    'mtu-disc',
    'mtu-test',
    'txqueuelen',
    'socket-flags',
    'cipher',
    'data-ciphers',
    'data-ciphers-fallback',
    'ncp-ciphers',
    'ncp-disable',
    'auth',
    'auth-nocache',
    'auth-retry',
    'auth-user-pass',
    'key-direction',
    'keysize',
    'tls-version-min',
    'tls-version-max',
    'tls-cipher',
    'tls-ciphersuites',
    'tls-timeout',
    'reneg-sec',
    'reneg-bytes',
    'reneg-pkts',
    'remote-cert-tls',
    'ns-cert-type',
    'verify-x509-name',
    'x509-username-field',
    'tls-cert-profile',
    'ecdh-curve',
    'compat-mode',
    'compress',
    'comp-lzo',
    'allow-compression',
    'block-outside-dns',
    'route-nopull',
    'pull',
    'verb',
    'mute',
    'mute-replay-warnings',
    'replay-window',
    'suppress-timestamps',
    'ignore-unknown-option',
})

_ALLOWED_INLINE_BLOCKS = frozenset({'ca', 'cert', 'key', 'tls-auth', 'tls-crypt', 'tls-crypt-v2'})

COUNTRY_NAMES = {
    'AR': 'Argentina', 'AT': 'Austria', 'AU': 'Australia', 'BE': 'Belgium',
    'BG': 'Bulgaria', 'BR': 'Brazil', 'CA': 'Canada', 'CH': 'Switzerland',
    'CL': 'Chile', 'CN': 'China', 'CO': 'Colombia', 'CZ': 'Czechia',
    'DE': 'Germany', 'DK': 'Denmark', 'EE': 'Estonia', 'ES': 'Spain',
    'FI': 'Finland', 'FR': 'France', 'GB': 'United Kingdom', 'GR': 'Greece',
    'HK': 'Hong Kong', 'HR': 'Croatia', 'HU': 'Hungary', 'ID': 'Indonesia',
    'IE': 'Ireland', 'IL': 'Israel', 'IN': 'India', 'IS': 'Iceland',
    'IT': 'Italy', 'JP': 'Japan', 'KR': 'South Korea', 'LT': 'Lithuania',
    'LU': 'Luxembourg', 'LV': 'Latvia', 'MX': 'Mexico', 'MY': 'Malaysia',
    'NL': 'Netherlands', 'NO': 'Norway', 'NZ': 'New Zealand', 'PH': 'Philippines',
    'PL': 'Poland', 'PT': 'Portugal', 'RO': 'Romania', 'RS': 'Serbia',
    'RU': 'Russia', 'SE': 'Sweden', 'SG': 'Singapore', 'SI': 'Slovenia',
    'SK': 'Slovakia', 'TH': 'Thailand', 'TR': 'Turkey', 'TW': 'Taiwan',
    'UA': 'Ukraine', 'UK': 'United Kingdom', 'US': 'United States', 'VN': 'Vietnam',
    'ZA': 'South Africa',
}

_COUNTRY_KEYWORDS = {
    'japan': 'JP', 'tokyo': 'JP', 'osaka': 'JP',
    'unitedstates': 'US', 'usa': 'US', 'miami': 'US', 'seattle': 'US', 'newyork': 'US', 'dallas': 'US', 'chicago': 'US',
    'netherlands': 'NL', 'amsterdam': 'NL',
    'germany': 'DE', 'frankfurt': 'DE', 'berlin': 'DE',
    'france': 'FR', 'paris': 'FR',
    'canada': 'CA', 'montreal': 'CA', 'toronto': 'CA', 'vancouver': 'CA',
    'singapore': 'SG',
    'korea': 'KR', 'seoul': 'KR',
    'switzerland': 'CH', 'zurich': 'CH',
    'sweden': 'SE', 'stockholm': 'SE',
    'unitedkingdom': 'GB', 'london': 'GB', 'britain': 'GB',
    'australia': 'AU', 'sydney': 'AU',
    'vietnam': 'VN', 'hanoi': 'VN', 'hcmc': 'VN',
    'thailand': 'TH', 'bangkok': 'TH',
    'hongkong': 'HK', 'taiwan': 'TW', 'taipei': 'TW',
    'finland': 'FI', 'helsinki': 'FI', 'norway': 'NO', 'oslo': 'NO',
    'poland': 'PL', 'warsaw': 'PL', 'spain': 'ES', 'madrid': 'ES',
    'italy': 'IT', 'milan': 'IT', 'brazil': 'BR', 'india': 'IN',
}

# Avoid matching common English short words as ISO2 country tokens in arbitrary filenames.
_AMBIGUOUS_ISO2 = frozenset({'IN', 'IT', 'IS', 'AT', 'BE', 'ID', 'MY', 'NO', 'US'})


def _normalize_cc(code):
    cc = str(code or '').strip().upper()
    if cc == 'UK':
        cc = 'GB'
    return cc if len(cc) == 2 and cc.isalpha() else ''


def country_name(code):
    cc = _normalize_cc(code)
    return COUNTRY_NAMES.get(cc, cc)


def infer_country_from_name(filename):
    stem = Path(str(filename or '')).stem
    if not stem:
        return ''
    lower_compact = re.sub(r'[^a-z]+', '', stem.lower())
    for keyword, cc in _COUNTRY_KEYWORDS.items():
        if keyword in lower_compact:
            return cc

    tokens = [tok for tok in re.split(r'[^A-Za-z0-9]+', stem) if tok]
    if not tokens:
        return ''
    # First token is the strongest signal in Mullvad/Proton/IVPN naming (`jp-tyo`, `US-FREE#12`, `de_fra`).
    first = tokens[0].upper()
    if len(first) == 2 and first in COUNTRY_NAMES:
        return _normalize_cc(first)
    # Check remaining tokens (skipping ambiguous short English words unless explicitly uppercase).
    for tok in tokens[1:]:
        up = tok.upper()
        if len(up) == 2 and up in COUNTRY_NAMES:
            if up in _AMBIGUOUS_ISO2 and tok != up:
                continue
            return _normalize_cc(up)
    return ''


def sanitize_ovpn_text(raw_text, *, force_route_nopull=True):
    """Strip executable/route-hijack directives and optionally enforce route-nopull on untrusted .ovpn configs."""
    raw = str(raw_text or '')
    if not raw.strip():
        raise ValueError('OpenVPN config is empty.')
    if len(raw.encode('utf-8', errors='replace')) > MAX_CONFIG_BYTES:
        raise ValueError('OpenVPN config exceeds 256 KiB limit.')

    out = []
    in_block = ''
    has_remote = False
    has_ca = False
    has_route_nopull = False
    has_aes_cbc = False
    has_fallback = False

    for raw_line in raw.splitlines():
        line = raw_line.strip()
        if not line or line.startswith('#') or line.startswith(';'):
            continue

        open_match = re.fullmatch(r'<([A-Za-z0-9_-]+)>', line)
        if open_match and not in_block:
            tag = open_match.group(1).lower()
            if tag not in _ALLOWED_INLINE_BLOCKS:
                raise ValueError(f'Unsupported inline block in OpenVPN config: <{tag}>')
            in_block = tag
            if tag == 'ca':
                has_ca = True
            out.append(f'<{tag}>')
            continue

        close_match = re.fullmatch(r'</([A-Za-z0-9_-]+)>', line)
        if close_match and in_block:
            tag = close_match.group(1).lower()
            if tag != in_block:
                raise ValueError(f'Mismatched inline block tag: </{tag}>')
            out.append(f'</{tag}>')
            in_block = ''
            continue

        if in_block:
            out.append(line)
            continue

        try:
            parts = shlex.split(line, comments=True, posix=True)
        except ValueError as exc:
            raise ValueError(f'Malformed quoting in OpenVPN config: {exc}') from exc
        if not parts:
            continue
        directive = parts[0].lstrip('-').lower()
        if directive in _FORBIDDEN_OVPN_DIRECTIVES or directive not in _ALLOWED_OVPN_DIRECTIVES:
            continue
        if directive == 'auth-user-pass' and len(parts) > 1:
            continue
        if directive == 'remote' and len(parts) >= 2:
            has_remote = True
        elif directive == 'route-nopull':
            has_route_nopull = True
        elif directive == 'cipher' and len(parts) >= 2 and parts[1].upper() == 'AES-128-CBC':
            has_aes_cbc = True
        elif directive == 'data-ciphers-fallback':
            has_fallback = True
        out.append(shlex.join([directive, *parts[1:]]))

    if in_block:
        raise ValueError(f'Unclosed inline block <{in_block}> in OpenVPN config.')
    if not has_remote:
        raise ValueError('OpenVPN config is missing a remote directive.')
    if not has_ca:
        raise ValueError('OpenVPN config is missing an inline <ca> certificate.')

    if force_route_nopull and not has_route_nopull:
        out.insert(0, 'route-nopull')
    if has_aes_cbc and not has_fallback:
        out.insert(1 if out and out[0] == 'route-nopull' else 0, 'data-ciphers-fallback AES-128-CBC')
    return '\n'.join(out) + '\n'


_FORBIDDEN_WG_KEYS = frozenset({'preup', 'postup', 'predown', 'postdown', 'saveconfig'})


def sanitize_wg_text(raw_text):
    """Strip shell-hook keys from a WireGuard .conf file and validate size/header."""
    raw = str(raw_text or '')
    if not raw.strip():
        raise ValueError('WireGuard config is empty.')
    if len(raw.encode('utf-8', errors='replace')) > MAX_CONFIG_BYTES:
        raise ValueError('WireGuard config exceeds 256 KiB limit.')
    out = []
    has_interface = False
    for raw_line in raw.splitlines():
        stripped = raw_line.strip()
        if not stripped or stripped.startswith('#') or stripped.startswith(';'):
            continue
        if stripped.lower() == '[interface]':
            has_interface = True
            out.append(stripped)
            continue
        if stripped.startswith('[') and stripped.endswith(']'):
            out.append(stripped)
            continue
        if '=' in stripped:
            key = stripped.split('=', 1)[0].strip().lower()
            if key in _FORBIDDEN_WG_KEYS:
                continue
        out.append(stripped)
    if not has_interface:
        raise ValueError('WireGuard config is missing an [Interface] section.')
    return '\n'.join(out) + '\n'


def _int_or_zero(val):
    try:
        return int(str(val or '').strip())
    except ValueError:
        return 0


def parse_vpngate_csv(raw_text, *, country_filter='', limit=0):
    """Parse VPNGate `/api/iphone/` CSV into ranked relays and per-country summaries."""
    cc_filter = _normalize_cc(country_filter)
    lines = [line for line in str(raw_text or '').splitlines() if line.strip() and not line.startswith('*')]
    header_idx = -1
    for idx, line in enumerate(lines):
        if line.startswith('#'):
            header_idx = idx
            break
    data_lines = lines[header_idx + 1:] if header_idx >= 0 else lines
    reader = csv.reader(io.StringIO('\n'.join(data_lines)))

    relays = []
    for row in reader:
        if len(row) < 15:
            continue
        hostname = row[0].strip()
        ip = row[1].strip()
        score = _int_or_zero(row[2])
        ping_ms = _int_or_zero(row[3])
        speed_bps = _int_or_zero(row[4])
        country_long = row[5].strip()
        cc = _normalize_cc(row[6])
        sessions = _int_or_zero(row[7])
        operator = row[12].strip()
        b64 = row[14].strip()
        if not hostname or not ip or not cc or not b64:
            continue
        if cc_filter and cc != cc_filter:
            continue
        relays.append({
            'provider': 'vpngate',
            'hostname': hostname,
            'ip': ip,
            'score': score,
            'pingMs': ping_ms,
            'speedMbps': round(speed_bps / 1_000_000.0, 1),
            'countryCode': cc,
            'countryName': country_long or country_name(cc),
            'sessions': sessions,
            'operator': operator[:64],
            '_b64': b64,
        })

    relays.sort(key=lambda r: (-r['score'], -r['speedMbps'], r['pingMs'] or 9999))

    country_map = {}
    for relay in relays:
        cc = relay['countryCode']
        entry = country_map.get(cc)
        if entry is None:
            country_map[cc] = {
                'provider': 'vpngate',
                'countryCode': cc,
                'countryName': relay['countryName'],
                'relayCount': 1,
                'bestHost': relay['hostname'],
                'bestIp': relay['ip'],
                'bestPingMs': relay['pingMs'],
                'bestSpeedMbps': relay['speedMbps'],
                'bestScore': relay['score'],
            }
        else:
            entry['relayCount'] += 1

    countries = sorted(country_map.values(), key=lambda c: (-c['bestScore'], c['countryCode']))
    public_relays = [{k: v for k, v in r.items() if not k.startswith('_')} for r in relays]
    if limit and limit > 0:
        public_relays = public_relays[:limit]
    return {'provider': 'vpngate', 'countries': countries, 'relays': public_relays, '_rawRelays': relays}


def parse_riseup_eip(data):
    """Parse RiseupVPN `eip-service.json` into country/location gateway presets."""
    if isinstance(data, str):
        data = json.loads(data)
    if not isinstance(data, dict):
        raise ValueError('Invalid Riseup eip-service.json payload.')
    raw_locs = data.get('locations') or {}
    gateways = data.get('gateways') or []
    ovpn_cfg = data.get('openvpn_configuration') or {}

    grouped = {}
    for gw in gateways:
        if not isinstance(gw, dict):
            continue
        loc_key = str(gw.get('location') or '').strip()
        ip = str(gw.get('ip_address') or '').strip()
        host = str(gw.get('host') or '').strip()
        if not loc_key or not ip:
            continue
        loc_meta = raw_locs.get(loc_key) if isinstance(raw_locs, dict) else {}
        cc = _normalize_cc((loc_meta or {}).get('country_code'))
        if not cc:
            continue

        transports = ((gw.get('capabilities') or {}).get('transport')) or []
        chosen_port = 0
        chosen_proto = ''
        for tr in transports:
            if not isinstance(tr, dict) or tr.get('type') != 'openvpn':
                continue
            protos = [str(p).lower() for p in (tr.get('protocols') or [])]
            ports = [int(p) for p in (tr.get('ports') or []) if str(p).isdigit()]
            if not ports:
                continue
            # Prefer UDP 1194/53, else TCP 80/443, else first available.
            if 'udp' in protos:
                chosen_proto = 'udp'
                for pref in (1194, 53, 80):
                    if pref in ports:
                        chosen_port = pref
                        break
                chosen_port = chosen_port or ports[0]
                break
            if 'tcp' in protos:
                chosen_proto = 'tcp'
                for pref in (80, 443, 1194):
                    if pref in ports:
                        chosen_port = pref
                        break
                chosen_port = chosen_port or ports[0]
        if not chosen_port or not chosen_proto:
            continue

        entry = grouped.get(loc_key)
        if entry is None:
            grouped[loc_key] = {
                'provider': 'riseup',
                'location': loc_key,
                'city': str((loc_meta or {}).get('name') or loc_key),
                'countryCode': cc,
                'countryName': country_name(cc),
                'host': host,
                'ip': ip,
                'port': chosen_port,
                'proto': chosen_proto,
                'gatewayCount': 1,
                'hosts': [{'host': host, 'ip': ip, 'port': chosen_port, 'proto': chosen_proto}],
            }
        else:
            entry['gatewayCount'] += 1
            entry['hosts'].append({'host': host, 'ip': ip, 'port': chosen_port, 'proto': chosen_proto})

    locations = sorted(grouped.values(), key=lambda x: (x['countryCode'], x['city']))
    return {'provider': 'riseup', 'locations': locations, 'openvpnConfig': ovpn_cfg}


def _extract_pem_block(text, block_kind):
    pat = re.compile(
        rf'-----BEGIN [A-Z0-9 ]*{re.escape(block_kind)}-----[\s\S]+?-----END [A-Z0-9 ]*{re.escape(block_kind)}-----'
    )
    match = pat.search(str(text or ''))
    return match.group(0).strip() if match else ''


def build_riseup_ovpn(loc_entry, ca_pem, combined_cert_pem, openvpn_cfg=None):
    """Build a sanitized OpenVPN 2.6 config for a RiseupVPN location using ephemeral LEAP cert."""
    ip = str(loc_entry.get('ip') or '').strip()
    port = int(loc_entry.get('port') or 1194)
    proto = str(loc_entry.get('proto') or 'udp').strip().lower()
    if not ip or proto not in ('udp', 'tcp') or not (1 <= port <= 65535):
        raise ValueError('Invalid Riseup gateway parameters.')
    try:
        ip = str(ipaddress.ip_address(ip))
    except ValueError as exc:
        raise ValueError(f'Invalid Riseup gateway IP: {ip!r}') from exc
    ca_clean = _extract_pem_block(ca_pem, 'CERTIFICATE')
    cert_clean = _extract_pem_block(combined_cert_pem, 'CERTIFICATE')
    key_clean = _extract_pem_block(combined_cert_pem, 'PRIVATE KEY')
    if not ca_clean or not cert_clean or not key_clean:
        raise ValueError('Incomplete Riseup PEM material (missing CA, cert, or key).')

    cfg = openvpn_cfg if isinstance(openvpn_cfg, dict) else {}
    cipher = str(cfg.get('cipher') or 'AES-256-GCM').strip()
    data_ciphers = str(cfg.get('data-ciphers') or cipher).strip()
    auth = str(cfg.get('auth') or 'SHA512').strip()
    tls_min = str(cfg.get('tls-version-min') or '1.2').strip()
    if (
        not _CIPHER_TOKEN_RE.fullmatch(cipher)
        or not _CIPHER_TOKEN_RE.fullmatch(data_ciphers)
        or not _CIPHER_TOKEN_RE.fullmatch(auth)
        or not _TLS_VER_RE.fullmatch(tls_min)
    ):
        raise ValueError('Invalid Riseup OpenVPN crypto/TLS parameters.')

    lines = [
        'client',
        'dev tun',
        'nobind',
        'persist-key',
        'persist-tun',
        'route-nopull',
        f'remote {ip} {port} {proto}',
        f'cipher {cipher}',
        f'data-ciphers {data_ciphers}',
        f'auth {auth}',
        f'tls-version-min {tls_min}',
        'remote-cert-tls server',
        'keepalive 10 30',
        'verb 3',
        '<ca>',
        ca_clean,
        '</ca>',
        '<cert>',
        cert_clean,
        '</cert>',
        '<key>',
        key_clean,
        '</key>',
    ]
    return sanitize_ovpn_text('\n'.join(lines))


def build_inclusive_nm_modify_args(uuid, name=''):
    """Enforce host-safe inclusive routing settings on an imported NM VPN profile."""
    argv = [
        'nmcli', 'connection', 'modify', 'uuid', str(uuid).strip(),
        'ipv4.never-default', 'yes',
        'ipv4.dns-priority', '50',
        'ipv6.method', 'disabled',
        'connection.autoconnect', 'no',
    ]
    if name:
        argv.extend(['connection.id', str(name).strip()])
    return argv


def scan_config_folder(dir_path):
    """Inspect a user folder of .conf/.ovpn files without leaking any secrets."""
    folder = Path(str(dir_path or '')).expanduser()
    if not folder.is_dir():
        raise ValueError(f'Directory not found: {folder}')

    files = []
    entries = sorted(folder.iterdir(), key=lambda p: p.name.lower())
    for entry in entries:
        if len(files) >= MAX_FOLDER_FILES:
            break
        if not entry.is_file() or entry.is_symlink():
            continue
        ext = entry.suffix.lower()
        if ext not in ('.conf', '.ovpn'):
            continue
        try:
            size = entry.stat().st_size
            if size <= 0 or size > MAX_CONFIG_BYTES:
                continue
            raw = entry.read_text(encoding='utf-8', errors='replace')
        except OSError:
            continue
        kind = 'wireguard' if ext == '.conf' else 'openvpn'
        valid = ('[interface]' in raw.lower()) if kind == 'wireguard' else ('remote ' in raw.lower())
        cc = infer_country_from_name(entry.name)
        files.append({
            'file': entry.name,
            'path': str(entry),
            'kind': kind,
            'valid': valid,
            'countryCode': cc,
            'countryName': country_name(cc) if cc else '',
            'label': entry.stem,
        })
    return {'ok': True, 'dir': str(folder), 'files': files}


def _http_get_text(url, timeout=12):
    req = urllib.request.Request(url, headers={'User-Agent': USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read(8 * 1024 * 1024)
    return raw.decode('utf-8', errors='replace')


def _nmcli_import_and_harden(kind, file_path, friendly_name):
    nmcli = shutil.which('nmcli')
    if not nmcli:
        raise FileNotFoundError('nmcli is not installed.')
    res = subprocess.run(
        [nmcli, 'connection', 'import', 'type', kind, 'file', str(file_path)],
        capture_output=True,
        text=True,
        timeout=20,
    )
    if res.returncode != 0:
        raise RuntimeError((res.stderr or res.stdout).strip() or 'nmcli connection import failed')
    match = _UUID_RE.search(res.stdout + '\n' + res.stderr)
    if not match:
        raise RuntimeError('Could not determine imported NetworkManager connection UUID.')
    uuid = match.group(0).lower()
    mod_argv = build_inclusive_nm_modify_args(uuid, friendly_name)
    mod = subprocess.run([nmcli, *mod_argv[1:]], capture_output=True, text=True, timeout=15)
    if mod.returncode != 0:
        raise RuntimeError((mod.stderr or mod.stdout).strip() or 'nmcli connection modify failed')
    return uuid


def _import_ovpn_text(ovpn_text, friendly_name):
    clean = sanitize_ovpn_text(ovpn_text)
    safe_stem = _SAFE_NAME_RE.sub('-', friendly_name).strip('-')[:48] or 'lme-vpn'
    with tempfile.TemporaryDirectory(prefix='lme-vpn-imp-') as tmp:
        ovpn_path = Path(tmp) / f'{safe_stem}.ovpn'
        fd = os.open(ovpn_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, 'w', encoding='utf-8') as fh:
            fh.write(clean)
        return _nmcli_import_and_harden('openvpn', ovpn_path, friendly_name)


def _probe_ovpn_tcp_reachable(relay, timeout=2.0):
    """Best-effort TCP connect probe for VPNGate relays so Refresh skips offline volunteer nodes."""
    b64 = str(relay.get('_b64') or '').strip()
    if not b64:
        return True
    try:
        ovpn = base64.b64decode(b64).decode('utf-8', errors='replace')
    except Exception:
        return False
    proto = 'udp'
    remote_ip = ''
    remote_port = 0
    for raw_line in ovpn.splitlines():
        line = raw_line.strip()
        if not line or line.startswith('#') or line.startswith(';'):
            continue
        parts = line.split()
        head = parts[0].lower()
        if head == 'proto' and len(parts) >= 2:
            proto = parts[1].lower()
        elif head == 'remote' and len(parts) >= 3 and parts[2].isdigit():
            remote_ip = parts[1]
            remote_port = int(parts[2])
            if len(parts) >= 4:
                proto = parts[3].lower()
            break
    if not remote_ip or not remote_port or not proto.startswith('tcp'):
        return True
    try:
        with socket.create_connection((remote_ip, remote_port), timeout=timeout):
            return True
    except OSError:
        return False


def select_vpngate_candidate(candidates, *, exclude_host='', probe=None):
    """Pick the highest-ranked reachable VPNGate relay, skipping `exclude_host` when alternatives exist."""
    if not candidates:
        raise ValueError('No VPNGate relays available.')
    ex = str(exclude_host or '').strip().lower()
    pool = [r for r in candidates if str(r.get('hostname') or '').strip().lower() != ex] if ex else list(candidates)
    if not pool:
        pool = list(candidates)
    checker = _probe_ovpn_tcp_reachable if probe is None else probe
    for relay in pool[:6]:
        if checker(relay):
            return relay
    return pool[0]


def _import_preset(args):
    if args.provider == 'vpngate':
        raw_csv = _http_get_text(VPNGATE_API_URL, timeout=15)
        parsed = parse_vpngate_csv(raw_csv, country_filter=args.country)
        candidates = parsed['_rawRelays']
        if args.host:
            exact = [r for r in candidates if r['hostname'] == args.host]
            if exact:
                candidates = exact
        if not candidates:
            raise ValueError(f'No VPNGate relays available for country {args.country!r}.')
        chosen = candidates[0] if args.host else select_vpngate_candidate(candidates, exclude_host=args.exclude_host)
        raw_ovpn = base64.b64decode(chosen['_b64']).decode('utf-8', errors='replace')
        cc = chosen['countryCode']
        short_host = _SAFE_NAME_RE.sub('', chosen['hostname'])[:18] or chosen['ip'].replace('.', '')
        name = f'lme-vpngate-{cc.lower()}-{short_host}'
        uuid = _import_ovpn_text(raw_ovpn, name)
        return {
            'ok': True,
            'provider': 'vpngate',
            'uuid': uuid,
            'name': name,
            'countryCode': cc,
            'countryName': chosen['countryName'],
            'label': f"{chosen['countryName']} (VPNGate)",
            'host': chosen['hostname'],
        }

    if args.provider == 'riseup':
        eip = json.loads(_http_get_text(RISEUP_EIP_URL, timeout=12))
        parsed = parse_riseup_eip(eip)
        locs = parsed['locations']
        chosen = None
        if args.location:
            chosen = next((loc for loc in locs if loc['location'].lower() == args.location.lower()), None)
        if chosen is None and args.country:
            cc_target = _normalize_cc(args.country)
            chosen = next((loc for loc in locs if loc['countryCode'] == cc_target), None)
        if chosen is None:
            raise ValueError(f'No RiseupVPN location matched country={args.country!r} location={args.location!r}.')
        ca_pem = _http_get_text(RISEUP_CA_URL, timeout=12)
        cert_pem = _http_get_text(RISEUP_CERT_URL, timeout=12)
        ovpn_text = build_riseup_ovpn(chosen, ca_pem, cert_pem, parsed.get('openvpnConfig'))
        cc = chosen['countryCode']
        city_slug = _SAFE_NAME_RE.sub('-', chosen['city'].lower()).strip('-')[:16] or cc.lower()
        name = f'lme-riseup-{cc.lower()}-{city_slug}'
        uuid = _import_ovpn_text(ovpn_text, name)
        return {
            'ok': True,
            'provider': 'riseup',
            'uuid': uuid,
            'name': name,
            'countryCode': cc,
            'countryName': chosen['countryName'],
            'label': f"{chosen['city']}, {cc} (Riseup)",
            'location': chosen['location'],
        }

    raise ValueError(f'Unsupported provider: {args.provider!r}')


def _import_folder(dir_path, only_files=None):
    scan = scan_config_folder(dir_path)
    selected = set(only_files or [])
    imported = []
    errors = []
    for idx, item in enumerate(scan['files']):
        if selected and item['file'] not in selected:
            continue
        if not item['valid']:
            errors.append({'file': item['file'], 'error': 'Invalid config format'})
            continue
        src = Path(item['path'])
        cc = item['countryCode']
        try:
            if item['kind'] == 'openvpn':
                raw = src.read_text(encoding='utf-8', errors='replace')
                uuid = _import_ovpn_text(raw, item['label'])
            else:
                stem = src.stem
                if _WG_BASENAME_RE.fullmatch(stem):
                    uuid = _nmcli_import_and_harden('wireguard', src, stem)
                else:
                    # NM derives the WireGuard interface name from the filename stem (<=15 chars).
                    short = f"wg-{(cc.lower() or 'byo')[:3]}-{idx + 1}"[:15]
                    with tempfile.TemporaryDirectory(prefix='lme-wg-imp-') as tmp:
                        tmp_conf = Path(tmp) / f'{short}.conf'
                        fd = os.open(tmp_conf, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
                        with os.fdopen(fd, 'w', encoding='utf-8') as fh:
                            fh.write(src.read_text(encoding='utf-8', errors='replace'))
                        uuid = _nmcli_import_and_harden('wireguard', tmp_conf, item['label'])
            imported.append({
                'uuid': uuid,
                'name': item['label'],
                'file': item['file'],
                'kind': item['kind'],
                'countryCode': cc,
                'countryName': item['countryName'] or item['label'],
                'source': 'byo',
            })
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
            errors.append({'file': item['file'], 'error': str(exc)})
    return {'ok': len(imported) > 0 or not errors, 'imported': imported, 'errors': errors}


def _read_regular_file_nofollow(file_path):
    """Open a user-selected VPN config safely with O_NOFOLLOW and bounded size."""
    raw_str = str(file_path or '').strip()
    if not raw_str or raw_str.startswith('-') or any(ord(ch) < 32 for ch in raw_str):
        raise ValueError('Invalid VPN config file path.')
    target = Path(raw_str).expanduser()
    flags = os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0)
    fd = os.open(target, flags)
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            raise ValueError('VPN config path must be a regular file.')
        if st.st_size <= 0:
            raise ValueError('VPN config file is empty.')
        if st.st_size > MAX_CONFIG_BYTES:
            raise ValueError('VPN config file exceeds 256 KiB limit.')
        with os.fdopen(fd, 'rb') as fh:
            fd = -1
            data = fh.read(MAX_CONFIG_BYTES + 1)
    finally:
        if fd >= 0:
            os.close(fd)
    if len(data) > MAX_CONFIG_BYTES:
        raise ValueError('VPN config file exceeds 256 KiB limit.')
    return target, data.decode('utf-8', errors='replace')


def _import_single_file(kind, file_path, *, inclusive=False):
    norm_kind = 'wireguard' if str(kind or '').strip().lower() == 'wireguard' else 'openvpn'
    target, raw = _read_regular_file_nofollow(file_path)
    friendly_name = target.stem.strip() or 'lme-vpn'
    nmcli = shutil.which('nmcli')
    if not nmcli:
        raise FileNotFoundError('nmcli is not installed.')
    with tempfile.TemporaryDirectory(prefix='lme-vpn-imp-') as tmp:
        if norm_kind == 'openvpn':
            clean = sanitize_ovpn_text(raw, force_route_nopull=bool(inclusive))
            safe_stem = _SAFE_NAME_RE.sub('-', friendly_name).strip('-')[:48] or 'lme-vpn'
            tmp_file = Path(tmp) / f'{safe_stem}.ovpn'
        else:
            clean = sanitize_wg_text(raw)
            stem = target.stem
            if not _WG_BASENAME_RE.fullmatch(stem):
                stem = (_SAFE_NAME_RE.sub('-', stem).strip('-') or 'wg-imp')[:15]
                if not _WG_BASENAME_RE.fullmatch(stem):
                    stem = 'wg-imp'
            tmp_file = Path(tmp) / f'{stem}.conf'
        fd = os.open(tmp_file, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, 'w', encoding='utf-8') as fh:
            fh.write(clean)
        if inclusive:
            uuid = _nmcli_import_and_harden(norm_kind, tmp_file, friendly_name)
        else:
            res = subprocess.run(
                [nmcli, 'connection', 'import', 'type', norm_kind, 'file', str(tmp_file)],
                capture_output=True,
                text=True,
                timeout=20,
            )
            if res.returncode != 0:
                raise RuntimeError((res.stderr or res.stdout).strip() or 'nmcli connection import failed')
            match = _UUID_RE.search(res.stdout + '\n' + res.stderr)
            if not match:
                raise RuntimeError('Could not determine imported NetworkManager connection UUID.')
            uuid = match.group(0).lower()
            mod = subprocess.run(
                [nmcli, 'connection', 'modify', 'uuid', uuid, 'connection.id', friendly_name],
                capture_output=True,
                text=True,
                timeout=15,
            )
            if mod.returncode != 0:
                raise RuntimeError((mod.stderr or mod.stdout).strip() or 'nmcli connection modify failed')
    return {'ok': True, 'uuid': uuid, 'name': friendly_name, 'kind': norm_kind, 'inclusive': bool(inclusive)}


def build_parser():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='cmd', required=True)

    ft = sub.add_parser('fetch')
    ft.add_argument('--provider', choices=('vpngate', 'riseup'), required=True)
    ft.add_argument('--country', default='')
    ft.add_argument('--limit', type=int, default=40)

    imp = sub.add_parser('import-preset')
    imp.add_argument('--provider', choices=('vpngate', 'riseup'), required=True)
    imp.add_argument('--country', default='')
    imp.add_argument('--host', default='')
    imp.add_argument('--exclude-host', default='')
    imp.add_argument('--location', default='')

    sc = sub.add_parser('scan-folder')
    sc.add_argument('--dir', required=True)

    imf = sub.add_parser('import-folder')
    imf.add_argument('--dir', required=True)
    imf.add_argument('--file', action='append', default=[])

    ims = sub.add_parser('import-file')
    ims.add_argument('--kind', choices=('openvpn', 'wireguard'), required=True)
    ims.add_argument('--file', required=True)
    ims.add_argument('--inclusive', action='store_true')

    return parser


def main():
    parser = build_parser()
    args = parser.parse_args()
    try:
        if args.cmd == 'fetch':
            if args.provider == 'vpngate':
                raw = _http_get_text(VPNGATE_API_URL, timeout=15)
                parsed = parse_vpngate_csv(raw, country_filter=args.country, limit=args.limit)
                result = {
                    'ok': True,
                    'provider': 'vpngate',
                    'countries': parsed['countries'],
                    'relays': parsed['relays'],
                }
            else:
                eip = json.loads(_http_get_text(RISEUP_EIP_URL, timeout=12))
                parsed = parse_riseup_eip(eip)
                result = {
                    'ok': True,
                    'provider': 'riseup',
                    'locations': parsed['locations'],
                }
        elif args.cmd == 'import-preset':
            result = _import_preset(args)
        elif args.cmd == 'scan-folder':
            result = scan_config_folder(args.dir)
        elif args.cmd == 'import-folder':
            result = _import_folder(args.dir, args.file)
        elif args.cmd == 'import-file':
            result = _import_single_file(args.kind, args.file, inclusive=args.inclusive)
        else:
            raise ValueError(f'Unknown subcommand: {args.cmd}')
        print(json.dumps(result))
        return 0
    except (OSError, ValueError, RuntimeError, urllib.error.URLError, json.JSONDecodeError, subprocess.SubprocessError) as error:
        parser.exit(1, f'VPN presets: {error}\n')


if __name__ == '__main__':
    raise SystemExit(main())
