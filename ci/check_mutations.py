"""Stdlib-only parallel mutation gate: proves unit tests kill realistic bugs in temp copies.

Never mutates the working tree. Copies ci/, scripts/, config/, and qml/ into each
mutant's TemporaryDirectory, applies realistic mutants across Python gates,
scripts, QML action/state contracts, and pure-JS QML modules, runs the
corresponding unit test suites in parallel via ThreadPoolExecutor, and requires
a 100% kill rate.
"""
import concurrent.futures
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import time

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]

MUTANTS = [
    {
        "name": "ci_lib.scan_secrets_noop",
        "file": "ci/ci_lib.py",
        "old": "    for i, line in enumerate(text.splitlines(), 1):",
        "new": "    if True:\n        return []\n    for i, line in enumerate(text.splitlines(), 1):",
        "test": "ci/unit/test_ci_lib.py",
    },
    {
        "name": "ci_lib.check_state_budget_skip_lines",
        "file": "ci/ci_lib.py",
        "old": "    if len(lines) > max_lines:\n        errors.append(f\"line count {len(lines)} exceeds budget {max_lines}\")",
        "new": "    if False and len(lines) > max_lines:\n        errors.append(f\"line count {len(lines)} exceeds budget {max_lines}\")",
        "test": "ci/unit/test_ci_lib.py",
    },
    {
        "name": "ci_lib.scan_test_tampering_noop",
        "file": "ci/ci_lib.py",
        "old": "    hits = []\n    for path in targets:",
        "new": "    hits = []\n    return hits\n    for path in targets:",
        "test": "ci/unit/test_ci_lib.py",
    },
    {
        "name": "ci_lib.parse_requirements_allow_outside_section",
        "file": "ci/ci_lib.py",
        "old": '        if current is None or not re.fullmatch(r"[A-Za-z0-9._+-]+", s):',
        "new": "        if False:",
        "test": "ci/unit/test_ci_lib.py",
    },
    {
        "name": "qml_ratchet.drop_new_finding_failure",
        "file": "ci/qml_ratchet.py",
        "old": '    if new:\n        print(f"FAIL: {sum(new.values())} new qmllint finding(s); pay the debt or re-baseline with a reason")\n        return 1',
        "new": '    if False and new:\n        print(f"FAIL: {sum(new.values())} new qmllint finding(s); pay the debt or re-baseline with a reason")\n        return 1',
        "test": "ci/unit/test_qml_ratchet.py",
    },
    {
        "name": "qml_ratchet.drop_inline_allowlist_enforcement",
        "file": "ci/qml_ratchet.py",
        "old": '    if current["inline_disallowlist"]:',
        "new": '    if False and current["inline_disallowlist"]:',
        "test": "ci/unit/test_qml_ratchet.py",
    },
    {
        "name": "prefs_store.font_size_skip_bounds",
        "file": "scripts/prefs_store.py",
        "old": '    if key in FONT_SIZE_SPECS and type(value) is int:\n        spec = FONT_SIZE_SPECS[key]\n        if spec["min"] <= value <= spec["max"]:\n            return value',
        "new": '    if key in FONT_SIZE_SPECS and type(value) is int:\n        return value',
        "test": "ci/unit/test_prefs_store.py",
    },
    {
        "name": "prefs_store.font_weight_skip_validation",
        "file": "scripts/prefs_store.py",
        "old": '    if key in FONT_WEIGHT_SPECS and type(value) is int:\n        if value in ALLOWED_FONT_WEIGHTS:\n            return value',
        "new": '    if key in FONT_WEIGHT_SPECS and type(value) is int:\n        return value',
        "test": "ci/unit/test_typography_scale.py",
    },
    {
        "name": "settings_schema.drop_enum_check",
        "file": "scripts/settings_schema.py",
        "old": '            if "enum" in definition:\n                if value in definition["enum"]:\n                    return value',
        "new": '            if "enum" in definition:\n                return value',
        "test": "ci/unit/test_prefs_store.py",
    },
    {
        "name": "settings_schema.drop_number_bounds",
        "file": "scripts/settings_schema.py",
        "old": '            and definition["min"] <= value <= definition["max"]\n        ):\n            return float(value)',
        "new": '            and True\n        ):\n            return float(value)',
        "test": "ci/unit/test_prefs_store.py",
    },
    {
        "name": "prefs_store.corrupt_json_allow_overwrite",
        "file": "scripts/prefs_store.py",
        "old": "                if self._corrupt:\n                    raise CommandError(_CORRUPT_SETTINGS_MESSAGE)",
        "new": "                if False and self._corrupt:\n                    raise CommandError(_CORRUPT_SETTINGS_MESSAGE)",
        "test": "ci/unit/test_prefs_store.py",
    },
    {
        "name": "local_ops.notes_skip_symlink_refusal",
        "file": "scripts/local_ops.py",
        "old": "    if path.is_symlink() or (path.exists() and not path.is_file()):",
        "new": "    if False:",
        "test": "ci/unit/test_local_ops.py",
    },
    {
        "name": "local_ops.calculate_ignore_error",
        "file": "scripts/local_ops.py",
        "old": '    if op == "calculate":\n        query = payload.get("query")\n        result = calculate(query)\n        return {"ok": True, "message": result, "query": query}',
        "new": '    if op == "calculate":\n        query = payload.get("query")\n        try:\n            result = calculate(query)\n        except Exception:\n            result = "0"\n        return {"ok": True, "message": result, "query": query}',
        "test": "ci/unit/test_local_ops.py",
    },
    {
        "name": "media_ops.gowall_skip_boundary_check",
        "file": "scripts/media_ops.py",
        "old": "        or not source.is_relative_to(cache_root)",
        "new": "        or False",
        "test": "ci/unit/test_media_ops.py",
    },
    {
        "name": "check_architecture.skip_cycle_reporting",
        "file": "scripts/check_architecture.py",
        "old": '    for edge in sorted(current_cycles - cycles.keys()):\n        errors.append("New cycle edge: " + " -> ".join(edge))',
        "new": '    for edge in []:\n        errors.append("New cycle edge: " + " -> ".join(edge))',
        "test": "ci/unit/test_architecture_and_probes.py",
    },
    {
        "name": "LauncherSearch.js_break_prefix_score",
        "file": "qml/services/LauncherSearch.js",
        "old": "    if (name.startsWith(term)) return 85;",
        "new": "    if (name.startsWith(term)) return 50;",
        "test": "ci/unit/test_qml_js_logic.py",
    },
    {
        "name": "KeybindsKdl.js_ignore_disabled_nodes",
        "file": "qml/services/KeybindsKdl.js",
        "old": '            const disabled = kind === "disabled";',
        "new": "            const disabled = false;",
        "test": "ci/unit/test_qml_js_logic.py",
    },
    {
        "name": "ActionPending.js_drop_pending_flag",
        "file": "qml/services/ActionPending.js",
        "old": "        pending: Object.assign({}, state.pending, {[action]: true})});",
        "new": "        pending: state.pending});",
        "test": "ci/unit/test_qml_js_logic.py",
    },
    {
        "name": "Digest.js_drop_sort_keys",
        "file": "qml/services/Digest.js",
        "old": "    const keys = Object.keys(value).sort();",
        "new": "    const keys = Object.keys(value);",
        "test": "ci/unit/test_qml_js_logic.py",
    },
    {
        "name": "ControlGridLogic.js_skip_bounds_check",
        "file": "qml/components/ControlGridLogic.js",
        "old": "    if (!origin || row < 0 || row >= rows || col < 0 || col + widths[id] > columns) return null;",
        "new": "    if (!origin) return null;",
        "test": "ci/unit/test_qml_js_logic.py",
    },
    {
        "name": "DemoSnapshot.js_drop_volume_clamp",
        "file": "qml/services/DemoSnapshot.js",
        "old": "function clamp(v, lo, hi) { return Math.min(hi, Math.max(lo, Math.round(Number(v)))); }",
        "new": "function clamp(v, lo, hi) { return Math.round(Number(v)); }",
        "test": "ci/unit/test_qml_js_logic.py",
    },
    {
        "name": "NightLightModel.js_break_midnight_wrap",
        "file": "qml/services/NightLightModel.js",
        "old": "    const scheduled = first < last ? (first <= minute && minute < last) : (minute >= first || minute < last);",
        "new": "    const scheduled = first <= minute && minute < last;",
        "test": "ci/unit/test_qml_js_logic.py",
    },
    {
        "name": "NiriModel.js_skip_unknown_event_invalidation",
        "file": "qml/services/NiriModel.js",
        "old": "    if (!handler || !isObject(payload) || !handler(state, payload)) { invalidate(state); return true; }",
        "new": "    if (!handler || !isObject(payload) || !handler(state, payload)) { return false; }",
        "test": "ci/unit/test_qml_js_logic.py",
    },
    {
        "name": "platform_ops.drop_poweroff_op",
        "file": "scripts/platform_ops.py",
        "old": '    if op == "poweroff":',
        "new": '    if op == "__removed_poweroff__":',
        "test": "ci/unit/test_action_dispatch_contract.py",
    },
    {
        "name": "PlatformState.qml_drop_poweroff_action",
        "file": "qml/services/PlatformState.qml",
        "old": '"poweroff", "reboot", "suspend", "logout", "openSettings", "desktopEdit",',
        "new": '"reboot", "suspend", "logout", "openSettings", "desktopEdit",',
        "test": "ci/unit/test_action_dispatch_contract.py",
    },
    {
        "name": "FontCatalog.js_keep_subweight_variants",
        "file": "qml/services/FontCatalog.js",
        "old": "        if (baseFamily(canonical, map)) continue;",
        "new": "        if (false && baseFamily(canonical, map)) continue;",
        "test": "ci/unit/test_qml_js_logic.py",
    },
    {
        "name": "VpnModel.js_drop_wg_basename_check",
        "file": "qml/services/VpnModel.js",
        "old": "        if (!WG_BASENAME_RE.test(base)) {",
        "new": "        if (false && !WG_BASENAME_RE.test(base)) {",
        "test": "ci/unit/test_qml_js_logic.py",
    },
    {
        "name": "VpnPlans.js_drop_single_active_disconnect",
        "file": "qml/services/VpnPlans.js",
        "old": "    if (!allowMulti) {",
        "new": "    if (false) {",
        "test": "ci/unit/test_qml_js_logic.py",
    },
    {
        "name": "vpn_control.drop_iface_validation",
        "file": "scripts/vpn_control.py",
        "old": "    if not _IFACE_RE.fullmatch(value):",
        "new": "    if False:",
        "test": "ci/unit/test_vpn_control.py",
    },
    {
        "name": "vpn_control.drop_multi_split_masquerade",
        "file": "scripts/vpn_control.py",
        "old": "        nat_rules.append(f'        meta mark {mark_hex} oifname \"{iface}\" masquerade')",
        "new": "        pass",
        "test": "ci/unit/test_vpn_control.py",
    },
    {
        "name": "vpn_presets.drop_ovpn_script_strip",
        "file": "scripts/vpn_presets.py",
        "old": "        if directive in _FORBIDDEN_OVPN_DIRECTIVES or directive not in _ALLOWED_OVPN_DIRECTIVES:",
        "new": "        if False and (directive in _FORBIDDEN_OVPN_DIRECTIVES or directive not in _ALLOWED_OVPN_DIRECTIVES):",
        "test": "ci/unit/test_vpn_presets.py",
    },
    {
        "name": "VpnModel.js_drop_inclusive_slice_country",
        "file": "qml/services/VpnModel.js",
        "old": "            const key = normalizeSlotKey(entry.country || \"default\");",
        "new": "            const key = \"default\";",
        "test": "ci/unit/test_qml_js_logic.py",
    },
    {
        "name": "vpn_control.drop_dns_dnat",
        "file": "scripts/vpn_control.py",
        "old": "            f'        socket cgroupv2 level 5 \"{slice_path}\" ip daddr 127.0.0.53 udp dport 53 dnat ip to {dns}:53'",
        "new": "            ''",
        "test": "ci/unit/test_vpn_control.py",
    },
    {
        "name": "VpnModel.js_allow_physical_uplink_slot",
        "file": "qml/services/VpnModel.js",
        "old": "        if (!t || !t.interface || !IFACE_RE.test(t.interface) || isPhysicalUplink(t.interface)) continue;",
        "new": "        if (!t || !t.interface || !IFACE_RE.test(t.interface)) continue;",
        "test": "ci/unit/test_qml_js_logic.py",
    },
    {
        "name": "vpn_control.drop_reconcile_mode_check",
        "file": "scripts/vpn_control.py",
        "old": "    if mode not in ('inclusive', 'vpn-only'):",
        "new": "    if False:",
        "test": "ci/unit/test_vpn_control.py",
    },
    {
        "name": "ActionPending.js_ignore_settled_serial",
        "file": "qml/services/ActionPending.js",
        "old": "    if (serial !== undefined && state.local[action] !== undefined && state.local[action] > serial) return state;",
        "new": "    if (false && serial !== undefined && state.local[action] !== undefined && state.local[action] > serial) return state;",
        "test": "ci/unit/test_adversarial_audit_bf9206b.py",
    },
    {
        "name": "Calculator.js_drop_python_modulo_sign",
        "file": "qml/services/Calculator.js",
        "old": "                left = checkBound((r !== 0 && ((r < 0) !== (right < 0))) ? r + right : r);",
        "new": "                left = checkBound(r);",
        "test": "ci/unit/test_pr2_cli_and_fastpaths.py",
    },
    {
        "name": "JellyGeometry.js_skip_flat_warp_loop",
        "file": "qml/components/JellyGeometry.js",
        "old": "        for (let i = 0; i < wCount; ++i) {",
        "new": "        for (let i = 0; i < 0; ++i) {",
        "test": "ci/unit/test_qml_js_logic.py",
    },
    {
        "name": "qml_ratchet.allow_piggybacked_disable",
        "file": "ci/qml_ratchet.py",
        "old": "        if not tokens or not set(tokens).issubset(allowed):",
        "new": "        if not any(a in line for a in allowed):",
        "test": "ci/unit/test_adversarial_audit_bf9206b.py",
    },
    {
        "name": "vpn_control.reintroduce_killswitch_established",
        "file": "scripts/vpn_control.py",
        "old": "        '        oifname \"lo\" accept',\n    ]",
        "new": "        '        oifname \"lo\" accept',\n        '        ct state established,related accept',\n    ]",
        "test": "ci/unit/test_adversarial_audit_bf9206b.py",
    },
    {
        "name": "display_control.drop_raw_mode_index",
        "file": "scripts/display_control.py",
        "old": "            if type(index) is int and i == index:",
        "new": "            if type(index) is int and len(modes) - 1 == index:",
        "test": "ci/unit/test_core_scripts_hardening.py",
    },
    {
        "name": "charge_control.drop_threshold_digit_check",
        "file": "scripts/charge_control.py",
        "old": "            if not value.isdigit() or not (1 <= int(value) <= 100):",
        "new": "            if False:",
        "test": "ci/unit/test_core_scripts_hardening.py",
    },
    {
        "name": "deploy_state.skip_missing_backup_preflight",
        "file": "scripts/deploy_state.py",
        "old": "            if current != before and before[0] in ('file', 'directory'):",
        "new": "            if False and current != before and before[0] in ('file', 'directory'):",
        "test": "ci/unit/test_core_scripts_hardening.py",
    },
    {
        "name": "sink_files.allow_symlink_backup_restore",
        "file": "scripts/sink_files.py",
        "old": "        if backup_path.is_symlink():",
        "new": "        if False and backup_path.is_symlink():",
        "test": "ci/unit/test_core_scripts_hardening.py",
    },
    {
        "name": "shell_update.skip_dirty_worktree_check",
        "file": "scripts/shell_update.py",
        "old": "        if self.git('status', '--porcelain=v1', '--untracked-files=normal'):",
        "new": "        if False:",
        "test": "ci/unit/test_core_scripts_hardening.py",
    },
    {
        "name": "feature_catalog.allow_noncanonical_index",
        "file": "scripts/feature_catalog.py",
        "old": '    if path.read_text(encoding="utf-8") != canonical_index(index):',
        "new": "    if False:",
        "test": "ci/unit/test_core_scripts_hardening.py",
    },
    {
        "name": "memory_report.drop_clipboard_watch_worker_role",
        "file": "scripts/memory_report.py",
        "old": '                        "clipboard_watch.py": "clipboard worker",',
        "new": '                        "clipboard.py": "clipboard worker",',
        "test": "ci/unit/test_remaining_scripts.py",
    },
    {
        "name": "content_types.skip_eloop_symlink_check",
        "file": "scripts/content_types.py",
        "old": "if exc.errno == errno.ELOOP:",
        "new": "if False:",
        "test": "ci/unit/test_remaining_scripts.py",
    },
    {
        "name": "bluetooth_agent.pin_skip_utf8_byte_length",
        "file": "scripts/bluetooth_agent.py",
        "old": 'len(value.encode("utf-8"))',
        "new": "len(value)",
        "test": "ci/unit/test_remaining_scripts.py",
    },
    {
        "name": "palette_render.skip_contrast_enforcement",
        "file": "scripts/palette_render.py",
        "old": "    if contrast_ratio(fg_hex, bg_hex) >= minimum:",
        "new": "    if True:",
        "test": "ci/unit/test_remaining_scripts.py",
    },
    {
        "name": "image_utilities.allow_bad_dimensions",
        "file": "scripts/image_utilities.py",
        "old": "        if not isinstance(size,str) or not re.fullmatch(r'[1-9][0-9]{0,4}x[1-9][0-9]{0,4}',size): raise ValueError('Enter dimensions such as 1920x1080')",
        "new": "        if False: raise ValueError('Enter dimensions such as 1920x1080')",
        "test": "ci/unit/test_remaining_scripts.py",
    },
]

COPY_DIRS = ("ci", "scripts", "config", "qml")
COPY_FILES = ("shell.qml",)


def _build_overlay(dst_root: pathlib.Path, copy_rel_paths: tuple[str, ...]) -> None:
    """Create a symlink overlay of REPO_ROOT, copying source/config files under COPY_DIRS while symlinking binaries/top files."""
    copy_set = {pathlib.PurePosixPath(p) for p in copy_rel_paths if p}

    def populate(rel_dir: pathlib.PurePosixPath) -> None:
        src_dir = REPO_ROOT / rel_dir
        dst_dir = dst_root / rel_dir
        dst_dir.mkdir(parents=True, exist_ok=True)
        for entry in src_dir.iterdir():
            if entry.name == "__pycache__" or entry.suffix == ".pyc":
                continue
            rel_entry = rel_dir / entry.name
            dst_entry = dst_root / rel_entry
            if entry.is_dir():
                populate(rel_entry)
            elif entry.is_file():
                # Keep .py (Path(__file__).resolve) and config/*.json (feature_catalog symlink check) local;
                # symlink all other assets (qml/, js/, shaders, shell scripts, kdl) to keep overlay fast.
                keep_local = (
                    entry.suffix == ".py"
                    or (rel_entry.parts[:1] == ("config",) and entry.suffix == ".json")
                    or rel_entry in copy_set
                )
                if keep_local:
                    shutil.copy2(entry, dst_entry)
                else:
                    os.symlink(entry, dst_entry)

    for rel in COPY_DIRS:
        src = REPO_ROOT / rel
        if src.is_dir():
            populate(pathlib.PurePosixPath(rel))
    for rel in COPY_FILES:
        src = REPO_ROOT / rel
        if not src.is_file():
            continue
        rel_p = pathlib.PurePosixPath(rel)
        if rel_p in copy_set:
            shutil.copy2(src, dst_root / rel)
        else:
            os.symlink(src, dst_root / rel)


def _run_mutant(mutant: dict) -> tuple[str, str]:
    with tempfile.TemporaryDirectory() as tmp:
        root = pathlib.Path(tmp).resolve()
        _build_overlay(root, (mutant["file"], mutant["test"]))
        target = root / mutant["file"]
        text = target.read_text(encoding="utf-8")
        if mutant["old"] not in text:
            return mutant["name"], f"ERROR: mutant anchor not found in {mutant['file']}"
        target.write_text(text.replace(mutant["old"], mutant["new"], 1), encoding="utf-8")

        env = os.environ.copy()
        env["PYTHONPATH"] = f"{root / 'ci'}:{root / 'scripts'}"
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        try:
            proc = subprocess.run(
                [sys.executable, "-m", "unittest", mutant["test"]],
                cwd=root,
                env=env,
                capture_output=True,
                text=True,
                timeout=60,
                check=False,
            )
        except subprocess.TimeoutExpired:
            return mutant["name"], "KILLED"
        if proc.returncode != 0:
            return mutant["name"], "KILLED"
        return mutant["name"], "SURVIVED"


def _check_baseline(test_path: str) -> tuple[str, bool, str]:
    with tempfile.TemporaryDirectory() as tmp:
        root = pathlib.Path(tmp).resolve()
        _build_overlay(root, (test_path,))
        env = os.environ.copy()
        env["PYTHONPATH"] = f"{root / 'ci'}:{root / 'scripts'}"
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        try:
            proc = subprocess.run(
                [sys.executable, "-m", "unittest", test_path],
                cwd=root,
                env=env,
                capture_output=True,
                text=True,
                timeout=60,
                check=False,
            )
        except subprocess.TimeoutExpired:
            return test_path, False, "timed out after 60s"
        if proc.returncode != 0:
            detail = (proc.stderr or proc.stdout or "").strip().splitlines()[-1:]
            return test_path, False, detail[0] if detail else f"rc={proc.returncode}"
        return test_path, True, ""


def main() -> int:
    started = time.monotonic()
    baseline_tests = sorted({m["test"] for m in MUTANTS})
    baseline_workers = min(len(baseline_tests), max(4, os.cpu_count() or 4))
    with concurrent.futures.ThreadPoolExecutor(max_workers=baseline_workers) as pool:
        for test_path, ok, detail in pool.map(_check_baseline, baseline_tests):
            if not ok:
                print(f"BASELINE FAILED: {test_path}: {detail}")
                return 2

    max_workers = min(len(MUTANTS), max(4, os.cpu_count() or 4))
    results = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as pool:
        for name, status in pool.map(_run_mutant, MUTANTS):
            results[name] = status

    killed = 0
    errors = 0
    for name in sorted(results):
        status = results[name]
        if status == "KILLED":
            killed += 1
            print(f"KILLED: {name}")
        elif status == "SURVIVED":
            print(f"SURVIVED: {name}")
        else:
            errors += 1
            print(f"{status}: {name}")

    total = len(MUTANTS)
    elapsed = time.monotonic() - started
    print(f"Mutation score: {killed}/{total} killed in {elapsed:.2f}s")
    if errors:
        return 2
    return 0 if killed == total else 1


if __name__ == "__main__":
    raise SystemExit(main())
