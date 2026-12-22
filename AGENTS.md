# Working in LME Desktop Shell

Read `docs/STATE.md` first. Use `docs/INDEX.md` for docs, `docs/ARCHITECTURE.md` for design contracts, and `docs/WORKSPACE_MAP.md` for module relationships. Do not read `docs/archive/` unless answering a historical question.

Use `.agents/skills/pstack/SKILL.md` (and the installed `pstack` plugin when available) as the sole engineering workflow for this repository. Keep source, UI text, and documentation in English, reuse existing controls/services/stdlib helpers, and preserve third-party attributions in `THIRD_PARTY.md`.

## Layout & Architecture Rules

- `shell.qml`: live desktop shell entry; `settings.qml`: standalone Settings entry (`settings-demo.qml`: preview).
- `qml/features/<id>/`: preferred home for new or refactored self-contained features (auto-owned by `scripts/check_architecture.py` without editing `config/architecture.json`).
- `qml/bar`, `qml/panels`, `qml/settings`: hosts and existing feature UI; `qml/components`, `qml/theme`, `qml/services`: shared controls, theme tokens, and native QML/JS services (`ShellState.qml`, `DemoSnapshot.js`).
- `scripts/`: standalone stdlib one-shot CLI helpers (`prefs_store.py`, `media_ops.py`, `platform_ops.py`, `local_ops.py`, `screen_recording.py`, `palette_sinks.py`) and deliberate runtime helpers (`idle_control.py`, `charge_control.py`, `clipboard.py`, `clipboard_watch.py`, `file_search.py`, `vpn_control.py`, `vpn_presets.py`, `vpn_app_sync.py`).
- `config/features.json`: canonical feature index; `config/architecture.json`: cycle/dependency boundary policy (`scripts/check-architecture.sh`). Feature implementations import only their own files and shared/service APIs, never another feature. Remove exceptions when their edge vanishes; never widen `cycleEdges` or `legacyEdges`.

## Runtime & Safety Non-Negotiables

- **Retained pages, zero idle cost:** Keep `maxPages: 0` retained pages/panels for instant switching while ensuring parked pages unload GPU shaders and timers. Monitor aggregate PSS with `python3 scripts/memory_report.py --label steady`.
- **Preferences & user config safety:** Preserve `scripts/prefs_store.py` file-lock/merge/fsync/atomic-write semantics. `deploy.sh` no-arg must stay a read-only dry-run, and patching `~/.config/niri/config.kdl` must keep backups, staged `niri validate`, diff, and rollback.
- **Disposable test environment:** Never mutate live `~/.config/niri` or `~/.config/lme-shell` during tests. Keep `settings-demo.qml` working.
- **PR & merge discipline:** Work on review branches and open PRs; the owner reviews and merges into `main`.

## Comments (`no-comments` / Comment Sicko)

Do not add narration, section banners, commented-out code, or workaround/excuse comments. Future agents read excuse comments as architectural law and propagate bad patterns.

Keep comments **only** for:
- Legal / SPDX license headers.
- Proven external-system `WHY` constraints we cannot reshape (Qt/Quickshell, Niri/Wayland, PipeWire, BlueZ, kernel/nftables), naming the removal condition if temporary.
- Public API contracts and CI-verified `REL:` path links (`ci/check_repo.sh` Check #9).

Before keeping a `do not remove` or workaround comment on our own code, reshape the code or encode the constraint in a behavioral test or lint instead.

## Testing, Verification & CI

- **Test behavior, not implementation:** Assert observable return values, errors, persisted files, CLI/IPC outputs, and JS logic (`Node.js` + `tempfile.TemporaryDirectory`) at real boundaries. Never add new `read_text()` source-grep tests pinning internal QML variable names or formatting.
- **Red before Green:** For bug fixes and new checks, observe failure on the bug or an injected mutant before declaring pass.
- **Prove against the real artifact:** Mark Wayland/GPU/hardware paths that headless CI cannot prove as `NOT VERIFIED IN CI` (or verify them live when on the Fedora + Niri host).
- **Locked quality gates (never weaken):** `ci/check_mutations.py` (`100%` kill rate), `ci_lib.scan_test_tampering`, `.qmllint.ini`, `ci/qml_lint_baseline.json`, and `config/architecture.json`.

### Pre-PR Commands

- `./scripts/check.sh` — architecture, feature catalog, Python lint (`ruff`) + unit tests + mutation gate, Bash (`shellcheck`), demo JSON.
- `./ci/check_repo.sh` — JSON/YAML, secrets, home-path leaks, `requirements-fedora.txt` drift, `docs/STATE.md` budget (`<=150` lines, `<=12 KB`, `<=400` chars/line), living-doc links, `REL:` paths, test-tampering scan.
- `./ci/check_qml_assets.sh` — literal `assets/`/`config/` paths and relative QML imports.
- `./ci/test_deploy_dryrun.sh` — byte-level read-only `deploy.sh` contract.
- `./ci/fedora_qmllint.sh` — Qt 6 `qmllint --max-warnings 0` + baseline ratchet (on Fedora).
- `./scripts/start.sh --preview` / `./scripts/settings.sh --page appearance` — quick UI smoke check.
