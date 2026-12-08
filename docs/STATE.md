# Agent state (2026-12-08)

Read this file first; use [INDEX.md](INDEX.md) for docs, [ARCHITECTURE.md](ARCHITECTURE.md) for
contracts, and [WORKSPACE_MAP.md](WORKSPACE_MAP.md) for module relationships. Do not read
`docs/archive/` unless answering a historical question.

## Current baseline

- `main` post PR #220: **71.5% QML-side runtime**; all Q1–Q5 families own their native flows,
  **Q6 Leg 1 (`D1(b)` standalone `scripts/prefs_store.py` + `StorageState.qml`)** and **Q6 Leg 2
  (2a capture/recording/catalog + 2b one-shot `MediaOpsState`/`PlatformState`/`LocalOpsState`)** are
  complete. **ONLY Q6 Leg 3 (retiring `desktop_backend.py` & ~45 fallback `.py` files)** remains.
- **PR #216**: zero-idle CPU & UI polish (`PageHost`/`PanelStage` retained pages, `MediaAmbient` idle fix).
- **PR #217**: suspend/lock hardening (`LockState`, `qml/features/lock/`, `prepare-sleep`/`resume` handshake).
- **PR #218**: post-unlock hardening & hybrid-GPU documentation.
- **PR #219**: single-registry `config/motion-presets.json` & Aperture motion profile.
- **PR #220**: popup blur close sync.
- **Current branch (`feat/q6-leg2b-remaining-one-shots`)**: Q6 Leg 2b — remaining one-shot
  services (`MediaOpsState.qml`, `PlatformState.qml`, `LocalOpsState.qml` + `media_ops.py`,
  `platform_ops.py`, `local_ops.py`) and live `ShellState.*` UI projections; only Q6 Leg 3 remains.

## Approved next phase: Q6 (retiring `desktop_backend.py`)

Owner-approved decisions (2026-12-08; see [Q6_RETIREMENT_PROPOSAL.md](Q6_RETIREMENT_PROPOSAL.md)):
- **D1(b) — standalone preferences writer:** Keep `scripts/prefs_store.py` (`settings.lock` + atomic
  fsync; remove `desktop_backend` import). Both `shell.qml` and `settings.qml` read via
  `FileView(watchChanges: true)` and write via `StorageState.qml -> scripts/prefs_store.py`. Do NOT
  use `Quickshell.IpcHandler` D1(a), which breaks standalone `settings.qml`.
- **D2 split — one-shots vs. recording supervisor:** One-shot Python helpers for `--restore-session`,
  wallpaper scan, gowall, Material palette, and Kitty palette sink (`scripts/palette_sinks.py`);
  **recording-scoped supervisor process** for `scripts/screen_recording.py` (spawned via QML
  `Process` only while recording, exits after remux).
- **Pre-Q6 freeze rules:**
  - Do NOT reorganize `qml/` or `scripts/` directory trees before Q6 Leg 3 deletes fallback Python files.
  - Do NOT bulk-unwrap semicolon-packed QML lines: 20 QML files have exact substring anchors in
    `scripts/perf/probe_patch.py`.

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
