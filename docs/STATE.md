# Agent state (2026-12-08)

Read this file first; use [INDEX.md](INDEX.md) for docs, [ARCHITECTURE.md](ARCHITECTURE.md) for
contracts, and [WORKSPACE_MAP.md](WORKSPACE_MAP.md) for module relationships. Do not read
`docs/archive/` unless answering a historical question.

## Current baseline

- **Q6 COMPLETE (80.8% QML-side, `desktop_backend.py` daemon retired):** QML services own all
  live state and action routing (`ShellState.qml` + native QML singletons + `DemoSnapshot.js`
  for demo/preview modes), backed by standalone one-shot Python CLI helpers (`prefs_store.py`,
  `media_ops.py`, `platform_ops.py`, `local_ops.py`) and recording-scoped `screen_recording.py`.
  Runtime mix: `27,143 QML/JS vs 6,433 Python` (`-4,327` runtime Python lines vs `71.5%` pre-Q6;
  T1's `85%` target predated post-Q5 additions such as Kitty sinks `+571L`, `bluetooth_agent`,
  and `idle_control`/`prefs_store`/`*_ops` one-shots).
- **PR #216**: zero-idle CPU & UI polish (`PageHost`/`PanelStage` retained pages, `MediaAmbient` idle fix).
- **PR #217**: suspend/lock hardening (`LockState`, `qml/features/lock/`, `prepare-sleep`/`resume` handshake).
- **PR #218**: post-unlock hardening & hybrid-GPU documentation.
- **PR #219**: single-registry `config/motion-presets.json` & Aperture motion profile.
- **PR #220**: popup blur close sync.
- **Branch `fix/restore-actions-settings-and-dispatch-gate`**: Added
  `ci/unit/test_action_dispatch_contract.py` (live-shell & `settingsApp === true` QML action
  dispatch + `scripts/*_ops.py` parity + zero `ShellState.backend` gate) and expanded
  `ci/check_mutations.py` to 22 mutants (`22/22` kill gate), building on
  `.agents/skills/honest-testing/SKILL.md`, AST `ci_lib.scan_test_tampering`,
  `ci/check_pr_integrity.py`, `ci/qml_lint_baseline.json` (`211` findings), and Node.js QML JS
  unit tests.
- **Current branch (`feat/vpn-and-split-tunneling`)**: Added `qml/services/VpnModel.js`,
  `qml/services/VpnPlans.js`, `scripts/vpn_control.py` (nftables kill switch, cgroupv2 app
  split, WireGuard dump, `trusted_helper`), `ci/unit/test_vpn_control.py`,
  `TestVpnModelJs`/`TestVpnPlansJs` in `ci/unit/test_qml_js_logic.py`, and 3 VPN mutants in
  `ci/check_mutations.py` (`26/26` kill gate).

## Completed Q6 architecture

Owner-approved decisions (2026-12-08; see [Q6_RETIREMENT_PROPOSAL.md](Q6_RETIREMENT_PROPOSAL.md)):
- **D1(b) — standalone preferences writer:** `scripts/prefs_store.py` (`settings.lock` + atomic
  fsync). Both `shell.qml` and `settings.qml` read via `FileView(watchChanges: true)` and write
  via `StorageState.qml -> scripts/prefs_store.py`.
- **D2 split — one-shots vs. recording supervisor:** One-shot Python helpers for `--restore-session`,
  wallpaper scan, gowall, Material palette, Kitty palette sink (`scripts/palette_sinks.py`), and
  hardware probes (`scripts/platform_ops.py`); **recording-scoped supervisor** for
  `scripts/screen_recording.py` (spawned via QML `Process` only while recording, exits after remux).
- **Probe anchors:** 20 QML files keep exact substring anchors in `scripts/perf/probe_patch.py`.

## Active compatibility & exceptions

- Public facades (`Pending.js` `pendingActions`/`emit`/`handle`/`snapshot`, `DEFAULT_PREFERENCES`/
  `validate_preference`, `PORTABLE`/`APPEARANCE_KEYS`, integer `controlTab`/named env mapping,
  `PageNavigation` `navigateRequested`, `ClipboardFeature`, `Notifications.start`) stay compatible
  until zero consumers + owner approval.
- Descriptor-provider domains (light, controller batches, audio W1, wifi W2) keep explicit fallback
  factories and withdrawal diagnostics until owner-approved retirement.
- Legacy 68-key schema fragment, validator/default bindings, and bar-layout resolver retire only
  with their last consumer/fault contract.
- `config/architecture.json` records allowed legacy edges/cycles; remove exceptions when an edge
  vanishes, never widen them to pass a check. Source-size ceilings were lifted on 2026-11-24.
- Runtime Python helpers (`file_search`, `clipboard`, `clipboard_watch.py`, `json_store`,
  `charge_control`, `idle_control.py`, `shell_update`) stay Python by design.
- Hard numeric memory/RAM caps were lifted on 2026-11-24; monitor aggregate PSS with
  `scripts/memory_report.py`.

## Maintenance rules for future AI agents

- **STATE budget (CI-enforced):** Keep `docs/STATE.md` at `<=150` lines, `<=12 KB`, and
  `<=400` chars/line.
- **Migration log:** Record milestone details in [MIGRATION_LOG.md](MIGRATION_LOG.md) in
  reverse-chronological order directly under `# Migration summaries` (`<=30` lines/entry).
- **Archiving:** Move completed plans and superseded reviews/audits to `docs/archive/plans/`
  and `docs/archive/reviews/`.
- **Integrity:** Keep `REL:`/`INVARIANT:`/`GOTCHA:` paths valid; never leave personal
  home-directory paths or scratch summaries (`CHANGES_SUMMARY.md`).
- **Pre-PR checks:** Run `./scripts/check.sh`, `./ci/check_repo.sh`, and `./ci/check_qml_assets.sh`
  (plus `./ci/fedora_qmllint.sh` on Fedora) before opening a PR.
