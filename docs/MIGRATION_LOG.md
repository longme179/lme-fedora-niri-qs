# Migration summaries

## 2026-12-27 — Post-PR #271 bench-test & forensic bug fixes (`fix/poteto-bench-audit-p1-p2`)

- **Wi-Fi & Devices layout (`DeviceControls.qml`, `NetworkState.qml`, `WifiModel.js`):** Raised `DeviceControls` 2-column breakpoint from `540px` to `760px` so default `600px` Control Center never crushes labels or overflows buttons; optimistically pruned forgotten UUIDs with `500 ms` delayed NM re-sync and `wifi.connected`/`wifiEnabled` listeners so `activeIp4` and `allSavedProfiles` stay current; matched saved UUIDs case-insensitively with SSID fallback; preserved duplicate same-name saved profiles in `otherSaved`.
- **Screenshot pipeline & toast polish (`local_ops.py`, `CaptureOps.qml`, `ShellState.qml`, `ClipboardState.qml`, `ScreenshotPreviewToast.qml`):** Verified PNG `IEND` trailer, tightened `sinceMs` cutoff to `250 ms`, and added `excludePath` in `latestScreenshot`; added capture generation token + verified-path `captureSaved` emission so `ClipboardState` copies the finished file via positional `$1` with stdout/stderr redirected; retained `displayedCapture` during toast slide-out; cleared `ShellState.statusError` on non-error status reports.
- **Hot-reload, Launcher & VPN hygiene (`ActivityIsland.qml`, `PageHost.qml`, `LauncherCommands.js`, `Launcher.qml`, `VpnState.qml`):** Set `asynchronous: false` on `ActivityIsland` and dropped pending/prewarming async loaders when `PageHost.hostPresented` turns false (clearing the `"17 items"` engine-destruction warning); hid disabled VPN/Clipboard entries in `>` Command Palette and guarded empty-list Up/Down keys; added `3s -> 60s` exponential backoff on `nmcli monitor` restarts.

## 2026-12-26 — Daily-driver UX & features (`feat/daily-driver-ux-and-features`)

- **Wi-Fi 1-click saved networks & 3-tier UX (`WifiModel.js`, `NetworkState.qml`, `WifiWidget.qml`):** Partitioned Wi-Fi into Connected (with IPv4/security summary), Saved nearby (1-click Connect without password modal, `"Saved"` badge, 2-step Forget), Available (with SSID filter when `>6` visible), and collapsible `"Other saved networks"` (out-of-range Forget by UUID); added `needsPassword` fallback when stored credentials fail.
- **Bluetooth Forget, battery & 2-column Devices (`bluetooth_agent.py`, `PeripheralIdentity.js`, `BluetoothState.qml`, `DeviceControls.qml`):** Added `bluetoothForget` (`org.bluez.Adapter1.RemoveDevice` via `busctl` and `bluetooth_agent.py`), inline battery `%` pills, Connected/Paired/Available grouping, and a responsive 2-column `DeviceControls.qml` (`columns: width >= 540 ? 2 : 1`).
- **Launcher `>` Command Palette (`LauncherCommands.js`, `Launcher.qml`):** Added `>` prefix command mode with 4 curated groups (Appearance, Connectivity & Toggles, Capture & Session, dynamic Settings deep-links from `SettingsRegistry.pages`) and Node.js unit tests.
- **Smart Screenshot Preview Toast (`local_ops.py`, `CaptureOps.qml`, `ShellState.qml`, `ScreenshotPreviewToast.qml`, `shell.qml`):** Added `latestScreenshot` op (strict `Pictures/Screenshots` containment, symlink refusal, PNG IHDR dimension parsing), bottom-right `PanelWindow` toast (`WlrLayershell.namespace: "lme-notifications"`, zero `margins` `qmllint` findings, 7 s hover-pausable timer), clickable bounded thumbnail, and safe argv-only Copy/Open/Folder/Trash actions.

## 2026-12-25 — `pstack` structural debt reduction (Phases A–D)

- **Phase A (zero static debt):** Replaced direct cross-feature embeds in `DesktopCard.qml` (`QuickNotes`) and `UtilitiesPage.qml` (`GowallSettings`) with `FeatureCatalog` loaders, emptying `config/architecture.json::legacyEdges` (`2 -> 0`, `cycleEdges: 0`); removed dead `performance` global in `Heartbeat.qml` (`ci/qml_lint_baseline.json` `10 -> 8`, zero fixable QML findings left); fixed `DemoSnapshot.js` `vpn.plugins` object-vs-array type mismatch.
- **Phase B (declarative preference schema):** Extended `scripts/settings_schema.py::Schema.validate` with declarative `enum`, `number` bounds, `string` (`pattern`, `minLength`/`maxLength`, `strip`, `lower`, `noControl`, `allowEmpty`), `integer` (`enum`, `allowZero`), and `stringList` rules; migrated ~55 scalar keys across `config/preferences-legacy.json` and 10 feature descriptors; collapsed `scripts/prefs_store.py` (`-247L`, `68` `if key` branches -> 3 checks + `_LEGACY_VALIDATORS` dispatch table) and added 2 behavioral mutants (`51/51` killed).
- **Phase C (singleton decomposition):** Extracted stateless color/typography/motion/corner helpers and fallback catalogs out of `Theme.qml` (`-146L`) into Node.js-testable `qml/theme/ThemeLogic.js` (`TestThemeLogicJs`); extracted screenshot/recording `Process` + timers out of `ShellState.qml` (`-81L`) into `qml/services/CaptureOps.qml`.
- **Phase D (VPN UI modularization):** Split `VpnSettingsPage.qml` (`1,536L -> 76L`) into 5 cohesive sibling cards in `qml/features/vpn/` (`VpnProfilesCard`, `VpnPresetsCard`, `VpnNmSplitCard`, `VpnProvidersCard`, `VpnKernelControlsCard`), and moved shared `formatBytes`/`profileForUuid`/`activeSlotForCountry` helpers from `VpnPanel.qml` and `VpnSettingsPage.qml` into `VpnModel.js` with Node.js unit tests.

## 2026-12-25 — Configurable `Labels and emphasis` weight & full QML weight token sweep

- **5th weight role (`emphasisFontWeight`):** Added `emphasisFontWeight` (`Labels and emphasis`, portable & appearance-profile) to `config/theme-tokens.json`, `config/preferences-legacy.json`, `scripts/desktop_features.py`, and `qml/theme/Theme.qml` (`emphasisWeight` defaults to `Font.DemiBold` 600 in Claude Editorial to balance serif stroke weight and `Font.Bold` 700 in Smoked/Liquid Glass; `subtleEmphasisWeight` and `clockWeight` derive cleanly from user weights).
- **Zero hardcoded QML weights (`172 -> 0` across `60` files):** Migrated all remaining `font.weight: Font.*` and `font.bold: true` declarations across `qml/components/`, `qml/panels/`, `qml/settings/`, and `qml/features/` to `Theme.emphasisWeight`, `Theme.subtleEmphasisWeight`, `Theme.bodyWeight`, and `Theme.clockWeight` (and added missing `import "../theme"` to `DesktopPage.qml`).
- **Structural CI guard:** Added `test_qml_surfaces_use_theme_font_weight_tokens_not_raw_weights` in `ci/unit/test_encoded_constraints.py` so future QML surfaces cannot bypass Settings weight controls.

## 2026-12-25 — Font weight controls & multi-weight editorial serif (`feat/font-weights-and-editorial-serif`)

- **Single-registry font weight system (`config/theme-tokens.json` -> `prefs_store.py` -> `Theme.qml`):** Added `fontWeightChoices` (`0=Auto`, `300..800`) and 4 portable, appearance-profile weight roles (`bodyFontWeight`, `headingFontWeight`, `barFontWeight`, `buttonFontWeight`) with `FONT_WEIGHT_SPECS`/`ALLOWED_FONT_WEIGHTS` validation in `desktop_features.py`/`prefs_store.py` and behavioral mutant `prefs_store.font_weight_skip_validation` in `ci/check_mutations.py`.
- **Zero-loop QML wiring & Settings UI:** Bound `ShellText` and `ExpressiveField` to `Theme.bodyWeight`, `LiquidButton` and `LiquidComboBox` to `Theme.buttonWeight`, `SegmentSwitch` to `Theme.strongButtonWeight`/`Theme.buttonWeight`, and existing `Theme.barFontWeight`/`Theme.headingWeight` tokens to user preferences (`0` preserves per-style defaults); guarded `LabelText` auto-heading with `weight > Theme.bodyWeight` to prevent binding loops at high body weights. Added declarative `LiquidComboBox` weight controls, per-row reset, and undoable `Reset text weights` in `ElementsPage.qml` plus live preview updates in `FontShowcase.qml` and `NotificationCard.qml`.
- **Multi-weight Vietnamese editorial serif:** Prioritized `Source Serif 4 Variable`, `Source Serif 4`, `Literata`, `IBM Plex Serif`, and `Noto Serif` ahead of two-weight `Aptos Serif` in `FontCatalog.js`, and added `typetogether-literata-fonts` to `requirements-fedora.txt` and `scripts/install-fedora.sh`.

## 2026-12-22 — Old-guardrail cleanup, 5 runtime bug fixes & full `/no-comments` sweep (Phases A–F)

- **Phase A (5 runtime bug fixes):** Bound `ActivityIsland.expansion` to `slideProgress` (restoring the fluid droplet detach neck), fixed `ShellState.displays` preview expiration to read `deadline` instead of nonexistent `expiresAt`, isolated `LockState` (`enabled`, `recoveryFile`, `LazyLoader` `lockIpc`) from standalone Settings, forwarded `MirrorState` actions in Settings through `shell.qml` IPC, and unified all 14 `awww` wallpaper transitions across `scripts/wallpaper.py`, `WallpaperModel.js`, and `MediaOpsState.qml`.
- **Phase B (dead-code & hot-path subtraction):** Deleted `SystemMerge.js`, `catalog_metadata.py`, `command_output.py`, `peripheral_values.py`, `ActionPending.js::received()`, 19 no-op `canRoute()` methods, `LME_SHELL_BACKEND_DEMO`, unused test-injection hooks, dead `SettingsView` prewarm pointer/scroll tracking, dead `GlassMaterial` hover bindings + duplicate `nestLevel` walk, dead `StretchIndicator` springs, dead `PageHost` LRU/preload code, dead `ShellState` `osdTimer`/`wifiWatch`/redundant `monitor` dispatch, dead `FeatureCatalog` `Instantiator`, dead daemon code in `idle_control.py`/`wallpaper.py`/`palette_sinks.py`; fixed `media_ops.py` double reloads (`gowallThemes` `114.98 -> 89.00 ms`), skipped self-edges in `check_architecture.py`, and cut `config/architecture.json` `legacyEdges` from `7` to `2`.
- **Phase C (consolidation & `qmllint` paydown):** Added 0-dependency `SessionEnv.qml`, upgraded `CommandRunner.qml` (`dispatchStdin`, `coalesce`, `dispatchJson`, `callShellIpc`) and migrated 5 hand-rolled `Process` runners, unified `run_op_cli` in `storage.py`, moved `make_battery_saver` to `battery_saver.py`, loaded `liquid_glass.py` blur rules directly from `config/niri/lme-shell.kdl`, and paid down `ci/qml_lint_baseline.json` from `24` to `10` findings (`eq-lightning.frag` `effectScale` rebuilt).
- **Phase D–F (formatting, `/no-comments`, CI encodings):** Uncompressed 14 size-cap Python scripts (`100%` AST-identical) and 5 QML files (syncing 6 mutation anchors); purged production non-SPDX comments from `2,365` down to `298` (`-87.4%`, zero code token changes); extended Check #9 (`tests/` + continuations), added Check #11 comment-fossil guard in `ci/check_repo.sh`, and added `ci/unit/test_encoded_constraints.py` (shader UBO, KDL blur, clipboard config, battery-saver, symlink, monotonic deadline, and VPN secret parity tests).

## 2026-12-22 — Legacy QML source-grep test sweep & 100% behavioral mutations (Phase 2)

- **Removed brittle QML source-grep test files (`-1,282` net LOC):** Deleted 4 pure QML `read_text()` grep files (`test_audio_mixer_ui.py`, `test_equalizer_and_fluid_fixes.py`, `test_gui_visual_audit_fixes.py`, `test_pr3_shaders_motion_and_ci.py`), migrated the 3 real Node.js behavioral tests (`NiriModel.resolveScreen`, `GlassNesting.findParkingHosts`, `JellyGeometry` flat-warp/strips parity) out of `test_pr1_reactivity_and_parked.py` and `test_milestone_glass_screen_blur.py` into `ci/unit/test_qml_js_logic.py` (deleting both wrapper files), and pruned pure QML `read_text()` grep methods from 8 mixed suites (`test_pr2_cli_and_fastpaths.py`, `test_adversarial_audit_bf9206b.py`, `test_adversarial_audit_fixes.py`, `test_singularity_audit_fixes.py`, `test_pr250_singularity_closure.py`, `test_audit_p0_p1_p2_fixes.py`, `test_core_scripts_hardening.py`, `test_motion_presets.py`) while keeping 100% of executable Python and Node.js behavioral tests (`272` tests).
- **Structural shader check & behavioral mutation parity (`48/48` killed):** Added compiled `.qsb` binary validation to `ci/check_qml_assets.sh`, made `test_pr2_cli_and_fastpaths.py`'s `wallpaperScan` test self-contained in a temp dir for mutation-overlay portability, and replaced the 2 QML-grep mutants (`PageHost.qml_mutate_prewarm_in_place`, `VpnState.qml_drop_refresh_queue`) in `ci/check_mutations.py` with `Calculator.js_drop_python_modulo_sign` and `JellyGeometry.js_skip_flat_warp_loop`.

## 2026-12-22 — Guardrail modernization, `pstack` adoption & `scripts/perf/` retirement (Phase 1)

- **Sole repo skill (`pstack`):** Replaced `.agents/skills/{ponytail,modularity,honest-testing}/` with `.agents/skills/pstack/{SKILL.md,UPSTREAM.md,LICENSE}` (MIT, pinned to `cursor/plugins@559923e0c8236ab1ca43d0ccf56a634248053548`) and updated `THIRD_PARTY.md`.
- **Lean `AGENTS.md`:** Removed obsolete Oct/Nov migration ceremony, added `pstack`'s `no-comments` ("no excuse comments") and behavioral-testing policies, and lifted the post-Q6 tree-reorganization freeze (`qml/features/<id>/` auto-ownership).
- **Retired `scripts/perf/` (`probe_patch.py`):** Deleted all 22 files of the completed `perf/responsive-v2` harness and its 37 `config/architecture.json` entries while keeping `memory_report.py`, `memory_workload.py`, and standalone `qml/services/Heartbeat.qml`; removed dead `SettingsView` perf-probe scaffolding and lowered `ci/qml_lint_baseline.json` from `26` to `24` (`0` warnings).
- **Behavioral-aware `ci/check_pr_integrity.py`:** Kept all 4 structural ratchets and behavioral tests strictly locked while allowing pure `read_text()` source-grep test cleanup, migrated tests, and retired-subsystem test removal (enabling Phase 2's legacy QML grep sweep).

## 2026-12-22 — Remaining script tests, memory_report/content_types fixes & 6.6.0 changelog

- **Fixed 2 verified script bugs:** Mapped persistent `clipboard_watch.py` (instead of one-shot `clipboard.py`) to `'clipboard worker'` in `scripts/memory_report.py` (and removed dead `MARKER` constant), restoring `scripts/memory_workload.py` history-worker ownership/restart tracking; added `os.stat` `errno.ELOOP` check in `scripts/content_types.py::image_path()` so symlink loops still raise `ValueError` on Python 3.13+/3.14 where `Path.resolve(strict=False)` no longer raises `RuntimeError`.
- **Closed remaining `scripts/*.py` test gap (`377` unit tests, `48/48` mutations killed):** Added `ci/unit/test_remaining_scripts.py` (14 real-boundary tests covering `memory_report`, `memory_workload`, `bluetooth_agent`, `peripheral_values`, `content_types`, `desktop_widgets`, `palette_render`, `image_utilities`, `command_output`, `detached_log`, `deploy_runtime`, and `regen_equalizer_test_tone`) and 5 new mutants in `ci/check_mutations.py`.
- **Release `6.6.0` prep:** Refreshed `CHANGELOG.md` with dated `6.6.0`, `6.5.1`, and `6.5.0` sections covering PRs `#243–#256` and this release polish.

## 2026-12-22 — Core script hardening, 43-mutant gate, single-process clipboard & doc sync

- **Fixed 5 edge-case/data-safety bugs in core Python scripts:** Preserved raw `current_mode` indices across filtered modes and guarded missing/non-numeric `deadline` in `scripts/display_control.py`; guarded non-numeric sysfs reads in `scripts/charge_control.py::state()`; added pre-flight backup verification in `scripts/deploy_state.py::Transaction.rollback()` to prevent partial rollbacks; added `fsync` + parent-dir `fsync`, per-target backup filenames, and symlink backup refusal in `scripts/sink_files.py`; caught `OSError` on `self.lock()` in `scripts/shell_update.py::inspect()`.
- **Expanded test & mutation coverage (`43/43` killed):** Added real-boundary stdlib suite `ci/unit/test_core_scripts_hardening.py` covering `display_control`, `display_layout`, `charge_control`, `deploy_state`, `deploy_files`, `sink_files`, `shell_update`, `feature_catalog`, and `clipboard_watch --kind both`; added 6 mutants to `ci/check_mutations.py` (`37 -> 43`).
- **Single-process clipboard supervisor (`scripts/clipboard_watch.py`, `qml/services/ClipboardState.qml`):** Added `--kind both` so one Python supervisor holds both per-kind flocks/FIFOs, both `wl-paste` children, and one persistent SQLite `History` connection instead of two 24/7 Python processes (`~10–12 MB` steady PSS reduction).
- **Living-doc sync & stale comment cleanup:** Archived superseded `docs/AUDIT.md` → `docs/archive/reviews/AUDIT_2026-11-03.md` and `docs/OPTIMIZATION_PLAN.md` → `docs/archive/plans/OPTIMIZATION_PLAN_2026-11-13.md`, refreshed `docs/INDEX.md` and `docs/WORKSPACE_MAP.md` for post-Q6/VPN/Fluid/PR-255 architecture, and replaced obsolete `DEPRECATED(Q2/Q4/Q5->Q6)` comments across 11 source files.

## 2026-12-20 — Live binding-loop fix, multi-monitor targeting, zero-alloc blur & qmllint paydown

- **Live `LiquidButton.targetFill` binding-loop fix (`qml/components/GlassMaterial.qml`):** Added `property bool ready: false` so `onActiveChanged`, `onParentChanged`, and `onHostWindowChanged` wait until `Component.onCompleted` before calling `syncHostContainers()`/`scheduleNestUpdate()`. Eliminates mid-construction re-entrancy through `LiquidButton.targetFill` (`5 -> 0` live warnings across `BarModule`, `ChargingWidget`, `ControlCenter`, `ActivityCard`, `ClipboardPanel`) and removes 2 redundant ancestor walks per `GlassMaterial` instantiation.
- **Compositor-aware multi-monitor output targeting (`qml/services/NiriModel.js`, `ShellState.qml`):** Added pure `NiriModel.focusedOutput()` / `NiriModel.resolveScreen()` and routed `ShellState.activePanelScreen` through it so IPC/hotkey opens, toasts, and Polkit auth follow Niri's focused monitor instead of `screens[0]`, while bar clicks pin `panelScreen` until `!panelOpen && !overlayVisible` (preventing mid-exit monitor jumps).
- **Zero-allocation quantized blur mask (`qml/components/JellyGeometry.js`, `SurfaceBlurRegion.qml`):** Added scalar `warpPoint()`, `outlineFlat()`, `warpContourFlat()`, `maskKey()`, and `stripsFlat()` with reusable `Float64Array` scratch buffers and quantized skip (`0.5 px` / `0.002` strain) while preserving 100% bit-identical strip rectangles and legacy `vertex()`/`warp()`/`outline()`/`strips()` exports.
- **`qmllint` debt paydown (`211 -> 26` findings, `-87.7%`):** Removed 9 unused imports, renamed 8 shadowed base-type properties (`ControlDashboard.resources`/`state`, `SlideLoader.progress`, `MirrorControls`/`SystemMonitor`/`BehaviorPage`/`KeybindsPage`/`NightLightPage` `state`, `WallpaperPage` `palette`/`transitions`), replaced layout-managed `ShellIcon` `width`/`height` with `Layout.preferred*`, fixed unqualified accesses across 16 QML files while preserving all 52 `probe_patch.py` anchors, and re-ratcheted `ci/qml_lint_baseline.json`.
- **Prior merged milestones (`#247–#254`, 2026-12-16 to 2026-12-20):** Full-codebase P0/P1/P2 fixes (`#247–#248`), Singularity stability & visual audit (`#249–#251`), NVIDIA `s2idle`/`acpiphp` doctor check (`#252`), 28-finding `bf9206b` adversarial audit & `37/37` mutation gate (`#253`), and calm Activity Island pill motion + dual-slot lyric crossfade (`#254`).

## 2026-12-15 — Performance PR-3: GPU shaders, render-thread micro-motion & fast CI

- **Fragment shader optimizations (recompiled via `./scripts/build-shaders.sh`):** Replaced 4-tap central difference with 2-tap forward difference reusing `dist` in `liquid-blob.frag` (~50% fewer rim SDF evaluations); removed dead `fillet`/`earsOnly`/`boxRect` uniforms and branches from `liquid-glass.frag` and `GlassOptics.qml`; culled `eq-lightning.frag` to only the 2 neighboring band columns around `p.x`; guarded `wave-progress.frag` trig inside `px.x <= playX + AA` and `sdRoundBar` inside `indeterminate < 0.5`.
- **GPU SDF `MorphShape`, zero overdraw & render-thread micro-motion:** Replaced CPU `Canvas` `qml/components/shapes/` (13 files, `-2,170` LOC) with 66-line `morph-shape.frag(.qsb)` + plain `Rectangle` resting-circle/software fallback in `MorphShape.qml`; added `GlassMaterial.skipWhenNested` + `shaderActive` and made `LiquidButton.qml` skip opaque `plateRect` fill under top-level glass while using a lightweight translucent tint + 1 px rim on nested buttons (`nestLevel >= 1`); gated `LockWallpaper.qml` `MultiEffect` behind a `Loader` active only when `blurEnabled` is true; replaced JS `MotionValue` Euler loops with render-thread `ScaleAnimator` / native `Behavior` on `LiquidButton`, `IconButton`, `LiquidSlider`, and `ExpressiveSwitch`.
- **3×–50× faster CI & mutation gate (zero weakened checks):** Replaced 41× `shutil.copytree` in `ci/check_mutations.py` with a temp symlink overlay copying only the mutated file and its test file (`~25–41 s -> ~9.5 s`, `32/32` killed); replaced 100+ cold `node -e` spawns in `ci/unit/test_qml_js_logic.py` with a single persistent Node.js `vm` worker (`~12 s -> 0.21 s`; full `unittest discover` `244` tests in `~10.3 s`).
- **Verification:** `./scripts/build-shaders.sh`, `./scripts/check.sh` (`244` unit tests, `32/32` mutations killed), `./ci/check_repo.sh`, `./ci/check_qml_assets.sh`, `./ci/fedora_qmllint.sh` (`0` new findings), `./ci/test_deploy_dryrun.sh`, `check_pr_integrity.py`, live GPU showcase (`0` runtime warnings, Vision QA PASS across Smoked/Liquid Glass/Fluid), and `scripts/memory_report.py` (`245.9 MB` live Quickshell PSS on PR-2 checkout) all PASS.

## 2026-12-15 — Performance PR-2: CLI latency, IPC fast-paths, persistent clipboard & batching

- **Python CLI lazy-loading & early dispatch:** Replaced eager 37-tool `shutil.which` scan in `scripts/command_runner.py` with lazy `@lru_cache` lookup; deferred JSON/schema/module loading via PEP 562 `__getattr__`, fast `sys.argv` parsing, and early `--op` dispatch across `settings_schema.py`, `desktop_features.py`, `prefs_store.py`, `idle_control.py`, `local_ops.py`, `platform_ops.py`, and `media_ops.py`. Unloaded 5-run CLI medians (`python3 -c pass` floor `16.13 ms`): `local_ops calculate` `46.07 -> 25.49 ms`, `local_ops notificationLoad` `76.19 -> 31.81 ms`, `platform_ops systemProbe` `78.86 -> 36.80 ms`, `platform_ops platformRefresh` `92.80 -> 50.19 ms`, `media_ops wallpaperScan` `80.40 -> 29.07 ms`, `media_ops paletteSinkStatus` `77.82 -> 36.30 ms`, `prefs_store --key` `52.44 ms` (single reload under lock).
- **Removed hot-path subprocess forks:** Routed `WindowState.qml` `focusWindow`/`nativeOverview` directly over `NiriIpc.act()` (live `FocusWindow` `19 ms` cold, 0 `niri msg` forks); added pure-JS recursive-descent `qml/services/Calculator.js` (100% parity with `desktop_features.calculate`, `1 ms` live in `LocalOpsState.qml`, 0 Python forks); converted `scripts/clipboard_watch.py` to hold one persistent SQLite `History` connection + private FIFO ingest (0 Python spawns per `Ctrl+C`, preserving `flock` + `PR_SET_PDEATHSIG` on both supervisor and `wl-paste`).
- **Consolidated VPN/Network storms & batched glass presets:** Added parallelized `scripts/vpn_control.py snapshot` + session static-probe caching + `isRelevantNmMonitorLine` noise filter in `qml/services/VpnState.qml` (8–12 sequential calls -> `1` call, `86 ms` live cached); batched `qml/services/NetworkInventoryState.qml` from 8 sequential calls to `1–2` calls (`87 ms` live); batched `LiquidGlassSettings.qml::applyMaterialPreset` from 5 writes to `1`.
- **Verification:** `./scripts/check.sh` (`240` unit tests in `13.68 s`, `32/32` mutations killed), `./ci/check_repo.sh`, `./ci/check_qml_assets.sh`, `./ci/fedora_qmllint.sh` (`0` new findings), `./ci/test_deploy_dryrun.sh`, and `check_pr_integrity.py` all PASS.

## 2026-12-15 — Performance PR-1: core reactivity, idle wakeups & 0-cost parked pages

- **Container-portable VPN settings guard:** Handled missing `/etc/passwd` UID `KeyError` in `scripts/vpn_control.py::_read_user_settings_safe` (root callers fail closed with `PermissionError`; unprivileged explicit `--settings-path` reads cleanly).
- **Eliminated 2 s `ShellState.system` reactive cascade:** Single-assigned `MonitorState.pushHistory`, folded `PlatformState.recording` into `NativeState.baseSections` (removing `Object.assign` in `ShellState.system`), and bound `MonitorState.systemFields` directly in `BarModule.qml`, `ControlDashboard.qml`, and `SystemMonitor.qml` (live probe: 2 monitor ticks → `0` `ShellState.systemChanged` emissions).
- **0-cost parked pages with `maxPages: 0` retained:** Added `isPageHostSlot`/`pageParked` (`PageHost.qml`), `isSlideLoader` (`SlideLoader.qml`), and `GlassNesting.findParkingHosts` so `GlassMaterial.qml` unloads `ShaderEffect` on parked/dormant trees (live GPU verify: `27 -> 0` active glass shaders on parked `AppearancePage`, `16 -> 0` on parked `DisplayPage`, `15 -> 0` on parked `ControlDashboard`, restored cleanly on reopen; 6/6 Vision QA PASS).
- **Removed eager prewarm & idle JS wakeups:** Disabled `SettingsView.onFrameSwapped` outside perf probes (`framesRendered: 0` in production; all 52 `probe_patch.py` anchors verified), removed eager background prewarm loops in `SettingsView.qml` and `ControlCenter.qml`, gated `AppearancePage`/`LiquidGlassSettings`/`DisplayPage`/`IdlePage`/`NightLightPage`/`WallpaperPage` on `presented` with `cache: false` on large previews/album art, replaced `Notifications.qml`'s 1 Hz timer with one-shot `localExpiryTimer`, suppressed self-write `FileView` reloads in `StorageState`/`NotesState`/`LauncherState`, and cached `:emoji` in `Launcher.qml`.
- **Baseline (`ea2c918`) & verification:** Live shell PSS `252.23 MB` (PID `3582`); CLI 5-run medians: `prefs_store.py --read` `78.43 ms`, `platform_ops.py --op platformRefresh` `91.24 ms`, `local_ops.py --op calculate` `46.09 ms`. PR-1 gates: `./scripts/check.sh` (`232` unit tests in `14.29 s`, `32/32` mutations killed), `./ci/check_repo.sh`, `./ci/check_qml_assets.sh`, `./ci/fedora_qmllint.sh` (`209` files, 0 new findings), `./ci/test_deploy_dryrun.sh`, and `check_pr_integrity.py` all PASS.

## 2026-12-08 — Honest CI & anti-tampering gates (zero fake-green)

- Added `.agents/skills/honest-testing/SKILL.md` and `AGENTS.md` section `## Honest tests and CI (zero fake-green)` enforcing Red-before-Green proof, anti-tampering locks, real-boundary tests, `NOT VERIFIED IN CI` escalation, and the 4-line verification receipt.
- Fixed `ci/check_python.sh` to use `rglob('*.py')` (covering `scripts/perf/*.py` and `ci/unit/*.py`) and appended `python3 ci/check_mutations.py`.
- Added `ci_lib.scan_test_tampering(repo_root)` + Check #10 in `ci/check_repo.sh` + unit tests in `ci/unit/test_ci_lib.py` to reject skip/only/tautological markers in `ci/unit/` and `ci/check_mutations.py`.
- Added `ci/unit/test_qml_js_logic.py` (Node.js real-boundary tests for `ActionPending.js`, `DemoSnapshot.js`, `Digest.js`, `KeybindsKdl.js`, `LauncherSearch.js`, and `ControlGridLogic.js`) and stdlib-only `ci/check_mutations.py` (6/6 mutants killed in `TemporaryDirectory`).

## 2026-12-08 — Q6 COMPLETE (Leg 3: `desktop_backend.py` daemon retired, 80.8% QML-side)

- Retired the long-lived `scripts/desktop_backend.py` daemon + 43 superseded Python modules, `qml/services/SnapshotIdentity.js`, and `abCompare`/`compareSections()`, moving runtime share from `71.5%` to **80.8% QML-side** (`27,143 QML/JS vs 6,433 Python`, `-4,327` runtime Python lines; T1's `85%` target predated post-Q5 additions like Kitty sinks `+571L`, `bluetooth_agent`, and `idle_control`/`prefs_store`/`*_ops` one-shots).
- Added pure JS `qml/services/DemoSnapshot.js` (`initial()`, `apply()`) for interactive demo/preview/backendDemo modes without spawning Python.
- Wired final hardware probes (`systemProbe`, `processTable`, `powerProfile`, and `platformRefresh` hardware fields) into `qml/services/PlatformState.qml`, `AudioState.qml` (`brightnessWritten` signal), `MonitorState.qml`, `NativeState.qml`, and `ShellState.qml` (`readyFallback` + 500ms `readyTimer`, direct `controlsRefresh`/`refresh`/`monitor`/`wifiWatch` handling, and `chargeMode`/`bluetoothToggle` post-action re-probe).
- Removed obsolete `ShellState.snapshot.catalogValidation` from `qml/services/FeatureCatalog.qml`, cleaned all stale `REL:`/`INVARIANT:`/`GOTCHA:` references across `qml/`, and synced `LIVING_DOCS`.

## 2026-12-08 — Q6 Leg 2b: remaining one-shot services (`MediaOpsState`, `PlatformState`, `LocalOpsState`)

- Added QML one-shot singletons `qml/services/MediaOpsState.qml`, `qml/services/PlatformState.qml`, and `qml/services/LocalOpsState.qml` (registered in `qml/services/qmldir`, zero `ShellState` imports) backed by `scripts/media_ops.py`, `scripts/platform_ops.py`, and `scripts/local_ops.py`.
- Wired `qml/services/ShellState.qml` to expose live-projected properties (`platform`, `batterySaver`, `wallpaperLibrary`, `palettePreview`, `paletteSinks`, `imageUtilities`, `wallpaperTransitions`, `launchpadJobs`, `notificationHistory`, plus pending `displays.preview`), route all 27 one-shot actions outside `backendDemo` (respecting `settingsApp`), and merge optional `extra` fields in `nativeDone()`.
- Updated UI `ShellState.snapshot.*` projections to `ShellState.*` across `ControlDashboard.qml`, `ControlCenter.qml`, `LaunchpadEditor.qml`, `AppearancePage.qml`, `BehaviorPage.qml`, `LiquidGlassSettings.qml`, `WallpaperPage.qml` (with lazy `MediaOpsState.refreshSinks()`), `GowallSettings.qml`, `AwwwSettings.qml`, and `Notifications.qml`, leaving ONLY Q6 Leg 3 (retiring `desktop_backend.py` & ~45 fallback `.py` files) remaining.

## 2026-12-08 — Q6 Leg 1: standalone `prefs_store.py` & native `"setting"` routing (D1(b))

- Made `scripts/prefs_store.py` standalone (`Preferences`, `settings.lock` + atomic fsync, zero `desktop_backend` import) with `--read`, `--set`, and `--key`/`--value`/`--token` CLI modes.
- Upgraded `qml/services/StorageState.qml` with startup one-shot `--read` (`defaults` + `publishValues`), `defaults`-gated `FileView.onLoaded`, `refresh()`, `set()`, and native action-router methods (`handles`/`canRoute`/`perform` for `"setting"`).
- Wired `qml/services/ShellState.qml` to project `StorageState.values` into `preferences` (outside `backendDemo`), route `"setting"` natively in both live shell and standalone Settings, match `accept()` Settings-app toast silence in `nativeDone()`, and route `syncWallpaper()` through `run("setting", ...)`.

## 2026-12-08 — AI-agent friendliness & CI hygiene

- Archived 34 historical plans and reviews into `docs/archive/plans/` and `docs/archive/reviews/`, deleted orphan `CHANGES_SUMMARY.md`, and created `docs/INDEX.md` as the top-level doc map.
- Slimmed `docs/STATE.md` to <=80 lines under the CI-enforced budget (`<=150` lines, `<=12 KB`, `<=400` chars/line) and recorded owner-approved Q6 decisions (**D1(b)** standalone `scripts/prefs_store.py`, **D2 split** with recording-scoped `scripts/screen_recording.py`, and pre-Q6 freeze rules for `qml/`/`scripts/` trees and `scripts/perf/probe_patch.py` anchors).
- Pruned `.agents/skills/modularity/upstream/` Claude-specific templates while preserving `LICENSE` and `UPSTREAM.md` attribution, and aligned `SKILL.md` + `AGENTS.md` on aggregate PSS monitoring and event-driven wake rules.
- Refreshed `docs/WORKSPACE_MAP.md`, `docs/Q6_RETIREMENT_PROPOSAL.md`, `docs/CI.md`, `docs/VALIDATION.md`, `docs/DESKTOP_UPGRADES.md`, and `README.md` to match the live tree and CI checks.

## 2026-12-01 — perf verdict contract (CPU plan P0)

- `analyze.py` now aggregates the CPU the sampler always recorded: per process
  `cpu_core_ms`, `% of one core`, GUI thread ms (tid == pid), render thread ms,
  child CPU (cutime+cstime) and wake-ups/s, differenced inside one PID lifetime
  only; a PID restart is INCOMPLETE, never merged. All of it lands in
  `metrics()`, `summary.md` and `compare()`.
- New verdict PASS / FAIL / INCOMPLETE (section 5.3 of the CPU plan): analyze
  exits 0/1/2; `run.py` maps it to exit 4 (criteria FAIL) and 5 (INCOMPLETE)
  without masking the session codes 1/2/3. A run without CPU samples can no
  longer exit as a pass.
- The frame budget follows the measured `meta.screen.refresh_hz` (1000/Hz, no
  silent 120 Hz fallback; missing/bogus refresh = INCOMPLETE for the frame
  criteria, CPU plan Q3).
- `sampler.py` records `cutime+cstime`, process context switches, schedstat and
  per-thread extras alongside the thread table.
- The A/B comparison prints both verdicts and lists regressions under the noise
  rule (max(5% of A, abs floor)); any regression exits non-zero.
- `sim.py` (selftest model) now writes a `sampler.jsonl` with a GUI and a render
  thread so the verdict contract is provable offline; `--simulate` records
  `screen.refresh_hz`.
- New tracked unit tests `ci/unit/test_perf_verdict.py` (23 checks: CPU delta,
  PID restart, missing sampler, 60 vs 120 Hz, A/B regression, exit codes).
  Selftest: 9/9 cases; verdicts verified PASS=0 / FAIL=1 / INCOMPLETE=2.

## 2026-11-24 — instant panels and Settings pages (branch)

- `qml/components/PageHost.qml` rewritten as a keyed retained-page host: one synchronous
  Loader per visited key, `resolve(key)`, `active`, `pageLoaded`, off-screen parking
  (no per-page `Item.visible`), LRU `maxPages` (default 6). The old two-loader swap
  destroyed the previous page on every switch.
- New `qml/panels/PanelStage.qml`: one PageHost keyed by `ShellState.panelKind` (LRU 4) is
  the permanent `SlideLoader` content, so every built panel stays alive. `shell.qml` uses
  it and loads the stage synchronously; the 4 s prewarm now actually finishes (async
  incubation only advances on rendered frames and an idle scene swaps none).
- `qml/settings/SettingsView.qml` uses the keyed host (LRU 6); `ControlCenter.qml` drops
  the removed warm list. `qml/settings/SettingsApplication.qml` hides instead of
  `Qt.quit()` and exits after `LME_SETTINGS_LINGER_MS` (default 60 s); IPC `openPage`
  re-shows the same instance without clobbering the visibility binding.
- Measurements (harness `tools/lme-latency/measure.py`, private headless Sway/gles2,
  demo, relative only): first Control Center open 986→102 ms, panel switch back
  888→84–98 ms, Control Center tab revisits 200–730→0–16 ms, retained Settings page
  revisits 21–27 ms. First visits remain build-bound and are retained after.
- Gates: `check-architecture` green (shell.qml ratcheted 291→289; PanelStage declared a
  host). `check.sh`/G0-G3 results recorded on the PR. Real-session checks owed: prewarm
  hitch duration, Settings re-show through niri rules, aggregate PSS vs 400/500 MB.

## 2026-11-23 — wallpaper palette follow repaired; Next wallpaper widget

- `--no-wallpaper` polarity fixed in `desktop_backend.py::main` (the flag used to
  ENABLE the backend playlist scheduler in the main shell, starving the native
  WallpaperState scheduler that carries the palette follow).
- `WallpaperState.qml` no longer sets `busy` before `ready()`; the premature
  flags wedged the native scheduler on its first job (runTool queued forever).
- The backend `wallpaperCycle` job now composes `follow_wallpaper_palette`,
  so any backend-side rotation also regenerates the palette.
- New **Next wallpaper** bar module (`config/wallpaper.json` bar entry,
  `qml/bar/WallpaperButton.qml`) and Control Center tile (`config/control-grid.json`,
  `ControlDashboard.qml`, layout migrations in `desktop_features.py`); new
  `image` ShellIcon glyph.

## Q6 leg 1 — the preferences single-writer, step 1: StorageState, prefs_store, the native weatherSelect — 2026-11-13

- Q6 was authorized ("phê duyệt q6", 2026-11-13) on the #139 proposal — D1(a) the IpcHandler single-writer, D2(a) one-shot helpers, D3 per-domain at each leg's review stop.
- StorageState.qml (new): the shell's single-writer preferences surface. The settings document reads through a FileView with watchChanges — the shell stays current with the backend's own writes through the A/B window — and every native write is a one-shot `scripts/prefs_store.py` run through the queued tool Process (the eq/clipboard pattern).
- scripts/prefs_store.py (new): the validated, locked, atomic write. It REUSES the backend's `Preferences.update` rather than re-implementing it — the same settings.lock flock, the reload under the lock, the per-key merge, the schema validation, the 0o600 temp + fsync + atomic replace — so the equivalence is exact and byte-level: test_prefs_store pins parity with the class, the unknown-key round-trip, the corrupt-file refusal, the lock timeout surface and the refused-write-never-touches-the-file rule. Leg 2 re-homes these semantics out of desktop_backend.py; leg 3 retires the backend itself.
- weatherSelect routes natively — the Q5 leftover closes: WeatherState validates through Weather.location (the Q5 port), writes `{weatherLocation, weatherAutoLocation: false}` through the single-writer and flips the resolved place optimistically; demo/preview stay in-memory exactly like the backend's demo path (the storageWriter seam, default inert-gated — inert covers exactly ShellState.demo's env pair). The WeatherPage select button no longer waits for the backend.
- The Settings-instance forwarding (D1a's IpcHandler hop) is leg 1 step 2: until it lands, the Settings app's own writes keep coordinating through settings.lock — today's mechanism, which is exactly what the helper takes.
- Verification: sandbox G0 1321/0-fail/373 skips (24 new local cases: the helper parity suite, the storage/weatherSelect contracts, the engine case with the injected runner); the owner's machine, worktree at the branch, full G0 with engine cases live: exit 0, **1321/0-fail/188 skips** (366.9 s) — the engine case (apply/queue/select payload/optimistic flip/failure surface) and the helper parity suite green, and the inherited cross-cutting engine regressions (controls refresh, clipboard navigation, launcher ranking, notification expiry, minute clocks, process filter, wifi consumers) all green with the routing changes. Ratchets: none needed (prefs_store 47, StorageState 100 — under the default cap); prefs_store joins sharedFiles beside storage.py.

## Q5 closed — the content families native, the tests-local policy, the stack repair — 2026-11-13

- Q5 is complete. All five content families own their flows in QML: weather+lyrics (leg 1, #130), the wallpaper scheduler (leg 2, #131→#133), file search/fileOpen/cava (leg 3, #132→#133), the equalizer (leg 3b, #134→#135) and the clipboard (leg 4, #137). Every leg ran test-first; the engine cases ran live on the owner's machine per leg (20, 18, 18 and 33 passed twice for legs 2, 3, 3b and 4), and leg 1's — pending since the session-5 gateway 401 — ran green in the close-out G0 below.
- Close-out G0 on the final tree, worktree at `qml/q5-final` on the owner's machine (engine cases live): architecture green, **1296 collected / 0 failures / 188 skips** in 337.6 s; sandbox G0 on the same tree: 1296 / 0 / 358 (engine cases skip without quickshell — three of them, `test_clipboard_integration`'s catalog probe, `test_pending_reducer` and `test_selection_lens.LensQmlCase`, spawned quickshell without the standard skipUnless guard and gained it now, the test_bar_gestures idiom). Two local-set fixes ride along: the `test_clipboard.py` size pin ratchets 251→252 (the leg-4 final tweak added one assertion after the pin) and the stale pre-leg-4 `test_clipboard_bursts.py` leaves the set (its coverage folded into the rewritten `test_clipboard.py`).
- Repository policy (PR #136, 2026-11-13): tests stay local — the suite is untracked and gitignored, `check.sh` runs discovery where `tests/` exists and notes the skip on fresh clones, and the canonical local set (204 files) lives at `~/glm-work/tests-local` on the owner's machine, restored into worktrees with `cp -r`.
- The stack repair (PR #138): #136 and #137 merged into their own base branches — GitHub retargets a stacked PR only when its base branch is deleted, and ours were not — so main kept the tracked `tests/` and never received leg 4. Branch `qml/q5-final` merges the policy-branch tip onto main as a real merge commit (tree byte-identical to a82c74d, plus the pin ratchet); merged with a merge commit, main contains the whole stack lineage and the squash-lineage conflict trap is spent. Live at close-out the shell still runs pre-#138 main (both wl-paste watchers on the old `clipboard.py --capture` argv); it converges on the #138 pull + restart, when the watchers move to `clipboard_watch.py` (flock + PR_SET_PDEATHSIG + exec wl-paste --watch).
- Deferred to Q6 by design: `weatherSelect` (it writes preferences — routes natively once Q6's preferences coordination exists), the wallpaper backend paths (user saves, folder scan, gowall, palette — no directory listing in quickshell 0.3.2), the capture/recording FS-op revisit, and the whole `DEPRECATED(Q1..Q5->Q6)` sweep — **58 marker sites across 36 files** (Python and QML both), inventoried with measured line counts in `docs/Q6_RETIREMENT_PROPOSAL.md`, the review-stop document for the owner's Q6 authorization.

## Q5 leg 4 — the clipboard native (PR stacked on the tests policy) — 2026-11-13

- The JSON-lines serve daemon retired (clipboard.py serve/CaptureService, -123 lines):
  ClipboardState.qml owns every flow as one-shot subcommands through a queued Process
  (the equalizer runner pattern) — --state/--search/--copy/--pin/--delete/--clear/--pause/
  --configure, one JSON line per run, message-for-message identical to the serve handlers.
- scripts/clipboard_watch.py (new): the capture supervisor — flocks capture.lock, arms
  PR_SET_PDEATHSIG against the shell pid, then execs wl-paste --watch. Probed on
  quickshell 0.3.2: normal shell exit SIGKILLs direct children; a plain watcher ORPHANS
  when the shell is kill -9'd while the wrapper dies clean on the kernel SIGTERM. The
  lock fd is set inheritable — Python's default close-on-exec would drop the flock at
  execvp and re-enable duplicate capture (caught by the local supervisor regression).
  startDetached does not exist in 0.3.2; the attached Process + wrapper covers both
  death paths, and pause/disable is a plain Process.running = false.
- The panel surface is untouched except one line: onVisibleChanged sets
  ClipboardState.monitoring, which gates a 2 s revision poll (fresh entries while the
  panel is open; the daemon's push loop needed no poll). The History sqlite layer and
  the capture worker are unchanged.
- Verification: sandbox G0 1296/0-fail (tests local-only per the 2026-11-13 policy); the
  watcher supervisor regression runs with a faked wl-clipboard (the exec argv, the
  second-instance lock, the PDEATHSIG kill). Engine cases ran on the owner's machine.

## Repository policy — tests stay local (PR policy/local-tests-only) — 2026-11-13

The published repository ships without the test suite: tests/ is untracked (kept on the
development machines only) so the codebase reads clean for end users. scripts/check.sh
runs the discovery where tests/ exists and skips with a note on fresh clones; the
architecture pins for tests/* only apply where those files are present (the checker
iterates existing files). The suite itself is unchanged — this is a packaging decision,
not a quality retreat.

## Q5 leg 3b — the equalizer native (PR #134, stacked on #133) — 2026-11-13

- EqualizerModel.js + the EqualizerState perform layer port equalizer_actions.py exactly:
  the staging machine (band edits persist with pending, apply pushes and commits, live
  balance/mono/swap/dyneq/dynamics push without committing bands, the revert restores
  committed bands with live values), the daemon runner (a queued one-shot Process with a
  watchdog — every push retries once after an auto-start), and the 17-token ctl get seed.
- The eq_state document reads through a FileView and writes through scripts/json_store.py
  (the lyrics --store pattern: 0o600 temp, fsync, atomic replace); the shell is its only
  writer, so the in-memory copy is authoritative after the first load. The test tone ships
  as assets/equalizer-test.wav (the ChannelTestTone synthesis, verbatim; regenerable via
  scripts/regen_equalizer_test_tone.py) and plays through pw-play with pw-dump targeting.
- The panel's optimistic machine is untouched: send() still rides ShellState.run, which
  routes the sixteen eq* actions to the native owner; failures still re-read via eqGet.
- Deviations documented in the source: available() checks become spawn failures (a binary
  that never started reads as 'unavailable'; a pw-play that cannot start self-heals through
  audioTestRunning); the tone stop is a plain SIGTERM (pw-play is a single process).
- Also in this stack: the qml/services/qmldir merge-marker fix (the stack merge left
  markers in the only conflicted file without a known extension — every QML directory
  import failed until it was resolved; a contract guard now sweeps the whole directory).
- Verification: sandbox G0 1278/0-fail; engine cases on the owner's machine 18 passed
  twice (the model corpus, the fake-transport action flows — seed, staging, apply, live
  balance, revert, preset, validation errors, the failed-quit stop). Ratchets:
  EqualizerState 442, ShellState 371, equalizer_actions 374.

## Q5 leg 3 part 1 — file search, fileOpen and the cava visualizer native (PR #132, stacked) — 2026-11-13

- FileSearchState.qml owns the search: file_search.py stays the bounded scandir helper
  (quickshell 0.3.2 cannot list directories) and gains a lean --worker mode (one request
  line in, one result line out); the state spawns and kills the worker — a new search
  replaces the previous, the cancel Event's native half. The section composes through
  NativeState.fileSearch and the Launcher reads ShellState.fileSearch.
- fileOpen validates against the live entries and spawns gio. Deviation: the Python
  re-stat of the target (resolve + is_file) has no QML equivalent — a file moved after
  the search degrades to gio failing silently (documented in the source).
- VisualizerState.qml spawns cava directly with the in-repo config/cava-visualizer.config
  (the bridge's temp config, verbatim) and parses the raw ascii frames in JS; the python
  bridge retires. A binary that never started surfaces the 'install cava' message.
- The equalizer moves as its own leg: the QML state machine already exists
  (EqualizerState.qml); what stays backend is the serpantinum daemon runner with the
  autostart retry and the persisted eq_state document (the storage-helper pattern).
- Verification: sandbox G0 1260/0-fail; engine cases on the owner's machine 18 passed
  twice (the worker round trip over a temp tree, the search flow with validation and the
  disabled/entry guards, the frame() corpus). Ratchets: ShellState 368→370, NativeState
  253→257.

## Q5 leg 2 — the wallpaper scheduler native (PR #131, stacked on #130) — 2026-11-13

- WallpaperState.qml + WallpaperModel.js port the awww daemon ownership (query → spawn
  awww-daemon --no-cache → 4 s ready poll; the Q4 swayidle pattern) and the playlist
  deadline machine — plan() is a pure port of Wallpapers.due(): connected/applied
  bookkeeping, signature reset, pause keeping the remaining time, restore-before-advance
  with the 30 s retry, and the missing playlist output cancelling the automatic advance.
- Advances apply per-output natively through a queued awww Process with a watchdog; the
  flock's in-process half becomes the busy guard. Per-output persistence rides the
  ShellState-injected setting token write (services stay ShellState-free); shared
  rotations (output '') delegate to the backend 'wallpaper' action, which stays atomic
  under its flock — the setting action refuses the 'wallpaper' key by design.
- wallpaperStatus/wallpaperEnsure/wallpaperNext route through the owner registry. Stays
  backend: user saves, the folder scan (no directory listing in quickshell 0.3.2), gowall
  and palette (file writes / matugen). Real sessions spawn the backend with --no-wallpaper.
- Deviations documented in the sources: file-existence prefilters become apply-failure
  driven (a missing single playlist image reads 'No wallpaper could be applied'); the
  restore compare is direct (QML cannot resolve symlinks).
- Verification: sandbox G0 1242/0-fail; engine cases on the owner's machine 20 passed
  twice in a row (the plan machine, parsers with the real 'NAME: WxH, scale: 1, currently
  displaying: image: /path' rows, and the fake-transport advance/status/restore flows).
  Ratchets: ShellState 358→368, desktop_backend 1625→1627.

## Q5 leg 1 — weather and lyrics native (branch qml/q5-weather-lyrics) — 2026-11-13

- WeatherState.qml + WeatherModel.js port WeatherClient to XMLHttpRequest: same endpoints
  (ipwho.is / open-meteo forecast + geocoding), same scheduling (geo 3600/120, forecast
  900/120, keep-last-good), same section shape and error strings; loader/clock/wallClock
  stay injectable (the opener-injection pattern) for the engine cases. The Q4 owner registry
  routes weatherSearch/weatherDetect/weatherRefresh; weatherSelect stays backend until Q6
  (it writes preferences). Night Light follows the native resolved place.
- LyricsState.qml + LyricsModel.js port the lyrics worker chain (embedded → local LRC sidecar
  via FileView → metadata check → disk cache → offline check → LRCLIB). The cache key becomes
  an encodeURIComponent slug with the TTL inside the JSON (storedAt — FileView has no mtime,
  QML has no sha256); old sha256 entries expire unread. Cache writes go through a bounded
  `lyrics.py --store` helper (quickshell 0.3.2 has no file-write API) with the 128-entry
  maintenance; the LyricsSession Process worker protocol is retired.
- The backend gains `--no-weather` (real sessions spawn fetch-idle; the Python sections stay
  the A/B window) and DEPRECATED(Q5->Q6) markers on weather.py/weather_actions.py/lyrics.py.
- Verification: sandbox G0 identical to clean main (1222 collected, 0 failures, the 3 known
  quickshell-absent errors; architecture green; qmllint 0/0). The engine cases
  (tests/test_native_weather_lyrics.py — WeatherState machine, lyrics chain with the --store
  round trip) and the live checks are PENDING: the OpenCode gateway rejected the stored
  credential (401 — password rotated); they run on the owner's machine as soon as access is
  restored. Ratchets: ShellState 355→358, NativeState 249/250→253, desktop_backend
  1624→1625, the new test file 275.
## Glass bugfix — Materials popup blur scoped to the popup plates — 2026-11-13

- Owner-reported: with Liquid Glass off (Materials) and **Blur behind popups** on, reopening
  a popup covered the whole screen in a murky blur layer. Branch `fix/materials-popup-blur`
  (test → impl → docs; owner-authorized bugfix alongside the Q5 authorization).
- Root cause (traced live on the owner's machine): the Materials branch of the overlay's
  `BackgroundEffect.blurRegion` used `Region { item: overlay.contentItem }` over the
  full-screen overlay surface — niri 26.04 blurs exactly the requested region, so the whole
  output blurred behind the scrim (`passes 2, offset 1.0, noise 0.02, xray false` — the noise
  layer reads as murk on bright content; on dark wallpapers it is subtle, which is why the
  first opens looked "normal"). Verified with standalone layer-shell probes: an explicit
  500x400 region blurs exactly that area; the contentItem region blurs everything. The
  live-session repro initially showed no blur at all because **Battery saver was active**
  (it gates every blur flag off) — reproducing required saver-off + smoked + popupBlur.
- Fix: both material styles now blur through the same per-surface union —
  `Region { regions: [islandBlur, panelBlur, ...GlassState.popupsFor(overlay)] }` — and
  `SurfaceBlurRegion` bounds un-gate on `ShellState.popupBlurEnabled` (battery saver /
  reduced transparency still gate both paths off). The 0.90-opacity smoked plates show the
  blur through; the screen outside the popups stays sharp. The authentication modal keeps
  its full-surface treatment deliberately. Ratchets shell.qml 301→305, test_liquid_style
  391→424.
- Verification: sandbox G0 identical to clean main (1192, 0 failures, 267 skips, the same
  3 quickshell-absent errors; architecture green). Real machine: the engine case
  (`test_local_region_tracks...`, now driven by popupBlur itself against the real backend
  probe — the backend-demo snapshot has no platform section) **passes**; a standalone probe
  running the branch's `SurfaceBlurRegion` against the live niri blurs only behind the
  plate (outside-area edge-sd unchanged at 27.2, plate area 224→109); qmllint clean.
  `LiquidNativeCase` (the private-Wayland gate class) has **3 pre-existing environmental
  failures on this machine, identical on main** (its green history is the cloud Sway
  validation; the on-machine gates G0–G6 never include it) — the branch's new first-wait
  expectation passed before the same style-switch stall that fails the old test on main.
  The end-to-end live visual of the fixed shell lands with the owner's merge + restart.

## Q4 close-out — capture/recording backend-fed, the banded strength compare, the live drift day — 2026-11-12

- The owner advanced the project past Q4 ("Tiếp tục hoàn thành cho đến khi trước khi chuyển sang
  Q5"): capture/recording is resolved **backend-fed transitional keys** — the Q2 `tempC`/
  `brightness` pattern, exactly the #124 review-stop proposal (quickshell 0.3.2 has no
  mkdir/stat/chmod/exclusive-create/binary-read for the temp-file and PNG-signature flows).
  `screen_capture`/`capture_actions`/`screen_recording`/`recording_actions` keep serving real
  sessions unmarked; the revisit is tracked for Q6's retirement sweep, when quickshell gains
  the filesystem APIs. Q4's scope per plan §5 is complete.
- Live drift day on merged main (a1bc941, the shell the owner restarted ~11:28, 12.5 h of real
  use): **zero drift lines in every Q4 family** (no niriWindows/niriWorkspaces count pairs, no
  battery, no Q3 lists) and no new crash patterns (tray/mpris D-Bus noise only). Two known
  annotated signals: the Q2 apps superset (57 vs 62, OnlyShowIn/NotShowIn/TryExec — by design)
  and 92 `[Q1 A/B] network` lines that are **strength-only jitter** — the backend's nmcli poll
  and the live Networking model sample at different instants (65 vs 71 observed, every other
  field equal), the same cross-instant rationale as the Q2 cpu/memoryPercent non-compare.
- Branch `qml/q4-closeout` (test → impl → docs): `strength` leaves the network strict field
  list and gets an **8-point band** (`Math.abs(a-b) > 8`; non-numbers keep strict equality) —
  #116's 0-1 scale class (65 vs 1) and flag/ssid/null transitions still mismatch, so the
  counter stays a parity signal. Engine case pins all four shapes (jitter silent, scale/flag/
  null mismatch, null-null silent); ratchets NativeState 240→249 in both Q4 pins.
- Verification: sandbox G0 matches clean main exactly (1192 collected, 0 failures, 267 skips,
  the same 3 quickshell-absent errors; architecture green, language mix 20,667 = 68.9%
  QML-side). Real machine (worktree, `~/glm-work/closeout`): the wifi suite 17 pass including
  the new case, session/display-idle/state suites 48 pass/3 hardware skips with 63 subtests,
  qmllint clean on NativeState.
- Remaining owner checks after this merge + restart (the panels serve native sections; the
  engine and parity rounds ran pre-merge on this same code): the Displays page and mirror
  controls, Night Light enable/schedule, idle profiles on AC/battery, stayAwake, the
  Keybindings page, the IME indicator — and the `[Q1 A/B] network` lines should now be silent
  through normal strength jitter.

## Q4 legs 2-3 — display/mirror + night-light/idle — 2026-11-11

- Owner approved both legs ("Duyệt Leg 2 (display/mirror) và Leg 3 (night-light/idle)").
  Branch `qml/q4-display-idle-families` (tests → implementation → docs). 715 Python lines
  across display_control/display_actions/display_mirror/display_layout and
  night_light/night_light_actions/idle_actions/idle_control.
- DisplayState.qml + DisplayModel.js: displayRefresh over `niri msg --json outputs`
  (CommandRunner, the 16 MiB niri cap) with normalized_outputs ported verbatim (the %g
  label formatting, current-mode gating, logical defaults, name sort), plus the
  socket-scoped preview journal read through a watching FileView — the Settings preview
  flow (apply/confirm/revert + its independent watchdog process) keeps the backend path
  that owns it; those actions only dispatch from Settings where native never routes.
- MirrorState.qml: the wl-mirror child ownership — the backend's exact argv, the start
  validation, the stop/exit/disconnect tails, the mirroringEnabled re-check, and the 2 s
  re-check driven from ShellState.accept (the backend's poll cadence). FailedToStart
  discovery stands in for runner.available() (a 150 ms grace; the install message stays
  exact — a parity deviation documented in the header).
- NightLightState.qml + NightLightModel.js: wlsunset ownership with the
  signature-only-on-change restart, the -T/-t 06:00/18:00 argv and the exit/stderr error
  surfaces; the Almanac solar math and the schedule modes ported verbatim (13-case parity
  corpus incl. the midnight wrap, sunset places, polar errors, HH:MM validation).
- IdleState.qml: the swayidle ownership with idle_command's exact argv (shlex-joined
  command strings — swayidle runs them through sh -c; shlex.quote's safe-set reproduced)
  and the close-time power-on-monitors restore.
- First spontaneous-ownership split: the shell's backend spawns with
  `--no-session-daemons` in real sessions (its night/idle syncs skip; the sections stay
  {} there) while the native services own the daemons. Both spawns go through
  idle_control.py's client path so PDEATHSIG tracks the shell; the helper gained a
  `probe` subcommand (which() discovery — quickshell 0.3.2 has none) and execvp for the
  plain-name argv. The lock/sleep helpers stay Python (flock/ready-fd//proc — outside
  quickshell 0.3.2's surface; the infra-helper pattern of the pkexec charge helper).
- Sections publish through NativeState.displays/mirror/nightLight/idle; Settings
  forwarding keeps working through shell.qml's IPC (the three status handlers now read
  the native-served properties). No A/B compare entries (the backend copies stay empty
  while native serves); ratchets ShellState 337→355, NativeState 218→240,
  test_native_session 491→496, desktop_backend 1622→1624; new
  tests/test_native_display_idle.py 681 (contract + engine cases with PATH-injected fake
  wl-mirror/wlsunset/swayidle and the fake-socket outputs read). Backend markers
  DEPRECATED(Q4->Q6) on the seven family modules + the two daemon-sync sites.
- G0 sandbox: architecture green (no new cycle edges), 916 passed / 280 skips / 0
  failures; language mix 68.9% QML-side (20,647 runtime lines). Real-machine
  verification (engine cases, live parity, gates) follows before merge; capture/recording
  remains backend-fed per the review-stop proposal — Q4 then needs only the owner's
  close-out decision.

## Q4 — session families (compositor actions, niri IPC, keybinds, IME) — 2026-11-10

- Owner approved Q4 ("duyệt Q4"). Scope split per plan §5 Q4: this branch delivers the
  session/compositor leg (ime/keybind/window actions + niri_events, 318 Python lines);
  display/mirror and night-light/idle follow as their own legs; capture/recording is
  blocked on quickshell 0.3.2 (no mkdir/stat/chmod/exclusive-create/binary-read for PNG
  checks, temp files, hard links) — the review stop proposes keeping them backend-fed.
- WindowState.qml: focus/overview as one-shot `niri msg` argv through CommandRunner;
  moveWindow/workspace through NiriIpc with the backend's validation order (move refreshes
  before checking; workspace trusts the merged lists first). launch stays Q2, fileOpen Q5.
- NiriIpc.qml: desktop_backend.niri_action ported — fresh connection per request, compact
  {"Action":...} line, 1 MiB reply cap, 3 s timeout ("timed out"), Err surfaced verbatim;
  queued one deep. Also serves the Workspaces/Windows reseed pair.
- NiriState.qml + NiriModel.js: the event stream moves to a long-lived Quickshell.Io
  Socket (bare "EventStream" request, ack skipped; 5 s backoff on drop; 2 s reseed while
  not serving — seed() alone marks the cache valid, the snapshot()||niri_state() shape).
  NiriModel ports niri_events.py verbatim; node parity 15/15 over seed/connect/feed/close.
- KeybindsKdl/Model/State: niri_keybinds.py's tokenizer and include-chain traversal as a
  FileView-driven state machine (32 files/12 levels/512 KiB/2 MiB bounds); node parity
  6/6 on tokens/nodes and full section equality over a nested-include corpus. Deviation: a
  missing include says "File could not be read" where the backend echoes errno text.
- ImeState.qml: inputMethod routes fcitx5-remote -n through CommandRunner; the message
  stays the method name, the lastResult consumer unchanged. Router fans out to the three
  services; the context gains niri + preferences; the busy gate is scoped to the incoming
  mutation (the backend's busy() contract — rapid workspace switches and volume stay
  dispatchable during a pending wifi mutation; a Q3 approximation corrected in scope).
- NativeState gains niri()/keybinds() gating with the drag pin; the A/B compare gains
  niriWindows/niriWorkspaces count pairs (skip on drag). Three ImeState cycle edges
  recorded; ratchets ShellState 328→337, test_native_session 480; backend markers
  DEPRECATED(Q4->Q6) on the four families + five backend sites.
- G0 sandbox: architecture green, 1167 tests, 0 new failures, 255 skips (4 new engine
  cases need quickshell — real machine; the 3 quickshell-absent errors match clean main).
  Language mix 68.1% QML-side (19,842 lines). qmllint/G1+ pending the real machine.

## Q3 final leg hotfix series — startup + two live-only engine bugs — 2026-11-10
- Owner-reported `quickshell -c lme-shell` refusing to load; the remote agent bridge
  (OpenCode gateway) was back up, so the whole series was driven on the real machine.
- Startup fix 1 (43806ea): af2c5a2 shipped `CommandRunner.qml` without a qmldir entry —
  a qmldir'd directory exports only its declared types (including to its own documents'
  implicit same-directory import), so `CommandRunner` could not resolve. The qmldir now
  declares it; `test_native_inventory` freezes the invariant (any type-referenced .qml in
  a qmldir'd directory must be declared). Verified red without the line.
- Startup fix 2 (04f8184): with the name resolving, the engine surfaced
  `NetworkInventoryState.qml:29:81 Unexpected token }` — `{operation: ({}}` with an
  unclosed paren. The text-freeze tests cannot parse QML and the 6 engine cases skip
  without quickshell, so it rode through; a brace/paren balance check in the agent
  workspace reproduces the engine's 29:81 report on the pre-fix text.
- Test fix (b922436): first real run of the engine cases — 5 probes referenced
  AudioDeviceModel/NetworkModel/NetworkPlans/Digest after `import "qml/services"`,
  but a qmldir'd directory never exposes undeclared .js namespaces; they now import
  each library by file path (the launcher-history convention).
- Live bug 3 (4c7a492, both worlds): the probe's network read failed with "Invalid
  NetworkManager property row" — nmcli >= 1.5x (1.56.1 verified) prints multiline
  values RAW (HWADDR `AA:BB:...`, IPv6 `fe80::1`), so the all-colon split broke; the
  Python backend failed identically (the family was never exercised end to end before).
  `blocks()` now splits at the first unescaped colon and folds only the legacy `\:`,
  with HWADDR/IPv6 fixtures rendered raw like a modern nmcli.
- Live bug 4 (8090333): the instrumented probe showed `pendingActions.networkRefresh`
  never clearing — `inspect()`/`surface()` settle through `settleDone(record)`, which
  drops `done()` when no activation record exists, but networkRefresh/hotspotPlan are
  non-mutations; the busy gate then deadlocked the whole connection family. Non-mutation
  paths now settle through `done()` directly (contract tripwires pin both arms).
- Verified on the machine: shell loads (Configuration Loaded, only the known WARNs);
  17/17 test_native_inventory with quickshell; full discover 1150 tests / 1 pre-existing
  failure (`test_settings_startup` reconnect — fails identically on the e59d09f
  baseline, machine drift, not this branch); probe parity — audio serverId equal,
  counts 3/1/2/1 equal, network serverId equal, devices 4=4, profiles 1=1 (wifi-infra
  and loopback excluded by design), `audioPort` → "Audio port confirmed",
  `networkConnect` (stale id) → "NetworkManager changed; refresh connections", IPv6
  addresses and gateway parsed from live nmcli. The owner checklist items still
  pending after this round were completed the same day (see the Q3-closed bullet
  below).

## Q3 closed — owner checklist verified on the live shell — 2026-11-10

- Q3 closed (2026-11-10, remote agent on the live machine, main 87a93b2, shell PID
  unchanged throughout): the remaining owner checklist ran to completion through a
  fixed-plan probe that dispatches the real `AudioDeviceState`/`NetworkInventoryState`
  singletons offscreen — the same `perform()` the panels call. Deep read parity: the
  native `audioDevices`/`networkConnections` sections are field-for-field identical to
  the live Python backend's own models (`AudioDevices.refresh` / `NetworkProfiles.inspect`)
  read seconds apart (checkedAt dropped only). Audio writes: `audioPort` re-select →
  "Audio port confirmed"; a real profile switch on the analog card (duplex →
  output-only → duplex) → "Audio profile confirmed" twice with the card back on duplex;
  `audioRoute` (re-apply the speech-dispatcher stream's sink) → "Application output
  confirmed" through the pw-dump/pw-metadata path. A request built from the pre-switch
  sink id settled with the exact "Audio object changed or disappeared; refresh devices"
  — WirePlumber recreates the ALSA sink (new index/serial) on profile switches, so the
  refresh-before-edit contract is load-bearing. Network: the hotspot warning flow
  (`networkHotspotPlan` over a temporary ap-mode profile) produced the live token and
  warning (disconnectWifi true, no other uplink) and the cancel settled with "No network
  activation is running" — no AP was started, the radio was never taken. connect +
  disconnect of a temporary wireguard profile (the only non-hotspot kind activatable on
  this wifi-only machine): "Connection active (NetworkManager)" and "Selected connection
  disconnected", the active list confirming both ways; both temporary profiles were
  deleted afterwards (the three original connections restored, wifi uninterrupted).
  Drift lines for the day: the known Q1 strength jitter, the Q2 apps 57v62 superset and
  one transient powerProfile line (backend poll lag, the documented sampling class); no
  Q3-family categories exist by design (the on-demand sections have no compare entries).
  Q3 is closed; Q4 still needs its own owner authorization.
## Q3 final leg — inventory families (audio devices, network plans/profiles) — 2026-11-10
- The last Q3 leg per plan §5 delivered on `qml/q3-inventory-families` (tests
  -> impl -> docs): the inventory-based families ported to QML. Q3 is now
  complete; Q4-Q7 still need per-phase owner authorization.
- Audio device actions (audioDevicesRefresh/audioPort/audioProfile/audioRoute)
  route natively through `AudioDeviceState.qml` over `AudioDeviceModel.js`
  (audio_inventory.py's normalization/validation/selection ported with the
  same argv plans and messages; the pw-dump/pw-metadata route proves the
  PipeWire core and falls back to the pactl argv when the tools are missing,
  mirroring audio_devices.py's availability gate; the observed read-back retry
  and fresh-read confirmation keep their cadence).
- Network connections (networkRefresh/Connect/Disconnect/HotspotPlan/
  HotspotStart/Edit + networkCancel) route natively through
  `NetworkInventoryState.qml` over `NetworkModel.js`/`NetworkPlans.js`
  (nmcli/busctl parsers, the safe_error mapping, the change/cancel flows, the
  operation projection and the lastRequest hint — the panel contract is
  unchanged).
- `CommandRunner.qml` is the plan §4 Q4 Process machinery scoped to these
  families: queued one-shot argv-only dispatch, per-call watchdog with the
  backend's TERM->KILL ladder, output caps and command_runner.py's exact
  error strings. `Digest.js` reproduces hashlib.sha256 + json.dumps
  byte-exactly so server ids and the hotspot plan token intercompare across
  both worlds during the A/B window (parity tests pin them against the Python
  modules over the frozen fixtures).
- Router: nativeOwner fans out to the two new services; inventoryBusy mirrors
  the backend prepare gates (audio family includes bluetoothDevice; the
  connection actions block each other including refresh/plan); the on-demand
  sections surface as ShellState.audioDevices/networkConnections (NativeState
  gates fixture modes through). No compareSections entries — these sections
  only populate on dispatch, so the backend copy stays empty while native
  serves; the owner's panel checklist is the parity signal instead.
- Known native edge: networkEdit spawns nm-connection-editor detached — a
  missing editor is silent where the backend toasted the generic failure.
- G0 green (sandbox contract suites; 3 known quickshell-absent errors
  identical to clean main); full discover 1149 tests 0 failures; 67.1%
  QML-side runtime (Q3 writes: 65.5%). Real-machine verification pending (the
  bridge was down; the brief is prepared).

## Q3 — remaining native-API write families — 2026-11-09
- Owner approved the rest of Q3 ("duyệt phần còn lại của Q3"). Delivered the
  native-API write families on `qml/q3-write-families` (tests -> impl -> docs);
  the inventory-based families (audio device actions, network plans/profiles)
  remain as the last Q3 leg.
- AudioState gains volume/mute/micVolume/micMute (PwNodeAudioIface writes, the
  wpctl scale/clamp/bounds/messages ported) and brightness (brightnessctl
  Process, backend argv/timeout/failure shapes, queued one-shot).
- BluetoothState gains bluetoothToggle (adapter.enabled + set_bluetooth's
  confirm cadence/message; rfkill-blocked enables fall back to the registry's
  unblock dance) and bluetoothDevice (device.connected writes, 15 s ceiling,
  backend validation/messages).
- PowerState gains chargeMode: the same pkexec helper argv (helper stays Python,
  plan §6) with set_charge's JSON verification; admission reads the backend-fed
  charging section via the router context (no new ShellState backreferences).
- ShellState.run generalizes into the family router (nativeOwner fan-out +
  canRoute/perform with a context carrying the merged system and an interim
  status emitter); accept()'s routine toast list extracted so native results
  suppress the same names; the polkit closePanels guard covers both paths.
- G0 green (sandbox contract suites; 3 known quickshell-absent errors identical
  to clean main); 65.5% QML-side runtime. Real-machine verification (temp
  worktrees, live checkout/shell untouched): full discover 1134 OK; probe —
  validation strings exact, volume 75->80->75 vs wpctl 0.75, mute round-trip,
  brightnessctl writes settled, audio A/B drift 0 through native writes; two
  post-audit fix commits (charge outcome arguments, ties-to-even rounding +
  watchdog/available hardening) confirmed in round 2 (40 tests OK).

## Q3 — Wi-Fi lists + first write actions — 2026-11-09
- Owner approved Q3 scoped to the wifi networks/saved lists (the network leg of
  plan §5 Q3; audio/power/bluetooth writes and network plans/profiles await
  their own authorization). Branch `qml/q3-wifi-lists` (tests -> impl -> docs).
- Read side: `NetworkState.state` gains networks (SSID-deduped model, 0-100
  rescaled strength, connected-first, 60 cap, bssid "" — no native BSSID) and
  saved ({uuid, name} from the device's profiles; hotspot ap-mode is a 0.3.2
  gap), populated only while watching (scannerEnabled driven by watchWifi —
  A6; the scan action re-arms it, rate-limited ~10 s).
- Write side (first of the migration): ShellState.run routes the six wifi
  action names to NetworkState.perform in real sessions; Pending sequencing
  unchanged (Pending.sent + new ActionPending.settled — local completion
  without backend metadata); busy() cross-block ported; fixture modes keep
  the backend round-trip; no-NM/no-adapter falls back to the registry.
  Connect is event-driven (state/connectionFailed, 45 s ceiling,
  wifi_auth.py message mapping; connectWithPsk updates the saved PSK then
  activates); password validation ports exactly (UTF-8 bytes via
  encodeURIComponent — V4 has no TextEncoder).
- Wiring: compose drops the network overlay; compareSections gains [Q3 A/B]
  networks/saved count drift; DEPRECATED(Q3->Q6) at the backend emit sites
  and the wifi registry; ShellState ratchet 261->296 (router behind run()).
- G0 green (1121 tests; 3 known quickshell-absent errors; 65.1% QML-side
  runtime). Real-machine verified over two read-only worktree rounds: 16/16
  test_native_wifi (4/4 QML running), regressions OK, and full probe parity —
  native 7 vs nmcli 7 SSID-deduped, identical SSID sets, 0 strength deltas,
  identical saved UUIDs; the router's validation connect and wifiScan produced
  the exact pinned messages with the pending slot settled synchronously.
  Owner post-merge checklist: wrong+right password connect, saved connect,
  disconnect, forget, radio toggle, a day of [Q3 A/B] drift lines.

## Q2 — native read-only files — 2026-11-09
- Owner approved Q2 ("GREAT RESULTS, Q2 can start now", after validating the #116
  battery hotfix). Branch `qml/q2-native-files` (tests -> implementation -> docs).
- `LauncherState.qml`: app list from Quickshell DesktopEntries mapped to the
  backend apps shape (ids keep the .desktop suffix; casefold+id ordering);
  native launch via byId + execute()/terminal wrap, detached from the shell;
  usage store = FileView JSON on the same launcher.json with launcher_history.py's
  exact decay/validation/atomic-write semantics, event-driven file watch.
- `MonitorState.qml`: /proc/stat + /proc/meminfo always at 2 s (the backend
  --interval default, no A6 change), /proc/net/dev + history only while the
  System monitor panel is open; ElapsedTimer windows match the Python
  monitor across panel reopenings.
- `NativeState` gains apps()/usage()/monitor() gates + cpu/memory system fields
  in the merge; A/B compares memoryTotalGiB and the apps count.
- Transitional backend-fed keys (no directory-listing API in quickshell 0.3.2):
  tempC + brightness (hwmon/backlight globs) and the monitor process table
  (/proc/<pid> iteration); DEPRECATED(Q2->Q6) markers at five emit sites.
- Two cycle edges recorded with reasons (LauncherState->ShellState launch
  fallback/status; NativeState->LauncherState gating).
- Known fidelity edges for the A/B window: native apps can be a superset
  (no OnlyShowIn/NotShowIn/TryExec properties in quickshell); Exec field codes
  are stripped rather than expanded.
- G0 green (1105 tests; 3 known quickshell-absent errors). Real-machine
  verification on the owner's desktop (temp worktree, live checkout and
  running shell untouched) took four rounds: two engine blockers the sandbox
  cannot see — `native` is a reserved QML identifier (parse error broke the
  singleton chain; gate renamed to `nativeMode`, all 164 QML files swept) and
  `Object.fromEntries` is missing from quickshell 0.3.2's V4 engine (ES2019;
  replaced with a `fromPairs` loop, contract test now bans both patterns in
  qml/services) — plus verification-harness races fixed along the way
  (DesktopEntries/FileView readiness-polls; finish() from a Timer, the eb5f2db
  lesson). Final round: test_native_files 18/18 (5/5 QML cases running on the
  real machine), Q1 suites 26 OK, apps parity native 51 / backend 57 / overlap
  46 with the predicted OnlyShowIn/NotShowIn/TryExec superset, launcher.json
  md5 unchanged. Post-merge owner checks: GUI + terminal launch, monitor panel
  values, a day of apps-count/memoryTotalGiB drift logs.

## Q1 — native read-only state — 2026-11-09
- Owner approved Q1 + the A6 wake-model change. Branch `qml/q1-native-read-state`
  (tests -> implementation -> docs; carries the Q0 re-land, see STATE).
- Native singletons (AudioState/PowerState/BluetoothState.sectionFor/NetworkState)
  expose the exact backend section shapes; `NativeState.merge` composes
  `ShellState.system` with reference-stable caching; consumers unchanged.
  Transitional backend-fed keys: bluetooth rfkill flags, wifi networks/saved.
- Backend keeps emitting the sections (DEPRECATED(Q1->Q6)); A/B compare
  (compareSections) warns on drift, rate-limited; demo fixtures test-frozen.
- batterySaver re-homed to the write phases (state machine + toggle move together).
- G0 green (1082 tests; 3 known quickshell-absent errors). Real-session checks:
  day of A/B warnings, value parity, wake-rate delta — pending owner validation.
- Same-day hotfix (owner-reported battery 1% at ~80%): Quickshell 0.3.2's
  `UPowerDevice.percentage` is a 0-1 fraction (D-Bus Percentage * 0.01), which
  Q1 read as 0-100 — `PowerState` now rescales both read sites via
  `percent100()` (the *100 Q1 already applied to Pipewire volume / wifi
  signalStrength / Bluetooth battery was missing only here). Real-machine A/B
  audit (crouton-alpha agent, deployed f607734): 27/27 battery drift lines
  backend 79 vs native 1; network ±2 strength sampling jitter only;
  audio/mic/bluetooth/powerProfile/peripheralBatteries zero drift.

## Q0 — QML-first migration baseline — 2026-11-09
- Owner accepted the phased QML-first plan (docs/QML_FIRST_MIGRATION_PLAN.md;
  PR #113) and authorized Q0. Branch `qml/q0-metric-baseline` (tests, then
  implementation, then docs commits).
- `config/architecture.json` gains `toolingFiles` (12 dev-tooling modules:
  deploy chain, architecture/catalog/schema/memory/keybind tooling);
  `check_architecture.language_mix()` prints runtime QML/JS vs runtime Python
  vs tooling vs tests (wc -l parity) in every G0 summary — informational
  only, exit codes and gates unchanged. `tests/test_architecture.py`
  characterizes the classification and slice arithmetic.
- Baseline frozen at `8ebc597`: runtime 16,228 QML+JS (63.6%) vs 9,277 Python
  (36.4%); tooling 1,637; tests 26,161; whole-repo 69.5% Python. Post-Q0
  actual: tooling 1,672, tests 26,198 (Q0's own lines), whole-repo 69.6%.
- STATE/WORKSPACE_MAP/plan refreshed. Q1 (five read-only native-state
  families) needs A6 approval before starting.

## Full-codebase audit fixes — 2026-11-06
- Audit issues #64–#67 (equalizer popup defects, apply-contract drift, backend
  robustness, docs/tooling drift); branch `fix/audit-2026-11-06`.
- Equalizer: removed the windowless bootstrap popup (`EqualizerPopup.qml`,
  `EqualizerFeature.qml`, descriptor bootstrap, `ShellState.equalizerPopupOpen`);
  the bar module, Control Center tile and Audio mixer now open the registered
  catalog panel through `togglePanel("equalizer")`. Panel `apply()` and page
  presets gained the same daemon auto-start guard as the page Apply button.
- Backend: `finish_features` now converts unexpected completion exceptions into
  an error result and still clears the job (CancelledError policy unchanged);
  `snapshot()` copies the capture state dict; `eqApply` rejects NaN balance and
  oversized gains with clean ValueErrors; `eqStop` no longer swallows timeouts.
- Tests: new `tests/test_equalizer_actions.py` (8 cases incl. the 17-token
  `eqGet` contract); new `UnexpectedCompletionCase` regression for
  `finish_features`.
- Docs: CHANGELOG Unreleased gains the equalizer/IME/network entries; README
  adds Equalizer + IME rows and the niri include-expansion caveat; doctor.sh
  and INSTALL.md document the optional `serpantinum-audio`/`fcitx5-remote`
  runtimes; settings.sh help lists `equalizer`; AUDIT-2026-11-05 verification
  commands corrected; STATE refreshed.
## Agent state and architecture guard — 2026-10-21
- Branch: `chore/agent-state`, based on merged main `b751f67`.
- Commits: `169cfc4` archive/state; `9fa207f` tests; `52bbd52` guard;
  this final documentation commit records verification.
- Archived 184 files with identical SHA-256 contents; no new raw evidence committed.
- STATE: 56 lines; AGENTS: 78 lines. No shell/backend runtime code changed.
- Characterization before guard: 3 passed, 16 guard contracts N/A (not implemented).
  The additional ES-import contract failed before support; final focused run: 20/0/0.
- G0 before: not run; this task explicitly requested one final G0 execution only.
- G0 after: 587 tests = 459 passed / 0 failed / 128 skipped, 114.092 s.
  Command: `scripts/run-gates.sh --env-file /workspace/.lme-dev/env.sh
  --pointer-dir /workspace/.lme-dev --gates G0 --output /tmp/lme-agent-state-g0`.
- G0 used disposable XDG, private Sway/D-Bus; opt-in flags disabled as usual.
  Skips: 116 UI/Wayland/D-Bus/OpenGL; 5 BlueZ; 5 MPRIS; 1 Matugen; 1 fake-niri.
  These skipped cases are NOT reported as passed. No other gate was run.
- qmllint: 146 QML files, 0 errors / 71 warnings; Bash/demo/catalog checks completed.
- Guard: Python AST imports, QML/JS literal imports/types/entry URLs; descriptor
  ownership plus temporary legacy map; 10 exact legacy edges, 12 existing cyclic
  edges with reasons. No new edges/cycles; stale exceptions must be removed.
- Size cap: 250 nonblank lines for new source/config files; 26 existing large-file
  ceilings must ratchet downward. Checker + shell wrapper: 168 lines, stdlib only.
- Adapters unchanged; STATE lists retirement conditions. Guard baseline exceptions
  retire with their exact edge; legacy ownership retires as descriptors cover it.
- Behavior differences: none on exercised contracts; existing assertions untouched.
- Startup/RSS sanity not run: this docs/tooling task requests G0 only; D1 stays closed.
- Laptop checklist: none required for runtime behavior; hardware needs real-session check.
- STOP: await the next owner prompt; no M5/M6/conversion or merge performed.

## M5 — shared preference schema — 2026-10-21
- Branch `refactor/m5-settings-schema`, base main `a7f73bf`; no merge or M6 work.
- Tests: `b0d882e`, `19c075f`, approved assertions `b6c1280`, `ba0abf5`, `b9d7991`.
- Effective source: `a49994b`, `64d1898`, `c345995`, `6ea4ed7`, `0cdf18d`; harness `97bb735`; final docs commit records this summary.
- Immutable schema owns Clipboard 3, weather 2, OSD 5; 137 keys retain legacy bindings. Weather/OSD UI stays legacy, with empty startup projections.
- Baseline goldens: all 147 defaults/types/order, 2,707 validation outcomes, exact export/profile membership; old flat file, tokens and worker/main fault policies covered.
- Before refactor: focused units 41/0/5; G0 466/0/130 (pass/fail/skip). Other native gates were not run on unmodified main.
- Latest results: G0 474/0/128; G1 3/0/0; G2 4/0/0; G3 53/0/0; G4 34/0/0; G6 polling 1/0/0. Final focused units plus catalog contracts: 55/0/3.
- G0 skips: 116 opt-in UI/Wayland/D-Bus/OpenGL, 5 BlueZ, 5 MPRIS, 1 Matugen, 1 fake-niri. Two initially N/A schema ownership contracts now execute; six tests added after baseline.
- Full gates ran once; affected G0/G1/G3/G4 retried after reverts, then G0/units after resolver support. G2/G6 results precede these unaffected changes.
- Initial G0 467/1/128 required the approved three assertion updates; failed extraction reverted (`db1ae69`) before retry.
- Initial full G3 49/3/0 and G4 32/2/0 exposed a mistyped harness target and eager schema-only descriptor loads; harness/group commits reverted (`e66e615`, `522b987`, `1ed0e89`) before retry. No other existing assertions changed.
- qmllint: 146 files, 0 errors/71 warnings. Architecture guard passes; Preferences class AST identical to main; no persistence protocol or exercised public behavior difference.
- Sanity, private software-rendered session, 10 launches/path/arm: preview main/head 812.56/792.90 ms; Settings 818.85/822.22 ms; no threshold flags.
- RSS at 10 s (KiB, main/head): preview QS 281360/280968, backend 25504/25548; Settings QS 234784/234636, backend 25452/25500. Earlier collector attempts aborted on PID lookup, not counted as completed checks.
- Adapters DEFAULT_PREFERENCES/validate_preference/PORTABLE/APPEARANCE_KEYS retain public names until owner-approved retirement; legacy callbacks/order/bar-default bridge retire with their last consumer.
- Bundled-fragment discovery preserves schema on UI-catalog fallback; revisit with authorized descriptor moves. Worker preferences() retains its separate malformed-file policy.
- Remaining groups (137): appearance/motion/palettes/profiles 27 high; wallpaper/playlist/outputs 20 high; bar/layout/gestures 12 high; idle/display/night-light 10 high.
- Activity/media/lyrics 13 medium; notifications/privacy 14 medium; desktop canvas/shapes 9 medium-high; capture/recording 9 medium.
- Laptop/Bluetooth/mirroring 7 medium; weatherLocation 1 medium; identity/search/Launchpad/tasks/general/control 15 low-high (control layout is high).
- Laptop checklist (real hardware needs real-session check):
  1. Change Clipboard capture/images/limit (20 and 500); confirm history/annotation access.
  2. Change weather automatic location and temperature unit.
  3. Change OSD enabled/position/layout/margin/output and trigger an OSD.
  4. Export a preset, change values, import; confirm private fields stay excluded.
  5. Restart shell and standalone Settings; confirm all changed values persist.
  6. Check settings/lock/import-backup mode 0600, parent 0700; one backup per import, no unexpected backups.
- STOP after M5; no startup optimization, polling change, other UI conversion or file move.

## M6 — Launchpad synchronous action pilot — 2026-10-22
- Branch `refactor/m6-launchpad-actions`, base main `948c371` (M5 already merged); no dependency on its review branch.
- Tests: `396524f`, `9c7c1d3`, `80e21dc`; extraction/routing: `fc17698`; final docs commit records this summary.
- Re-found baseline live branch 1735, separate demo branch 1331, launchpadJobs projection 1056 in desktop_backend.py.
- Explicit provider list binds provide(capabilities) in the composition root; catalog currently rejects backend fields and exports UI projections only. Discovery would also need broken/disabled-index ownership policy, beyond a small validated field.
- Only launchpadRun is registered; provider receives current-preference, controller-run and controller-snapshot callbacks. Registration reads no preferences/state and starts nothing.
- Characterization on unchanged production: focused 52/0/4; verified G0 481/0/132 (pass/fail/skip). Initial uncommitted fixture leaked disabled state across subtests (G0 480/1/132); corrected the fixture before the tests commit.
- Four registry contracts were N/A in baseline G0; five later registry-only cases also proved N/A against unmodified main. Delegate checkpoint 56/0/0; final focused tests plus existing completion regression 62/0/0.
- Final gates: G0 490/0/128; G1 3/0/0; G2 4/0/0; G3 53/0/0; G6 polling 1/0/0. G4/G5 not run: outside the explicit M6 gate scope.
- G0 skip change: four existing N/A registry cases now execute, plus five new cases; 128 remain opt-in (116 UI/Wayland/D-Bus/OpenGL, 5 BlueZ, 5 MPRIS, 1 Matugen, 1 fake-niri). No skips count as passes.
- Full requested gates ran once after the source commit, in disposable XDG/Sway/D-Bus. qmllint 146 files, 0 errors/71 existing warnings; architecture guard passes without new exception/ceiling growth.
- Sanity: 10 launches/path/arm, private software-rendered session; preview main/head 812.36/789.08 ms, Settings 838.89/822.49 ms. No +100 ms/+10% threshold flag.
- RSS at 10 s (KiB, main/head): preview QS 282336/282148, backend 25564/26240; Settings QS 234728/234284, backend 25524/26192 (backend maximum +2.65%).
- Controller source unchanged; literal argv/Bash/terminal, detached jobs/logs/eight-job limit, disabled-live/permissive-demo, exact errors/results/order and acknowledgement/completion contracts preserved. Existing test assertions untouched.
- Compatibility: public JSON-lines actions/results/snapshots stay unchanged; unregistered live/demo trees (including prefixes) remain. Retire their branches per ID only with provider parity and same-commit registration removal.
- Explicit provider binding retires when Launchpad UI/catalog conversion supports backend discovery with covered ownership/fallback semantics. execution/complete/presentation fields exist; worker execution is rejected, not migrated.
- Assessment: cheap for further synchronous domains (53-line registry, 23-line provider); each needs narrow callbacks, one composition entry, live/demo characterization and its state projection.
- Best second candidate: launcherHistoryClear, with history clear/snapshot callbacks; app launch itself additionally needs app lookup, terminal runner and usage recording contracts.
- Appearance profiles need preference reload/update/validation capabilities and prefix parity; Wi-Fi/recorder require a separately authorized async completion contract first. No second domain implemented.
- Laptop checklist (real hardware needs real-session check):
  1. From the launcher, run a saved literal-argv Launchpad entry in the main shell without a terminal; inspect its log/job status.
  2. Run the same entry in a terminal and verify cwd, arguments and exit status.
  3. Run from the shell Launchpad panel and standalone Settings Utilities; verify both background/terminal choices.
  4. Disable Launchpad: live must show the existing disabled error; re-enable and retry.
  5. In preview/demo (including Settings demo), request that entry; verify no command, log or output file is created.
- STOP after M6; no async, executor, queue, cache, polling or power-policy changes; no merge performed.

## M4c-1 — four light catalog features — 2026-10-22

- Branch refactor/m4c1-light-features, base main d9a7211 (M5/M6 merged). Tests c0d9c0c, cd7e8c7, 20b9f9d; final docs commit records verification.
- One conversion commit each: Night Light 951ae17; Idle 190869b; Keybinds ee39333; Weather 806e9fd. No files moved or features added.
- Five catalog Settings pages now include Clipboard; exact sidebar/search order and CLI admission retained. Schema owns 20 keys; 127 remain legacy (Night +5, Idle +3, Keybinds +1, Weather +1).
- Baseline G0 495/0/132, G1 3/0/0; focused/native 50/0/2 (ownership/withdrawal N/A). All counts are pass/fail/skip; production was unchanged during characterization.
- Night/Idle/Keybinds each: G0 496/0/131, G1 3/0/0; focused/native 52/0/0. Weather focused/native plus existing Settings cases: 63/0/0; its G0/G1 ran within the one final full set.
- Final gates: G0 496/0/131; G1 3/0/0; G2 4/0/0; G3 53/0/0; G4 34/0/0; G6 polling 1/0/0. Disposable XDG/Sway/D-Bus; no gate failure/revert.
- G0 skips: 116 other opt-in UI/Wayland/D-Bus/OpenGL, 5 BlueZ, 5 MPRIS, 1 Matugen, 1 fake-niri, 3 light native cases. Ownership N/A now runs; all three new native cases ran separately with zero skips.
- Legacy CLI fixtures now derive the remaining list/use Behavior instead of Weather; existing assertions and frozen JSON goldens unchanged. Full 147-key defaults/validation/export parity passed after every conversion.
- Withdrawal preserves exact settings/grid/schema/data bytes and IDs, hides pages/card/tiles, disables the Night Light -> Weather link, rejects withdrawn CLI keys and restores access on re-enable.
- Fifth-page copied fixture adds only own QML/schema descriptor and one index record; no host edit. Action-provider capability bindings remain the explicit host adapter, not automatic discovery.
- Preferences class AST and all four worker/controller files unchanged; enabled behavior, public facades/results/snapshot shape, privacy exclusions and worker policy preserved. No new dependency exceptions/cycles; backend ceiling ratcheted downward.
- Sanity: ten launches/path/arm; preview main/head 891.88/884.28 ms, Settings 885.55/901.42 ms (+15.87 ms); no +100 ms/+10% flag.
- RSS T+10 s (KiB, main/head): preview QS 281076/280624, backend 26240/26184; Settings QS 234836/234520, backend 26184/26160. Private software-rendered session.
- Retain settingsPageAvailable/control-grid availability guards while surface factories remain legacy; retire per namespace when catalog surface entries cover the same routes/IDs.
- Explicit sync providers retain host night_state/idle_state/keybinds facades and projection slots; retire with covered controller/state-consumer migration and backend-discovery ownership/fallback parity. Public import facades need owner-approved retirement.
- Weather search/detect/select/refresh stay legacy: its controller owns asynchronous requests/cache. No registry worker/complete extension, sampling, cache or power-policy change.
- M4c-2 plan, Notifications: preserve NotificationServer/history/annotation bootstrap and the fontSettingsRequested -> Elements route via a common navigation adapter; page-only loading cannot forward that signal today.
- Desktop: preserve per-output layer/input/geometry lifecycle, DesktopState/notes bootstrap, edit IPC and Notes/media services; characterize withdrawal without deleting widget data.
- Wallpaper/Utilities: retain scan/palette/awww/gowall async completion/cancellation, playlist/output state, managed/detached jobs, Utilities -> Wallpaper route and Launchpad editor composition; no async conversion without authorization.
- Expected dependency work: retain or replace existing DesktopCard -> QuickNotes, UtilitiesPage -> GowallSettings, image_utilities.py -> wallpaper.py seams with shared APIs/composition. Do not create a new Utilities owner that imports Launchpad/Gowall implementations or add exceptions to bypass the rule.
- Laptop checklist (hardware needs real-session check):
  1. From Gear, open each of the four pages; verify headings and normal layout.
  2. Run settings.sh --page nightLight/idle/keybinds/weather separately; repeat through Settings search and verify sidebar order.
  3. Change temperature/schedule, idle profile, keybind config path and weather unit/location; restart and confirm persistence.
  4. Use weather-card Gear and Night Light's Weather link; confirm they reuse the expected page IDs.
  5. Disable one index entry in a copy, restart shell/Settings; confirm page/UI/CLI withdrawal and graceful links with saved grid/data unchanged.
  6. Re-enable the entry, restart and confirm access/settings return; check real gamma/idle behavior without competing daemons.
- STOP after M4c-1; M4c-2/M7 are not authorized; no merge or main push performed.

## M4c-2 — stateful pages and local navigation — 2026-10-22

- Branch refactor/m4c2-stateful-features; base main f5b5bda (M4c-1 merged). No main push or merge.
- Commits: characterization aaeeb40/4eedd69; navigation aae273e; fixture-only 06ea4ca/a0ffa77; Wallpaper a28ca9e; Utilities e652aaa. Failed conversion commits cae954f/f3be258 were reverted by ae4597c/e32027c before retrying.
- Converted Wallpaper page +21 keys; Utilities page +2 keys under existing launchpad ownership. Seven catalog pages, 43 descriptor keys, 104 legacy; sidebar/search/CLI order unchanged. Shared palette controls remain with Appearance legacy bindings.
- Wallpaper/Utilities scope is pages/schema only: scan/palette/awww/gowall, playlist/output state, managed/detached jobs, Launchpad editor/actions and all async/live/demo routing remain unchanged. No backend Python code changed.
- Notifications SKIPPED: complete center withdrawal needs preservation of numeric tab 4, which current catalog metadata/projection cannot express. No server/history/mute/DND/toast policy changes; see the ten-line M4C2_NOTIFICATIONS.md addendum.
- Desktop SKIPPED LAST: current canvas runs in non-preview demo as well as live; FeatureBootstrap is main-live-only. An equivalent context-aware bootstrap needs a separately scoped metadata/guard contract. Canvas/ambient/input/geometry/edit IPC/notes files unchanged; copied native lifecycle passes; hardware needs real-session check.
- No new dependency exceptions/cycles. Utilities keeps its existing Launchpad composition owner and exact Gowall edge; navigation removes no static implementation edge, so no stale exception was removed. No file moves.
- Unmodified-main baseline: G0 497/0/136, G1 3/0/0; focused 35/0/2 (ownership/withdrawal N/A). Fixture adaptation baselines: Wallpaper native 3/0/0; CLI/model fixtures 10/0/0 before retrying conversions. Counts are pass/fail/skip.
- One full G0-G4/G6 run: G0 488/2/135 (Utilities-first test selectors), G1 3/0/0, G2 4/0/0, G3 53/0/0, G4 34/0/0, G6 polling 1/0/0. After revert/fixture correction/retry: affected G0 498/0/135 and G1 3/0/0; final production config/scripts/qml is byte-identical to f3be258, where G1-G4/G6 ran. The full set was not repeated.
- Focused final native/domain/schema suite: 42/0/0; post-selector correction 37/0/0. Ownership N/A now executes (+1 G0 pass/-1 skip). G0 skips: 123 opt-in UI/Wayland/private-session cases (including four new stateful native cases), 5 BlueZ, 5 MPRIS, 1 Matugen, 1 fake-niri. All four new native cases executed separately. qmllint: 147 files, 0 errors/71 warnings.
- Withdrawal tests preserve exact settings/history/notes bytes and saved IDs, hide pages/search/CLI, disable Utilities -> Wallpaper when unavailable and restore access on re-enable. Fifth-entry copied fixture still needs only own QML/descriptor/index. Notifications/Desktop withdrawal is deferred, not claimed tested.
- Existing assertions (AST comparison), timeouts and frozen fixtures unchanged. Existing Wallpaper QML fixture now loads its retained file URL; two CLI/model fixture selectors read the actual legacy list. Early navigation prototypes were discarded on failed checks; the new fixture waits for closed-popup unmount.
- Adapters: PageNavigation locally forwards navigateRequested(pageId) to SettingsView; old fontSettingsRequested/wallpaperRequested signals remain public facades. Retire only with owner-approved public compatibility removal. settingsPageAvailable/hybrid legacy lists retire per namespace after their final surface/fixture migrates.
- Schema legacy validator/resolver callbacks, default/export facades and bundled-fragment fallback remain until their last consumer/fault policy migrates. Preferences transactions, schema data format, defaults, limits, privacy membership and CLI messages unchanged. No observed enabled-UI difference beyond the authorized local navigation seam.
- Sanity ONCE, ten launches/path/arm, private software-rendered session: preview main/head 1049.22/927.96 ms; Settings 989.87/946.64 ms. No +100 ms/+10% flag; these are medians, not a performance claim.
- RSS at T+10 s (KiB main/head): preview Quickshell 281048/281148, backend 26216/26208; Settings Quickshell 234524/233644, backend 26172/26172. No raw logs/evidence committed.
- M4c-3 plan: Appearance/Elements need ownership of palette/theme/font tokens, runtime default/profile resolvers, picker dialogs and platformRefresh/reconnect characterization; keep handwritten UI and token-patch persistence unchanged.
- Top bar/bar modules need catalog layout/default/gesture/visibility parity, saved IDs and per-screen/window contexts. Convert simple ActionBarButton families first; keep workspace/tray/media/privacy service lifecycles legacy until separately characterized.
- Behavior is a composite of battery saver, lyrics, peripherals, recording/capture, launcher, OSD and transfers: move only page/scalar ownership with clear fragments; keep async/hardware actions legacy. Display should keep apply/confirm/revert/watchdog and reconnect routing legacy; About needs UpdateState inspect/check/update/bootstrap process-lifecycle tests.
- Controls/Launcher/Activity panels are best left legacy pending composition/refresh leases, numeric-tab compatibility, ranking/search workers and MPRIS/lyrics/focus/notes seams. Expected dependency work: explicit host composition/shared APIs for cross-feature cards, then retire exact QuickNotes/Gowall edges; no new exceptions, event bus, async registry, polling or power-policy changes. Notifications/Desktop need their deferred contracts before conversion.
- Laptop checklist (needs real-session check):
  1. Open Wallpaper/Utilities from Gear, CLI and search; verify sidebar/order and close/reopen.
  2. Change wallpaper transition/playlist and a Launchpad entry; restart, confirm persistence and run the entry in terminal/background.
  3. Check Notifications Font families -> Elements and Night Light -> Weather; verify DND/history and screenshot annotation still work.
  4. In a copy disable wallpaper, restart: page/search/CLI disappear and Open awww controls is disabled; existing engine/output data stays.
  5. Disable the launchpad index record: only Utilities page withdraws in this batch; Launchpad runtime/saved entries remain. Re-enable both records and confirm access/data return.
  6. Check unchanged Desktop clock/notes/media, edit drag/resize, input/layers and multiple outputs on the laptop.
- STOP after M4c-2; M4c-3/M7 and later are not authorized.

## M4c-3 — catalog capabilities and stateful bootstrap — 2026-10-22

- Branch refactor/m4c3-capabilities; base main 37ab8ac. Review branch only; no merge/main push.
- Commits: tests f2758f1/e39a57d/c186ca6; fixture b37da99 reverted dcddefc → 5882838; capabilities da03d5d/e0922c3; withdrawal contract 431b74a; Notifications 760c270, Desktop f06a9cc, About 95ab3db.
- Converted Notifications (page/tab/toasts/server), Desktop (page/canvas/ambient/widgets) and About (page only); none skipped. All other requested legacy families stay legacy.
- A: explicit unique int32 legacyIndex for controlTab/agendaTab; original six tab mappings/order and numeric/ID/env routes preserved. Unnumbered entries follow reserved indices.
- B: contexts live-main/demo/preview/settings, omitted = live-main. Clipboard remains main-live-only/once; Desktop runs live/demo, never preview/Settings.
- Schema: moved Notifications 14 + Desktop 9 keys unchanged; 66 descriptor/81 legacy keys; About owns no keys. No file moves, new exceptions, async registry, cadence/power changes.
- Withdrawal preserves exact settings/history/notes/widget bytes and saved IDs; no notification server/UI or desktop surfaces; edit IPC returns false. Re-enable restores access. Ten-line policy: M4C3_NOTIFICATIONS.md.
- Enabled history/mute/DND/annotation/toast suppression, canvas geometry/layer/input/media/notes seams and updater lifecycle pass native tests; hardware needs real-session check.
- Baseline on unmodified production: G0 499/0/139, G1 3/0/0; initial capability/domain suite 26/0/4 and feature suite 2/0/1 (extension/withdrawal N/A).
- Affected final runs: Notifications 71/0/1, Desktop 41/0/1, About 30/0/0; each G0 501/0/141 + G1 3/0/0. N/A skips were About withdrawal before its conversion; CLI fixture baseline 6/0/0.
- Full G0-G4/G6 at final tested head 5882838 (production identical to 95ab3db): G0 501/0/141; G1 3/0/0; G2 4/0/0; G3 53/0/0; G4 34/0/0; G6 1/0/0 (pass/fail/skip); following docs only record results. qmllint 148 files, 0 errors/71 warnings.
- G0 skips: 129 opt-in UI/private-session cases (six new native); 5 BlueZ, 5 MPRIS, 1 Matugen, 1 fake-niri; the six new native cases run in affected private sessions. No skipped gate is reported passed.
- Discarded failed uncommitted prototypes (import/JSON/readiness/CLI). Preliminary full G3 was 52/1/0: helper hard-coded six legacy tabs; b37da99 was reverted, corrected as 5882838, native probe 2/0/0. No assertions/timeouts relaxed.
- Existing assertion ASTs and frozen JSON unchanged. Fixture diffs: [5882838](https://github.com/longme179/lme-fedora-niri-qs/commit/5882838.diff), [c186ca6](https://github.com/longme179/lme-fedora-niri-qs/commit/c186ca6.diff); new probe wait: e39a57d.
- Fixture-only diff: `- DesktopPage/AboutPage {…}` → `+ Loader {source: retained file URL; …}`; tab probe strips after/maps URL to original type ID, legacy expected bars exclude withdrawn owners; reordered fixture relocates the catalog record; `- tabs>=6` → `+ tabs>=len(remainingLegacyTabs)` (readiness helper only).
- CLI fixture diff: `- ('appearance','behavior','controlLayout','about')` → `+ current legacy admission list`; copied reader gains catalog_metadata.py. All original success/error assertions remain exact.
- Adapters: public integer/env/page/panel/flag/schema facades remain; internal projections retire at zero callers/legacy entries. Notifications.start/demo-ready and bar guards retire with equivalent composition/worker isolation; KINDS/FIELDS stay re-exported.
- Behavior differences: none on exercised enabled user paths; authorized catalog withdrawal/context/index capabilities added. Demo annotation ready now waits for its bootstrap; persistence formats/transactions and worker policies unchanged.
- Sanity ONCE, 10 launches/path/arm, private software-rendered session: preview main/head 909.04/932.13 ms; Settings 889.43/941.16 ms. No timing/CI/profiling study or raw evidence committed.
- RSS T+10 s (KiB main/head): preview QS/backend 281140/279764; 26216/26228; Settings 233008/231128; 26172/26196. Settings +51.73 ms; maximum backend RSS +0.092%; no +100 ms/+10% flag.
- M7 inventory/plan: 89 IDs = 59 sync (5 registered), 29 worker/async, 1 conditional suspend; domain counts and lifecycle qualifications in [M4C3_M7_PLAN.md](M4C3_M7_PLAN.md).
- Proposed M7 order: local content → audio/palette → launcher; separately authorize async wallpaperScan pilot → remaining workers → display/power lifecycle last. No M7 implementation or merge authorized; STOP here.
- Laptop checklist (needs real-session check):
  1. Open Notifications/Desktop/About by Gear, CLI and search; verify order, close/reopen and updater controls.
  2. Receive native notifications; check history, mute/DND, center/toast suppression and screenshot click → annotation.
  3. Check Desktop clock/notes/media, edit drag/resize, input/layers, reconnect/multiple outputs and saved geometry.
  4. In a copy disable Notifications/Desktop/update entries; restart shell/Settings: UI/server/surfaces withdraw, saved bytes/IDs stay.
  5. Re-enable/restart; confirm data/access return and the Clipboard worker starts once live and never in Settings/demo/preview.

## M7a — synchronous coordinator providers — 2026-10-23

- Branch refactor/m7a-sync-actions, base main add26d5; review only, no merge/main push. Final runtime tree 70f2af9; subsequent changes are documentation only.
- Tests 1ec793c/a78b9aa; fixture 26f60ce; providers: local 98ee7b4, audio f80f164, windows e156f3f, appearance 70f2af9.
- Reverted audio 07a0355 with f72ce29 after G0 513/1/141 exposed a stale perform mock; corrected fixture before retry. Reverted appearance 82a7071 with f0c4542 after direct demo-return reproduction; one corrected extraction per affected provider.
- Registered all 24 requested IDs: local content 4, audio/backlight/Bluetooth 7, windows/launcher 6, appearance/transfer 7. None skipped; 29/89 IDs registered including the existing 5; unlisted actions remain legacy.
- Discovery reuses the M6 explicit composition list. Four flat providers receive narrow callbacks, never DesktopBackend; no registry extension, worker/complete hook, second executor, new dependency exception or schema migration.
- Host retains context admission before demo/live, acknowledgement/sequence/query/result publication, explicit read-back invalidation and existing snapshot slots. Registered errors do not fall back; unknown IDs/prefixes retain both legacy trees.
- perform: 344 → 233 lines; perform_demo: 187 → 139 (AST function spans, physical/nonblank equal). Existing source ceiling ratcheted down; new files below 250 nonblank lines.
- Characterization on unmodified production: G0 513/0/142; focused backend/contracts 51/0/1. Golden matrices freeze live/demo × shell/Settings results, commands/kwargs, state and preference changes; UTF-8 byte bounds and private-file bytes/modes are asserted separately.
- Additional direct demo-facade characterization passed 1/0/0 on unmodified main; reproduced 3 profile subtest failures on the first extraction, then passed after revert/re-extraction. Retained facade now preserves None.
- Affected G0 after local/audio retry/windows/initial appearance: each 514/0/141. Focused final suites: local 64, audio 66, windows 82, appearance 76 passes, no failures/skips.
- Full final G0-G4/G6 at runtime head 70f2af9: G0 515/0/141; G1 3/0/0; G2 4/0/0; G3 53/0/0; G4 34/0/0; G6 polling 1/0/0 (pass/fail/skip). Earlier preliminary full run was interrupted in G3 for facade review and is not counted as complete.
- G0 skips: unchanged 141 baseline cases (129 opt-in session/UI, 5 BlueZ/PyGObject, 5 MPRIS, 1 Matugen, 1 detached fake-niri). The initial extra ownership N/A skip now executes; one added facade test accounts for the other pass. No skipped gate is called passed.
- qmllint: 148 files, 0 errors, 71 existing warnings. Architecture dependency/cycle/size checks pass; all existing assertion ASTs and frozen fixtures remain unchanged.
- Fixture-only diff in test_polling.py: `- FakeRunner({("pw-dump",): "[]"})` → `+ FakeRunner({("pw-dump",): "[]"}, available=("wpctl",))`; assertions/timeouts and production polling stay untouched.
- Behavior differences: none on exercised enabled user paths; detached jobs/history/literal argv/terminal choice, Bluetooth projection, demo no-I/O, profile transactions and Settings backup/permissions retain their contracts. No public CLI/IPC or persisted-format change.
- Sanity ONCE: 10 fresh-process/fresh-XDG launches per path/arm, private Sway/D-Bus software rendering; mapped-window endpoint, warm OS page cache. Preview median main/head 678.68/682.08 ms; Settings 748.90/741.60 ms. No startup profiling/CIs/raw evidence committed.
- RSS T+10 s, KiB main/head: preview QS 281644/279324, backend 26256/25944; Settings QS 231240/230820, backend 26212/25896. Neither Settings +100 ms nor process RSS +10% flag triggered.
- Adapters: explicit provider bindings retire only with descriptor discovery ownership/disabled/fault parity; direct perform/perform_demo facades require zero direct callers plus owner-approved retirement. Domain helper/public import facades remain while existing consumers or prefix contracts need them.
- Existing prepare_notes/valid_notifications/set_bluetooth/appearance_action helpers, state projections and Preferences lock/reload/merge/fsync/replace remain authoritative. M7b/async work is not authorized.
- Laptop checklist (needs real-session check):
  1. From the shell adjust volume/mute/microphone/brightness; confirm HUD and device read-back, including Bluetooth connect/disconnect.
  2. Launch apps normally and in the configured terminal; focus and move a window; confirm launcher history and literal arguments.
  3. Switch workspaces, including another output, and check focus/overview behavior.
  4. In Settings save/apply/delete an appearance profile and apply/reset a palette; confirm unrelated overrides remain.
  5. Export/import a preset, restart, verify values and private backup; confirm preview/demo runs no system commands.

## M7b — wallpaperScan asynchronous pilot — 2026-10-23

1. Baseline main 411cc9f: handle (1282) admits wallpaperScan in shell and the Settings legacy allowlist; process context precedes demo/live selection.
2. Live perform (1593) calls start_feature('wallpaperScan', lambda: wallpaper_library(request.get('folder'))); it does not scan synchronously.
3. start_feature (1112) rejects an existing owner with 'This operation is already running'; otherwise submit uses the existing two-worker feature_executor and feature_jobs.
4. handle returns {ok:true, action:'wallpaperScan', message:'Working…', pending:true, sequence:N}; no new result shape is needed.
5. snapshot (1025) uses result_unemitted to publish the input acknowledgement before inspecting completed jobs; emit (1780) retains JSON-lines publication.
6. finish_features (1117) chooses the first done job, increments sequence, obtains job.result(), installs wallpaper_library and publishes 'Wallpaper library refreshed'.
7. Completion removes that feature_jobs owner, invalidates system_cache and breaks; each later completion receives its own result/sequence.
8. CommandError/ValueError/OSError retain the old list, add error=str(error)[:400] and publish the same truncated error result; pending is absent.
9. Snapshot field remains wallpaperLibrary at feature_snapshot (1088); entries/folder/truncated/error and all other snapshot slots stay unchanged.
10. ShellState.accept (195) clears pendingActions[action] on a non-pending result; backend.onExited (216) clears all UI pending ownership.
11. Scan has no action-specific cancellation; shutdown (1933) calls feature_executor.shutdown(wait=False, cancel_futures=True), without a final completion emission.
12. Running futures finish normally; queued futures cancel. Manually finishing a cancelled future raises CancelledError today; that policy is not redesigned.
13. Demo perform_demo (1381) ignores the requested folder and synchronously reads assets/wallpapers; it never scans the user's folder or starts a job/process.
14. Demo handle returns the ordinary demo message without pending; the bundled library installs immediately, including in standalone Settings demo.
15. Minimal extension: worker specs delegate to start_feature; complete(value or caught error) only installs domain state; existing presentation supplies the success text and the host emitter retains publication/cancellation.

- Commits: flow b5b4d29, characterization 9430b33, extraction d5b9b47; base main 411cc9f, branch refactor/m7b-async-pilot. Full set ran on the final runtime tree d5b9b47; subsequent changes are docs only. No reverts or second action.
- Baseline G0 524/0/145 and focused 76/0/4; after extraction focused 85/0/0 (including existing routing contracts). Four worker N/A cases now execute. Existing assertions/frozen fixtures unchanged; rejected incomplete specs retain the old diagnostic.
- Final gates (pass/fail/skip): G0 528/0/141, G1 3/0/0, G2 4/0/0, G3 53/0/0, G4 34/0/0, G6 polling 1/0/0. G0's 141 baseline skips remain (129 opt-in/session, 5 BlueZ, 5 MPRIS, 1 Matugen, 1 fake-niri); qmllint 148 files, 0 errors/71 existing warnings.
- Sanity ONCE, 10 launches/path/arm, private software-rendered Sway/D-Bus, fresh XDG/processes, warm OS cache: preview median main/head 806.17/809.12 ms; Settings 854.65/843.70 ms. RSS at T+10 s KiB main/head: preview QS 280072/280332, backend 25944/25956; Settings QS 231112/231100, backend 25888/25936. No +100 ms/+10% flag; no profiling/CIs/raw logs committed.
- Extension proven: ActionSpec('wallpaperScan', {'shell','settings'}, scan, demo, execution='worker', complete=complete, presentation='Wallpaper library refreshed'); only installs state on completion. Explicit binding retires with descriptor backend ownership/fallback parity; direct perform/invoke_live facade at zero direct callers plus owner approval; scheduler/emitter remain shared infrastructure.
- Behavior differences: none on exercised paths. 30/89 IDs registered (29 sync + this worker); perform 233→231, perform_demo 139→136, finish_features 34→35 lines. Other legacy handler bodies are byte-identical (53 live/40 demo/9 completion); start_feature, snapshot/feature_snapshot and main lifecycle ASTs unchanged. No queue/timer/executor, polling/cache/power, public JSON/CLI or persisted-format changes.
- Assessment: the same extension fits 9 more IDs without a new registry phase: wallpaperStatus, wallpaperEnsure, imageAnnotate, recordStop, wifiScan/wifiConnect/wifiSaved/wifiDisconnect/wifiForget. Recommend wallpaperStatus/Ensure next only with owner authorization and their own characterization; none converted here.
- Remaining 19 need more: fileSearch (replacement/cancellation); palettePreview (preflight/options snapshot); captureExport/captureAnnotate/captureOcr (tokens/leases); recordStart/lock (preflight); wallpaper/wallpaperNext/wallpaperResetOutput, gowallThemes/gowallGenerate/gowallSave/gowallApply, batterySaver (group admission/guards); chargeMode and weatherSearch/weatherDetect/weatherRefresh (separate executor/controller contracts). Conditional suspend/internal wallpaperCycle are outside the 28-ID inventory.
- Laptop checklist (needs real-session check):
  1. Open Wallpaper Settings from Gear/CLI/search; confirm the current library and controls render.
  2. Rescan a real folder; confirm Scanning → sorted image list with the expected folder and no stuck pending.
  3. Try a missing folder, then rescan a valid one and restart Settings; confirm the error clears, no stuck pending and no settings/history loss.

## Development skills and async follow-up plan — 2026-10-23

- Branch chore/modularity-skill, base main 16de00e (M7b merged); docs/skills only, no new async action authorized or converted.
- Added repo-local Modularity + Ponytail guidance; pinned vladikk/modularity bcdca9a595764b9aa88d5d8d6020f52e7f5f1f52 with provenance and CC BY-NC-SA 4.0 documentation license. Seven upstream files are byte-identical; runtime licensing unchanged.
- Local adapter overrides upstream approval/report ceremony; use cohesive boundaries, narrow shared contracts and the smallest complete change. No plugin installer or runtime dependency/service added.
- Aggregate memory target: <=400 MB steady / <=500 MB ordinary active use, including Settings/backend/workers; prefer PSS and label RSS shared-memory limits and temporary-job peaks. No new profiling or memory-saving claim.
- ASYNC_ACTIONS.md records all 28 remaining async IDs and proposed batches. Correction to M7b: imageAnnotate captures the editor before enqueue, so eight (not nine) fit the worker hook directly; twenty need additional contracts. Wallpaper status/ensure are the recommended next pair, not implemented.
- Verification: G0 528 passed / 0 failed / 141 skipped; qmllint 148 files, 0 errors / 71 existing warnings; integrity/local links, line caps and diff checks passed. Existing assertions/fixtures unchanged.
- G0 skips remain 129 opt-in session/UI, 5 BlueZ, 5 MPRIS, 1 Matugen and 1 detached fake-niri. No skipped case is called passed.
- GUI gates and runtime launch/RSS sanity not run: docs/skills-only scope, zero runtime/config/test changes; this limited check policy is recorded explicitly in STATE/AGENTS. No raw gate logs committed.
- Adapters/retirement: existing runtime adapters unchanged; the local skill adapter remains while LME uses the upstream references and owner-specific workflow. STATE now records M7b merged.
- Behavior differences: none; no measured whole-shell memory result or laptop/hardware guarantee. No merge/main push performed.

## M7c — Wallpaper daemon worker pair — 2026-10-23

- Branch refactor/m7c-wallpaper-daemon, base main 7d56552; tests 483ba0d, extraction 27d05a7. Final full gates ran on runtime head 27d05a7; later changes are documentation only. No reverts or additional action conversions.
- Registered wallpaperStatus/wallpaperEnsure (32/89 IDs: 29 sync + 3 workers). Existing wallpaper_actions module/explicit composition list, narrow available/run/ready/install callbacks; no registry extension or new executor/queue/timer/process.
- Removed both live/demo legacy branches, Settings legacy admission IDs and status completion branch; scheduler, result/sequence/pending/snapshot and daemon lifecycle remain authoritative in the host/controller.
- Preserve status RuntimeError as a successful unavailable-daemon report with its full error field; other caught errors leave old state intact and truncate result text as before. Ensure only waits for existing readiness and installs no completion state. Demo is command/job/write-free.
- Characterization on unmodified production: new cases 7/0/1 N/A; focused suites 97/0/2; G0 535/0/142. Initial uncommitted fixture prototype used the wrong ManualExecutor.complete API; corrected before baseline, without production changes.
- After extraction focused suites 98/0/1; the worker ownership N/A now executes. Final gates pass/fail/skip: G0 536/0/141; G1 3/0/0; G2 4/0/0; G3 53/0/0; G4 34/0/0; G6 polling 1/0/0. qmllint 148 files, 0 errors/71 existing warnings.
- G0 skips unchanged: 129 opt-in session/UI, 5 BlueZ, 5 MPRIS, 1 Matugen, 1 detached fake-niri. Focused skip is the same detached display opt-in. No skipped case is called passed; laptop/real daemon checks remain below.
- Owner-approved test data diff: `('wallpaperStatus', 'wallpaperUnknown')` → `('wallpaperNext', 'wallpaperUnknown')` in action_registry_workers.py. All existing assertion ASTs/timeouts and frozen fixtures unchanged; no QML change.
- perform 231→221, perform_demo 136→135, finish_features 35→34 lines; backend nonblank ceiling ratcheted 1849→1841. Dependency/cycle/size checks pass; wallpaper.py and backend_actions.py are unchanged.
- Sanity ONCE: 10 fresh-process/fresh-XDG launches per path/arm, private software-rendered Sway/D-Bus, warm OS cache, mapped-window endpoint. Preview median main/head 795.22/799.50 ms; Settings 834.50/825.55 ms. No profiling/CIs/raw evidence committed.
- RSS T+10 s KiB main/head: preview QS 279880/281492, backend 25960/25968; Settings QS 230876/231000, backend 25952/25896. Largest increase 0.576%; no Settings +100 ms/process RSS +10% flag.
- Existing T+10 s sample also sums PSS of each launch's two owned processes: preview 287785/289405 KiB main/head; Settings 238817/238885 KiB. These separate private instances do not prove total live-shell + open Settings/workers memory or hardware rendering performance.
- Adapters: explicit provider bindings retire with descriptor backend ownership/withdrawal/fault parity; direct perform/perform_demo facades require zero direct callers plus owner-approved retirement. WallpaperScanCapabilities/provide remain compatible; shared scheduler/emitter stay.
- Behavior differences: none on exercised paths. No public IPC/CLI/data/schema, cadence/cache/power or visual change. Remaining async: six simple candidates (Wi-Fi five + recordStop), twenty with extra contracts; further conversion needs authorization.
- Laptop checklist (needs real-session check):
  1. Open Wallpaper Settings; Check daemon reports the existing awww state/query and clears pending.
  2. Start if needed with awww stopped/running; confirm readiness or the existing useful error, then retry.
  3. Check daemon from the shell and standalone Settings; preview/demo must start no daemon and leave saved settings/wallpapers unchanged.

## M7d — Wi-Fi worker provider — 2026-10-23

- Branch refactor/m7d-wifi-actions, base main 130600b; characterization 97ef647; extraction ef4434e reverted e46d9e6; fixture-only repair 18d7f86; identical extraction reapplied as 2afc0b1. Later changes are documentation only.
- Registered wifiScan/wifiConnect/wifiSaved/wifiDisconnect/wifiForget: 37/89 IDs (29 sync + 8 workers). Discovery remains the M6 explicit composition list; network/run/demo_network callbacks only, never DesktopBackend. No registry extension/executor/queue/timer/process added.
- Moved both legacy dispatch branches and command logic to wifi_actions.py; wifi_action remains a synchronous compatibility facade. Shell-only admission still precedes demo/live; validation/current-adapter lookup still occurs inside the existing worker, not at enqueue.
- Host keeps network parsing, sampling/subscription/caches, completion/result/sequence/ack/pending and snapshot projection; generic completion hook installs no state. Commands/argv/timeouts/messages, stdin-only password handling and demo no-op/state/no-I/O behavior remain identical.
- Characterization on unmodified production: nine new cases pass, one registry N/A; focused 102/0/2; G0 545/0/142. After extraction/retry focused 103/0/1 (only detached fake-niri opt-in skipped); ownership N/A now executes.
- Initial full G0 was 545/1/141: LiquidThemeCase.test_liquid_pauses_only_global_blur_and_preserves_the_saved_preference printed two identical all-true results. Its repeating fixture timer did not stop after readiness; finish/Qt.quit does not prevent another emission. This failure is not counted as passed.
- Classification: test-fixture race, unrelated to Wi-Fi. Main case passed 5/5 individually; a timer-driven double-finish probe on main reproduced the exact len=2 assertion without importing product features. Reverted extraction before repair; stopped only that fixture timer after readiness; assertions/timeouts/size ceiling unchanged. Fixed fixture passed 5/5 on baseline before re-extraction.
- Existing assertion ASTs and frozen fixtures unchanged; no product QML change. The moved command body is AST-identical after capability binding; network/handle/start_feature/finish_features/snapshot/main lifecycle remain unchanged.
- Final full gates on runtime head 2afc0b1 (pass/fail/skip): G0 546/0/141; G1 3/0/0; G2 4/0/0; G3 53/0/0; G4 34/0/0; G6 polling 1/0/0. qmllint 148 files, 0 errors/71 existing warnings. Temporary execution transport disconnect preserved files/processes; completed gate artifacts and exit status were checked after reconnect.
- G0 skips unchanged: 129 opt-in session/UI, 5 BlueZ, 5 MPRIS, 1 Matugen, 1 detached fake-niri. No skipped case or the initial failing run is reported as passed. No raw gate logs committed.
- Sanity ONCE: 10 fresh-process/fresh-XDG launches per path/arm, private software-rendered Sway/D-Bus, warm OS cache, mapped-window endpoint. Preview median main/head 788.09/777.97 ms; Settings 798.79/820.28 ms; no profiling/CIs/raw samples committed.
- RSS T+10 s KiB main/head: preview QS 279616/280116, backend 25968/25832; Settings QS 231552/231280, backend 25924/25800. Largest increase 0.179%; Settings +21.49 ms; no +100 ms/+10% flag.
- PSS of each separate launch's two owned processes, KiB main/head: preview 287527/287893; Settings 239465/239067. This existing sanity sample does not establish total live-shell + open Settings/workers memory or real hardware performance.
- perform 221→219, perform_demo 135→131, wifi_action 32→2 lines; backend nonblank ceiling 1841→1809. Added Wi-Fi source ownership, no new dependency exceptions; all new source files <250 nonblank lines.
- Adapters: explicit provider binding retires with descriptor ownership/withdrawal/fault parity; wifi_action and direct perform/perform_demo facades require zero callers plus owner-approved retirement. Host network reader remains authoritative; this milestone does not redesign its lifecycle.
- Behavior differences: none on exercised user paths; only the test fixture stops repeating after readiness. No public API/IPC/CLI/settings format, visuals, polling/cache/power-policy changes. Remaining async: recordStop plus twenty needing extra contracts; further conversion needs authorization.
- Laptop checklist (needs real-session check):
  1. Open Wi-Fi from the bar/Control Center; rescan, connect with a password, disconnect, reconnect a saved network, then forget a disposable saved network.
  2. Try an incorrect password and a stale/disconnected adapter; confirm useful errors, no secret in notifications/logs and no stuck pending; close/reopen the panel.
  3. Switch/reconnect adapters, then restart the shell; confirm summary/read-back and saved networks. Preview/demo must make no network change; standalone Settings still denies these actions.

## Wi-Fi authentication feedback and ported-feature review — 2026-10-23

- Branch fix/wifi-auth-feedback, base merged M7d main a963481; tests 4ce404c/2b9aade, backend 9f82891, UI 4041470. Final documentation is a separate commit; no further action migration or main merge.
- Owner authorized feature fixes/QoLs on 2026-10-23; STATE/AGENTS/Modularity now distinguish these from behavior-preserving refactors. Public JSON/IPC/settings/schema, registry contexts/ack/sequence/pending, worker ownership and polling/cache/power policies stay unchanged.
- Characterization: the old runner's ignored repeated prompt is reproduced with a fake process; baseline initial contract run 1 pass/6 N/A, expanded run 1 pass/8 N/A. Two new native regressions fail as expected against unmodified main UI (closed error dialog; stale-adapter submit). A late-activation cleanup regression also failed before its guard was completed.
- Implementation: optional cumulative-output observer reuses the runner's existing loop/teardown. Domain-owned nmcli --pretty parsing rejects repeated/empty password prompts, caps authentication at 15 s and preserves 45 s nmcli/50 s runner budget for IP configuration. Bounded state queries cover missing progress/late ActiveConnection paths; cleanup skips changed paths, DHCP/success and unavailable state.
- Known fresh WPA/WPA2 PSKs validate 8–63 bytes or 64 hex digits; SAE/WEP/unknown/saved-profile validation remains with NM. Passwords remain literal stdin-only memfd input with existing redaction, never command argv/disk/log fields.
- Dialog keeps selection on failure, displays an inline retry error, immediately clears submitted secrets, closes on success, disables duplicate/stale-adapter submission and handles backend loss/hidden panels. Closing a pending dialog lets the existing attempt continue; no new cancellation API is implied.
- Only approved existing expectations changed: two --pretty/observe expected-call cases and one password-boundary kwargs case in test_wifi_actions (plus ANY import). All other existing assertion ASTs and frozen fixtures are unchanged. New tests may be N/A on baseline, never counted as passed.
- Focused final: 106 pass/0 fail/1 skip (detached fake-niri opt-in). Authentication cases 10/0/0; native Wi-Fi 2/0/0, copied checkouts/fake backend/private Sway/D-Bus, including error/retry, saved profile, fast result, backend loss, changed adapter, close/reopen and secret clearing. No physical radio exercised.
- Affected prototype gates: G0 555/0/143 and G1 3/0/0; final full set ONCE on runtime head 4041470: G0 556/0/143, G1 3/0/0, G2 4/0/0, G3 53/0/0, G4 34/0/0, G6 polling 1/0/0. qmllint 148 files, 0 errors/71 existing warnings. Ratchet/dependency checks pass; no new exceptions or source moves.
- Compared with merged M7d G0 546/0/141, +10 authentication units execute and +2 native Wi-Fi opt-ins skip by default (both executed separately). G0 skips: 131 session/UI opt-ins, 5 BlueZ, 5 MPRIS, 1 Matugen, 1 detached fake-niri; no skipped case is called passed. No raw logs committed.
- Sanity ONCE: 10 fresh-process/fresh-XDG launches per path/arm, private software-rendered Sway/D-Bus, warm OS cache, mapped-window endpoint. Preview median main/head 872.59/860.86 ms; Settings 936.36/935.73 ms (−0.63 ms); no +100 ms flag. No CIs/profiling/raw samples committed.
- T+10 s RSS KiB main/head: preview QS 279324/278836, backend 25852/25856; Settings QS 230468/231020, backend 25812/25816. Largest increase 0.240%, no +10% flag. Memory collection alone was repeated after the scratch helper missed thread-spawned backend children; startup medians were not repeated.
- PSS for each separate launch’s QS/backend pair, KiB main/head: preview 287086/286602; Settings 238242/237401. These are not combined live shell + open Settings/workers totals and do not establish the 400–500 MB whole-shell target or hardware GPU performance.
- Adapters unchanged: wifi_action/direct dispatch facades retire only at zero callers plus owner approval; explicit providers retire with descriptor ownership/withdrawal/fault parity; shared scheduler/emitter and public runner facades remain. The optional observer defaults off; it is shared infrastructure, not a second domain scheduler.
- Review: PORTED_FEATURES_REVIEW.md records five findings and fixes, including mocked reproductions of sync Bluetooth blocking, notification memory-before-write, and export failure/retry. Next prioritize those, then adapter-scoped Wi-Fi admission; only afterward plan recordStop. No other reported finding is silently fixed here; no RAM saving is claimed.
- Laptop checklist (needs real-session check):
  1. Rescan; try a wrong then correct password in the same dialog; verify useful early feedback, no stuck pending, and successful saved-network reconnect.
  2. Close while connecting; reopen; test adapter removal/radio off and a slower DHCP network. Confirm no unexpected disconnect of an already successful or different connection.
  3. Restart the shell; confirm normal Wi-Fi summary/controls and that preview/demo makes no network change; inspect notifications/logs for accidental secret exposure.

## Device-action reliability QoLs — 2026-10-23

- Branch fix/device-action-reliability, base merged Wi-Fi feedback main ace2744. Runtime commits ec09774 (Bluetooth), d7bfd6f (persistence), 3e167ad (Wi-Fi); separate characterization/regression commits and final docs. No new action ID or registry extension: 37/89 registered, 28 sync + 9 workers.
- Unmodified production: 90 existing relevant tests pass; initial new suite 5 pass/6 expected regression failures/3 worker N/A. The additional export portability tests also expose failure/retry behavior before implementation. These expected failures/N/A are not counted as passing gates.
- Test fixture 22372ab omitted a Bluetooth batteries field and made its command mock reject snapshot readbacks. Reverted as 80bd822; corrected characterization ce3ab92 reran on unchanged production before implementation. Export follow-up coverage c4202cb; no product fix-forward commit.
- Owner approved DEVICE_QOL_TEST_REVIEW.md: existing Bluetooth tests observe final worker results; the old sync golden normalizes only Bluetooth result sequence, while new tests assert real ack/completion sequences. Wi-Fi concurrency/shutdown tests expect Scan + one mutation. No timeout increases or frozen JSON changes. Extracted the unchanged BlueZ test fixture to keep the existing file under its cap.
- Bluetooth Connect/Disconnect uses the existing worker spec/pool, not the coordinator. Context/demo, command argv/15 s command limit, errors and snapshot fields stay; live validation/errors now follow the initial pending ack. Completion invalidates Bluetooth read-back on success/error, including caches refilled midflight. Power toggle/pairing retain their paths.
- Notification history now installs in backend memory only after atomic persistence succeeds. Failed replace/fsync preserves old memory/file and permits retry; QML history/debounce and Preferences lock/reload/merge/token/fsync/replace/backup remain unchanged.
- Export stages a private file, flushes/fsyncs, and publishes without overwrite. Failed writes clean the stage; EEXIST text/filename, JSON bytes and 0600 remain. No-hardlink filesystems retain exclusive direct-write fallback with owned-inode cleanup; fallback preserves the old partial-visibility window rather than claiming atomic publication.
- Wi-Fi rejects competing connect/saved/disconnect/forget/radio changes against the existing job table before network I/O/enqueue. The current selected-adapter controller is conservatively serialized, including global profile/radio writes and direct wifi_action; Scan stays independent. Finished-but-unpublished jobs keep ownership. No second job table/executor/queue/timer or sampling/TTL/power-policy change.
- Relevant units after each change: Bluetooth 83/0/0; persistence 76/0/3 (personalization UI opt-ins); Wi-Fi/backend/polling 97/0/1 (detached fake-niri opt-in). All 16 new cases execute successfully in final discovery.
- Full set ONCE on final runtime head 3e167ad: G0 572/0/143, G1 3/0/0, G2 4/0/0, G3 52/1/0, G4 32/2/0, G6 polling 1/0/0. Unchanged-head fresh-session recheck: G3 53/0/0, G4 34/0/0; initial failures remain recorded. qmllint 148 files, 0 errors/71 existing warnings.
- G0 skips unchanged from main: 131 session/UI opt-ins, 5 BlueZ, 5 MPRIS, 1 Matugen, 1 detached fake-niri. +16 executed tests, no new skips; no skipped/failed case is called passed and no raw logs/evidence are committed.
- Initial native flakes were not reported green: UpgradeInterfaceCase.test_settings_launcher_wifi_notifications_and_responsive_cards timed out in recordingFormat IPC/termination; G4's live screenshot-toast and independent-editor checks timed out. On unchanged main the same UI test missed virtual typing (empty niriConfigPath submitted), while both capture checks passed. QML, handle/perform_demo/demo_snapshot are unchanged; this supports a private-session fixture/input/IPC flake, with the precise stall cause unverified. No assertion/timeout workaround or product change was applied for it.
- Sanity ONCE: 10 fresh-process/fresh-XDG launches per path/arm, private software-rendered Sway/D-Bus, warm OS cache, mapped-window endpoint. Preview median main/head 1766.92/1732.21 ms; Settings 1917.29/2005.43 ms (+88.14 ms), below the +100 ms stop flag. No startup optimization/profiling/CIs/raw samples.
- T+10 s RSS KiB main/head: preview QS 279060/279376, backend 25852/25832; Settings QS 231340/230960, backend 25828/25808. Largest increase 0.113%, below +10%. Thread-aware process discovery includes each owned backend.
- PSS of each separate QS/backend pair, KiB main/head: preview 286818/287112; Settings 239126/238726. These are not combined live-shell + open Settings/worker totals and do not establish the 400–500 MB whole-shell target or physical GPU/device behavior.
- Adapters: AudioCapabilities keeps its five-argument constructor via an optional invalidation callback; public CLI/IPC/import/data/schema facades remain. Explicit providers and wifi_action retain their existing retirement conditions (descriptor ownership/withdrawal parity; zero direct callers + owner approval). Host owns job/result/sequence/completion lifecycle. The sync-golden sequence adapter retires only with an owner-approved replacement of that historical golden.
- Dependency/size checks pass, no new exception/cycle/file moves; backend cap 1809→1806, polling test cap 320→313. Preference ownership remains 66 descriptor/81 legacy. No appearance change, new persistent service or claimed RAM saving.
- Updated PORTED_FEATURES_REVIEW.md marks its first four findings addressed; Launchpad log limits remain a separate follow-up. No further action migration started.
- Laptop checklist (needs real-session check):
  1. Connect/disconnect a paired Bluetooth device; adjust volume/open another panel while waiting; try an unavailable device and retry.
  2. Connect Wi-Fi or a saved profile; conflicting radio/profile operations must reject without stealing the active job. Scan, retry after failure and close/reopen must work.
  3. Export to a new path, then the same path; verify no overwrite. Test a disposable unwritable destination and retry after restoring access; include removable storage if used.
  4. Send a notification and restart the shell; confirm history restores. Preview/demo must make no real device changes; check normal Settings/import still works.

## Ported-feature optimization plan — 2026-10-23

- Branch docs/ported-feature-optimization-plan, base merged main 92c74d6 (PR21 included). Documentation only; no runtime/test/assertion/fixture changes or further migration.
- NEXT_OPTIMIZATION_PLAN.md reviews the 37 registered actions, Clipboard transport, Notifications persistence and Desktop/media seams; records source confidence, proposed owners, tests, risks and a small implementation sequence.
- Bounded scratch reproduction: a real Clipboard worker receives copy + search in one pipe write but publishes only search sequence 2; UI copyPending requires the missing copy outcome. No real clipboard capture/session used.
- Actual fake-device backend/ManualExecutor trace plus the QML reducer demonstrates duplicate rejection clearing UI pending while the original Bluetooth job still exists. Ordinary buttons already guard duplicates; no normal mouse-only reproduction claimed.
- Finite fake producers confirm Launchpad logs retain 5,242,880 bytes and CommandRunner retains 8,388,608 characters without an output bound. No disk exhaustion, RAM leak or performance saving claimed. Notification save-error recovery is source-verified, not native-UI verified.
- References pin inspected DMS, Noctalia, end4-pC, Caelestia and Serpantinum commits; compare adoption costs/limitations with Python subprocess, Qt Quick, notification protocol and Balanced Coupling theory. No third-party runtime code copied.
- Proposed order: Clipboard result delivery + Notification recovery; then approved pending-ownership contract; bounded command capture/conditional detached logs; only afterward consider recordStop migration. No new milestone authorized.
- Public snapshot ownership metadata and detached log retention/process cost require review before implementation. Do not add a broad duplicate-action guard, kill detached jobs, silently truncate successful JSON or infer GPU gains from another shell.
- G0 ONCE in disposable XDG/private Sway/D-Bus: 572 pass / 0 fail / 143 skip (715 total), unchanged from merged main; 105.649 s. qmllint 148 files, 0 errors / 71 existing warnings.
- Skips unchanged: 131 opt-in session/UI, 5 BlueZ, 5 MPRIS, 1 Matugen, 1 detached fake-niri. They are not reported passed; GUI gates/sanity are intentionally not run for this docs-only branch. No raw logs/evidence committed.
- STATE records PR21 as merged and links the next plan; the earlier review links forward. Adapters and their retirement conditions are unchanged; 66 descriptor / 81 legacy schema keys remain.
- Behavior differences: none, documentation only. D1 closed; A6 untouched; no startup profiling, cache/polling/power changes or new dependency exceptions.
- Real-session device/GPU checks and aggregate shell + Settings/worker memory remain unverified. The plan retains <=400 MB steady / <=500 MB ordinary active targets without deriving a combined total from separate PID-pair samples.

## Content result recovery — F1/F2 — 2026-10-23

- Branch fix/content-result-recovery, based on the owner's plan 50194c1 over merged main 92c74d6. First planned review boundary only; F3–F5 and recordStop remain subsequent branches.
- Commits: a14e571 tests / 59da4a2 Clipboard; 6b02acd notification fixture reverted as 652b2a6, corrected as 9c42ea5; 68aa6cd Notification recovery; 9b5d333 worker-restart regression; final documentation separately.
- Baseline: 12 existing Clipboard units passed; new burst tests had 2 passing / 2 failing cases (5 failure records including subtests). Copied-checkout burst UI and restart probes failed on unchanged main. Exploratory baseline G0 was red with those new regressions (5 failure records / 144 skips), not a passing gate.
- Three Notification recovery tests failed before its implementation. The initial post-fix fixture had 2 pass / 1 fail: opening the center also marks history read and could leave an earlier save in flight. Reverted the test commit, waited for center initialization/save before injecting the fault, re-characterized, then reapplied the same runtime patch. Assertion ASTs/timeouts unchanged.
- Clipboard publishes each command result even when requests share a read; idle revision/config checks retain .25/1 s intervals and unchanged-history serialization suppression. JSON fields, sequences, bounds, capture ownership and worker policies stay. No snapshot queue retained.
- Clipboard waits for all outstanding searches before emitting the latest search outcome/Enter activation. Worker exit clears pending counters and old result identity so reused sequence 1 is accepted after restart. Closed/reopened panels and image annotation retain their existing routes.
- Notifications owns only revision counters and a save-error string: one save in flight, latest dirty history coalesced through the existing 500 ms debounce. Success clears only the submitted revision; errors retain dirty state, show Retry in the center, and retry on a new change/backend reconnect. No recursive error notification or periodic retry loop.
- Behavior differences are the intended fixes above. Disk format, schema, Settings lock/merge/backup/fsync/atomic replace, permissions, transient/DND/mute/expiry policy and public IPC/CLI stay. Full shell exit before a successful retry can still lose unsaved in-memory history; user docs explain this limit.
- Affected F1 gates: G0 576/0/144, G1 3/0/0; focused final units 25/0/0. Final targeted native set 8/0/0: five new recovery cases plus existing live history/mute/DND/reload, withdrawal and appearance cases; all disposable copied checkouts/private Sway/D-Bus.
- Full set ONCE on final runtime/test head 9b5d333 (pass/fail/skip): G0 576/0/148; G1 3/0/0; G2 4/0/0; G3 53/0/0; G4 34/0/0; G6 polling 1/0/0. qmllint 148 files, 0 errors / 71 existing warnings. No failing or skipped gate called passed.
- G0 skips: 136 opt-in session/UI, 5 BlueZ, 5 MPRIS, 1 Matugen, 1 detached fake-niri. Versus recorded main, +4 executed units and +5 UI opt-ins (2 Clipboard, 3 Notification); all five new UI cases executed separately above. No existing assertions or frozen fixtures changed.
- One completed sanity comparison: ten fresh-process/fresh-XDG preview and Settings launches per main/head, private software-rendered Sway/D-Bus, warm OS cache, mapped-window endpoint. Preview medians 758.99/754.48 ms; Settings 889.68/844.27 ms (−45.41 ms). No startup optimization/CIs/raw samples committed.
- The first sanity attempt aborted before any valid comparison: descendant-only enumeration found no backend for its memory sample. The completed run identifies owned backends by exact disposable XDG_CONFIG_HOME and samples at T+10 s; it is not an above-threshold product result being retried.
- RSS KiB main/head: preview QS 279324/281356, backend 25892/25900; Settings QS 230848/231128, backend 25856/25860. Largest increase 0.727%; no +100 ms/+10% stop flag. Separate pair PSS KiB: preview 287117/289149, Settings 238655/238939; not a combined live-shell/Settings/worker total or hardware GPU evidence.
- Adapters/retirement conditions unchanged: Clipboard/content import facades, catalog bootstrap, public dispatch and schema facades remain. NotificationSave still uses the same backend/storage path; no new process, executor, dependency exception or file move. Registered actions remain 37/89; schema 66 descriptor/81 legacy.
- STATE/plan and Clipboard/Notification docs updated. No further action migration, A6 polling/cache/power changes or main merge. Hardware/device/rendering and aggregate real-session memory: needs real-session check.
- Laptop checklist:
  1. Super+V: type rapidly, press Enter, reopen, copy text/image and check image-click annotation; verify no stuck Copy/Search state.
  2. Send notifications, use DND/mute, open history and restart the shell; confirm history and settings restore.
  3. If a history storage error occurs, fix storage access and use Retry before quitting; confirm the message clears and history survives restart.

## F3 pending ownership plan — 2026-10-23

- Branch docs/f3-pending-ownership-plan, based on merged main f28be3d (F1/F2, PR22). Documentation only; no runtime/test/assertion/fixture changes.
- F3_PENDING_OWNERSHIP_PLAN.md specifies the proposed clientSerial request tag and actionPending wire metadata; existing lastResult/messages/sequences and direct backend snapshot facades stay. Owner approval of the additive wire contract precedes implementation.
- Ownership comes from existing feature_jobs/charge_job after snapshot completion handling; UI combines it with latest unacknowledged sends. Covers duplicate rejection, late snapshots, synchronous bursts, fileSearch replacement, reentrancy and reconnect without a second scheduler/job table.
- Plan preserves legacy-peer fallback, domain controllers, F1/F2 recovery, public Boolean pendingActions and emit(backend). Malformed metadata after negotiation conservatively retains ownership until a valid frame/reconnect; persistent peer faults can leave busy visible. Adapter retirement requires owner-approved removal of old peers/fixtures.
- G0 ONCE, disposable XDG/private Sway/D-Bus: 576 pass / 0 fail / 148 skip (724 total), 130.781 s; qmllint 148 files, 0 errors / 71 existing warnings. Counts unchanged from F1/F2; skips are 136 opt-in session/UI, 5 BlueZ, 5 MPRIS, 1 Matugen, 1 detached fake-niri.
- Docs-only scope: no GUI gates or launch/RSS sanity, no raw logs committed. Runtime/device/memory claims are unverified; the plan names the later native gates, normal sanity and real-session checklist.
- STATE and NEXT_OPTIMIZATION_PLAN link the review boundary. No behavior change, F4/F5, recordStop migration, D1 work, A6 change, source-ceiling increase or dependency exception.

## F3 action pending ownership — 2026-10-23

- Branch fix/action-pending-ownership, base merged main bc5768c (PR22/24); owner approved clientSerial/actionPending. F3 only plus requested roadmap, no further action migration.
- Commits: d47ec4f initial tests, reverted d1705f9; b24cc60 corrected tests; 94a1d97 legacy Bluetooth fixture data; f516ed4 implementation; final docs separately. No original assertions/frozen fixtures changed; one new batch-test expected was corrected with owner approval (calculate is denied in Settings).
- Unmodified-production characterization: 34 pass / 0 fail / 8 N/A (new wire/reducer cases unavailable). Native baseline: legacy case passes, two tests reproduce three failure records (duplicate, delayed frame, reentrancy), restart wire case N/A. Early pre-commit fake-device/ack fixture setup errors were corrected before the test commit.
- Initial post-change checks exposed two test-fixture defects: Settings calculate expected success, and Qt.quit before the engine connected its quit receiver. Reverted the test commit, corrected expected/fixture scheduling without timeout changes, re-characterized, then restored the implementation draft.
- G0 initially 585/1/152: existing Bluetooth status fixture manually set busy without corresponding ownership. Added only simulated ownership frame data; assertions AST unchanged and the fixture passes on unmodified main and F3. No product behavior was changed to accommodate it; G1 was 3/0/0.
- Backend: optional safe-integer clientSerial advances an acknowledgement watermark even for rejected attempts. emit(backend) appends actionPending from existing feature_jobs/charge_job AFTER snapshot completion. Small stdlib transport helper; no second scheduler/table/executor. lastResult/messages/sequences and direct snapshot/dispatch facades unchanged.
- UI: pendingActions is the Boolean union of existing owners and latest unacknowledged sends. Publish ownership before snapshot/readiness/result callbacks; write a new request before notifying pending consumers. Duplicate errors, stale frames and reentrant sends cannot steal another owner's busy flag; restart clears transport state without mutation replay.
- Legacy peers keep result-based fallback. After negotiation, malformed/missing/regressing ownership preserves the last valid state with a warning until recovery/reconnect. A persistently broken peer may retain busy; no guessed timeout or replay. Weather/capture/detached-job controllers keep their own lifecycle.
- Focused checks: 81/0/0; copied-checkout native F3 + F1/F2 recovery: 9/0/0. Final full set ONCE on runtime/test head f516ed4 (pass/fail/skip): G0 586/0/152; G1 3/0/0; G2 4/0/0; G3 53/0/0; G4 34/0/0; G6 polling 1/0/0. qmllint 148 files, 0 errors / 71 existing warnings.
- G0 versus recorded main: +10 executed units, +4 native opt-ins skipped by default. Skips: 140 session/UI opt-ins, 5 BlueZ, 5 MPRIS, 1 Matugen, 1 detached fake-niri. Four new native cases ran separately above. Temporary execution transport disconnected/recovered during full gates; the same live session completed, no restart or substituted gate result.
- Sanity ONCE: 10 fresh-process/fresh-XDG launches per path/arm, private software-rendered Sway/D-Bus, warm OS cache, mapped-window endpoint. Preview median main/head 847.15/824.29 ms; Settings 907.20/873.49 ms. No +100 ms stop flag; no profiling/CIs/raw samples committed.
- T+10 s RSS KiB main/head: preview QS 279880/280880, backend 25876/25868; Settings QS 231092/231152, backend 25832/25820. Largest increase 0.357%, below +10%. Owned backend identified by exact disposable XDG_CONFIG_HOME.
- Separate pair PSS KiB main/head: preview 287665/288651; Settings 238869/238917. These do not establish combined main shell + Settings/workers memory or hardware GPU/device behavior; needs real-session check. No RAM saving claimed.
- Adapter retirement: old-peer result-based reducer only at zero legacy consumers/fixtures plus owner approval. pendingActions and emit/handle/snapshot stay public facades; prior registry/schema/import adapter conditions remain. Backend remains 1806 nonblank lines, ShellState 246; no new dependency exception/cycle or file moves.
- Intended behavior difference: busy remains accurate until acknowledged/complete or backend exit. Preferences AST, start_feature/finish_features/finish_charge and live/demo routing AST unchanged; settings/history formats, worker ownership, error text, polling/cache/power/visual policy unchanged. Counts remain 37/89 actions and 66 descriptor/81 legacy preference keys.
- ROADMAP.md describes coverage and release criteria: F3 review → proposed F5 output bounds → conditional F4 detached logs → separately authorized lifecycle migrations; core legacy pages and optional M8 stay deferred. README/STATE/architecture/plan updated; no future boundary started.
- Laptop checklist (needs real-session check):
  1. Connect/retry Bluetooth while adjusting volume; close/reopen Devices and confirm busy lasts until completion/error.
  2. Try Wi-Fi failure then retry, including close/reopen; other controls must stay responsive and pending must clear correctly.
  3. Type file searches rapidly; replacing a search must finish with the latest query and no stuck Searching state.
  4. If supported, apply/cancel a charge request; toggle battery saver off again and check restored settings/display mode.
  5. Restart shell/Settings; change a setting and check Clipboard copy/search plus Notification save/Retry recovery.

## Resource bounds and async contracts — 2026-10-24

- Branch fix/resource-bounds-and-async-contracts, main 03e7006; plan committed first as 22047c2. F5/F4 plus the owner's 21-action lifecycle batch; no later boundary, A6 or D1 work.
- Tests/implementation: F5 7f0fa11/8d24297; F4 09b595a/02b2916, signal regressions fe68c97/3e8430e and 0ed8127/9984a4c; async golden 6083964, recordStop 17a3253, preflight 2c6e43b, gowall/saver 7bce3fb, search 4eed0c0, capture 8936169, controllers 1ff90c8, wallpaper 0c75505; final docs separate.
- Baseline new contracts (pass/fail/N/A): F5 combined 28/1/5 (overflow reproduces); F4 combined 32/1/7 (unbounded log reproduces); async 5/0/1, including 84 golden shell/Settings x live/demo subcases. Registry prepare is N/A before its addition; golden JSON unchanged afterward.
- Reverted failed inherited-writer fixture 325eea8 via d441c5e before 09b595a; preflight a7685ac via 297703c, then privacy fixture 4222fef and identical refactor 2c6e43b; wallpaper wiring 97c1387 via 650b4e1 before 0c75505. No failures presented as passes.
- Existing assertion ASTs/timeouts and frozen fixtures unchanged. Owner-approved fe55161 changes only legacy test input wallpaperNext -> mirrorRefresh; fixture-only mocks preserve the original direct-spawn/privacy boundary. New frozen async-domains.json added.
- F5: combined output 8 MiB default, niri/busctl/pw-dump 16 MiB, nmcli 2 MiB; bounded draining, explicit overflow error even at exit 0, no successful truncated JSON. Timeout/cancel/redaction/observer/UTF-8/memfd behavior retained; teardown no longer buffers output.
- F4 intended differences: each log <=8 MiB including marker; excess discarded without SIGPIPE, private 0600/no-symlink handling. One detached event-driven relay per job, none idle; inherited writers keep a job running. Sink error yields 74 only after a successful child, preserving existing nonzero/signal exits.
- Final relay-only cost: one RSS/PSS 7,748/5,186 KiB; eight 62,032/34,447 KiB, 5 FD each. Eight-job limit remains per controller; surviving jobs can add relays after restart. No global directory quota or deletion of old logs; RESOURCE_LIMITS.md explains limits.
- Async: 17 worker specs + 4 sync entry calls into existing Weather/charge controllers; 58/89 registered (32 sync entry calls/26 workers), 31 legacy. PreparedWork captures original preflight/options/Future tags; existing scheduler, completion emitter, charge/search/capture ownership and read-back stay.
- Final full gates on runtime/test HEAD 9984a4c (pass/fail/skip): G0 612/0/152; G1 3/0/0; G2 4/0/0; G3 53/0/0; G4 34/0/0; G6 polling 1/0/0. qmllint: 148 files, 0 errors/71 existing warnings. Command: run-gates.sh --env-file /workspace/.lme-dev/env.sh --pointer-dir /workspace/.lme-dev --gates G0,G1,G2,G3,G4,G6.
- Versus recorded merged-main G0 586/0/152: +26 executed tests (F5 7, F4 13, async 6); skips unchanged: 140 opt-in session/UI, 5 BlueZ, 5 MPRIS, 1 Matugen, 1 detached fake-niri. Native F1/F2/F3 recovery separately executed: 9/0/0 in disposable copied checkouts/private Sway/D-Bus.
- Earlier full green at 3e8430e was superseded after a direct SIGPIPE probe exposed inherited ignored signal state (99 instead of -SIGPIPE). Added failing regression, fixed exec defaults in 9984a4c, then reran the full set above because runtime changed; no stale final-head claim.
- Sanity ONCE: ten fresh-process/fresh-XDG launches per main/head path, warm OS cache, software-rendered private Sway/D-Bus, mapped-window endpoint. Preview medians 815.45/793.08 ms; Settings 832.15/827.86 ms. No +100 ms flag, no profiling/CIs/raw logs committed.
- T+10 s RSS KiB main/head: preview QS 281184/279648, backend 25876/25864; Settings QS 230640/231356, backend 25828/25824. Largest increase 0.31%; no +10% flag. Backend identity uses exact disposable XDG_CONFIG_HOME.
- Simultaneous default-Smoked VM PSS KiB main/head: steady main QS/backend/history worker (3 PIDs) 199479/199425; +Settings/backend (5 PIDs) 365589/365670; +8 relays, excluding payloads 401489/436009; including eight idle Python payloads 424964/458777 (head 21 PIDs). Branch decimal MB: 204.21 / 374.45 / 446.47 / 469.79.
- PSS counts all owned instances/workers/relays; private Sway/D-Bus/OS services excluded. Head summed RSS KiB: 210640/463784/611576 (last includes payloads), with shared pages double-counted. One virtual monitor, software OpenGL, weather auto/capture off; history worker active. No Liquid/laptop/GPU/heavy-command guarantee or RAM-saving claim.
- perform physical lines 216->123, perform_demo 131->93; desktop_backend nonblank ceiling ratchets 1806->1715. No new dependency exception/cycle/file move. Preferences AST and battery_saver/display_control/weather files unchanged; schema remains 66 descriptor/81 legacy.
- Adapters: explicit provider discovery retires only with equivalent descriptor ownership/withdrawal/fallback; PreparedWork/complete/presentation keep existing scheduler/emitter/Future tags. Charge/Weather retain controller lifecycle. Public import/dispatch/snapshot/schema facades retire at zero consumers plus owner approval; F3 legacy-peer pending fallback retains its prior condition.
- Behavior differences: intended F5/F4 resource policies above, including relay PID/lifetime/log-write status; ordinary action errors/results/sequences/snapshots preserved by golden cases. Settings/history formats, persistence/permissions, detached survival, polling/cache/power/visual policy unchanged. Roadmap and six-row RELEASE_CHECKLIST.md updated; release sign-off remains pending.
- Laptop checklist (needs real-session check):
  1. Open/reopen panels and Settings in Smoked/Liquid; verify Clipboard/image annotation and Notification history/Retry.
  2. Exercise Bluetooth and Wi-Fi failure/retry/reconnect while changing volume/brightness; check media/lyrics/widgets.
  3. Export/annotate/OCR and start/stop actual recording; close stale sessions and confirm pending clears/output survives errors.
  4. Launch argv/Bash/terminal jobs, cap a log, check exit/error/eight-job admission and survival after shell restart.
  5. Apply/confirm/revert displays, reconnect outputs, toggle battery saver off and check restored mode/theme/brightness/charge.
  6. Sum PSS for all LME instances/workers/Settings/surviving relays in real ordinary use; record theme/output/job scope and separate heavy-tool peaks before release.

## Capture entry action family — 2026-10-24

- Branch refactor/capture-entry-actions, merged main 3f9ac22 (PR26). Owner authorized the next roadmap family with planning and code on the same branch; plan 7b25dd9 precedes tests 7b718dd and refactor 41cb405. Final docs separately.
- Scope: screenshot/screenshotArea/screenshotWindow/captureClose/captureLanguages, five existing synchronous controller entries. Registry now 63/89 (37 sync entry calls/26 workers), 26 legacy; schema remains 66 descriptor/81 legacy. No async extension or second executor/process.
- Characterization on unchanged production: 6 pass/0 fail/1 registry-specific N/A. Covers 20 action/context/demo combinations, exact errors/sequences, delay/call order, live private-session reopen/close, language filtering, snapshots, demo no spawn/write and unrelated pending owners. No existing tests/assertions/fixtures changed.
- Baseline G0 with new tests: 618/0/153; after extraction 619/0/152. The pure-registration/no-fallback case is the one N/A that now executes; merged-main G0 was 612/0/152. Focused backend/registry/capture/async units: 92/0/2, with two native Capture cases skipped in the unit run and executed in G4 below.
- Runtime changes only capture_actions.py, desktop_backend.py and the lowered architecture ceiling. Four narrow controller callbacks; explicit provider composition unchanged. Both old live/demo branches removed together; no dependency exception/cycle or file move.
- Preferences, handle, start_feature/finish_features/finish_charge, snapshot/feature_snapshot and main ASTs unchanged; screen_capture.py, pending transport, registry and schema modules byte-identical. Surface-teardown delay stays .2 s; Settings rejection precedes demo/live; close retains language state and old worker ownership.
- Final full gates ONCE on runtime/test HEAD 41cb405 (pass/fail/skip): G0 619/0/152; G1 3/0/0; G2 4/0/0; G3 53/0/0; G4 34/0/0; G6 polling 1/0/0. qmllint 148 files, 0 errors/71 existing warnings. Disposable XDG/private Sway/D-Bus only; no real configuration/session touched.
- G0 skips unchanged relative merged main: 140 opt-in session/UI, 5 BlueZ, 5 MPRIS, 1 Matugen, 1 detached fake-niri. G4 actually ran native editor close/reopen, drawing/redaction/export/real OCR, clipboard and annotation cases; hardware niri/GPU behavior still needs real-session check.
- Sanity ONCE: ten fresh-process/fresh-XDG launches per main/head and path, warm OS cache, software-rendered private Sway/D-Bus, mapped-window endpoint polled every 20 ms. Preview median main/head 686.90/688.54 ms; Settings 740.98/740.15 ms. No +100 ms flag; no profiling/CIs/raw evidence committed.
- T+10 s RSS KiB main/head: preview QS 279448/279808, backend 25880/25872; Settings QS 230908/231364, backend 25840/25824. Largest increase 0.197%, no +10% flag. Exact disposable XDG_CONFIG_HOME identifies the owned backend; separate PID samples do not establish a combined shell total.
- Memory context: reuse the preceding simultaneous default-Smoked VM totals (204 MB steady/374 MB Settings/470 MB including eight relays and idle payloads); not re-measured here and not a laptop/Liquid guarantee. This family adds no process or worker; no RAM-saving claim.
- Adapters/retirement: explicit provider bindings retire with equivalent descriptor ownership/withdrawal/fallback. Public perform/perform_demo and controller/snapshot/import/schema facades remain until zero consumers plus owner approval. No new compatibility adapter or wire/data-format change.
- perform physical lines 123->115, perform_demo 93->90; desktop_backend nonblank ceiling 1715->1706. Behavior differences: none on exercised paths. No polling/cache/power/visual changes, D1 work, log-retention change, main merge or later-family implementation.
- Laptop checklist (needs real-session check for this branch):
  1. Capture screen, area and focused window from Control Center/IPC; close/cancel and reopen, including a duplicate attempt while the studio is open.
  2. Check installed OCR languages, extract/copy text, save/copy a redacted PNG and annotate externally; close during OCR and confirm no stale text appears in a new session.
  3. Restart shell/Settings, confirm saved settings and exports remain; Settings must not start its own capture session.

## Display preview action family — 2026-10-24

- Branch refactor/display-preview-actions, merged main 201c452 (PR27). Owner authorized the next roadmap family with planning/code together; plan d81cac2 precedes characterization 1e5f39f and extraction 04ac0d6. Final docs separate.
- Five sync entries: displayRefresh/Apply/Confirm/Revert and platformRefresh. Registry now 68/89 (42 sync entry calls/26 workers), 21 legacy; schema remains 66 descriptor/81 legacy. DisplayPage and mirroring stay legacy by scope; no new executor, worker or registry feature.
- Baseline characterization: 9 pass/0 fail/1 provider-specific N/A; unchanged tests after extraction: 10/0/0. Covers 20 context/demo combinations, exact messages/sequences, snapshot/guard/call order, bad layouts/tokens/deadlines, private real-controller journals/settings, failed-save ordering, demo isolation and legacy mirrorRefresh linkage. No existing assertion/fixture edits.
- G0 before/after: 628/0/153 -> 629/0/152, with the one provider-specific N/A now executing. Merged main was 619/0/152; +10 executed units. Focused backend/display/battery-saver/registry/laptop checks: 120/0/3; skips are detached watchdog and two native idle cases, not counted passed.
- DetachedDisplayCase explicitly enabled separately in disposable XDG/private Sway/D-Bus: before 1/0/0 (20.411 s), after 1/0/0 (20.369 s). Fake niri verifies the independent watchdog restores mode after its initiating process exits; not physical output/GPU evidence.
- Full gates ONCE on final runtime/test HEAD 04ac0d6 (pass/fail/skip): G0 629/0/152; G1 3/0/0; G2 4/0/0; G3 53/0/0; G4 34/0/0; G6 polling 1/0/0. qmllint 148 files, 0 errors/71 existing warnings. No skipped or failing gate called passed.
- G0 skips unchanged from merged main: 140 opt-in session/UI, 5 BlueZ, 5 MPRIS, 1 Matugen, 1 detached fake-niri; the latter actually ran separately above. All checks use disposable config/state/runtime, private compositor/D-Bus and simulated command boundaries; no real session/config touched.
- DisplayControl/watchdog, BatterySaver, schema/pending modules and DisplayPage are byte-identical. Preferences, scheduler/completion, snapshots, main and compositor_features ASTs unchanged. handle changes only by deleting the five migrated legacy admission entries; registry admits shell/Settings before demo/live as before.
- Apply retains saver-pending rejection then guard/start, guard exit then snapshot. Confirm retains decide/journal mutation, Preferences.set then snapshot; a save error still leaves the decision first and old snapshot until refresh. Demo fixtures/deadline/permissive token behavior and live errors stay. No behavior difference on exercised paths or data-format/transaction/polling/cache/power/visual change.
- Sanity ONCE: ten fresh-process/fresh-XDG launches per main/head path, warm OS cache, software-rendered private Sway/D-Bus, mapped-window endpoint polled every 20 ms. Preview median main/head 723.77/709.80 ms; Settings 749.05/764.18 ms (+15.13 ms, below +100 ms). No stop flags or repeat tuning.
- T+10 s RSS KiB main/head: preview QS 281408/279856, backend 25868/25812; Settings QS 231220/231088, backend 25828/25772. No sample increased or crossed +10%; owned backend matched by exact disposable XDG_CONFIG_HOME. Separate PID samples do not establish combined memory or a saving.
- Memory context: prior scoped Smoked VM totals (204 MB steady/374 MB Settings/470 MB including eight relays/test payloads) are not re-measured here or a laptop/Liquid guarantee. This batch adds no processes; no RAM-saving claim or D1 profiling/CIs/raw evidence committed.
- Explicit provider bindings retire with equivalent descriptor ownership/withdrawal/fallback. Public perform/perform_demo, controller/import/snapshot/schema facades stay until zero consumers plus owner approval; legacy demo mirrorRefresh still calls perform_demo(displayRefresh). No new compatibility adapter or dependency exception/cycle/file move.
- perform physical lines 115->98, perform_demo 90->75; coordinator nonblank ceiling ratchets 1706->1681. Roadmap proposes mirroring's three IPC/child-owned actions as the next candidate; no later family, main merge, A6 or schema/UI conversion started.
- Laptop checklist (needs real-session check for this branch):
  1. Open Display settings, refresh, apply an available mode/scale and Keep changes; restart and confirm saved layout/permissions remain normal.
  2. Apply then Revert; apply again and let the timeout restore; repeat while closing Settings so the independent worker must restore.
  3. Turn Battery saver on and confirm Apply stays blocked; turn it off and check prior display mode/brightness/theme restore.
  4. Reconnect an output and refresh Display/Appearance; check supported modes/version and that failure messages leave the UI usable.

## Mirroring action family — 2026-10-24

- Branch refactor/mirroring-actions, merged main b73a7b0 (PR28). Plan fd65fe5 precedes characterization 55dbf6d, approved fixture 844707c and extraction c174f14; final docs separate. No later family or main merge.
- Three synchronous entries: mirrorRefresh/Start/Stop, shell/Settings and live/demo. Registry now 71/89 (45 sync entry calls/26 workers), 18 legacy; schema remains 66 descriptor/81 legacy. Existing controller/IPC/state owners stay; no new executor, worker or registry feature.
- Baseline new cases: 7 pass/0 fail/1 provider-specific N/A. Characterization tests unchanged after extraction: 8/0/0. Covers 12 context/demo combinations, exact errors/sequences/state/privacy invalidation, literal IPC argv/ack-before-status, strict bool parsing/fallback, demo cloning/validation/order/isolation and unknown prefixes.
- Owner-approved MIRRORING_TEST_REVIEW.md input mirrorRefresh -> controlsRefresh applied exactly in 844707c. That fixture passed 4/0/0 with unchanged baseline production loaded from lme-mirroring-main before commit. Existing assertion ASTs, timeouts and frozen fixtures unchanged; controlsRefresh stays legacy in the tested live/demo modes.
- Baseline G0 with new tests: 636/0/153 (106.318 s); merged main was 629/0/152. Final G0: 637/0/152, +8 executed tests vs main; the added registration/context/no-fallback N/A now executes.
- Expanded focused checks after approval: 100/0/1; the one skipped MirrorUiCase actually ran separately in private Wayland before 1/0/0 (1.336 s) and after 1/0/0 (1.165 s) on the runtime source committed as c174f14. Existing controller cases exercise real owned test children, disconnect/disable/close, errors/restart and outsider isolation.
- Initial native setup found an absent temporary helper, so no test ran in that attempt; recreated a scratch copy of run-gates.sh before the actual native runs. No production hook or raw evidence committed; no skipped case called passed.
- Full gates ONCE on final runtime/test HEAD c174f14 (pass/fail/skip): G0 637/0/152; G1 3/0/0; G2 4/0/0; G3 53/0/0; G4 34/0/0; G6 polling 1/0/0. qmllint 148 files, 0 errors/71 existing warnings. No failing or skipped gate called passed.
- G0 skips retain 140 opt-in session/UI, 5 BlueZ, 5 MPRIS, 1 Matugen, 1 detached fake-niri. Disposable XDG/private Sway/D-Bus only; no real config/session touched. MirrorUiCase separately ran as above; it does not prove physical capture-protocol/multi-output behavior.
- Source guard passed without new exceptions/cycles. DisplayMirror/DisplayControl, shell IPC and MirrorControls byte-identical; Preferences, snapshot/feature_snapshot, scheduler/completion and main ASTs unchanged. handle only removes three migrated legacy admission entries; privacy/read-back/shutdown remain at the original seams.
- Sanity ONCE: ten fresh-process/fresh-XDG launches per main/head path, warm OS cache, software-rendered private Sway/D-Bus, mapped-window endpoint polled every 20 ms. Preview median main/head 766.17/740.84 ms; Settings 833.39/811.56 ms. No +100 ms stop flag or repeat tuning.
- T+10 s RSS KiB main/head: preview QS 279464/280780, backend 25824/25760; Settings QS 230344/231100, backend 25784/25732. Largest increase 0.471%, below +10%; exact disposable XDG_CONFIG_HOME identifies owned backends. Separate PID samples do not establish a combined total or memory saving.
- Memory context: prior Smoked VM total (204 MB steady/374 MB Settings/470 MB with eight relays/test payloads) is not re-measured here or a physical mirroring/Liquid guarantee. This batch adds no process; actual mirror-child costs remain the existing feature's workload. No RAM-saving claim, D1 profiling/CIs or A6 changes.
- Provider discovery remains explicit, retiring only with equivalent descriptor ownership/withdrawal/fallback. Public dispatch/controller/import/snapshot/schema facades retire at zero consumers plus owner approval. Demo displayRefresh still uses the existing compatibility facade; no new protocol, data format or adapter.
- perform physical lines 98->77, perform_demo 75->61; nonblank ceiling 1681->1654. Behavior differences: none on exercised paths, including Settings true meaning request accepted rather than active. Mirroring preferences, disabled rules, error text and cleanup policy unchanged; no UI/schema/retention/power conversion.
- Laptop checklist (needs real-session check for this branch):
  1. From the main shell choose source/target, start and stop; confirm the correct output is mirrored and its output layout stays intact.
  2. Start/stop from Settings with the shell running; stop the shell and check the named-shell fallback without a second owned mirror child in Settings.
  3. Disconnect/disable a mirrored output, reconnect and restart; verify errors clear and shell exit stops its own child while unrelated wl-mirror instances remain.

## Selection/application family — 2026-10-24

- Branch refactor/selection-application-actions, main 2390d8d (Mirroring PR29 merged). Plan 640fc95 before tests 4209727 and extraction a490075; final docs separate. No later family/main merge.
- Scope: paletteApply/glassBlurApply/gowallSetup/weatherSelect. Registry 75/89 (49 sync entry calls/26 workers), 14 legacy; schema unchanged at 66 descriptor/81 legacy. Existing providers/glass service; no new provider file, process, queue, timer, dependency or registry feature.
- Baseline characterization 7 pass/0 fail/1 ownership-only N/A; after extraction 8/0/0, unchanged expectations. Covers 16 context/demo/action combinations, exact results/sequence/clientSerial, preferences/snapshot fields, validation order, failed-save behavior, owned blur bytes/permissions, literal Gowall setup argv/terminal, prefix admission and demo zero-I/O.
- First local test attempt used serial instead of clientSerial; corrected the new request field before commit, without changing assertions. Production and existing tests were untouched at that point.
- Baseline G0 with tests: 644/0/153 (88.340s); affected after G0 645/0/152 (88.100s). Focused units: 134/0/4; skips were real Matugen, native palette UI and two private glass controls checks, not passes.
- Full final runtime/test head a490075, disposable XDG/private Sway/D-Bus: G0 645/0/152 (87.524s); G1 3/0/0 (8.923s); G2 4/0/0 (32.209s); G3 53/0/0 (97.559s); G4 34/0/0 (43.551s); G6 polling 1/0/0 (19.366s). Counts are pass/fail/skip; final docs do not change runtime/tests.
- G0 skip count returns to main's 152: 140 opt-in session/UI, 5 private BlueZ/PyGObject, 5 MPRIS, 1 real Matugen, 1 detached fake-niri. The only before/after skip change is the new ownership test now executing. qmllint: 148 files, 0 errors, 71 pre-existing warnings.
- Existing assertion ASTs/timeouts and frozen fixtures untouched. All coordinator method ASTs except composition/handle/perform/perform_demo unchanged; underlying apply_blur, image utilities, palette/weather algorithms, Preferences transactions and UI remain unchanged.
- perform physical lines 77->60; perform_demo 61->54; backend nonblank ceiling 1654->1634. Four old live/demo branches and Settings admission entries removed together; permissive demo gowall prefix and other unknown-ID routing stay legacy.
- One branch sanity: 10 fresh-process/fresh-XDG launches per path/arm, warm OS cache, mapped private Sway endpoint/20ms polling, Mesa software OpenGL/pixman. Main/head preview median 520.24/517.58ms; Settings 558.57/542.01ms. No D1 profiling/CIs or cross-run inference.
- T+10s RSS KiB main/head: preview QS 278752/278844, backend 25768/25732; Settings QS 231364/230728, backend 25736/25716. Largest increase 0.033%; no +100ms/+10% flags. Separate-process pairs do not establish combined whole-shell memory or physical GPU behavior; no RAM-saving claim.
- Behavior differences found: none on exercised paths. Preserve preview matching/lowercase colors, element overrides, single live settings transaction, normalized weather location, explicit owned blur writes, Gowall admission/setup/terminal and demo no-op vs memory-only selection. No A6, schema/UI/policy changes.
- Adapters: explicit composition bindings retire with descriptor ownership/withdrawal/fallback parity; public perform/perform_demo, helper/import/snapshot/schema facades remain until zero consumers plus owner approval. No new compatibility mechanism, dependency exception/cycle or file move.
- Remaining boundary: 14 coordinator IDs mostly own transactions/control/power/lifecycle. Retain them when extraction adds no value; prefer RELEASE_CHECKLIST.md laptop integration and combined PSS before further migrations. M8/D1/A6 stay deferred/closed/out of scope respectively.
- Laptop checklist (needs real-session check):
  1. Generate/apply a wallpaper palette; change preview image/options and verify stale apply is rejected, element overrides persist after restart.
  2. Apply Liquid blur explicitly; validate the owned niri snippet and appearance. Try Gowall setup in the configured terminal, including busy rejection and normal upscale behavior.
  3. Select a weather city from shell/Settings, restart and verify automatic location stays off; demo must not write files/spawn commands. Complete the combined-memory/release checklist separately.

## Release memory inventory — 2026-10-24

- Branch chore/release-memory-check, main d72e48a (selection/application PR30 merged). Plan 5a87635 before tests 508e715 and tooling 2a2fa29; final docs separate. No main merge or later milestone.
- New one-shot stdlib CLI: python3 scripts/memory_report.py [--label TEXT] [--json] [--pid PID ...]. Reads current-user proc metadata/counters and checkout identity; never reads environment/command contents into reports, spawns tools, signals jobs or changes settings. Not integrated into running shell.
- Inventory: multiple checkouts and Quickshell ancestors, backend/workers, surviving detached relays, deduplicated descendants; relay payloads separate and inclusive PSS available. Manual --pid covers independent/shared helpers; ownership review is still required. Missing/ambiguous data yields incomplete/exit 1, not zero/pass; exit 0 is not budget/release approval.
- Existing detached relay characterization passed on unchanged main. Baseline focused: 19/0/11 (nine new tool cases + native inventory N/A, one old Launchpad UI opt-in); after: 28/0/2. Existing tests/assertions/timeouts/frozen fixtures unchanged.
- Initial uncommitted new fixture assumed /proc/PID/task/PID/children, absent here: initial G0 645/1/162 (128.712s). Classified as test/environment portability, not product behavior; replaced only how the new fixture discovers children with PPID from stat, assertions unchanged, before test commit.
- Corrected baseline G0 with new tests on unchanged production: 646/0/162 (124.755s). Affected after G0: 655/0/153 (116.804s). Nine contracts moved from N/A to executed; the new native inventory remains a default opt-in skip.
- Private Wayland native inventory: 1/0/0 (2.515s), preview + standalone Settings + detached relay/payload after controller ownership drops. Real CLI smoke: exit 0, complete=true, four unique QS/backend PIDs, no issues/unattributed QS. Fixture tests cover symlinks/relative paths, false mentions, UID, unresolved/explicit roots, missing counters/permissions, PID reuse and private output.
- Full final tool/test head 2a2fa29, disposable XDG/Sway/D-Bus: G0 655/0/153 (117.607s); G1 3/0/0 (11.388s); G2 4/0/0 (41.954s); G3 53/0/0 (135.106s); G4 34/0/0 (59.518s); G6 polling 1/0/0 (20.294s). Counts pass/fail/skip; final docs do not change executable/tooling/tests.
- Default G0 skips: prior 152 plus test_memory_report_native.NativeMemoryCase (executed separately above). Total: 141 opt-in session/UI, 5 BlueZ/PyGObject, 5 MPRIS, 1 real Matugen, 1 detached fake-niri. qmllint 148 files/0 errors/71 existing warnings; skips are not passes.
- One normal branch sanity, 10 fresh-process/fresh-XDG launches each, warm OS cache, private software OpenGL/pixman mapped-window endpoint (20ms polling): main/head preview 927.25/933.56ms; Settings 996.27/1002.57ms. No D1 work, CIs or raw evidence committed.
- T+10s RSS KiB main/head: preview QS 280348/279428, backend 25724/25728; Settings QS 231060/230820, backend 25688/25696. Largest increase 0.031%; no +100ms/+10% flags. These separate pairs do not establish a whole-shell total; no saving/budget claim.
- Runtime behavior differences: none; only a new explicitly invoked diagnostic CLI. Shell/QML/backend/controller/schema code stays byte-identical; 75/89 actions and 66 descriptor/81 legacy keys unchanged. New source fits 250 nonblank lines; architecture adds one tooling host, no exception/cycle changes.
- Adapters: none added/retired; existing explicit providers/public import/dispatch/schema facades retain STATE.md retirement conditions. No extra daemon, timer, runtime process, polling/cache/power policy, UI/schema conversion or log-retention change.
- Laptop checklist (needs real-session check):
  1. Run --label steady after settling; inspect every checkout/PID, add confirmed independent helpers with --pid, document unrelated exclusions and incomplete counters.
  2. Repeat with Settings open and ordinary media/widgets/jobs; keep relay vs payload and inclusive PSS, record theme/outputs/instances, review <=400 MB steady/<=500 MB ordinary-active targets.
  3. Complete RELEASE_CHECKLIST.md radio/capture/display/battery-saver restore checks; do not mark the release validated from VM samples or the diagnostic's exit status.

## Shared image/peripheral values — 2026-10-25

- Branch refactor/shared-domain-values, main d2a58b0 (release-memory PR31 merged). Plan 3d560c9 before characterization 2c1a2e5; approved test inputs ea26d3c; image extraction 1581b09; peripheral extraction 7942d92; final docs separate. No main merge or later milestone.
- Move image_path/EXTENSIONS to shared content_types; Wallpaper re-exports both, Gowall imports shared directly. Move percentage/identity/kind/bluetooth_device to peripheral_values; peripheral_battery re-exports them, pairing imports shared directly. No file moves or duplicated implementations.
- Baseline focused 37/0/1; approved architecture data passed 20/0/0 with unchanged main production loaded from lme-shared-main before applying. Owner approval 2026-10-25 covers exactly SHARED_VALUES_TEST_REVIEW.md; old assertions/timeouts/frozen fixtures stay unchanged, assertion ASTs checked.
- Baseline G0 with characterization: 660/0/154 (110.254s). Image-only focused 76/0/1 and G0 660/0/154 (110.929s). Both groups focused 97/0/0 and affected G0 661/0/153 (111.990s). The shared export/import-isolation N/A now executes; no test was removed.
- Native private BlueZ/Gowall/peripheral UI: before 9/0/0 (5.231s), after 9/0/0 (5.173s), identical source later committed. Includes five real Gio/private-BlueZ-fixture protocol cases, image preview/awww controls and three peripheral UI/alert cases. Not physical-device evidence.
- Full final runtime/test head 7942d92, disposable XDG/private Sway/D-Bus: G0 661/0/153 (109.133s); G1 3/0/0 (10.526s); G2 4/0/0 (38.283s); G3 53/0/0 (120.519s); G4 34/0/0 (52.543s); G6 polling 1/0/0 (19.855s). Counts pass/fail/skip; final commit changes docs only.
- Default G0 skips: 141 opt-in session/UI, 5 BlueZ/PyGObject, 5 MPRIS, 1 real Matugen, 1 detached fake-niri. BlueZ's five defaults skip by flag, but execute in the separate native run above. qmllint 148 files/0 errors/71 existing warnings; skips are not passes.
- Extracted function ASTs are identical to main; all remaining domain functions/classes match. Path/error/Unicode/symlink/boundaries, missing output files, strict finite percentages and bool gating, raw/typed property readers, zero/unknown/disconnects, callback order and input immutability pinned. Fresh shared/consumer imports do not load the former foreign implementations.
- Architecture legacy exceptions 10->8: seven QML composition edges plus BatterySaver->Display; cycles stay 12, old large-file ceilings unchanged, new helper under 250 nonblank lines. No new exceptions. Production BatterySaver/Display, backend coordinator, QML, schema and frozen fixtures are byte-identical.
- One branch sanity: 10 fresh-process/fresh-XDG launches each, warm OS page cache, private software OpenGL/pixman mapped-window endpoint (20ms polling). Main/head preview median 779.85/743.93ms; Settings 851.29/822.09ms. No D1 profiling/CIs, raw logs or cross-run conclusions.
- T+10s RSS KiB main/head: preview QS 280328/281060, backend 25736/25744; Settings QS 231868/231420, backend 25696/25716. Largest increase 0.261%; no +100ms/+10% flags. Separate pairs do not prove combined <=400/500 MB or a RAM saving; laptop inventory remains pending.
- Behavior differences found: none on exercised paths. Public imports/error/result/state shapes and persistence, worker lifecycle, UI, sampling/cache/power policy stay; counts remain 75/89 actions and 66 descriptor/81 legacy preference keys. No new dependency, process, executor or timer.
- Adapters: old Wallpaper and peripheral_battery value exports remain; retire only at zero consumers plus owner approval. Other public dispatch/schema/controller/provider adapters retain STATE.md conditions. No provider discovery/schema-format extension, further UI conversion or retention policy.
- Laptop checklist (needs real-session check):
  1. Generate/save/apply a Gowall image and select wallpaper using spaces/Unicode or a symlink path; confirm expected path errors and existing-file protection.
  2. Pair/connect/disconnect/reconnect a peripheral; check names, battery 0% vs unknown, adapter changes and low-battery/DND behavior without duplicate or stale values.
  3. Recheck the real-session release checklist and reviewed steady/Settings/ordinary-active PSS inventory; physical device/GPU/restore behavior is not certified by private fixtures.

## Shared display layout contract — 2026-10-25

- Branch refactor/shared-display-layout, main 53e321a (shared values merged). Plan 732dd37, characterization bd492a8, approved test inputs fc49f16, extraction 3e59a02; final docs separate. No main merge or later milestone.
- Move validate_layout/current_layout/apply_layout unchanged to shared display_layout; BatterySaver imports shared directly and display_control re-exports all three. No controller/file moves, duplicate implementation, new dependency/process/executor/timer or schema change.
- Characterization on unchanged production: focused 126/0/2; after extraction 127/0/1. Counts pass/fail/skip. The shared import/identity case was N/A before and now runs; detached fake-niri is an opt-in tested separately below. Architecture 20/0/0 after approved data updates.
- Owner approved exactly SHARED_DISPLAY_LAYOUT_PLAN.md's two legacy-test updates on 2026-10-25: expected shared import and copied Utilities/Gowall stale-edge fixture. Existing assertion ASTs, timeouts and frozen fixtures stay unchanged; production Utilities is untouched.
- Affected G0 before 668/0/154 (114.056s), after 669/0/153 (108.154s); qmllint 148 files/0 errors/71 existing warnings. One new import-isolation skip becomes a pass; no test removal.
- Full final runtime/test head 3e59a02: G0 669/0/153 (108.375s), G1 3/0/0 (10.306s), G2 4/0/0 (38.226s), G3 53/0/0 (121.506s), G4 34/0/0 (50.310s), G6 polling 1/0/0 (19.838s). Run once; final commit changes README/docs only. Final qmllint 148 files/0 errors/71 existing warnings.
- Default G0 skips: 141 opt-in session/UI, 5 BlueZ, 5 MPRIS, 1 real Matugen and 1 detached fake-niri. Opt-ins are not passes; this branch explicitly executes the detached watchdog and saver UI below, not physical devices.
- Private watchdog/saver UI before: 4/0/1 (25.676s), then the skipped canvas case with UPGRADE_UI enabled 1/0/0 (1.326s). After, both flags enabled: 5/0/0 (26.717s), including independent rollback after initiator exit and canvas/settings/spectrum/visual restore checks.
- Extracted functions, all remaining DisplayControl/watchdog functions/classes and BatterySaver functions/classes are AST-identical to main. Exact validation errors, boundaries/bool/finite checks, filtering/order, fractional refresh argv, fail-fast/best-effort errors and input immutability pinned.
- One branch sanity: 10 fresh-process/fresh-XDG launches each, main/head medians preview 734.02/741.86ms, Settings 804.18/805.59ms (same runtime source later committed unchanged in 3e59a02). Warm OS cache, private Sway pixman/software OpenGL, mapped-window endpoint/20ms poll; no D1 profiling/CIs or raw evidence committed.
- T+10s RSS KiB main/head: preview QS 278916/280764, backend 25748/25744; Settings QS 230684/231048, backend 25708/25708. Largest increase 0.663%; no +100ms/+10% flags. Separate pairs do not establish combined laptop PSS/budget or a memory saving.
- Architecture exceptions 8->7, all QML; no Python cross-feature exception remains. Cycle edges stay 12; old size ceilings unchanged; shared module 39 nonblank lines. Coordinator/QML/preferences/catalog/frozen fixtures byte-identical; 75/89 action IDs, 66 descriptor/81 legacy preference keys unchanged.
- Adapters: display_control's three old imports remain (also through desktop_backend); retire only at zero consumers plus owner approval. Other STATE.md adapter conditions remain. Function __module__ now identifies display_layout; no exercised UI/CLI/result/journal difference.
- No polling/cache/power-policy/guard/timeout/worker change, provider discovery, retention/deletion or further UI/schema conversion. Laptop release and reviewed aggregate PSS checks remain pending.
- Laptop checklist (needs real-session check):
  1. Apply mode/scale/position, confirm, then preview again and revert; confirm all original values return.
  2. Let an unconfirmed preview time out after closing Settings; confirm independent rollback still restores the original layout.
  3. Toggle saver on/off from 120 Hz; check exact supported ~60 Hz timing and original mode/brightness/profile/theme restore, including a disconnected/reconnected output.
  4. Complete RELEASE_CHECKLIST.md and reviewed steady/Settings-open/ordinary-active memory inventories; private VM tests do not certify hardware or total RAM.

## Device preference schema fragments — 2026-10-25

- Branch refactor/device-preference-schema, main 8d1764e (shared layout PR33 merged). Plan 8e7df8f; characterization 7f9eb06, fixture binding f991013; peripherals 4850204, saver 6196245, mirroring 4cde2ae; final docs separate. No main merge or later milestone.
- Three OSD-style preference-only descriptors own peripheralBatteryAlerts/Threshold, batterySaverBrightness and mirroringEnabled. Defaults true/20/70/true, strict integer ranges 5..50/1..100, portable=true and appearance=false stay. Remove corresponding legacy definitions/validation in the same domain commit; use existing Schema boolean/integer validators.
- Fourteen catalog records, ten Settings pages, 70 descriptor/77 legacy keys; all 147 flat keys/default order and frozen portable/profile sets unchanged. Empty startup metadata adds no page/bar/gesture/provider/bootstrap entry. These are schema-only records: disable retains schema/data, not withdrawal of legacy UI/controllers.
- Corrected baseline focused 107/0/7; peripherals 108/0/6, saver 109/0/5, final 111/0/3 (114 cases). Counts pass/fail/skip. Four ownership/authority cases are N/A before fragments and pass afterward; three personalization opt-ins execute in final G2.
- Failed scratch trials: one module-selection import error (plural test name), corrected command only; one new authority-fixture failure (unbound glass default resolver), uncommitted extraction discarded before fixture-only binding f991013. Assertion/expectation lines stayed identical; no production corrective commit or old-test/frozen-fixture edit.
- Baseline G0 with new characterization: 672/0/157 (133.190s). Final G0 676/0/153 (134.471s): the four N/A cases now execute; no test removal. qmllint 148 files/0 errors/71 existing warnings.
- Final runtime/test head 4cde2ae, disposable XDG/private Sway/D-Bus, full set once: G1 3/0/0 (18.529s), G2 4/0/0 (41.558s), G3 53/0/0 (147.524s), G4 34/0/0 (74.919s), G6 polling 1/0/0 (20.698s); G0 above. Final commit is README/docs only.
- Default G0 skips: 141 session/UI opt-ins, 5 BlueZ, 5 MPRIS, 1 real Matugen, 1 detached fake-niri; not reported as passes. This data-only branch does not certify radios, backlight or display hardware.
- Private saver/peripheral UI before 7/0/0 (9.971s), after 7/0/0 (9.029s). Includes low-battery/DND/latch/hysteresis/zero-vs-unknown, opaque saver overlay, canvas/settings/spectrum and visual restore checks. Mirror action contracts execute in focused units and legacy UI projections in G3.
- Runtime changes are limited to schema ownership and removing three legacy branches/one boolean-set member. Other backend functions/classes are AST-identical; QML, controllers/workers, Preferences, settings transfer, shared schema reader and frozen fixtures byte-identical. No new process, dependency, timer, executor, cache/polling/power-policy change.
- Architecture: seven QML legacy exceptions/twelve cycle edges unchanged, no new exceptions. Coordinator ceiling ratcheted 1634->1632->1631. Action coverage stays 75/89 (49 sync entry calls/26 workers); six core pages remain legacy.
- One normal sanity: ten fresh-process/fresh-XDG launches each, main/head medians preview 1076.31/1063.90ms, Settings 1155.20/1151.72ms. Warm OS cache, private software OpenGL/pixman, mapped-window endpoint/20ms poll. No D1 profiling/CIs, raw evidence or performance-saving claim.
- T+10s RSS KiB main/head: preview QS 279740/279728, backend 25740/25716; Settings QS 230520/231060, backend 25700/25660. Largest increase 0.234%; no +100ms/+10% flags. Separate process pairs do not establish whole-shell PSS/budget; laptop inventory remains pending.
- Adapters: DEFAULT_PREFERENCES/validate_preference and portable/profile exports remain, retiring only with owner-approved compatibility changes. Legacy inventory/default resolver/bundled-fragment fallback retain STATE.md conditions; descriptors remain in config, no M8 moves.
- No exercised UI/CLI/preset/settings-format difference. Schema ownership/limits are intentionally descriptor metadata; private legacy validation no longer handles those four keys. Laptop release/PSS evidence remains pending.
- Laptop checklist (needs real-session check):
  1. In Behavior, change low-device-battery alerts/threshold, restart shell and Settings, and confirm values/alert behavior persist.
  2. Change starting saver brightness, toggle saver on/off and confirm the configured start plus original mode/brightness/profile/theme restoration.
  3. Toggle Display mirroring availability; with two outputs, start/stop mirroring and verify the existing Settings-to-shell route.
  4. Export/import a preset, restart, confirm all four values and expected private backups/0600 permissions; complete RELEASE_CHECKLIST.md and reviewed aggregate PSS inventory.

## Lyrics/search/Bluetooth schema fragments — 2026-10-25

- Branch refactor/content-preference-schema, main 8aea87f (device schema PR34 merged). Plan 3c2cb4b before characterization 1c82d76; Lyrics dc9556f, search 4bff067, Bluetooth 7e9670b; final docs separate. No main merge or later milestone.
- Three preference-only fragments own Lyrics (five keys), File search (two) and Bluetooth (two). Existing boolean validation, named lyricsMode/bluetoothAdapter callbacks and direct search_roots binding reuse existing policy; redundant roots dispatch is removed.
- Seventeen records (seven schema-only), ten Settings pages; 79 descriptor/68 legacy keys, all 147 flat keys/default order and portable/profile sets unchanged. No page/bar/gesture/bootstrap/provider entry; no new enum field or schema mechanism. Disabled schema-only records retain definitions/data, not withdrawal of legacy UI/services.
- Focused baseline on unchanged production 99/0/7; Lyrics 100/0/6, search 101/0/5, Bluetooth 103/0/3 (106 cases). Counts pass/fail/skip. Four descriptor cases are N/A before and execute after; three personalization opt-ins run in final G2. Existing assertions/frozen fixtures unchanged; no failed trial or corrective implementation commit.
- Baseline G0 with new characterization 681/0/157 (113.144s); final G0 685/0/153 (112.022s). Four N/A cases become passes; no test removal. qmllint 148 files/0 errors/71 existing warnings.
- Default skips: 141 session/UI opt-ins, 5 BlueZ, 5 MPRIS, 1 real Matugen, 1 detached fake-niri. The five BlueZ and five Lyrics/MPRIS tests explicitly execute separately below; skips are not passes.
- Native before 10/0/0 (10.342s), after 10/0/0 (9.198s): cue/follow/seek/pause/track/disconnect lifecycle through private MPRIS, plus scan/pair/PIN/passkey/reconnect/adapter-change/cancel through private BlueZ. No physical radio/media-session claim.
- Golden 147-key default/type/validation/context/membership tests remain unchanged. New tests pin home-dependent search defaults, exact errors, deduplicated normalized paths, root limits/input immutability, private root/adapter preset rejection, old-file/backup/stale-writer/last-valid reload and disabled/broken-index preservation.
- Other backend functions/classes are AST-identical, including Preferences/controllers. QML, workers, shared schema reader, transfer implementation and frozen fixtures byte-identical. No process, dependency, executor/timer, lookup/network/scan/retry/polling/cache/power-policy change; online lyrics remains opt-in.
- Architecture: seven legacy QML exceptions/twelve cycle edges unchanged; coordinator ceiling 1631->1630. Actions remain 75/89 (49 sync entry calls/26 workers); six core pages stay legacy. No new source helper, provider discovery or M8 move.
- Final runtime/test head 7e9670b; full set once: G1 3/0/0 (11.198s), G2 4/0/0 (36.984s), G3 53/0/0 (124.945s), G4 34/0/0 (52.983s), G6 polling 1/0/0 (19.956s), G0 above. Final commit is README/docs only.
- One normal sanity, ten fresh-process/fresh-XDG launches each: main/head preview medians 813.59/802.40ms, Settings 825.20/831.57ms. Warm OS cache, private Sway pixman/software OpenGL, mapped-window endpoint/20ms poll. No D1 profiling/CIs/raw evidence or performance-saving claim.
- T+10s RSS KiB main/head: preview QS 279200/279328, backend 25720/25688; Settings QS 231248/230828, backend 25688/25668. Largest increase 0.046%; no +100ms/+10% flags. Separate pairs do not establish whole-shell PSS/budget or a memory saving.
- Adapters: DEFAULT_PREFERENCES/validate_preference and portable/profile exports retain STATE.md conditions; inventory/default resolvers/bundled-fragment fallback remain. The two named legacy mode/adapter callbacks stay until equivalent domain-owned validation replaces them with parity coverage; public root/CLI/IPC facades stay.
- No exercised UI/CLI/preset/settings-file difference; only schema ownership/bindings change. Search roots and selected adapter remain private; metadata-only disable never rewrites user data or stops legacy services. Laptop release/PSS checks remain pending.
- Laptop checklist (needs real-session check):
  1. Change Lyrics scroll/line/follow/Island options; play/pause/seek and switch tracks, checking online lookup remains opt-in and fallback still works.
  2. Change local search folders/toggle, restart Settings/shell and search/open a file through the launcher; confirm folders persist.
  3. Change adapter/pairing, rescan/pair/reconnect and restart; confirm selected adapter and normal cancellation/error behavior.
  4. Export/import a preset: Lyrics options restore, roots/adapter are absent and retained locally; complete RELEASE_CHECKLIST.md plus reviewed aggregate PSS inventory.

## Combined release session verification — 2026-10-26

- Branch test/release-session-verification, main 83f9cad. Plan 9c12cd5; combined coverage f7e290e; Wi-Fi fixture alignment 17b2064; final docs separate. No runtime/tool/schema/action/UI change, main merge, release publication or later milestone.
- Reuse copied real shell/Settings, original private history worker and unchanged memory_report collector. Read-only copy probes, demo backend, Jelly-v2, one software-rendered virtual output; capture/weather auto/pairing/desktop shapes off. No real media/device/encoder workload or niri compositor blur claim.
- Existing memory/relay/native characterization 11/0/0 (1.633s), unchanged production. New combined cases final 2/0/0 (28.944s), 18 panel cycles/style; separate 48-cycle Liquid probe completes. Counts pass/fail/skip; probes are not extra unittest cases.
- First uncommitted trial 1/1/0: the new Smoked assertion sampled pending while legitimate notificationSave ran. Readiness now waits for completion within the original deadline; assertion/timeout unchanged. Intermediate passes and memory observations motivated per-PID/per-round probes; no production correction.
- First expanded suite 20/2/0: two old Wi-Fi UI tests fail identically on unmodified main (0/2/0, 21.738s). Frozen actionPending ACK=0 in the fake snapshot prevents completion; classified fixture protocol drift, not product failure. 17b2064 advances ACK/active; whole existing test class AST/data/timeouts unchanged. Wi-Fi 2/0/0 (3.627s), expanded final 22/0/0 (44.834s).
- Expanded coverage: Clipboard/revision-save/notification retry/restart, pending reentry/legacy compatibility, Wi-Fi error/retry/context, BlueZ scan/PIN/passkey/adapter lifecycle, Lyrics/MPRIS and existing inventory. All disposable XDG/private Sway/D-Bus; no physical radio test.
- Full final test head 17b2064, once: G0 685/0/155 (89.334s); G1 3/0/0 (8.773s), G2 4/0/0 (32.266s), G3 53/0/0 (97.239s), G4 34/0/0 (42.332s), G5 52/0/0 (29.433s), G6 polling 1/0/0 (19.367s). Final commit changes README/docs only.
- G0 skips: 143 session/UI opt-ins (+2 new release cases versus main), 5 BlueZ, 5 MPRIS, 1 Matugen, 1 detached fake-niri. Native suites and G5 explicitly execute relevant opt-ins; skips never counted as passes. qmllint 148 files/0 errors/71 existing warnings. No old assertions or frozen fixtures edited.
- Complete-counter fixture samples have no outside-scope LME PIDs. Main/history 3 PIDs, +Settings 5, +eight relays/eight payloads 21; main shutdown leaves Settings/jobs 18, restart restores 21 with one replacement history worker. Ninth admission rejected; cleanup limited to test-created PID/start-time/checkout/process-group identities.
- After each close, both loaders unmount and pending clears; no worker/PID multiplication. Glass registry stays Smoked 0/0/0, Liquid 1/1/0 (backdrops/consumers/popup regions; bar retained). These counts do not rule out other Qt/driver/allocator retention.
- Curated PSS table is in RELEASE_CHECKLIST.md. Smoked/Liquid decimal MB: cold steady 246.58/268.76; +Settings 461.54/517.78; after 18 cycles 672.57/814.08; Settings closed 421.37/533.01; +8 jobs 699.41/829.77 inclusive; shell restarted with Settings/jobs retained 480.97/490.45. Warmed VM misses 400/500 MB targets; functional passes are not budget passes.
- Extra Liquid rounds 3-8 range 778299-792544 KiB inclusive, with stable process/registry counts; no continued monotonic rise in the bounded probe, no leak-free/root-cause claim. Growth is chiefly main QS, not backend/history. No speculative runtime/cache/render/power fix or RAM-saving claim.
- Owner-reported laptop steady: 169.64 MB PSS, 8 PIDs, complete counters/no unattributed QS; below steady target for detected inventory. Theme/revision/helper ownership and Settings-open/ordinary-active snapshots remain pending; no raw owner paths/PIDs committed.
- Product scripts/QML/config/assets/entry files byte-identical to main. No new dependency, process service, executor or polling/cache/power policy; no duplicate startup/RSS benchmark of identical runtime. Coverage stays 75/89 actions, 79 descriptor/68 legacy keys; dependency/size ratchets and adapters unchanged, retirement stays per STATE.md.
- Release remains pending laptop GPU/media/radio/capture/display/power restoration and reviewed aggregate active PSS; use actual GPU-path evidence before deciding any memory correction. No new schema/UI/provider/retention migration.
- Laptop checklist (needs real-session check):
  1. Complete Settings-open and ordinary-active memory snapshots, record theme/revision/outputs and review helper ownership alongside steady.
  2. In Smoked/Liquid, repeat panel/Settings open/close/reopen and shell restart; check Clipboard/history, notifications and idle detached jobs.
  3. Recheck Wi-Fi wrong-password/retry and Bluetooth/media/lyrics/device reconnect while controls remain responsive.
  4. Complete actual capture/recording, display apply/confirm/revert and Battery Saver restore checks in RELEASE_CHECKLIST.md; no fully validated release before these pass.

## Render resource lifetime verification — 2026-10-26

- Branch fix/render-resource-lifetime, main e91ca29. Plan abcc92f; characterization dfd7253; final docs separate. Owner-authorized investigation, no later family/release or main merge.
- Owner identifies main shell plus standalone Settings; normal Settings close leaves 186.12 MB inclusive PSS with no Settings/backend pair. Earlier two-instance PSS 318.27 MB is below active budget; summed RSS 633.77 MB is not an overrun proof. Separate snapshots are not a measured optimization; theme/warmed/Settings-open/helper review remains pending.
- Native characterization on unchanged runtime: 2/0/0 (81.144s), copied checkout/private Sway/D-Bus/XDG. Settings close-request signal (X handler) exits/reopens twice with original main PIDs preserved, Settings worker isolation/first-frame readiness intact. Physical pointer delivery is not claimed.
- Forty-eight Liquid/Jelly-v2 panel cycles return material/optics/backdrop/Jelly counts to baseline after each close; layers disabled, Loaders unmounted, pending empty; five PIDs stable, one bar backdrop/consumer and no popup regions. Counters do not establish native GPU texture release or unlimited leak freedom.
- Complete-counter PSS MB: initial shell+Settings 406.07; cycles 6/12/18 =754.19/770.71/781.48; 24/30/36 =783.69/783.42/785.51; 42/48 =786.64/786.73. Separate close test 226.43 main-only; Settings open/closed 483.83/227.84, then 471.99/227.38. Warmed software VM fails budget; see RENDER_LIFETIME_RESULTS.md for scope.
- Scratch-only: removing Jelly and reducing llvmpipe threads still exceed budget. Paired 24 Activity cycles with automatic/fixed maximum layer texture size end 748.75/748.47 MB; no useful saving, candidate discarded. No proven native allocation owner or production RAM fix.
- Paired 18-cycle glibc default/two-arena probe ends 786.97/763.33 MB (initial 482.98/472.99); both miss budget. Single-pair allocation sensitivity does not establish a reliable saving or safe FPS trade-off; allocator policy unchanged.
- Initial uncommitted harness trials hit startup-toast/count and pointer-delivery problems; setup now excludes synthetic alerts and invokes the actual close signal. Overlapping scratch sessions made cross-parent /proc counters unreadable; incomplete trials excluded, final tests sequential.
- Full test head dfd7253, once: G0 685/0/157 (138.641s); G1 3/0/0 (12.342s), G2 4/0/0 (42.358s), G3 53/0/0 (141.306s), G4 34/0/0 (59.767s), G6 polling 1/0/0 (20.320s). Counts pass/fail/skip; final commit docs only.
- G0 skips 145 session/UI opt-ins, 5 BlueZ, 5 MPRIS, 1 Matugen, 1 detached fake-niri. Versus main: +2 skips are NativeRenderLifetimeCase's close/reopen and 48-cycle cases; both explicitly pass above. qmllint 148 files/0 errors/71 existing warnings. No existing assertions, expected cases or frozen fixtures edited.
- All production scripts/QML/config/assets/entries byte-identical to e91ca29. No extra launch/RSS sanity of identical runtime; no startup/CI/D1 work, visual/cadence/cache/power change or claimed saving. Existing compatibility adapters, dependencies and retirement conditions remain per STATE.md; no new runtime adapter.
- Laptop checklist (needs real-session check):
  1. Record theme/GPU/output context; review main/Settings/shared-helper ownership including any independent wallpaper daemon.
  2. Keep the same session/theme; after 24 and 48 normal panel cycles collect warm-24/warm-48 PSS and check whether growth settles.
  3. Collect simultaneous Settings-open PSS, close by X and confirm its two processes disappear; target <=400 MB steady / <=500 MB active.
  4. Confirm blur/sharpness/Jelly visually and complete remaining RELEASE_CHECKLIST.md hardware checks; do not declare 100% release validation yet.

## One-command deployment — 2026-10-30
- Branch `feat/oneshot-deploy`, base `e91ca29`; owner explicitly authorized reversible niri edits.
- Plan `5ec16b5`; new tests `cb5a03c`, `1239073`, `d0e73a1`, `639397c`; effective implementation `a7e24cd`; documentation `db276c1` plus this summary.
- `948af20` reverted by `142aacf` after a real niri edge check rejected JSON Unicode escapes; new regression failed first, corrected literal UTF-8 includes then passed. No existing assertion/fixture edits.
- New deploy: read-only default; Fedora packages, actual QS >=0.3.2/Region API probe, explicit COPR/private pinned source fallback; journalled shell/launcher/niri integration and conservative rollback.
- User differences are opt-in deploy/start flags; start/Settings/doctor prefer the managed verified runtime, with explicit LME_QS_BINARY precedence. Legacy installers retain behavior; settings/history bytes stay untouched.
- New adapter: verified runtime link + wrapper, retained until an owner-approved deployment migration has no consumers. Optional KDL token/node positions preserve the default API; retain while the patcher consumes them.
- Main G0: 685 passed / 0 failed / 155 skipped (840 total); qmllint 148 files, 0 errors/71 warnings.
- Before Unicode correction (`db276c1`): G0 711/0/155; G1 3/0/0; G2 4/0/0; G3 53/0/0; G4 34/0/0; G6 polling 1/0/0. These are NOT final corrected-head results.
- Corrected-head focused checks: 49 passed / 0 failed / 2 skipped (51 total); 27 new deployment contracts execute. Skips are the existing laptop-feature private-Wayland cases.
- G0's 155 skips were unchanged: 143 opt-in/private UI cases, 5 BlueZ, 5 MPRIS, 1 portable Matugen, 1 detached fake-niri. Skipped tests are not counted as passes.
- Real binaries: QS 0.3.2 offscreen API probe; niri 26.04 fresh/included config validation; private-XDG apply/repeat/rollback; literal Unicode/spaces validation. No real config/session modified.
- Sanity: 10 launches/path/arm, disposable XDG + Sway/private D-Bus, software-rendered VM, fresh per-launch cache; medians only. One collector attempt aborted before a result because /proc/.../children is unavailable; completed run uses PPid discovery.
- Preview median main/head 1626.74/1388.37 ms; Settings 1354.33/1480.51 ms: +126.18 ms, ABOVE STATE's +100 ms threshold. No second timing run or startup optimization performed.
- RSS at T+10 s, KiB main/head: preview QS 279324/280040, backend 25664/25672; Settings QS 231620/231328, backend 25632/25644. No +10% RSS flag; these are per-process RSS, not total-shell PSS.
- Owner requested conflict resolution and merging on 2026-10-30 after disclosure of the +126.18 ms VM timing flag. Proceed under that instruction; no threshold redefinition or new profiling. Final integration gates are recorded below.
- Fedora DNF/COPR transactions, fresh Fedora source compilation, privileged charge helper and hardware/session integration: needs real-session check; command selection/failure paths tested with fakes.
- Root entry followup: tests `5db1cd1`, implementation `1d00dde`; `./deploy.sh` runs the full flow, old scripts/ path forwards unchanged args/status. Docs and generated rollback commands use the root. Focused checks 36/0/0; Bash/architecture checks pass.
- Root/corrected-head G0: 715 passed / 0 failed / 155 skipped (870 total); qmllint 148 files, 0 errors/71 warnings. Three new root-entry contracts execute; skipped tests unchanged. No new runtime timing/memory measurement.
- Final integration `63304a1` onto main `102a81a`: G0 715/0/157 (872 total); G1 3/0/0, G2 4/0/0, G3 53/0/0, G4 34/0/0, G6 polling 1/0/0. Counts pass/fail/skip; disposable XDG/Sway/D-Bus, no real-session writes.
- Integration skips: the previous 155 plus two existing render-lifetime opt-ins from merged PR #37; none counted as passes. qmllint 148 files/0 errors/71 existing warnings. Both historical records retained; no assertions changed. Final following commit is docs only.
- Laptop checklist:
  1. Run deploy dry-run; inspect listed conflicts/targets and choose the actual --niri-config if custom.
  2. Apply as desktop user; add --replace only for intentionally replaced old install targets.
  3. Read report.txt/changes.diff; run niri validate and ~/.local/bin/lme-shell doctor.
  4. Log out/in; check one bar/notification server/Polkit agent and all nine shortcuts.
  5. Open Settings by Gear and launcher; confirm existing preferences, wallpaper and blur.
  6. Re-run for zero file changes; optionally test the printed rollback before further manual edits.

## Deployment probe confirmation — 2026-10-30
- Branch `fix/deploy-probe-confirmation`, base merged main `b5ffbfd`; tests `d31d2bb`, fix `ca0a415`, final docs separate.
- Root cause reproduced on unmodified real QS 0.3.2: `QT_LOGGING_RULES=*.debug=false` hides the console.log success marker even though configuration loads successfully; the installer falsely rejects it.
- Tests first: 6/0/2 (pass/failure/error) before fix, with the real muted-log and simulated receipt-success cases reproducing rejection. No existing assertion/fixture edits.
- The isolated QML probe now synchronously writes a private completion receipt; Python accepts that receipt alongside the existing console marker. Minimum version, imports, Region APIs, nonzero exit/load-error rejection and the 20-second timeout stay in place.
- Focused deployment/installation regression: 44 passed, 0 failed, 0 skipped, including two real offscreen QS cases (debug disabled succeeds; deliberately missing Region property fails).
- G0: 721 passed / 0 failed / 159 skipped, 880 total; qmllint 148 files, 0 errors/71 existing warnings. Bash/architecture/catalog/demo checks passed.
- Skips: prior 157 plus the two new real offscreen opt-ins, both explicitly run above. G0 skips are not reported as passes.
- Installer-only fix: no application QML/startup/backend behavior or persistence protocol change; no GUI gates, launch/RSS comparison, D1 work or privileged package/build operations.
- Existing console acknowledgement remains a compatibility path; retire only alongside its test/consumer migration. No new dependency, runtime daemon or polling change.
- Fedora COPR retry remains a real-machine confirmation; this diagnosis does not require another source build or package reinstall.
- Laptop checklist: update to the fix and rerun the original deployment command with installed QS 0.3.2; confirm it advances beyond the capability probe and still validates niri before applying files.

## Laptop memory workload — 2026-10-31
- Owner reports deployment complete and authorizes resuming ROADMAP with planning plus execution. Scope: release evidence, not another feature migration or speculative RAM fix.
- Branch `chore/laptop-memory-workload`, main `a9108b0`; plan `32ce33f`, tests `4b4a488`/`7b1cd6d`/`1cd112c`, implementation `bcf5fa2`; final docs separate.
- Baseline collector contracts pass 10/0/0 on unmodified main. New diagnostic contracts are N/A before the module exists; the zero-exit/stderr regression fails before its guard and passes afterwards. Existing assertions/frozen fixtures untouched.
- New opt-in stdlib CLI reuses collect/read_identity and pinned public IPC; preflights live/unique main, catalog availability and complete ownership before changing UI. No startup integration, extra backend/daemon or schema change.
- Checkpoints: steady, warm-24, warm-48, simultaneous Settings-open, optional normal-X Settings-closed; inclusive PSS budgets 400/500 decimal MB. PID/start-time continuity guards main/backend/history and the Settings pair; unknown counters never become zero/pass.
- Settings opens through the main Gear route, preserving graphics environment and selected executable; no terminal-owned Settings launch. Copied-checkout tests prove owner-environment inheritance with a sentinel, not GPU identity.
- Exclusive mode-0600 JSON records progress/errors/Ctrl-C; existing paths/symlinks refused. Mutating IPC timeouts are never replayed; ambiguous stderr fails closed. No process kill, theme/renderer/preferences/quality or A6/D1 change. Notifications become read and are announced.
- Focused collector/tool units: 26 passed / 0 failed / 0 skipped. Private Wayland native cases: 3/0/0 (20.780 s): 48-cycle CLI/normal close, existing-Settings refusal, unchanged-host Gear contract.
- Native fixture uses short .1/.2-second timings, static software UI, demo backend and real private history; functional wiring only. These numbers are NOT normal-animation warming, GPU allocation or laptop budget evidence.
- Final implementation head `bcf5fa2`: G0 737/0/162 (899 total); G1 3/0/0, G2 4/0/0, G3 53/0/0, G4 34/0/0, G6 polling 1/0/0. Counts pass/fail/skip; disposable XDG/Sway/private D-Bus.
- Skips: previous 159 plus the three new native opt-ins, explicitly exercised above. qmllint 148 files, 0 errors/71 existing warnings. Architecture/size/catalog/Bash/demo checks pass; no new dependency exception or cycle.
- Application QML/hosts/backend/start scripts are byte-identical to main; no duplicate launch/RSS sanity or startup profiling. The new process exists only for an explicit diagnostic and is excluded by the existing collector as documented.
- Unmerged `chore/laptop-memory-check` prototype is not imported or claimed green; new tests pin Gear semantics directly. This branch supersedes that experimental diagnostic without editing its assertions or classifying its old unresolved failures.
- Adapters unchanged: stable collector/public IPC retained; no new runtime adapter or retirement. Report and workflow limitations are in LAPTOP_MEMORY_WORKLOAD.md; STATE/ROADMAP/release checklist updated.
- Next: review laptop helper ownership, real warm trend and Settings exit; fix only a demonstrated retained resource, or close only the memory row when its criteria pass. Radio/capture/display/power checks still need real-session check; no release/100% claim.
- Laptop checklist:
  1. Update to this tool; close Settings; choose actual --theme liquid or smoked and keep normal GPU/outputs/media unchanged.
  2. Run python3 scripts/memory_workload.py --theme liquid --wait-close; keep screen awake and avoid input; Notifications become read.
  3. At the prompt close Settings normally; wait for Settings-closed and review the private report's helper/job scope (add reviewed --pid roots if needed).
  4. Send the five PSS lines, warm delta, theme/GPU context and all OVER/INCOMPLETE lines; complete the remaining hardware release checklist separately.

## Descriptor provider ownership pilot — 2026-10-31
- Branch `refactor/catalog-provider-ownership`, main `edcda3c`; plan `fd7543b`, tests `4fe7069`, implementation `f80b631`; final docs separate. Scope: Night Light, Idle and Keybinds only.
- Characterization on an archive of unchanged main production + new tests: 71/0/17 (pass/fail/skip), including the existing 67 focused cases and four new parity cases; 16 new capability cases N/A, one native opt-in skipped.
- Four incorrect expectations in the uncommitted test draft were corrected to the read baseline before the tests commit: empty jobs object, actionPending envelope, demo snapshot fields, and the fixture's domain-state marker. No assertion, timeout or frozen fixture from main changed.
- Descriptor backend.entry/factory references are validated for declared canonical flat scripts/ sources, containment, synchronous top-level factory and duplicate ownership. No JSON code, sys.path change or new registry; only the root resolves factories and supplies existing narrow capabilities.
- Resolution reuses imported modules and the existing three-second bounded() guard. A copied slow-import reproduction timed out before the guard; afterwards it returns the ordinary diagnostic/legacy fallback, without hanging backend startup.
- Publication is atomic: invalid/unbound references retain legacy UI plus the existing diagnostic and original pilot factories. Disabled/missing entries keep actions/controllers, as before; no settings/history deletion. Factory/action errors never retry via fallback.
- Registered actions remain 75/89 (49 sync entry calls, 26 workers); descriptor/legacy preference keys remain 79/68. Context, live/demo routing, sequences, projection and worker/controller lifetime stay unchanged on exercised paths.
- Focused final units: 87/0/0. Final copied-checkout native suite: 4/0/0 in 26.220 s with LME_TEST_LIGHT_FEATURES=1 (three existing light-feature cases + new shell/Settings provider-fault case).
- Main G0: 737/0/162; final runtime head f80b631: G0 757/0/163 (920 total), G1 3/0/0, G2 4/0/0, G3 53/0/0, G4 34/0/0, G6 polling 1/0/0. Full set run once after implementation; following changes are docs only.
- Default skips: previous 162 + NativeProviderCatalogCase.test_invalid_or_unbound_provider_settles_and_retains_legacy_navigation (private Wayland opt-in), explicitly exercised above; no skips counted as passes. Native gates use disposable XDG/private Sway/D-Bus.
- qmllint: 148 files, 0 errors/71 existing warnings. Architecture/catalog/Bash/demo checks pass; no new dependency exception/cycle; desktop_backend remains at its 1,630-nonblank-line ceiling; new helper is 32 nonblank lines.
- One sanity check, ten fresh-XDG launches per path/head on the same software-rendered private Sway machine: preview median main/head 716.72/680.36 ms; Settings 721.18/732.17 ms (+10.99). No D1 profiling or optimization claim.
- RSS KiB at T+10s (QS/backend): preview main 279668/25736 -> head 281084/25856; Settings 231320/25700 -> 231340/25840. Maximum increase 0.55%; neither sanity flag fires. These per-process RSS samples are not aggregate laptop PSS evidence.
- Adapters: original factory imports/fallback map remain for missing/broken catalog and public callers; narrow capabilities remain host-owned. Retire fallbacks/imports only with equivalent fault/withdrawal coverage and owner-approved removal. Other explicit providers remain untouched.
- Intentional new contract: descriptor backend metadata is accepted/validated; malformed/new references fail closed. No existing public IPC/CLI/settings format or visual change. No new executor/process/polling/cache/power policy; rollback needs no saved-data migration.
- Next: owner review before choosing another provider family; main laptop warm/Settings/GPU and physical release rows stay open. No further conversion or release approval implied.
- Laptop checklist:
  1. Open Night Light, Idle and Keyboard shortcuts via Settings, CLI page IDs and search; confirm order/navigation.
  2. Toggle/retry Night Light with the main shell running; check Settings reads the same actual state, then restore your preference.
  3. Pause/resume Idle and check charger profile reporting; restore your previous enabled state/timeouts.
  4. Refresh Keyboard shortcuts from your configured niri path; confirm existing entries and a known shortcut.
  5. Restart Settings/shell and confirm preferences persist; perform LAPTOP_MEMORY_WORKLOAD.md separately for real GPU/PSS evidence.

## Controller-provider catalog batch — 2026-10-31
- Branch `refactor/catalog-controller-providers`, main `5e4a4d8`; plan `6f78cd2`, tests `f04a50c`, Weather `bb09686`, restored Saver `3d5f48c`, Mirror/final runtime `74d6c5e`; final docs separate.
- Scope: existing Weather/Saver/Mirror factories selected by descriptor metadata. WeatherClient keeps async work; Saver keeps prepare/worker/journal/restore; main keeps the mirror child and Settings IPC. No controller/action algorithm change.
- Initial Saver `e393dbd` passed focused cases but failed the existing schema-only fieldset assertion (sources/backend); reverted by `f2c467d`, unchanged targeted guard passed again. Owner approved the limited two-group assertion update in `1dcf2bb` before reapplying Saver; see CONTROLLER_PROVIDER_TEST_REVIEW.md.
- Baseline before production edits: 93/0/3 (pass/fail/skip; three new family cases N/A), plus native fault fixture 1/0/0. Approved schema update passes 7/0/0 before conversion; final affected units including those seven: 103/0/0.
- Existing setup-only diffs: old provider test filters metadata to original PILOTS; native unbound fixture weather/weather_actions -> fileSearch/file_search_actions. Their assertions/timeouts stay unchanged. Only the approved device fieldset/name assertion changes; no frozen JSON edits.
- New contracts cover pure specs, exact demo contexts/results/sequences/pending, retained state/data on disable/missing/broken catalog, full six-binding identity, copied-descriptor factory selection without host edits, and atomic fault fallback.
- Descriptor/source ownership replaces legacy Saver ownership and removes mirror files from legacy Display ownership in the same commits. No file moves, new dependency exceptions/cycles, QML changes or new registry/helper/process/executor/polling/power policy.
- Registered IDs remain 75/89 (49 sync entries + 26 workers); six descriptor-selected domains cover 12 existing IDs. Preferences remain 79 descriptor/68 legacy, 147 total; index/order/bootstrap/legacy UI stay. Seven records have empty startup UI metadata, not all schema-only anymore.
- Weather-only work G0: 761/0/166. Final runtime head 74d6c5e: G0 764/0/163 (927 total), G1 3/0/0, G2 4/0/0, G3 53/0/0, G4 34/0/0, G6 polling 1/0/0. Full set ran once after all conversions; following changes are docs only.
- Final default skips equal accepted main's 163; the temporary three family N/A cases now execute. Relevant final native suite explicitly enabled: 6/0/0 in 28.415 s (catalog fault, three light-feature navigation/withdrawal, Saver UI restore/brightness, Mirror start/stop); not hardware evidence.
- qmllint: 148 files, 0 errors/71 existing warnings. Architecture/catalog/Bash/demo checks pass; desktop_backend stays at 1,630 nonblank lines and new test source at 142. Native gates use disposable XDG/private Wayland/D-Bus; no real-session writes.
- One ten-launch sanity comparison per path/head, same private software-rendered machine: preview median main/head 678.30/679.77 ms; Settings 719.62/740.40 ms (+20.78). Neither threshold fires; no D1 profiling/optimization claim.
- RSS KiB at T+10s (QS/backend): preview main 279752/27144 -> head 279136/26040; Settings 230748/25852 -> 230968/26024. Maximum increase 0.67%; per-process RSS does not close aggregate laptop PSS acceptance.
- Adapters: original imports/fallback factories, narrow capabilities, controllers and perform/perform_demo facades remain. Retire fallbacks/imports only with equivalent fault/withdrawal coverage and owner approval; no saved-data migration required to roll back.
- Existing exercised behavior stays: disabled/missing records retain actions/controllers; only existing Weather UI guards withdraw. Saver/Mirror retain legacy UI. Invalid references use the existing diagnostic/legacy fallback; registered errors never retry via legacy.
- Progress convention requested by owner: fixed ten acceptance checkpoints, eight verified in their stated scope = 80%; physical-device sign-off and reviewed warm/GPU/Settings PSS remain pending. Branch delivery is separate; further metadata coverage does not inflate the acceptance score.
- Laptop checklist:
  1. Open Weather via Gear/CLI/search; search/select a city and confirm location/unit survive Settings restart.
  2. Enable Saver, adjust brightness, then disable; verify supported low-rate mode and exact prior mode/theme/brightness restoration.
  3. With two outputs, start/stop/disconnect mirroring from shell and Settings; check the main shell owns the single mirror child.
  4. Restart shell/Settings; confirm preferences and ordinary panels/media/radio behavior remain intact.
  5. Run LAPTOP_MEMORY_WORKLOAD.md with the actual theme/GPU and review ownership/PSS; software RSS checks do not certify the 400/500 MB targets.

## Owner practical acceptance — 2026-11-01
- Owner reports tested laptop functionality behaves as expected and confirms the btop observation is the aggregate shell/process total, not separate PID values; reported normal use does not exceed 400 MB.
- Owner explicitly closes RAM and the current roadmap at 100% (10/10 checkpoints). Acceptance covers practical ordinary use; opening every feature at once is not required. The <=400 MB steady / <=500 MB ordinary-active targets are unchanged.
- This owner-approved method replaces the earlier pending warm/Settings/GPU PSS acceptance requirement. No new quantitative PSS/GPU evidence, independent per-case hardware trace or production RAM-saving fix is claimed.
- STATE/ROADMAP/release status and the optional workload guide record that decision. Prior VM overruns, PSS snapshots, gate skips and dated migration entries retain their original values/status as historical evidence.
- Documentation-only verification: G0 764 passed / 0 failed / 163 skipped (927 total), 114.141 s; qmllint 148 files, 0 errors/71 existing warnings. Default skip count unchanged; no new GUI, launch/RSS sanity or profiling round.
- Runtime/config/tests remain byte-identical to 74d6c5e. No compatibility adapter, persistence protocol, public API or user file changes; existing retirement conditions stay.
- Decision is appended to PR #42 for owner merge. It does not authorize publishing a release, further migrations or reopening broad audits; future work needs a concrete request/regression. No additional laptop run requested for this accepted milestone.

## W1 Audio/headset — 2026-11-01
- Branch `feature/audio-headset-controls`, main `5e4a4d8`; tests `4ab9e04`/`a7391a7`/`e6d3a4b`/`6a4865a`/`3c05c46`/`68fdabd`/`641a0a3`; implementation `0b76136`; docs separate.
- Owner accepted the previous roadmap at 100% and aggregate ordinary-use RAM below 400 MB; W1 is an additional workflow, not a reopening of D1/memory acceptance. W2/later work is unauthorized.
- Characterization on unchanged production: seven focused cases pass; native existing-mixer case passes. G0 761/0/164 with four new characterization cases and one native opt-in. New provider contracts N/A before implementation; no N/A reported passed.
- Adds four shell-only workers in the existing pool: audioDevicesRefresh, audioPort, audioProfile, audioRoute. Context admission, pending/sequence/emission and old volume/mute/default selectors remain.
- Catalog selects the composed audio provider via existing metadata; startup entries/schema/layout are unchanged. 79 descriptor/68 legacy preference keys; no settings-file writes, extra daemon, watcher, executor or background polling.
- On-demand bounded inventories validate Pulse server identity and PW serials. Local routing proves native/Pulse core identity and writes per-stream metadata, never equating Pulse indexes to PW node IDs. Pulse fallback must also confirm actual state.
- Bounded read-back publishes observed or explicitly unknown state; unavailable/stale/ambiguous targets fail visibly. Refresh after external changes; native-only streams remain an Advanced audio settings case. Profiles/ports require real-session check.
- Approved test edits: exact provider order/set adds audio; native routing exercises the verified metadata path and compares the other app to its observed pre-operation route (AUDIO_TEST_REVIEW.md). No timeout/golden changes. Demo projections preserve legacy launchpadJobs absence.
- Final full gates at runtime head 0b76136: G0 777/0/173, G1 9/0/0, G2 4/0/0, G3 53/0/0, G4 34/0/0, G6 polling 1/0/0. Counts are pass/fail/skip; disposable XDG/private Sway/D-Bus. G0 repeated after approved test changes: 777/0/173; native backend 3/0/0 and UI 7/0/0 re-run without skips.
- G0 skip change vs main's previous 163: seven new native audio UI cases and three private-audio cases. G1 explicitly runs six of those UI cases plus three existing startup cases. No skipped case is claimed passed.
- Additional isolated UI/PipeWire run: 7/0/0, including actual UI-to-stream routing. Owner-approved native backend revisions applied: private backend suite 3/0/0, including explicit-client routing and other-stream independence; raw Pulse-only moves are not claimed reliable. Runtime was unchanged until the later merge audit below.
- qmllint 151 files, 0 errors/71 existing warnings; architecture/catalog/size/Bash/demo checks pass. No new dependency exceptions/cycles; desktop_backend stays 1,630 nonblank lines; new source files stay below 250.
- Once-per-branch sanity, 10 launches/path/head: preview main/head 693.13/677.95 ms; Settings 736.78/739.81 ms (+3.03). Software-rendered private Sway; medians only, no D1 optimization claim.
- RSS KiB at T+10s (QS/backend): preview 278436/27160 -> 281832/26064; Settings 230864/25840 -> 231220/26068. Largest increase 1.22%; neither sanity flag fires. Per-process RSS is not aggregate laptop PSS.
- Adapters: AudioCapabilities/provide_audio import facades and descriptor fallback remain; retire only at zero consumers plus owner-approved equivalent fault coverage. Demo launchpadJobs exclusion retires only after an approved API/fixture change.
- Intentional additive behavior: ports/profiles/live-stream destinations, manual/open refresh and inline observed errors. No LME per-app routing database or automatic profile/default policy; system WirePlumber may remember routes independently. Existing public APIs/formats remain compatible.
- Merge audit: integrated main 075329e in 44b8c54, retaining all seven provider bindings and both migration histories; owner approved the controller test expected-set addition. Audit contracts e192ca2 cover timeout recovery, server restart, partial metadata failure and reused sink indexes (4/0/0).
- Found/fixed in faf3664: native pactl ports use availability strings, not profile available booleans. Three new cases fail before and pass after; unplugged ports are disabled/rejected. Copied-checkout observer also lost audio completion to notificationSave; deterministic native regression fails before and passes after, with existing assertions/timeouts unchanged (eeeada4).
- Pre-fix full run stopped after G0 788/0/173 and G1 9/0/0; not a complete gate pass. Earlier combined native run was 7/1/0 due to the reproduced observer race. After correction, combined audio/provider-fault/observer native suite 9/0/0 and private backend 3/0/0; final full gate results follow. No repeat launch/RSS round: reuse this branch and main's completed sanity checks; no new startup work/process/resources.
- Final integrated head faf3664 gates (pass/fail/skip): G0 791/0/174, G1 9/0/0, G2 4/0/0, G3 53/0/0, G4 34/0/0, G6 1/0/0. G0 skips: main 163 + ten audio native cases + one observer opt-in; native cases exercised separately as above. qmllint 151 files, 0 errors/71 existing warnings; no new architecture exceptions/cycles.
- Laptop checklist (needs real-session check):
  1. Open Control Center -> Audio, Refresh; compare devices, profile and current physical input/output ports.
  2. Select headset/speaker ports and playback/call profiles; verify actual sound/mic and the read-back label.
  3. Play two apps; move one to headphones and leave the other on speakers; confirm each destination.
  4. Unplug/reconnect during use; Refresh; verify a clear error/actual state and no stuck pending or wrong target.
  5. Check existing volume/mute/defaults and Liquid/Smoked/Saver/reopen behavior; restart and check ordinary RAM.
  6. Disable the audio index entry in a backed-up test checkout: addon disappears, old mixer/layout/settings remain.

## Launcher application lifetime fix — 2026-11-01
- Branch fix/launcher-gio-lifetime, main bcbb359; regression tests 0e360af, runtime 4a0fdd0; tests restored within the cap in e19b0d5 after reverting the first test commit in 571d93e. Docs separate; no new workflow/migration authorized.
- Reproduced with real Gio/private D-Bus and an inert desktop app: gio launch inherits stdout/stderr pipes into the app; the control runner waits three seconds and kills the group. Native reproduction returns gio timed out in 3.107 s; the dummy app is killed. No real Firefox/profile or user session touched.
- Existing desktop-entry/window characterization: 8/0/0 on unchanged production. Two new unit regressions and one native lifetime regression fail before the fix, then pass after it; no timeout relaxation.
- Fix: the existing window provider uses runner.spawn([executable('gio'), 'launch', known_desktop_path]). Terminal choice, validated app ID/path, literal-argv fallback, history opt-out, demo/settings admission, result/sequence and desktop metadata remain.
- Success acknowledges dispatch to Gio, as with other detached app/file paths; later application startup/crashes are outside the control result. OS spawn failures still report an error and do not record usage/retry via fallback. No new daemon/helper/worker, preferences, polling/cache/power or shared-runner timeout changes.
- Owner-approved assertion updates pin no spawn for invalid IDs and detached Gio for a known entry. Frozen sync-windows JSON changes only calls/spawns in 20 shell/live observations; reverse transformation equals original JSON. Messages/sequences/other commands/demo/Settings rows unchanged.
- Initial G0 stopped at architecture before units: test_backend 488 > 486 nonblank lines. Reverted the responsible test commit; retained identical approved assertions on existing lines, cap 486. Prior interrupted run is not a full passing gate set; no size policy was raised.
- Focused final units: 20/0/3; three skipped UI cases explicitly enabled separately: 3/0/0. Real Gio/native lifetime: 1/0/0 (3.248 s), app alive after the old deadline and runner.close(); owned commands pending remains empty.
- Final full gates at e19b0d5 (runtime 4a0fdd0): G0 793/0/175, G1 9/0/0, G2 4/0/0, G3 53/0/0, G4 34/0/0, G6 1/0/0. Counts pass/fail/skip; G0 skips are main 174 + one new native Gio opt-in, explicitly exercised. qmllint 151 files, 0 errors/71 existing warnings; architecture/catalog/size/Bash/demo checks pass. Disposable XDG/private Sway/D-Bus.
- One sanity check, ten launches/path/head: preview main/head 678.49/678.06 ms; Settings 739.81/742.63 ms (+2.82). RSS KiB T+10s (QS/backend): preview 279524/27348 -> 279776/26232; Settings 231416/26148 -> 230984/26140. Maximum increase <0.1%; no flag. Software-session per-process RSS is not aggregate laptop PSS evidence.
- Adapters unchanged; existing WindowCapabilities and registry facades retain their zero-consumer/owner-approved retirement conditions. No source move, new dependency edge/cycle or data migration. Previous roadmap practical acceptance stays 100%; this is a separate reported bugfix.
- Laptop checklist:
  1. Update to the fix and restart the shell normally; keep one main instance.
  2. Close Firefox normally, open it through Launcher and leave it running beyond ten seconds; confirm no gio timeout/forced close.
  3. Launch Firefox again while open; check app ranking, a terminal desktop entry and file opening still work.
  4. Restart the shell with Firefox open; confirm the app remains. If it still exits, launch firefox in a terminal and retain its own error output.


## W2 — Saved network connections and confirmed hotspot — 2026-11-01
- Branch feature/network-connections from main 4e5fbf1; plan 6a94d10, characterization/contracts 743ef07/56f659a, backend 83b8839, UI/retry/bounds 3b790c6; native contracts 86c6b33/f74ec5b and focused follow-ups. Docs separate; owner merges.
- Before runtime: unchanged-main Wi-Fi/auth/control characterization 33/0/0 plus two startup/registration contracts passing; 13 new provider contracts explicitly N/A before implementation, native UI N/A until present. Golden fixtures unchanged.
- Recorded main G0 793/0/175; backend checkpoint 818/0/175; affected UI checkpoint G0 819/0/181, G1 9/0/0. Final units 67/0/0 include 27 new network contracts/boundaries and existing Wi-Fi/control/provider tests.
- Final gates on runtime 3b790c6: G0 820/0/181, G1 9/0/0, G2 4/0/0, G3 53/0/0, G4 34/0/0, G6 polling 1/0/0 (pass/fail/skip). Full set run once in disposable XDG/private Sway/D-Bus; no real session/config/network touched.
- G0 skips: main's 175 existing opt-ins plus six W2 NativeNetworkCase cases, exercised explicitly on final runtime: 6/0/0. Fake NM CLI, real backend/runner/workers; no claim of hardware, keyring/plugin/agent or shared-Internet validation.
- qmllint 153 files, 0 errors/71 existing warnings; catalog/architecture/size/Bash/demo checks pass. No dependency exceptions/cycles; desktop_backend remains 1,630 nonblank lines, new sources <=250. Schema stays 147 keys (79 descriptor/68 legacy).
- Only existing expected-set edit is owner-approved addition of wifi to provider BINDINGS. Native fixture searches the Qt Overlay and visible controls, waits for refresh ownership; assertions/timeouts/frozen fixtures retained. A repeated hotspot review exposed stale-plan publication; UI now waits for its final successful result.
- Discovery: backend-only wifi descriptor composes old WifiCapabilities/provide with ConnectionsCapabilities/provide_connections; six new workers and one sync cancel use the existing two-worker pool/completion publisher. Registry 86/100 IDs (50 sync +36 workers); no daemon, monitor, executor, preferences or polling/power change.
- Data: exact UUID/device/activation path plus bus/NM epoch; fresh secure-AP plan token; literal argv; secret-free bounded metadata (64 profiles/128 KiB). Read-back gates success; auth/plugin errors are sanitized. Cancellation stops only the new attempted activation and retains ownership through observed cleanup.
- Intentional new UI: lazy VPN/WireGuard/Ethernet/saved-hotspot view in Wi-Fi/Devices; IP/DNS editing uses the existing system editor. Mutations close panels for external agents; retry retains the selected adapter only within the same NM epoch. AP active does not claim Internet or automatic Wi-Fi restoration.
- Adapters: existing wifi_action/import/WifiCapabilities/provide and descriptor fallback remain until zero consumers plus owner-approved retirement. Disabled/broken catalog hides W2 UI; legacy Wi-Fi/actions, saved NM profiles and settings/history bytes remain. No page/bar/tab order or saved IDs change.
- One sanity, ten cold launches/path/head vs main 4e5fbf1: preview 672.46 ->675.46 ms; Settings 744.23 ->742.68 ms. RSS KiB T+10s (QS/backend): preview 280292/27336 ->282396/26540; Settings 222908/26148 ->231680/26524. Largest increase 3.94%; no +100 ms/+10% flag. Software VM per-process RSS is not aggregate laptop PSS.
- Practical old roadmap remains owner-accepted 100%; W2 implementation/VM verification is separate from physical-network acceptance. Guide: NETWORK_CONNECTIONS.md. W3+ not started; no merge performed.
- Laptop checklist (needs real-session check):
  1. Restart the updated shell; open Wi-Fi and Devices → VPN, Ethernet & hotspot; refresh and check saved profiles/adapters.
  2. Connect/disconnect a saved VPN/WireGuard; check nmcli connection show --active and keyring/agent/plugin behavior; errors must clear pending.
  3. Choose the correct Ethernet profile/adapter, edit IP/DNS, refresh; other adapters must remain connected.
  4. Review hotspot while on Wi-Fi: cancel preserves it; confirm explicitly disconnects the warned connection; verify AP and Internet separately.
  5. Cancel an activation, reopen and retry on the same adapter; stop hotspot and reconnect Wi-Fi explicitly if needed.
  6. Disable catalog wifi in a disposable copy: W2 hides, legacy Wi-Fi works, saved profiles/settings stay; re-enable restores access.

## M1 — Correct trio and bounded startup diagnostics — 2026-11-05
- Branch fix/audit-gate-settings-backend; M1 P-01…P-06 only. P-01 saves only when a persisted field changes; P-02 keys notifications on the feature record and retries a latched catalog failure on a clean backend verdict; P-03 quits the preview after a 10 s screenshot deadline; P-04 redirects live stderr to a rotated state log; P-05 logs launcher replies and leaves a listed instance open; P-06 fixes status precedence, surfaces `ok:false`, and warns once per malformed-snapshot streak.
- `./scripts/check.sh` 1018 passed / 0 failed / 184 skipped; six new focused cases pass. With owner approval the existing launcher sequence gained the pre-kill `list --json` call; an empty list still kills and relaunches.
- Verified after installing the gate tools: G0 completed with 834 passed / 0 failed / 184 skipped and qmllint 153 files with 0 errors and 0 warnings; G1 passed 9 / 0 failed / 0 skipped. The start-log case clears `LME_SHELL_DEMO`/`LME_SHELL_PREVIEW`, and the gate runner now counts indented `subTest` skips instead of misreporting a skip-parse failure. Preview deadline, log path/rotation and launcher replies still need a real-session check.
- Behavior: transient-only history changes do not save because the payload excludes them; errors always reach the banner; the catalog error appears once and then only in the log; live start output goes to `$XDG_STATE_HOME/lme-shell/log/lme-shell.log` with two rotations, while demo/preview keep terminal output.
- No new dependency, daemon, polling/cache change, source move or architecture cycle. ShellState stays at the 250-nonblank cap.

## M2 — Durability and installer defaults — 2026-11-05
- Branch fix/m2-durability-installer; P-07 and P-09 only; P-08 skipped as a non-issue.
- P-07: `storage.locked` and `Preferences.update` use a non-blocking 2 s `flock` loop; `write_json` and `Preferences._write` fsync the parent directory after `os.replace`. Timeouts surface as `TimeoutError`/`CommandError` with the path; rename or directory-fsync failures surface without a retry loop.
- P-09: `install.sh --replace` accepts links and empty directories only; regular files and non-empty directories such as `~/.config` are refused before any backup. The ZIP→Git bootstrap moves its old source to the timestamped backup itself, then calls the stricter installer. README/INSTALL/DEPLOYMENT/TROUBLESHOOTING updated.
- Tests: new `test_storage_durability.py` (five cases); install/updater fixtures cover non-empty refusal, linked replacement, empty-directory backup and bootstrap restoration. Existing fsync-event and non-empty `--replace` assertions updated with owner approval.
- G0 completed with 840 passed / 0 failed / 184 skipped; qmllint 153 files with 0 errors and 0 warnings. No QML changes, so no G1/G2.
- No new dependency, daemon, polling/cache change, source move or architecture cycle; `desktop_backend.py` stays at its 1628-nonblank ceiling.

## M3 — Diagnosability and docs hygiene — 2026-11-05
- Branch fix/m3-diagnostics; P-10, P-11 and P-12.
- P-10: Theme validates glass controls, palette lists, the token catalog and the custom palette; malformed files keep safe defaults, warn once per distinct message and expose `themeDiagnosticsText` in About.
- P-11: `OSDManager.outputName` falls back from a missing named/`all` output to the focused output, panel screen and then the first screen; the saved preference is untouched.
- P-12: `ARCHITECTURE_AUDIT.md` carries a superseded header, the README indexes the audit docs and VALIDATION has a six-row manual-check matrix covering all ten `unverified` claims.
- Tests: new `test_theme_osd_guards.py` mutates a copied config and asserts safe defaults/diagnostics plus fallback selection. G0 completed with 842 passed / 0 failed / 184 skipped; qmllint 153 files with 0 errors and 0 warnings. G1 passed 9 / 0 failed / 0 skipped.
- No visual/layout change, new dependency, daemon, polling/cache change or architecture cycle. Hardware matrix rows need owner/laptop checks.

## M4 — Runtime efficiency — 2026-11-05
- Branch fix/m4-runtime-efficiency; P-13, P-14 and P-15 only.
- P-13: backend snapshots carry `revisions` for apps/niri/preferences/launcherUsage. `qml/services/SnapshotIdentity.js` reuses the previous section when the revision matches; missing revisions keep the old JSON comparison, and dragging still pins niri.
- P-14: `scripts/niri_events.py` owns `niri msg` parsing and a cache fed by the already-running event stream (workspaces, windows, focus, urgency, layouts). Unknown/malformed/out-of-order events invalidate it and the next poll reseeds from `niri msg`; the cache is used only while the stream is connected, so a failed or stopped stream keeps today's polling path. This is the owner-requested 2026-11-05 A6 cache exception; no polling cadence or power policy changed.
- P-15: measured, no code change. Three read-only live samples of quickshell measured 11.8/11.8/11.7% of one core; a disposable private-Sway A/B measured 0.4% with MediaAmbient stopped and 92.0% with it running (software RHI exaggerates the absolute value). The drift loop is the dominant cost and no zero-visual frame-work removal was proven, so all 12 shapes and motion math stay. Real niri/Radeon soak is a hardware check.
- Tests: `test_niri_events.py` (6), `test_backend_revisions.py` (1), `test_snapshot_identity.py` (2 offscreen QML). G0 851 passed / 0 failed / 184 skipped, qmllint 153 files 0/0; G1 9/0/0; G6 1/0/0. G2/G3/G4 reproduce the identical 4/4/4 baseline failures on clean main (missing `wtype`, Sway/portal window checks), so they are not branch regressions.
- Startup: 10 cold launches per kind, main vs head medians — preview 1.001→0.993 s, Settings 0.991→1.010 s. RSS at 10 s (PSS medians): preview QS 255,863→258,798 KiB, backend 24,274→24,263 KiB; Settings QS 201,285→202,749 KiB, backend 24,232→24,255 KiB. All deltas are under +10%.

## P-16 · IME indicator (2026-11-05)
- Branch `feat/p16-ime-indicator`, default-off fcitx5 indicator + change OSD.
- New `scripts/ime_actions.py`, `ImeState`/`ImeModule`, `imeIndicator` preference, OSD text mode.
- Backed by tray identity + consumer-gated `fcitx5-remote -n`; added `fcitx5-remote` to TOOLS.
- Config/feature registration; frozen fixture/assertion updates approved.
- DMS attribution added to `THIRD_PARTY.md`. G0 1035/0/184; qmllint clean.

## Equalizer · optional Serpantinum daemon (2026-11-05)
- Branch `feat/equalizer`, default-disabled external `serpantinum-audio` integration.
- Added `eqStart`, `eqStop`, `eqStatus`, `eqApply` actions and Equalizer settings page.
- Uses only the published `ctl` command protocol; no DSP/daemon code is vendored.
- AGPL notice documented in THIRD_PARTY.md and third_party/Serpantinum-NOTICE.
- G0 unit slices pass; native GUI still needs a Wayland G1/G2 check.

## Native lock screen · Phase 0 groundwork (2026-11-13)
- Branch `feat/native-lock-screen`: the approved port of iNiR's lock module begins (plan in the owner's agent-collab).
- Inert env-gated `LockState` singleton: demo off or `LME_SHELL_LOCK_ENABLED=0` disables every entry point; no session-lock/auth code before Phase 1. Planned IPC contract as stubs.
- Vendored `config/pam/fprintd.conf` (dormant — no reader on this machine) and `scripts/keyring_unlock.sh` (GPL-3.0-only, no caller until Phase 3); iNiR lock-module credit in THIRD_PARTY.md.
- Engine cases in the local tests set (`tests/test_native_lock.py`): real-Quickshell PAM proof (pam_permit → Success, pam_unix wrong password → Failed) plus inertness under demo/env gates.
- Real machine: lock cases 9/9; full G0 1333 tests OK (skipped=188); G1 6/3/0 with the 3 audio-headset failures reproducing identically on clean main (disposable-session audio stack), so not a branch regression.
- Phase 1 (session-lock surface, `lock.*` IPC, keybind switch, swaylock fallback) starts after review.

## Native lock screen · Phase 1 core (2026-11-13)
- Branch `feat/native-lock-core`: LockState becomes the mechanism (150ms debounce, `secure/locked/activating/unlocked` status, v2 recovery file surviving shell restarts inside one compositor session, keyring unlock, focus heartbeat, `lock` IPC target, native-router ownership of the PowerMenu `lock` action; `lock_actions.py` stays the A/B fallback until Phase 4).
- `qml/features/lock/` (auto-owned feature folder): `LockMechanism` (the WlSessionLock object, hosted by shell.qml so qml/services stays feature-free), `LockSurface` (clock/login views, any-key capture, Esc, Ctrl+Enter, focus machinery), `LockWallpaper` (blurred session wallpaper, cache:false), `LockLoginView` (password card + shake + power buttons riding targetAction).
- Super+L flips from `swaylock --color 22212c` to `quickshell -c lme-shell ipc call lock activate` (config/niri/media-keys.kdl).
- Engine cases split into tests/test_native_lock{,_state,_ipc}.py (contracts, PAM seam incl. LockContext auth, gated state machine + recovery, IPC round-trip via the real CLI, opt-in live-compositor case under disposable Sway). Phase 0 assertions updated to the iNiR IPC contract (gated sessions report `unlocked`); one shell.qml comment condensed (ceiling ratchet 305→304).
- Real machine: lock engine cases 21/21 offscreen + the live-compositor case (disposable Sway, `LME_TEST_LOCK_WAYLAND=1`) — `activate` engages ext-session-lock, `deactivate` releases. Full G0 1346 tests OK (skipped=189). G1 6/3/0 and G2/G3/G4/G6 4·7·5·1 failures — every failing test reproduces the IDENTICAL set on clean main (missing wtype/portal checks and the disposable-session audio stack), so no branch regressions.

## Niri integration: one source fragment (2026-11-13)
- Branch `refactor/niri-single-fragment`: `config/niri/lme-shell.kdl` is now the single source (startup, settings window rule, panel binds, laptop media keys with `allow-when-locked`, Super+L lock, screenshot-studio Print binds, the marked blur section + budget). The old `media-keys.kdl`/`capture-keys.kdl`/`popup-blur.kdl` are deleted (byte-exact archives in `tests/niri_legacy/`, pinned by `deploy_niri.LEGACY_DIGESTS`).
- `deploy_niri.fragment()` renders the managed fragment from that source instead of its own generator: it swaps the startup line for the deploy wrapper, rewrites shell-IPC spawns through the wrapper (`toggle` keeps its case; `lock`/`capture` go through a new `lme-shell ipc` wrapper case), trims the blur section on niri < 26.04 and drops the budget block when the user already has one. Conflict keys now come from parsing the source (panels + media + lock + captures), not a parallel dict.
- Why: the machine had five external KDL files next to config.kdl — four stale manual copies (three byte-identical, one customized, none included), a duplicate `include lme-shell-deploy.kdl` line, and a Super+L keybind that lived only in a file niri never loaded. One rendered fragment plus one include removes the whole class.

## Idle/suspend rewiring: the native lock owns sleep (Phase 2, 2026-11-14)
- Branch `feat/idle-native-handshake`. The swayidle argv now drives the shell's native lock: the idle lock timeout runs `idle_control.py lock` (native activate, swaylock fallback), `before-sleep` runs the new `prepare-sleep` handshake (swayidle holds logind's delay inhibitor while the command runs — but a delay inhibitor only delays: logind ignores it after `InhibitDelayMaxSec` (default 5s; man swayidle 1.9, man logind.conf, verified on the machine) and the command continues after resume, so the handshake runs on a 4s deadline budget — fast-failing IPC retries across the boot window, a hung IPC falls back inside the window, deactivate-before-swaylock so two session-lock clients never stack, request restore on a failed fallback — and its exit code only reports an unprotected session, it cannot cancel the sleep), `after-resume` runs the new `resume` action (power-on-monitors + `lock focus`, since niri drops lock-surface focus after resume), and `timeout … suspend` is a plain `sleep` (the `--lock` flag is gone — the handshake owns lock-before-sleep).
- iNiR Idle.qml's `effectiveLockTimeout` is ported: with suspend and lock-before-sleep on, the idle lock engages 5 seconds before the suspend timer when the configured lock timeout is disabled or would fire later.
- `requiredNames` drops the swaylock requirement (the native lock is primary); `lock_session(suspend=…)` skips swaylock when `lock status` reports the native lock engaged (the lock-screen Suspend button no longer stacks a second locker).
- Review audit (2026-11-14, opencode agent, folded into PR #149 before merge): the first wording of this entry claimed a failed handshake 'aborts the sleep' — wrong mechanism. Verified against the installed man pages: before-sleep only delays within the inhibitor window; exit 1 releases the inhibitor and the sleep proceeds (on this machine every failure path still protects via the blocking swaylock fallback). Corrected everywhere and hardened the budget: a hung IPC previously burned up to ~31s of retries, falling back only after resume; the shared 4s deadline now decides inside logind's 5s window.

## B3-1 kitty palette sink — external apps get the live palette (2026-11-22)
- Branch `feat/b3-kitty-sink`. The wallpaper palette now renders to kitty too: `scripts/sink_files.py` (managed `kitty.conf` include block: one `# BEGIN/END lme-shell palette (managed)` block, exactly one include line, one-time backup, drift status) + `scripts/palette_render.py` (21-key text renderer with WCAG foreground/cursor/selection/base contrast enforcement, bright-variant lightness rules) + `scripts/palette_sinks.py` (latest-wins async sync, `kitty +runpy` `accumulate_bad_lines` validation, SIGUSR1 reload of running windows, status projection, undo). `kitty` joins the `command_runner` allowlist.
- Preferences: `paletteSinkKitty` (master) + `paletteSinkKittyInclude` (consent; backs up `kitty.conf` once to `~/.local/state/lme-shell/kitty.conf.backup`). Writers (wallpaper apply with follow on, palette sync/apply, preset apply, LME Dracula reset, "Apply now") call `palette_sinks.request_sync()`; identical renders are detected and skipped.
- Settings → Wallpaper → "External app colors": switch, muted status (include state / file / last-apply digest + pids / error, "status unavailable"), Add include / Apply now / Undo buttons, all guarded like the palette card.
- Architecture: the three new scripts are `sharedFiles` (legal cross-feature deps); `validate_palette` moved to `desktop_features.py`; the real import cycle (`wallpaper_palette → palette_sinks → palette_render → wallpaper_palette`) is broken, `check_architecture.py` exits 0; recorded ceilings adjusted (`architecture.json` +2 `largeFiles` entries). `desktop_backend.py` net 0 nonblank.
- Docs: `docs/PALETTES.md` (new user doc), `docs/STATE.md` line, `docs/WORKSPACE_MAP.md` refresh.
