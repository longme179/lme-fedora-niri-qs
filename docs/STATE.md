# Agent state (2026-12-26)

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
  `ci/check_mutations.py`, AST `ci_lib.scan_test_tampering`, `ci/check_pr_integrity.py`,
  `ci/qml_lint_baseline.json`, and Node.js QML JS unit tests.
- **PRs #235–#239**: Hardened CI honesty, VPN/file security, QML reactivity/watchdogs/lock,
  safe perf optimizations, dead-code cleanup, and 14-invariant stdlib property tests.
- **Fluid motion & Audio tab redesign (`ea2c918`, v6.5.1)**: Opt-in `"fluid"` preset with
  continuous morphing, 2D SDF circular `smin` liquid blending (`LiquidBlobSurface.qml` +
  `liquid-blob.frag.qsb`), and 2-column Control Center Audio tab redesign.
- **PR #243 (Performance PR-1)**: Decoupled 2 s `MonitorState` ticks from
  `NativeState`/`ShellState.system`, unloaded `GlassMaterial` shaders on parked `PageHost`/
  `SlideLoader` trees (`maxPages: 0` retained), disabled production `onFrameSwapped`, removed
  eager prewarm, gated settings refreshes/pixmap caches, replaced `Notifications` 1 Hz timer
  with one-shot expiry, suppressed self-write `FileView` echoes, and fixed `vpn_control.py`
  missing-UID `KeyError`.
- **PR #244 (Performance PR-2)**: Added lazy `shutil.which` & schema/import loading across
  Python one-shots, direct `NiriIpc.act()` for `WindowState`, in-process `Calculator.js` for
  Launcher, persistent-SQLite FIFO ingest in `clipboard_watch.py`, single-call
  `vpn_control.py snapshot` + static probe caching + filtered `nmMonitor`, 1–2 call batched
  `NetworkInventoryState` reads, and single-write `LiquidGlassSettings` presets.
- **PRs #245–#246 (Performance PR-3)**: Optimized fragment shaders (`liquid-blob` 2-tap gradient,
  `liquid-glass` dead fillet removal, `eq-lightning` 2-neighbor culling, `wave-progress` guards),
  replaced CPU `Canvas` `qml/components/shapes/` (`-2,170` LOC) with GPU SDF `morph-shape.frag.qsb`,
  removed `LiquidButton` opaque/nested glass overdraw and `LockWallpaper` blur-off FBO, moved
  hover/press micro-motion to render-thread `ScaleAnimator`/native `Behavior`, and sped up
  `check_mutations.py` (symlink overlay) + `test_qml_js_logic.py` (persistent Node.js worker).
- **PRs #247–#251**: Resolved full-codebase P0/P1/P2 audit bugs, `733ef51` adversarial regressions,
  Singularity stability items, and GUI visual display audit fixes (`G01–G14`).
- **PR #252**: Added `s2idle`/`acpiphp` NVIDIA dGPU hotplug diagnostic to `scripts/doctor.sh` and
  `docs/TROUBLESHOOTING.md`.
- **PR #253 (`bf9206b` audit)**: Verified and resolved all 28 security, state-machine, perf,
  visual, and CI findings (`SEC-01..05`, `STM-01..07`, `PRF-01..06`, `GUI-01..08`, `CI-01..02`);
  expanded `ci/check_mutations.py` to `37/37` killed.
- **PR #254**: Smoothed top-bar Activity Island lyric resize (`MotionValue` spring), added
  dual-slot lyric crossfade, and kept `BarGroup` blur regions synchronized during pill morphs.
- **PR #255 (`d6ba050`)**: Deferred `GlassMaterial` nest/host walks until `Component.onCompleted`
  (eliminated live `LiquidButton.targetFill` binding loops), added Niri focused-output
  `activePanelScreen` targeting (`NiriModel.resolveScreen`), moved `SurfaceBlurRegion`/
  `JellyGeometry.js` onto a flat zero-allocation quantized blur mask pipeline, and tightened
  `ci/qml_lint_baseline.json` from `211` down to `26` findings.
- **PR #256 (`6c88e57`)**: Fixed 5 verified edge-case bugs in core Python scripts
  (`display_control.py`, `charge_control.py`, `deploy_state.py`, `sink_files.py`,
  `shell_update.py`), added real-boundary tests + 6 new mutants (`43/43` killed), consolidated
  dual `clipboard_watch.py` processes into one `--kind both` supervisor, archived superseded
  `AUDIT.md`/`OPTIMIZATION_PLAN.md`, and synced `WORKSPACE_MAP.md` + obsolete Q6 comments.
- **Release `6.6.0` (`6536cae`, PR #257)**: Fixed `memory_report.py` `'clipboard worker'` role
  mapping for `clipboard_watch.py` (removed dead `MARKER`) and Python 3.13+/3.14 `ELOOP`
  symlink-loop detection in `content_types.py`; added `ci/unit/test_remaining_scripts.py`
  (`377` unit tests, `48/48` mutations killed) and refreshed `CHANGELOG.md`.
- **PR #258 (`515bae9`, Phase 1)**: Replaced legacy repo skills with
  `.agents/skills/pstack/SKILL.md`, rewrote `AGENTS.md` (with `no-comments` and
  behavioral-testing rules), retired `scripts/perf/` (`probe_patch.py` + 52 QML anchors),
  lowered `ci/qml_lint_baseline.json` (`26 -> 24`), and made `ci/check_pr_integrity.py`
  behavioral-aware.
- **PR #259 (`cc7a09c`, Phase 2)**: Deleted 6 pure QML source-grep test files (migrated 3
  real Node.js tests into `test_qml_js_logic.py`), pruned legacy QML `read_text()` greps from
  8 mixed suites, added `.qsb` binary validation to `ci/check_qml_assets.sh`, and moved
  `ci/check_mutations.py` to 100% behavioral mutants (`48/48` killed).
- **PRs #262–#267**: Fixed Cava visualizer & `MediaAmbient` overlay gating (`#262`), added
  Claude Editorial surface style & serif default (`#263–#264`), fixed Fedora installer
  `ffmpeg`/browser/idempotency (`#265`), unified 9-role typography scale (`#266`), and revamped
  README showcase (`#267`).
- **PRs #268–#269 (`2960048`)**: Added 5 registry-driven `fontWeights` (`body`, `heading`,
  `bar`, `button`, `emphasis`), swept all `172` hardcoded QML weights to `Theme.*Weight` tokens
  with a structural CI guard, prioritized multi-weight Vietnamese serifs (`Source Serif 4`,
  `Literata`, `Noto Serif`), and added `typetogether-literata-fonts` to Fedora requirements.
- **PR #270 (`6eba187`, Phases A–D)**: Retired final `2` `legacyEdges` (`0` edges, `0` cycles),
  fixed `Heartbeat.qml` `qmllint` debt (`10 -> 8`) and `DemoSnapshot.js` `vpn.plugins`, replaced
  `68` procedural `if key` branches in `prefs_store.py` (`-247L`) with declarative
  `settings_schema.py` JSON validation (`51/51` mutations killed), extracted `ThemeLogic.js`
  (`Theme.qml` `-146L`) & `CaptureOps.qml` (`ShellState.qml` `-81L`), and split
  `VpnSettingsPage.qml` (`1,536L -> 76L`) into 5 focused sibling cards + shared helpers.
- **PR #271 (`ef6880a`, daily-driver UX)**: Prioritized 1-click saved Wi-Fi networks
  (`WifiModel.js`, password-modal fallback, SSID filter, collapsible other saved), added
  Bluetooth `Forget` (`RemoveDevice`) + inline battery `%` + grouping in responsive
  `DeviceControls.qml`, added Launcher `>` Command Palette (`LauncherCommands.js`), and added
  bottom-right `ScreenshotPreviewToast.qml` (`latestScreenshot` in `local_ops.py`).
- **Current branch (`fix/poteto-bench-audit-p1-p2`)**: Fixed 7 P1 and 5 P2 post-PR-#271 audit
  bugs (`DeviceControls` 2-col breakpoint `>= 760`, NM forget/IPv4 sync & case-insensitive UUID
  fallback, duplicate same-name saved profiles, PNG `IEND` + `excludePath` + generation-gated
  screenshot copy/toast exit retention, `statusError` latch, `ActivityIsland`/`PageHost` stalled
  async reload warning, `Launcher` feature-gated commands & empty-arrow guard, `VpnState`
  `nmcli monitor` exponential backoff).

## Completed Q6 architecture

Owner-approved decisions (2026-12-08; see [Q6_RETIREMENT_PROPOSAL.md](Q6_RETIREMENT_PROPOSAL.md)):
- **D1(b) — standalone preferences writer:** `scripts/prefs_store.py` (`settings.lock` + atomic
  fsync). Both `shell.qml` and `settings.qml` read via `FileView(watchChanges: true)` and write
  via `StorageState.qml -> scripts/prefs_store.py`.
- **D2 split — one-shots vs. recording supervisor:** One-shot Python helpers for `--restore-session`,
  wallpaper scan, gowall, Material palette, Kitty palette sink (`scripts/palette_sinks.py`), and
  hardware probes (`scripts/platform_ops.py`); **recording-scoped supervisor** for
  `scripts/screen_recording.py` (spawned via QML `Process` only while recording, exits after remux).
- **Standalone stall watchdog:** `qml/services/Heartbeat.qml` stays opt-in (`LME_SHELL_WATCHDOG=1`);
  the `scripts/perf/` `perf/responsive-v2` harness and `probe_patch.py` anchors are retired.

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
