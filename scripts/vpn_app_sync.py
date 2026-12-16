#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Unprivileged per-app VPN sync: managed .desktop wrappers and live cgroupv2 process adoption.

Owned by feature `vpn` (config/vpn.json). Stdlib-only; runs as the desktop user (zero root needed).
Ensures included apps enter `app-lme_vpn_c_<slot>.slice` whether launched from LME Shell, fuzzel,
rofi, niri, or already running (by migrating their process tree into `<slice>/adopted.scope`).
"""
import argparse
import json
import os
from pathlib import Path
import re
import shlex
import sys

MANAGED_MARKER = '# X-LME-VPN-Managed=true'
_SLOT_RE = re.compile(r'^[a-z0-9][a-z0-9_]{0,15}$')
_APP_ID_RE = re.compile(r'^[A-Za-z0-9_.:-]{1,128}$')

_DEFAULT_SYS_DIRS = (
    Path('/usr/local/share/applications'),
    Path('/usr/share/applications'),
    Path('/var/lib/flatpak/exports/share/applications'),
)


def _normalize_slot(raw):
    val = str(raw or 'default').strip().lower()
    if val.startswith('country:'):
        val = val[8:]
    val = re.sub(r'[^a-z0-9_]', '', val)
    if not val or not _SLOT_RE.fullmatch(val):
        return 'default'
    return val[:16]


def _desktop_filename(app_id):
    raw = str(app_id or '').strip()
    if not raw or not _APP_ID_RE.fullmatch(raw) or '/' in raw or '..' in raw:
        return ''
    return raw if raw.endswith('.desktop') else f'{raw}.desktop'


def _find_system_desktop(filename, system_dirs=_DEFAULT_SYS_DIRS):
    for base in system_dirs:
        candidate = Path(base) / filename
        if candidate.is_file():
            return candidate
    return None


def extract_exec_binary(exec_line):
    """Extract the target executable basename from a `.desktop` `Exec=` line."""
    text = str(exec_line or '').strip()
    if text.startswith('Exec='):
        text = text[5:].strip()
    if not text:
        return ''
    try:
        tokens = shlex.split(text)
    except ValueError:
        tokens = text.split()
    idx = 0
    while idx < len(tokens):
        tok = tokens[idx]
        base = Path(tok).name.lower()
        if base == 'env':
            idx += 1
            continue
        if base == 'lme-vpn-run':
            # Skip `lme-vpn-run <country_slot>` wrapper prefix.
            idx += 2
            continue
        if '=' in tok and not tok.startswith('/'):
            idx += 1
            continue
        return base
    return ''


_XDG_EXEC_RESERVED_RE = re.compile(r'[\s"\'\\><~|&;$*?#()`]')


def _xdg_exec_quote(arg):
    text = str(arg)
    if not text or _XDG_EXEC_RESERVED_RE.search(text):
        exec_escaped = text.replace('\\', '\\\\').replace('"', '\\"').replace('$', '\\$').replace('`', '\\`')
        # XDG Desktop Entry KeyFile strings unescape \\ -> \ before Exec= argv parsing.
        keyfile_escaped = exec_escaped.replace('\\', '\\\\')
        return f'"{keyfile_escaped}"'
    return text


def _wrap_desktop_content(raw_text, slot, lme_vpn_run):
    runner = _xdg_exec_quote(str(lme_vpn_run))
    out = [MANAGED_MARKER]
    for line in str(raw_text or '').splitlines():
        if line.strip() == MANAGED_MARKER:
            continue
        if re.match(r'^\s*DBusActivatable\s*=\s*true\s*$', line, re.I):
            out.append('DBusActivatable=false')
        elif line.startswith('Exec='):
            cmd = line[5:].strip()
            if cmd and str(lme_vpn_run) not in cmd:
                out.append(f'Exec={runner} {slot} {cmd}')
            else:
                out.append(line)
        else:
            out.append(line)
    return '\n'.join(out) + '\n'


def sync_desktop_wrappers(
    *,
    mode,
    app_routes,
    lme_vpn_run,
    user_apps_dir=None,
    system_apps_dirs=_DEFAULT_SYS_DIRS,
):
    """Create/update managed `~/.local/share/applications/<app>.desktop` wrappers and clean removed ones."""
    user_dir = Path(user_apps_dir) if user_apps_dir is not None else (Path.home() / '.local/share/applications')
    user_dir.mkdir(parents=True, exist_ok=True)

    active_targets = {}
    if str(mode or 'off') in ('inclusive', 'vpn-only') and isinstance(app_routes, dict):
        for app_id, entry in app_routes.items():
            if not isinstance(entry, dict) or not entry.get('enabled'):
                continue
            fname = _desktop_filename(app_id)
            if fname:
                active_targets[fname] = _normalize_slot(entry.get('country') or 'default')

    wrapped = []
    skipped = []
    removed = []

    # 1. Remove any managed wrappers for apps no longer enabled.
    for existing in sorted(user_dir.glob('*.desktop')):
        if not existing.is_file() or existing.is_symlink():
            continue
        try:
            text = existing.read_text(encoding='utf-8', errors='replace')
        except OSError:
            continue
        if MANAGED_MARKER in text and existing.name not in active_targets:
            try:
                existing.unlink()
                removed.append(existing.name)
            except OSError:
                pass

    # 2. Create or update managed wrappers for active apps (never overwrite unmanaged user overrides).
    if user_dir.is_symlink():
        return {'wrapped': wrapped, 'removed': removed, 'skipped': sorted(active_targets.keys())}
    for fname, slot in sorted(active_targets.items()):
        dest = user_dir / fname
        if dest.is_symlink():
            skipped.append(fname)
            continue
        if dest.exists():
            try:
                cur_text = dest.read_text(encoding='utf-8', errors='replace')
            except OSError:
                skipped.append(fname)
                continue
            if MANAGED_MARKER not in cur_text:
                skipped.append(fname)
                continue
        src = _find_system_desktop(fname, system_apps_dirs)
        if src is None:
            skipped.append(fname)
            continue
        try:
            raw = src.read_text(encoding='utf-8', errors='replace')
            dest.write_text(_wrap_desktop_content(raw, slot, lme_vpn_run), encoding='utf-8')
            wrapped.append(fname)
        except OSError:
            skipped.append(fname)

    return {'wrapped': wrapped, 'removed': removed, 'skipped': skipped}


def _scan_user_procs(uid=None):
    target_uid = os.getuid() if uid is None else int(uid)
    procs = {}
    proc_root = Path('/proc')
    for entry in proc_root.iterdir():
        if not entry.name.isdigit():
            continue
        pid = int(entry.name)
        try:
            if entry.stat().st_uid != target_uid:
                continue
            status_text = (entry / 'status').read_text(encoding='utf-8', errors='replace')
            ppid = 0
            comm = ''
            for line in status_text.splitlines():
                if line.startswith('Name:'):
                    comm = line.split(':', 1)[1].strip()
                elif line.startswith('PPid:'):
                    ppid = int(line.split(':', 1)[1].strip())
            raw_cmd = (entry / 'cmdline').read_bytes()
            cmdline = [p.decode('utf-8', errors='replace') for p in raw_cmd.split(b'\x00') if p]
            cgroup = (entry / 'cgroup').read_text(encoding='utf-8', errors='replace').strip()
            procs[pid] = {'ppid': ppid, 'comm': comm, 'cmdline': cmdline, 'cgroup': cgroup}
        except (OSError, ValueError):
            continue
    return procs


def find_matching_pids(binary_name, procs):
    """Find root PIDs matching `binary_name` plus all of their descendant PIDs."""
    target = str(binary_name or '').strip().lower()
    if not target:
        return []

    children = {}
    roots = set()
    for pid, info in procs.items():
        ppid = int(info.get('ppid') or 0)
        children.setdefault(ppid, []).append(pid)
        comm = str(info.get('comm') or '').strip().lower()
        cmdline = info.get('cmdline') or []
        argv0 = Path(cmdline[0]).name.lower() if cmdline else ''
        argv1 = Path(cmdline[1]).name.lower() if len(cmdline) > 1 else ''
        if (
            comm == target
            or argv0 == target
            or (argv0 in ('sh', 'bash', 'dash') and argv1 in (target, f'{target}.sh'))
        ):
            roots.add(pid)

    matched = set()
    stack = list(roots)
    while stack:
        cur = stack.pop()
        if cur in matched:
            continue
        matched.add(cur)
        for child in children.get(cur, ()):
            if child not in matched:
                stack.append(child)
    return sorted(matched)


def _is_chromium_network_service(info):
    cmdline = info.get('cmdline') or []
    return any('network.mojom.NetworkService' in str(arg) for arg in cmdline)


def find_stale_network_service_pids(pids, procs, target_slice_suffix):
    """Return Chromium/CEF NetworkService PIDs whose cgroup is moving slices so stale sockets/DNS flush cleanly."""
    stale = []
    suffix = str(target_slice_suffix or '').strip('/')
    for pid in pids:
        info = procs.get(pid)
        if not info or not _is_chromium_network_service(info):
            continue
        cur_cg = str(info.get('cgroup') or '')
        if suffix and suffix not in cur_cg:
            stale.append(pid)
    return stale


def _move_pids_to_cgroup(pids, cgroup_dir):
    target_dir = Path(cgroup_dir)
    target_dir.mkdir(parents=True, exist_ok=True)
    procs_file = target_dir / 'cgroup.procs'
    moved = 0
    for pid in pids:
        try:
            procs_file.write_text(f'{int(pid)}\n', encoding='utf-8')
            moved += 1
        except OSError:
            continue
    return moved


def adopt_running_apps(
    *,
    mode,
    app_routes,
    uid=None,
    cgroup_root=Path('/sys/fs/cgroup'),
    system_apps_dirs=_DEFAULT_SYS_DIRS,
):
    """Move running processes of included apps into `<slice>/adopted.scope`, and release removed apps."""
    target_uid = os.getuid() if uid is None else int(uid)
    app_slice = Path(cgroup_root) / f'user.slice/user-{target_uid}.slice/user@{target_uid}.service/app.slice'
    if not app_slice.is_dir():
        return {'adopted': {}, 'released': 0}

    procs = _scan_user_procs(target_uid)
    my_pid = os.getpid()
    adopted = {}
    active_pids = set()

    if str(mode or 'off') in ('inclusive', 'vpn-only') and isinstance(app_routes, dict):
        for app_id, entry in app_routes.items():
            if not isinstance(entry, dict) or not entry.get('enabled'):
                continue
            fname = _desktop_filename(app_id)
            if not fname:
                continue
            search_dirs = (*system_apps_dirs, Path.home() / '.local/share/applications')
            src = _find_system_desktop(fname, search_dirs)
            binary = ''
            if src is not None:
                try:
                    for line in src.read_text(encoding='utf-8', errors='replace').splitlines():
                        if line.startswith('Exec='):
                            binary = extract_exec_binary(line)
                            break
                except OSError:
                    pass
            if not binary:
                binary = fname[:-8].lower()
            pids = [p for p in find_matching_pids(binary, procs) if p != my_pid]
            if not pids:
                continue
            slot = _normalize_slot(entry.get('country') or 'default')
            slice_name = f'app-lme_vpn_c_{slot}.slice'
            target = app_slice / slice_name / 'adopted.scope'
            stale_netsvc = find_stale_network_service_pids(pids, procs, slice_name)
            moved = _move_pids_to_cgroup(pids, target)
            if moved:
                recycled = 0
                for ns_pid in stale_netsvc:
                    try:
                        os.kill(int(ns_pid), 15)  # SIGTERM: Chromium/CEF respawns NetworkService inside the new slice
                        recycled += 1
                    except OSError:
                        pass
                adopted[fname] = {'slot': slot, 'pids': moved, 'recycledNetworkService': recycled}
                active_pids.update(pids)

    # Release any stale PIDs left inside `app-lme_vpn_c_*.slice/adopted.scope` that are no longer active.
    released = 0
    direct_scope = app_slice / 'app-lme_vpn_direct.scope'
    for slice_dir in app_slice.glob('app-lme_vpn_c_*.slice'):
        adopt_file = slice_dir / 'adopted.scope' / 'cgroup.procs'
        if not adopt_file.is_file():
            continue
        try:
            stale = [
                int(line.strip())
                for line in adopt_file.read_text(encoding='utf-8', errors='replace').splitlines()
                if line.strip().isdigit() and int(line.strip()) not in active_pids
            ]
        except OSError:
            continue
        if stale:
            released += _move_pids_to_cgroup(stale, direct_scope)

    return {'adopted': adopted, 'released': released}


def build_parser():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='cmd', required=True)
    sy = sub.add_parser('sync')
    sy.add_argument('--mode', default='off')
    sy.add_argument('--routes-json', default='{}')
    sy.add_argument('--lme-vpn-run', required=True)
    sy.add_argument('--no-adopt', action='store_true')
    return parser


def main():
    parser = build_parser()
    args = parser.parse_args()
    try:
        routes = json.loads(args.routes_json or '{}')
        if not isinstance(routes, dict):
            routes = {}
        wrappers = sync_desktop_wrappers(
            mode=args.mode,
            app_routes=routes,
            lme_vpn_run=args.lme_vpn_run,
        )
        adoption = {'adopted': {}, 'released': 0}
        if not args.no_adopt:
            adoption = adopt_running_apps(mode=args.mode, app_routes=routes)
        print(json.dumps({'ok': True, **wrappers, **adoption}))
        return 0
    except (OSError, ValueError, json.JSONDecodeError) as error:
        parser.exit(1, f'VPN app sync: {error}\n')


if __name__ == '__main__':
    raise SystemExit(main())
