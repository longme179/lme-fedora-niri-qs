# Workspace Map — LME Shell (`lme-fedora-niri-qs`)

> Relationship layer on top of existing docs. Read with:
> - [`AGENTS.md`](../AGENTS.md) — working rules, layout/dependency rule, commands.
> - [`docs/ARCHITECTURE.md`](ARCHITECTURE.md) — contracts (catalog, action registry, settings schema).
> - [`docs/STATE.md`](STATE.md) — current status, adapters/retirement, gate rules.
> - [`docs/CONFIGURATION.md`](CONFIGURATION.md) — user-facing config details.

## 1. Header
| Field | Value | Evidence |
|---|---|---|
| Current baseline | `main` post PR #220 (`71.5%` QML-side runtime); refresh graph with `python3 scripts/check_architecture.py` | `[verified]` `docs/STATE.md` |
| Map date | 2026-12-08 | `[verified]` |
| Static graph tooling | `scripts/check_architecture.py` (stdlib, literals-only imports/URLs, informational language-mix counter since Q0; source-size ceilings removed 2026-11-24) | `[verified]` `scripts/check_architecture.py` |
| Greppable tags | `REL:`, `INVARIANT:`, `GOTCHA:` — `grep -rn 'REL:\|INVARIANT:\|GOTCHA:' qml scripts *.qml` | `[verified]` repo tags |

## 2. Overview
`lme-fedora-niri-qs` is a Fedora + niri desktop shell: a Quickshell QML UI (`shell.qml`, `settings.qml`, `settings-demo.qml`) plus an unprivileged Python JSON-lines backend (`scripts/desktop_backend.py`) and domain/action modules. `[verified]`

Main layers: root entries → `qml/{bar,panels,components,services,settings,theme,auth,features/lock}` (UI/service composition) → `scripts/` core infra (backend, action registry/providers, command runner, storage, `prefs_store.py`, catalog/schema, deploy/check gates) → `scripts/` domain families (audio/network/display/power/media/capture/personalization/palette sinks/etc.) → `scripts/perf/` (CPU/frame verdict harness) → `config/*.json` (feature index, descriptors, layout/theme/preferences/motion fragments) → `ci/` + `ci/unit/` (automated CI checks) + local `tests/` (untracked working set). `[verified]` `config/architecture.json`, `AGENTS.md`

IPC boundary: QML `ShellState` spawns `desktop_backend.py` and exchanges JSON-lines requests/results over stdin/stdout; action dispatch uses `ActionRegistry`/providers with host-owned worker scheduling and completion publication. Since Q1, read-only state for audio/microphone/battery/power-profiles/bluetooth/network-summary is served natively (`AudioState`/`PowerState`/`BluetoothState.sectionFor`/`NetworkState` via `NativeState.merge` into `ShellState.system`, reference-stable through `SystemMerge.js`); since Q3 the write families route natively in real sessions through the family router in `ShellState.run` (`nativeOwner` fan-out to Network/Audio/Bluetooth/PowerState `canRoute`/`perform` with a context carrying the merged system, pending settled locally via `ActionPending.settled`): the six wifi action names (`NetworkState.perform`) plus the audio/backlight controls (`AudioState`, PwNodeAudioIface writes + brightnessctl Process), bluetooth radio/device writes (`BluetoothState`, adapter/device property writes) and chargeMode (`PowerState`, the pkexec helper argv) — with the registries as fallback (rfkill-blocked bluetooth enables use the backend's unblock path; no-native-backend sessions fall back for canonical errors); the backend still emits those sections and serves as fallback during the A/B window (`DEPRECATED(Q1->Q6)`/`DEPRECATED(Q3->Q6)` in `desktop_backend.py`). `[verified]` `qml/services/ShellState.qml:19,160-211`; `qml/services/NativeState.qml`; `scripts/desktop_backend.py:1122-1138`

Validation battery (read-only/isolated as used here): `python3 scripts/check_architecture.py`; `./scripts/check.sh`; `PYTHONPATH=scripts:tests python3 -m unittest discover -s tests -p 'test_*.py'` (AGENTS placeholder differs; `check.sh` uses `python3 -m unittest discover -s tests -v`); `./scripts/run-gates.sh --gates G0` (disposable XDG/Sway/D-Bus/qmllint). `[verified]` `AGENTS.md:60-72`, `scripts/check.sh`, `scripts/run-gates.sh:2-3,36-50,83`

## 3. Mermaid mindmap (module/function view)
```mermaid
mindmap
  root((LME Shell))
    Entries
      shell_qml
      settings_qml
      demos
      start_settings_deploy
    QML
      bar
      panels
      services
      settings_ui
      components
      theme
      auth
    PythonCore
      desktop_backend
      backend_actions
      command_runner
      storage
      feature_catalog
      settings_schema
      deploy_chain
      gates_checks
    PythonDomains
      audio_pipewire
      network_wifi
      display_niri
      power_battery
      capture_recording
      clipboard_launcher
      personalization
    Config
      features_json
      descriptors
      control_grid
      architecture_policy
      theme_tokens
    Tests
      unit_contracts
      fixtures_helpers
      migration_gates
    AssetsDocs
      assets
      docs
      third_party_vendored
```
`[verified]` module names reflect repo directories/files; mindmap is conceptual grouping.

## 4. Mermaid flowchart LR (module-level edges)
```mermaid
flowchart LR
  ShellQML[shell_qml] -->|imports| Services[qml_services]
  ShellQML -->|bootstrap| FeatureBoot[FeatureBootstrap]
  Services -->|JSONL stdin| Backend[desktop_backend]
  Backend -->|snapshot result| Services
  Backend -->|dispatch| ActionReg[backend_actions]
  ActionReg -->|providers| DomainAct[domain_action_modules]
  DomainAct -->|CLI D-Bus| ExtSvc[external_services]
  Backend -->|uses| Runner[command_runner]
  Backend -->|uses| Storage[storage]
  Backend -->|catalog schema| Catalog[feature_catalog_schema]
  Catalog -->|reads| Config[config_json]
  Services -->|reads| Config
  Deploy[deploy_py] -->|stages| Niri[niri_integration]
  Deploy -->|runtime files| Runtime[runtime_state]
  Gates[check_run_gates] -->|runs| Tests[tests_migration]
  Gates -->|validates| Arch[architecture_policy]
```
`[verified]` edges correspond to: `shell.qml:19`, `ShellState.qml:158,171,230`, `desktop_backend.py:553-554,1341-1342,1638`, `backend_actions.py`/providers, `command_runner.py`, `storage.py`, `feature_catalog.py`/`settings_schema.py`↔`config/*`, `deploy.py` chain, `check.sh`/`run-gates.sh`/`tests/migration_checks.py`.

## 5. Module index (module-level)
| Path/module | Role | Entrypoint(s) | Depends on | Depended by | Config/env involved | Evidence |
|---|---|---|---|---|---|---|
| Root entries | Live/settings/demo QML surfaces | `shell.qml`, `settings.qml`, `settings-demo.qml` | `qml/services,theme,components,panels,auth,features/lock` | user launch scripts, tests | `LME_SHELL_PREVIEW`, screenshot env, demo flags | `[verified]` `shell.qml`, `settings.qml`, `settings-demo.qml` |
| `qml/bar/` | Bar modules/registry/gestures/surfaces | `Bar.qml`/`BarModule.qml`/registry | services, components, theme, catalog/control ids | `shell.qml`, panels | `config/control-grid.json`, bar prefs | `[verified]` `qml/bar/*`, `config/control-grid.json` |
| `qml/panels/` | Feature panels/islands/popups, retained panel stage | panel components loaded by shell/catalog; `PanelStage.qml` = PageHost keyed by `ShellState.panelKind` (LRU 4) | services, components, theme | shell, bar, feature catalog | feature IDs, action names, prefs | `[verified]` `qml/panels/*`; `ControlDashboard.qml` anchors; `PanelStage.qml` header REL |
| `qml/components/` | Shared controls, motion, glass, shaders/helpers, retained-page host | reusable QML/JS components; `PageHost.qml` keyed Loader cache (`resolve`, `active`, LRU `maxPages`) | theme, services (selective) | all QML layers (high fan-in); SettingsView/ControlCenter/PanelStage | theme tokens, liquid-glass config | `[verified]` graph fan-in: `LabelText.qml`, `LiquidButton.qml`; `PageHost.qml` header REL |
| `qml/services/` | Singletons/state bridges (backend, catalog, notifications, clipboard, media, native state, etc.) | `ShellState.qml`, `FeatureCatalog.qml`, `NativeState.qml`+`AudioState`/`PowerState`/`BluetoothState`/`NetworkState` (Q1 native sections), `LauncherState`+`MonitorState` (Q2 native files), `NetworkState` wifi lists/actions + `AudioState`/`BluetoothState`/`PowerState` write legs (Q3 family router) + `AudioDeviceState`/`NetworkInventoryState` inventory legs with `CommandRunner.qml`/`Digest.js`/`AudioDeviceModel.js`/`NetworkModel.js`/`NetworkPlans.js` (Q3 final leg) + `WindowState`/`NiriState`/`NiriIpc`/`KeybindsState` with `NiriModel.js`/`KeybindsKdl.js`/`KeybindsModel.js` (Q4 session families — niri IPC over `Quickshell.Io.Socket`) + `DisplayState`/`MirrorState`/`NightLightState`/`IdleState` with `DisplayModel.js`/`NightLightModel.js` (Q4 legs 2-3 — display/mirror refresh, the wlsunset/swayidle daemon ownership) + `StorageState` (Q6 leg 1+2a: `--read --ensure`, `--op` appearance/palette/transfer, `FileView` watcher) + `RecordingState` (Q6 leg 2a: `screen_recording.py --run` supervisor) + `SessionState` (Q6 leg 2a: `suspend`/`reboot`/`poweroff`/`logout`/`openSettings`/`desktopEdit`) + `LockState`+`LockContext` (native lock screen Phase 1: gated state machine, `lock` IPC target, v2 recovery file, keyring unlock, native router owner for the PowerMenu `lock` action; `LockContext` is the shared non-singleton auth context), workers | Quickshell Io/Services (Pipewire/UPower/Bluetooth/Networking since Q1; DesktopEntries/FileView since Q2; one-shot Processes since Q3), config, Python workers | bar/panels/settings/components | `config/features.json`, `control-grid.json`, backend protocol, MPRIS/niri/env | `[verified]` `ShellState.qml:19,158,171`; `qml/services/NativeState.qml:26-40`; `FeatureCatalog.qml:154` |
| `qml/settings/` | Settings host/pages/registry/cards | `settings.qml`, `SettingsApplication/View/Registry`, `WallpaperPage.qml` (Material palette + "External app colors" card); View retains pages via PageHost LRU 6, Application lingers `LME_SETTINGS_LINGER_MS` | services, components, catalog | settings app, page CLI | page IDs, `legacyIndex`, prefs schema, linger env | `[verified]` `SettingsView.qml:3`, `SettingsRegistry.qml` REL tags, `SettingsApplication.qml` header |
| `qml/features/lock/` | Native lock screen feature (Phase 1) | `LockMechanism.qml` (WlSessionLock ownership + fallback release, hosted by `shell.qml`), `LockSurface.qml` (clock/login view machine + input handling + focus machinery + smoke/unlock overlays), `LockWallpaper.qml` (blurred session wallpaper), `LockClockView.qml` (status row + weather + hint), `LockMediaWidget.qml` (MPRIS media card), `LockLoginView.qml` (password card + shake + power buttons); Phase 3: `qml/settings/LockPage.qml` + `config/lock.json` (blur/weather/media/keyring preferences) | services (LockState/LockContext/ShellState), components, theme | shell.qml composition host | lock IPC, PAM stacks, recovery state | `[verified]` `shell.qml` LockMechanism; iNiR port per THIRD_PARTY.md |
| `qml/theme/` | Theme tokens/roles | `Theme.qml`, `qmldir` | services prefs/config | all QML | theme/palette/glass config | `[verified]` high fan-in; `Theme.qml` |
| `qml/auth/` | Authentication agent/dialog/window | `AuthenticationAgent.qml` | services, components | shell live session | demo/session guards | `[verified]` `shell.qml:22` |
| `scripts/` core backend | Request loop, snapshot, feature jobs, legacy routing | `desktop_backend.py` | action_pending, backend_actions, command_runner, storage, domain modules | QML ShellState, tests | `NIRI_SOCKET`, XDG, settings files | `[verified]` `desktop_backend.py:34,504,553,1172,1182,1341,1638,1679` |
| `scripts/` action/registry | ActionSpec registry, provider resolution, pending protocol | `backend_actions.py`, `backend_providers.py`, `action_pending.py` | feature_catalog/provider modules | desktop_backend, action modules, tests | action IDs, contexts, sequence/pending | `[verified]` `backend_actions.py:13-75`; `action_pending.py` |
| `scripts/` runtime infra | Command execution, managed processes, output/storage, standalone prefs | `command_runner.py`, `managed_command.py`, `command_output.py`, `storage.py`, `prefs_store.py` (standalone `Preferences`/schema, `--read`/`--set`/`--key`), `prefs_watcher.py` | stdlib, env, filesystem | backend, `StorageState.qml`, and domain modules | PATH, `LME_QS_BINARY`, XDG, tool whitelist | `[verified]` `command_runner.py`, `storage.py`, `prefs_store.py` |
| `scripts/` catalog/schema | Feature catalog + settings schema/metadata | `feature_catalog.py`, `settings_schema.py`, `catalog_metadata.py` | `config/features.json`, descriptors, legacy prefs | backend, QML catalog, checks/tests | feature IDs, prefs keys, control-grid refs | `[verified]` `scripts/feature_catalog.py`, `settings_schema.py` |
| `scripts/` deploy chain | Plan/apply/rollback, runtime/files/niri stages | `deploy.py`, `deploy_*.py` | filesystem, niri config, runtime probes | `deploy.sh`, operator | XDG, `NIRI_*`, `WAYLAND_DISPLAY` | `[verified]` `deploy.py`, `deploy_state.py`, `deploy_niri.py` |
| `scripts/` checks/gates | Architecture checks (ownership/cycles + informational language mix), fast checks, isolated gates | `check_architecture.py`, `check.sh`, `run-gates.sh` | `config/architecture.json` (incl. `toolingFiles` classification), local `tests/` | CI-local workflow, developers/agents | gate env isolation vars | `[verified]` `check_architecture.py`, `run-gates.sh` |
| `scripts/` domain families | Audio, network/wifi, display/mirroring, power/battery, recording, clipboard, launcher, wallpaper/image/personalization, kitty palette sink | `*_actions.py`, `image_actions.py`, `clipboard_watch.py`, `screen_recording.py` + domain libs | command_runner/storage/backend_actions, external CLIs/D-Bus | backend, QML panels/services | domain config/env/XDG paths, service CLIs | `[verified]` `scripts/*_actions.py`, `image_actions.py`, `clipboard_watch.py` |
| `scripts/` palette sink family | Managed kitty sink: render + managed-block edit + latest-wins sync + status + undo | `palette_sinks.py` (sync/validation/reload/undo/status), `sink_files.py` (`kitty.conf` include + backup), `palette_render.py` (21-key text + WCAG), `wallpaper_palette.py`/`appearance_actions.py` (`request_sync` hooks), `palette_actions.py` (`paletteSinkSync`/`paletteSinkUndo`) | `desktop_backend.py` (`configure`), `desktop_features.py` (`validate_palette` now lives here), `command_runner.py` (`kitty` allowlisted) | wallpaper writers + Settings "External app colors" | `~/.config/kitty/{kitty.conf,lme-palette.conf}`, `~/.local/state/lme-shell/sink-managed.json`, `paletteSinks` projection | `[verified]` `tests/test_palette_sinks.py`, `test_palette_sink_wiring.py` |
| `scripts/perf/` | CPU, thread, and frame-budget verdict harness | `run.py`, `analyze.py`, `sampler.py`, `probe_patch.py`, `sim.py` | `/proc` samplers, QML probe anchors, `ci/unit/test_perf_verdict.py` | developers, perf gates | `refresh_hz`, `probe_patch.py` QML anchors | `[verified]` `scripts/perf/analyze.py`, `probe_patch.py` |
| `ci/` + `ci/unit/` | Clean-room CI checks (bash/python/repo-hygiene/qml-assets/deploy/qmllint) + unit tests | `ci/check_repo.sh`, `ci/check_qml_assets.sh`, `ci/fedora_qmllint.sh`, `ci/qml_ratchet.py`, `ci/unit/test_*.py` | stdlib, `ruff`, `shellcheck`, `qmllint` | GitHub Actions (`.github/workflows/`), pre-PR checks | `CI`, Fedora COPR / Qt6 qmllint | `[verified]` `docs/CI.md`, `ci/check_repo.sh` |
| `tests/` (local-only) | Untracked unit/contract suites, helpers/fixtures, migration checks | `test_*.py`, fixtures, `migration_checks.py` | scripts modules, QML/native harness where gated | `check.sh`, `run-gates.sh`, developers | disposable session env for native/gates | `[verified]` `AGENTS.md`, `run-gates.sh` |
| `config/` | Static config, descriptors, policy, tokens | `features.json`, `architecture.json`, `control-grid.json`, `motion-presets.json`, `*.json` | referenced by catalog/schema/QML/scripts | runtime/UI/schema/checks | feature IDs, prefs, layout, theme, motion | `[verified]` JSON-descriptor edges; readers in catalog/schema/QML |
| `assets/` | Wallpapers, emoji/assets | static files | — | UI/docs | — | `[inferred]` asset role from tree; not code-analyzed |
| `third_party/` (if present in source refs) / vendored notices | Vendored/adapted third-party material | `THIRD_PARTY.md`, `third_party/*`, vendored shapes/shaders/components | upstream licenses | attribution/compliance; do not touch vendored code | license notices | `[verified]` `THIRD_PARTY.md`; Phase 2 skip reasons |
| `docs/` | Human/agent docs, plans, previews, state | `STATE.md`, `ARCHITECTURE.md`, etc. | repo reality | operators/agents | — | `[verified]` docs inventory |

## 6. Main flows (verified symbol anchors)

### (a) Shell startup
1. `shell.qml` — reads preview flag from env (`scripts/start.sh --preview` path) `[verified]`
2. `shell.qml` — mounts `FeatureBootstrap` for catalog/bootstrap init `[verified]`
3. `shell.qml` — mounts `AuthenticationAgent` only for live session (not demo) `[verified]`
4. `shell.qml` — exposes IPC target `shell` (`toggle/close/restartBackend/...`) `[verified]`
5. `qml/services/ShellState.qml` — creates long-lived backend `Process` (`scripts/desktop_backend.py`) `[verified]`
6. `qml/services/ShellState.qml::run` — serializes JSON-lines requests to backend stdin `[verified]`
7. `qml/services/FeatureCatalog.qml` + `qml/services/ControlRegistry.qml` — load `config/features.json` / `config/control-grid.json` for projections `[verified]`
8. `scripts/desktop_backend.py::main` — constructs `ActionRegistry` and provider state/capabilities `[verified]`
9. `scripts/desktop_backend.py::main/handle` — main selector loop reads stdin JSON-lines and dispatches via `action_pending.handle_line`/`handle` `[verified]`

### (b) Action round-trip UI → backend → UI
1. `qml/services/ShellState.qml::run` — UI/service calls `run(action, payload)` `[verified]`
2. `qml/services/ShellState.qml::run` — writes JSON line `{action,...}` (includes client serial/pending handling) `[verified]`
3. `scripts/desktop_backend.py::main` — selector loop receives stdin line; `action_pending.handle_line` parses/validates JSON `[verified]`
4. `scripts/desktop_backend.py::handle` — acknowledges client serial, increments `result_sequence`, dispatches by context `[verified]`
5. `scripts/backend_actions.py::ActionRegistry` — `dispatch`/`invoke_live` checks context, selects demo/live, starts worker via host `start_feature` when needed `[verified]`
6. `scripts/desktop_backend.py::start_feature` — host admits worker jobs in `feature_jobs`/executor (worker admission owned by backend) `[verified]`
7. `scripts/desktop_backend.py::finish_features` — completion/result publication builds `lastResult` (`ok,action,message,sequence`, optional `pending`) one completion at a time `[verified]`
8. `scripts/desktop_backend.py::emit` — emits snapshot/result projection via `action_pending.emit/publish` `[verified]`
9. `qml/services/ShellState.qml` — consumes `actionPending`/`lastResult`, reconciles ownership, updates status/UI state `[verified]`

### (c) Feature catalog registration/loading
1. `config/features.json` — canonical bundled feature index/descriptors `[verified]` `qml/services/FeatureCatalog.qml`, `scripts/feature_catalog.py`
2. `scripts/feature_catalog.py` — reads/validates index+descriptor resources; projects kinds/ids/preferences metadata `[verified]`
3. `scripts/settings_schema.py` — merges descriptor preference metadata with legacy fragment for defaults/validation metadata `[verified]` module header
4. `qml/services/FeatureCatalog.qml` — QML singleton loads catalog path and publishes projections (bar/settings/control/tab/bootstrap metadata) `[verified]`
5. `qml/services/ControlRegistry.qml` — loads `config/control-grid.json`; maintains tab/card IDs and `legacyIndex` compatibility `[verified]`
6. `scripts/check_architecture.py` — enforces declared ownership/shared/host roles and exception policy, and prints the informational language-mix trend (Q0, `docs/QML_FIRST_MIGRATION_PLAN.md` §1) `[verified]`

### (d) Settings open + page navigation
1. `settings.qml` / `qml/settings/SettingsApplication.qml` — standalone Settings entry/host composition `[verified]` `SettingsApplication.qml` header REL
2. `qml/settings/SettingsView.qml` — INVARIANT: page IDs/`legacyIndex` routes remain compatible with CLI/catalog `[verified]`
3. `qml/settings/SettingsRegistry.qml` — resolves settings page IDs/entries from catalog projections `[verified]` header REL
4. `qml/components/PageNavigation.qml` — local `navigateRequested(pageId)` bridge (no global bus) `[verified]`
5. `scripts/settings.sh` launches settings (page arg support) `[verified]` `scripts/settings.sh` header/usage
6. Persistence flows through `StorageState.qml` (startup `--read`, `FileView(watchChanges: true)` merged over `defaults`, native `"setting"` routing for both `shell.qml` and standalone `settings.qml`) -> `scripts/prefs_store.py` (standalone `Preferences`/schema + `settings.lock` atomic fsync) with stable flat preference keys `[verified]` `StorageState.qml`, `ShellState.qml`, `prefs_store.py`

### (e) Prewarm/warm-render / motion lifecycle
1. `qml/components/SlideLoader.qml`, popup/motion components (`MotionPopup.qml`, `MotionAnimation.qml`, `SpringMotion.qml` vendored/adapted), and `config/motion-presets.json` participate in staged UI motion `[verified]` component headers.
2. Panel prewarm: `shell.qml` 4 s timer sets `panelLoader.dormant/retainedContent/mounted`; the stage loader is synchronous because async incubation only advances on rendered frames (idle scenes stall) `[verified]` `shell.qml` prewarm timer + `docs/archive/plans/INSTANT_UI_PLAN.md` §3.
3. Page retention: `qml/components/PageHost.qml` (keyed Loaders, off-screen parking, LRU) is used by Settings, Control Center tabs and `PanelStage` `[verified]` component headers + call sites.

### (f) Clipboard capture/activity
1. `qml/services/ClipboardState.qml` — main-shell-scoped worker state/protocol; Settings/demo must not start capture worker `[verified]` header INVARIANT
2. `scripts/clipboard.py` + `scripts/clipboard_watch.py` — spawned JSON-lines worker and `wl-paste` watcher; bounded local history; XDG state/config paths, `CLIPBOARD_STATE` guard `[verified]` `scripts/clipboard.py`, `scripts/clipboard_watch.py`
3. Clipboard UI surfaces (`qml/bar/ClipboardButton.qml`, `qml/panels/ClipboardPanel.qml`, settings page) consume state and actions `[verified]`
4. Image annotation/capture/recording uses `scripts/image_actions.py` / `scripts/screen_recording.py` / QML `CaptureState`, not the clipboard worker `[verified]` `docs/ARCHITECTURE.md` contract

## 7. "If you change X, check Y"
| Change X | Check Y | Why | Evidence |
|---|---|---|---|
| JSON-lines protocol fields (`action,ok,message,sequence,pending`, `actionPending`/client serial) | `qml/services/ShellState.qml::run`, `scripts/action_pending.py::*`, `scripts/desktop_backend.py::handle/emit/finish_features`, provider result shapes | UI/backend ownership and completion delivery depend on stable envelope semantics | `[verified]` `ShellState.qml:158,171,182`; `desktop_backend.py:504,1182,1194,1209,1341-1342,1365,1679`; `backend_actions.py` |
| Action ID strings / `ActionSpec` names | `scripts/*_actions.py::provide`, `backend_actions.py::ActionRegistry`, `desktop_backend.py` legacy routing, QML `ShellState.run(...)` callsites | String-keyed dispatch couples UI/providers/backend; static graph does not capture it | `[verified]` `wifi_actions.py`, `lock_actions.py`, `saver_actions.py`, panel REL tags |
| Feature IDs / descriptor paths / catalog projections | `config/features.json`, descriptors, `scripts/feature_catalog.py`, `qml/services/FeatureCatalog.qml`, `check_architecture.py` ownership/policy | Registration, UI injection, schema discovery, and ownership checks share IDs/paths | `[verified]` `FeatureCatalog.qml:2`; `scripts/feature_catalog.py:121`; `config/architecture.json` |
| Settings keys / preference metadata / defaults | `config/*` `"preferences"` blocks, `config/preferences-legacy.json`, `scripts/settings_schema.py`, `desktop_backend.py` Preferences, QML `ShellState.preferences.*` | Validation/defaults/portability and UI bindings must agree; schema bindings are Python-owned | `[verified]` `settings_schema.py` INVARIANT; `storage.py` semantics |
| Control/grid/tab IDs and `legacyIndex` routing | `config/control-grid.json`, `qml/services/ControlRegistry.qml`, `qml/settings/SettingsView.qml`, panels/tabs, catalog projections | Layout, tab selection, and legacy routes are cross-file ID vocabularies | `[verified]` `ControlRegistry.qml:2-3,21-26`; `SettingsView.qml:3` |
| Jelly/popup mesh coupling | `qml/components/JellyGeometry.js::vertex`, `qml/components/shaders/popup-jelly.vert/.frag` (+ `.qsb` generated, do not edit) | Vertex layout/mesh size must match shader inputs | `[verified]` `JellyGeometry.js`, `popup-jelly.vert:3-4` |
| Atomic write/lock/fsync semantics | `scripts/storage.py::write_json/locked/fsync_directory` and all persistence callers | AGENTS owner constraint; corruption/loss prevention for settings/state files | `[verified]` `storage.py` module INVARIANT |
| Deploy/niri safety chain | `deploy.py` → `deploy_runtime/files/niri/niri_tree/state` | Apply requires backup, staged validation, diff, rollback path; planning is non-executing | `[verified]` `deploy_niri.py:4`; `deploy_state.py:4`; `deploy_niri_tree.py` header |
| Architecture exceptions | `config/architecture.json`, `scripts/check_architecture.py` | Source-size ceilings removed 2026-11-24; remove vanished edges, never widen exceptions | `[verified]` `check_architecture.py` |
| External tool whitelist / availability contracts | `scripts/command_runner.py` TOOLS, domain modules, doctor checks, descriptor/tool expectations | Missing/renamed CLIs affect feature availability and error handling; no shell interpolation | `[verified]` `command_runner.py` header; Phase 1 service table |

## 8. Config & env (important subset)
| Name | Defined in | Used by | Default / fallback | Purpose | Evidence |
|---|---|---|---|---|---|
| `config/features.json` | repo config | `feature_catalog.py`, `FeatureCatalog.qml`, `check_architecture.py`, schema/catalog flows | bundled file | Canonical feature index/descriptors/registrations | `[verified]` |
| `config/architecture.json` | repo config | `check_architecture.py`, policy tooling | bundled file | Ownership/shared/hosts, dependency/cycle exceptions, `toolingFiles` line classification (Q0 language mix) | `[verified]` |
| `config/control-grid.json` | repo config | `ControlRegistry.qml`, `feature_catalog.py` | bundled file | Control cards/tabs/layout metadata, legacyIndex-compatible projections | `[verified]` |
| `config/preferences-legacy.json` + descriptor `"preferences"` | repo config | `settings_schema.py`, backend validation/defaults | bundled fragments | Legacy/default preference metadata bridge (Python-bound validators/resolvers) | `[verified]` |
| `config/{theme-tokens,palettes,liquid-glass,wallpaper,...}.json` | repo config | theme/services/actions/domain modules | bundled files | Visual tokens, palettes, glass, feature/domain settings metadata | `[inferred]` exact per-file consumer map varies; static json edges exist |
| `NIRI_SOCKET` | runtime env | `desktop_backend.py`, `niri_events.py` usage, `battery_saver.py`, `display_control.py`, `NiriState.qml`/`NiriIpc.qml` (Q4 native IPC), `DisplayState.qml`/`MirrorState.qml` (Q4 outputs read + preview scoping), deploy/run gates | session-provided | niri IPC socket/session identity; preview/journal scoping; event stream + native request client | `[verified]` Phase 1/headers; `qml/services/NiriIpc.qml` |
| `XDG_CONFIG_HOME` / settings paths | runtime env | backend Preferences, clipboard, niri config lookup, start scripts | `~/.config` | `lme-shell/settings.json`, notification history, niri config paths | `[verified]` Phase 1 table |
| `XDG_STATE_HOME` / `XDG_CACHE_HOME` / `XDG_DATA_HOME` / `XDG_RUNTIME_DIR` | runtime env | backend/stateful features, launchpad/launcher/clipboard, caches, captures/runtime files | XDG defaults | Mutable state, caches, user data, runtime sockets/captures | `[verified]` Phase 1 table (grouped) |
| `WAYLAND_DISPLAY` / `DBUS_SESSION_BUS_ADDRESS` | runtime env | deploy/runtime probes, session checks; stripped/isolated for probes/gates | session-provided | Wayland/D-Bus session identity and isolation | `[verified]` deploy_runtime/run-gates |
| `LME_SHELL_PREVIEW` | runtime env | `shell.qml:18` | unset/`0` | Preview mode UI behavior | `[verified]` |
| `LME_QS_BINARY` | runtime env | `command_runner.py`, deploy/memory workload | `quickshell`/`qs`/managed | Quickshell binary selection | `[verified]` |
| `LME_SHELL_ENTRY`, `LME_NO_WALLPAPER`, `CLIPBOARD_STATE` | runtime env | backend/clipboard flows | feature-specific defaults | Shell entry override, wallpaper skip, clipboard worker state guard | `[verified]` Phase 1 table |
| Locale/PATH/git askpass vars (`LC_*`, `LANG`, `PATH`, `GIT_*ASKPASS`) | runtime env | `desktop_backend.py`, `command_runner.py`, `shell_update.py` | system/env defaults | Locale detection/deterministic output, tool resolution, noninteractive git | `[verified]` grouped |

## 9. Glossary
| Term | Meaning | Evidence |
|---|---|---|
| JSON-lines protocol | One JSON object per line over backend stdin/stdout; requests carry `action` (+ payload/client serial), replies/snapshots carry `ok/action/message/sequence` and pending/ownership metadata | `[verified]` `ShellState.qml:171`; `desktop_backend.py:1341-1342,1679` |
| ActionSpec | Backend action descriptor (`name,contexts,live,demo,execution,complete,presentation,prepare`) registered by providers | `[verified]` `backend_actions.py:13-26` |
| Provider | Factory/capabilities bundle supplying `ActionSpec`s and optional projection to `ActionRegistry.provide()` | `[verified]` `backend_actions.py:46-52`, `backend_providers.py` |
| Descriptor | Per-feature/config JSON describing sources, entries, preferences, worker/backend metadata | `[verified]` `config/features.json` refs, `feature_catalog.py` |
| Feature catalog | Bundled index + descriptor projections used by Python/QML registries and schema | `[verified]` `qml/services/FeatureCatalog.qml:154`, `feature_catalog.py` |
| Control grid | `config/control-grid.json` card/tab/layout metadata consumed by `ControlRegistry` and UI | `[verified]` `ControlRegistry.qml:26` |
| `legacyIndex` | Compatibility integer route/index for tabs/controls/pages where preserved | `[verified]` `ControlRegistry.qml:21-26`, `SettingsView.qml:3` |
| Park/dormant | UI/resource state where inactive surfaces release work while preserving recoverable state | `[inferred]` term used in repo context; component-specific contracts vary |
| keepAlive | Loader/surface retention hint preventing premature teardown during active/animated use | `[inferred]` common pattern; verify per component when changing loaders |
| Prewarm/warm-render | Early render/setup pass to reduce first-open jank; candidate flow, not fully step-mapped here | `[inferred]` |
| Gates G0–G6 | Isolated migration/native checks (`run-gates.sh`/`tests/migration_checks.py`); G0 is fast isolated baseline in this pass | `[verified]` `run-gates.sh`, `AGENTS.md` |
| Source-size policy | Size ceilings removed by owner order (2026-11-24); keep new code in its own files where practical | `[verified]` `AGENTS.md`, `config/architecture.json` |
| Hosts | Composition roots allowed to load/coordinate feature entries across boundaries | `[verified]` `config/architecture.json::hosts` concept |
| Shared prefix/file rule | Shared `qml/components,theme,services`/declared shared files are cross-cutting dependencies; feature implementations must not import other feature implementations | `[verified]` `AGENTS.md:34-36`, `architecture.json` |

## 10. Findings (record only; not fixed)
| Finding | Location | Notes |
|---|---|---|
| G0 baseline incomplete/environmental in Phase 0 | Phase 0 baseline logs (disposable temp, not committed): `baseline-g0` ended mid-test, no summary | Log ended mid-test, no final summary; excluded from baseline comparison `[verified]` Phase 0 report |
| `probe_patch.py` QML anchors | 20 QML files | `scripts/perf/probe_patch.py` matches exact substring anchors; do not bulk-unwrap semicolon-packed QML lines | `[verified]` `docs/STATE.md` |
| Test REL tags are heuristic/import-based | `tests/*.py` batch 5 annotations | Indicative, not exhaustive call-graph proof `[verified]` batch 5 reports |
| String-keyed action/protocol coupling not captured by static imports | `ShellState.qml:158,171`, `desktop_backend.py:1341+`, `scripts/*_actions.py` | REL tags and Phase 1/7 mitigate; grep for action IDs when changing `[verified]` |
| Computed imports/URLs not fully resolved by static scanner | `scripts/check_architecture.py:39-80` behavior | Manual review required for dynamic paths `[verified]` AGENTS note |
| Ephemeral build-artifact paths were removed from repo comments; docstrings now reference `docs/WORKSPACE_MAP.md`/config | scripts cleanup in Phase 2 | Avoid temporary local build paths in committed source `[verified]` batch 5a |
| Stale/incorrect old comments observed during Phase 2 | not exhaustively cataloged (rule: preserve old comments) | Any mismatches should be added as Findings when found with `file:line` `[inferred]` limited scan beyond touched areas |
| `__pycache__`/generated artifacts exist in worktrees generally | `tests/__pycache__/*` (not committed) | Do not commit; excluded from audits `[verified]` git hygiene |
| Intermittent `SettingsStartup` full-suite failure (environmental/timing) | `tests/test_settings_startup.py:153` (`SettingsStartupCase.test_backend_reconnect_keeps_the_loaded_window_and_theme`, asserts `result['disconnected']`) | Passes isolated (3x). Baseline `6c1dc3c` full rerun: `Ran 1073 tests in 182.472s` / `FAILED (failures=1, skipped=185)`. HEAD `e8cd117` full rerun: `Ran 1073 tests in 182.876s` / `OK (skipped=185)`. Evidence in disposable Phase 4b verifier logs (not committed). Not caused by comment/doc diff `[verified]` Phase 4b. |

## 11. Open questions / [inferred] items
| Item | Why uncertain | Needs owner confirmation? |
|---|---|---|
| Full prewarm/warm-render/island step-level flow | Not fully traced to file:line chain in this pass | Only if detailed map required `[inferred]` |
| Exact per-descriptor consumer list for every `config/*.json` | Static json edges + runtime composition vary by feature | Use `rg` per file when changing `[inferred]` |
| `managed_command.py`/supervision deep call graph | Header/usage documented; not fully step-mapped | Optional deep dive `[inferred]` |
| G0 environmental incompleteness root cause | Disposable gate log ended mid-test in this environment | Re-run G0 in target environment before relying on it `[inferred]` |
| Physical/hardware-only feature checks (audio headset, NM hotspot, etc.) | Explicitly out of scope for this read-only pass | Owner/real-session validation `[verified]` STATE/AGENTS policy |

---
*This map is a static relationship aid. Re-verify dynamic behavior and line numbers after further edits; rerun `python3 scripts/check_architecture.py` and relevant gates for behavior-affecting changes.*
