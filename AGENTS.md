# Working in LME Shell

Read `docs/STATE.md` first. Use `docs/INDEX.md` for the doc map and `docs/ARCHITECTURE.md` for design questions.
Do not read `docs/archive/` unless a specific historical question requires it.
Read `docs/WORKSPACE_MAP.md` for module relationships before changing code.
Find coupling tags with `grep -rn "REL:"`. When code changes, update the map
and nearby REL/INVARIANT/GOTCHA tags; check recent changes with
`git log -n 10 --stat`.
Use `.agents/skills/ponytail/SKILL.md` at full level together with
`.agents/skills/modularity/SKILL.md` for shell development, as requested by the owner.
Keep source, UI text and documentation in English. Prefer existing controls,
service APIs and stdlib helpers. Preserve attribution for third-party code.

## Pragmatic architecture and memory

Use Balanced Coupling to choose boundaries and Ponytail to keep changes small.
Read the local Modularity adapter first; upstream templates add no approval gates,
full audits or HTML reports unless the task calls for them. Keep stable legacy seams.
Memory policy (hard caps lifted by owner order 2026-11-24): retained pages and
panels are preferred over rebuilds; monitor with memory_report.py and report
aggregate PSS with PID ownership instead of enforcing numeric targets. Reuse shared
services/pools/textures; no backend, daemon or timer per widget. Owner-authorized
fixes/QoLs may improve behavior; characterize and report the changes.

## Layout and dependency rule

- `shell.qml`: live entry; `settings.qml`: standalone Settings entry.
- `qml/bar`, `qml/panels`, `qml/settings`: current feature UI and legacy hosts.
- `qml/components`, `qml/theme`, `qml/services`: shared controls/theme/service APIs.
- `qml/services/`: native QML/JS state singletons, `ShellState.qml` router, and `DemoSnapshot.js` for demo/preview modes.
- `scripts/`: standalone one-shot CLI helpers (`prefs_store.py`, `media_ops.py`, `platform_ops.py`, `local_ops.py`, `screen_recording.py`, `palette_sinks.py`) and deliberate Python runtime helpers (`idle_control.py`, `charge_control.py`, `clipboard.py`, `file_search.py`).
- `config/features.json`: versioned index; descriptors own feature registrations.
- `ci/` + `ci/unit/`: automated CI checks (bash, python, repo hygiene, qml-assets, deploy dry-run, qmllint) and unit tests; `tests/` is the local-only untracked working set.
- `docs/STATE.md`: current status; `docs/INDEX.md`: doc map; `docs/MIGRATION_LOG.md`: concise new milestones.

A feature implementation imports only its own files and shared/service APIs,
never another feature implementation. Composition hosts may load feature entries.
`scripts/check-architecture.sh` resolves local Python AST imports, literal QML/JS
imports and entry URLs. `config/architecture.json` records legacy ownership,
exact exceptions with reasons and existing cyclic edges.
Computed imports/URLs need manual review; the guard resolves static literals.
Remove exceptions when their edge disappears; never widen them to pass a check.
Source-size ceilings were removed by owner order (2026-11-24): files may grow as
needed; keep new code in its own files where practical. No tree reorganization.

## Add a feature

1. Reuse shared APIs; put implementation in its own files (future feature folders
   use `qml/features/<id>/`; defer tree reorganization until after Q6 Leg 3).
2. Add a descriptor with its sources, entry URLs and static metadata.
3. Add one canonical index entry; use an explicit `after` anchor for order.
   Remove corresponding legacy registrations in the SAME commit; no duplicates.
4. Add characterization/contracts, withdrawal and relevant native coverage.
5. Update user docs and STATE; keep public IPC/CLI/env/import facades compatible.
   Schema definitions live in descriptor preferences plus the legacy fragment.
   Declare portable/profile membership explicitly; defaults deny both. Bind named
   validators/resolvers to Python functions; JSON contains no code.
   Declare bootstrap contexts (default live-main) and tab legacyIndex when preserving integer routes.
   Guard cross-surface page links with ShellState.settingsPageAvailable; preserve saved IDs on withdrawal.
   Pages emit navigateRequested(pageId); PageNavigation connects locally to the Settings host, not a global bus.

## Commands and checks

- `./scripts/check.sh`: architecture/catalog checks, local unit discovery (when `tests/` is present), Bash syntax,
  demo JSON validation.
- `./ci/check_repo.sh`: JSON/YAML parse, secret scan, no hardcoded home-directory leaks, `requirements-fedora.txt` drift, `STATE.md` budget, `REL:`/`INVARIANT:`/`GOTCHA:` & doc link integrity.
- `./ci/check_qml_assets.sh`: literal `assets/`/`config/` path resolution and relative QML imports.
- `./ci/test_deploy_dryrun.sh`: read-only `deploy.sh` dry-run and `install-fedora.sh` preview contracts.
- `./ci/fedora_qmllint.sh`: Qt 6 `qmllint --max-warnings 0` + `ci/qml_ratchet.py` check (Fedora with Quickshell + Qt6).
- `./scripts/run-gates.sh --gates G0`: local-only isolated G0 (qmllint, disposable XDG, private Sway/Wayland and D-Bus); see `tests/migration_checks.py` for G1–G6 flags when local `tests/` is present.
- `./scripts/start.sh --preview`; `./scripts/settings.sh --page appearance`.
- `python3 scripts/memory_report.py --label steady`: read-only one-shot PSS inventory; review PID ownership/partial reports per `docs/RELEASE_CHECKLIST.md`.

## Owner process reset (2026-10-21)

- Priorities: modularity, scalability, functionality, stability, memory footprint.
- D1/startup optimization is CLOSED. No profiling, bootstrap CIs, A/A arms,
  seeds, raw CSV, aggregate c or backend-validation scheduling. A6 rule: no
  unmeasured polling additions; event-driven wake reductions require measured
  before/after wake rates.
- Characterize before refactoring; separate tests, implementation and docs commits.
  Never edit an existing assertion without asking. If a gate fails, revert the
  responsible commit rather than fixing forward. Never call skips/failures passed.
- Never touch real niri/Quickshell config or the running session. Use disposable
  XDG/Sway/D-Bus. Hardware-only checks must say "needs real-session check".
- During work: Python changes use G0 + relevant units; QML changes use G0 + G1
  + relevant native cases. Run G0-G4 and G6 polling ONCE before requesting merge.
  An explicit milestone gate scope takes precedence. Docs/skills-only: G0 only; no GUI gates or launch/RSS sanity.
- Before runtime merges, once per branch: 10 cold launches each of preview and Settings,
  main vs head, medians only; monitor aggregate PSS via `scripts/memory_report.py`
  with PID ownership. Ask only if Settings exceeds +100 ms or aggregate PSS regresses
  unexpectedly.
- Batch future conversions by families, 3-6 per branch; one review stop per branch.
  No unauthorized milestone, merge or push to main. Owner merges review branches.
- Ask only for unapproved behavior or public API/data-format changes, unclassifiable baseline
  failures, or the launch/RSS flags. Otherwise continue within authorized scope.
- Replies <=40 lines; one migration entry <=30 lines per milestone, checklist <=6
  lines. Commit a final gate summary only, no raw logs/evidence directories.
- Keep Preferences file-lock/merge/fsync/atomic-write semantics; stdlib backend;
  legacy installers must never overwrite `~/.config/niri/config.kdl`. Owner-invoked
  `deploy.sh` may patch niri with backups, staged validation, a diff and rollback (2026-10-30).

## Repo hygiene rules (CI-enforced)

- Keep `docs/STATE.md` within its CI budget (`<=150` lines, `<=12 KB`, `<=400` chars/line).
- Archive completed plans and superseded reviews under `docs/archive/plans/` and `docs/archive/reviews/`.
- Keep `REL:`/`INVARIANT:`/`GOTCHA:` paths and `LIVING_DOCS` links valid; never leak personal home-directory paths or scratch summaries (`CHANGES_SUMMARY.md`).
- Do not break `scripts/perf/probe_patch.py` QML substring anchors or bulk-unwrap semicolon-packed QML lines.
- Preserve `settings-demo.qml` and `./deploy.sh` read-only dry-run behavior.

## Honest tests and CI (zero fake-green)

- Follow `.agents/skills/honest-testing/SKILL.md` for all new and bugfix tests: prove Red-before-Green, test real module boundaries, and mark headless-untestable hardware/compositor paths `NOT VERIFIED IN CI`.
- Anti-tampering and mutation gates are CI-enforced: `ci_lib.scan_test_tampering` (Check #10 in `./ci/check_repo.sh`) rejects skip/only/tautological markers in `ci/unit/` and `ci/check_mutations.py`, and `./ci/check_python.sh` runs `python3 ci/check_mutations.py` (100% mutant kill rate required).
