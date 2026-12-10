# CI/CD — what the pipeline proves, and what it deliberately does not

The pipeline lives in `.github/workflows/` with all check logic in `ci/`
(fresh implementations, on purpose — see "Clean-room" below). This document
is the honest contract between what is checked and what is not.

## Why the repository's own check scripts are not used in CI

`scripts/check.sh` runs the local-only `tests/` working set when present and
reports a skip otherwise (the test suite is intentionally untracked — see
`.gitignore` and the CHANGELOG entry "The repository no longer ships the test
suite"). `scripts/run-gates.sh` requires a private Wayland/D-Bus session and
installed test tools. Neither can run honestly on a GitHub runner: calling
them there would produce green checks that prove nothing. Every CI check is
therefore rebuilt from the repository's real contracts; none of the legacy
test scripts is invoked, wrapped or copied.

## Workflows

| Workflow | Runner | What it proves |
| --- | --- | --- |
| `ci.yml` → `bash` | ubuntu | every shipped `.sh` passes `bash -n` and `shellcheck -S error` |
| `ci.yml` → `python` | ubuntu | every `.py` under `scripts/` and `ci/` (`rglob`) parses; no undefined names (`ruff --select F821,E9`); Node.js runtime verified; `ci/unit/` tests (incl. full QML JS logic via Node.js with `TestVpnModelJs`/`TestVpnPlansJs`, `ci/unit/test_vpn_control.py`, `ci/unit/test_action_dispatch_contract.py` QML/settings/ops dispatch contract, `probe_patch` & architecture tests, `pr-integrity` tests) pass; parallel `ci/check_mutations.py` kills 100% of mutants (26/26); `check_architecture.py` + catalog gates pass |
| `ci.yml` → `pr-integrity` | ubuntu (PRs) | `ci/check_pr_integrity.py` blocks deleted/renamed tests, assertion-count drops, `architecture.json` cycle/legacy edge regressions, removed mutants or `killed == total` weakening, new `.qmllint.ini` `disable` entries, and `qml_lint_baseline.json` deletion/inflation |
| `ci.yml` → `repo-hygiene` | ubuntu | all JSON parses; workflow YAML parses; no secret signatures; no hardcoded `/home/...` in code, `ci/`, `.github/`, or `.agents/`; `requirements-fedora.txt` structure + no drift against `install-fedora.sh`'s required array; `docs/STATE.md` budget (`<=150` lines, `<=12 KB`, `<=400` chars/line); `REL:`/`INVARIANT:`/`GOTCHA:` paths and script/doc references in `AGENTS.md`, `docs/`, and `.agents/skills/*/SKILL.md` resolve; AST `scan_test_tampering` rejects skip/only, zero-assertion tests, tautologies, and swallowed exceptions in `ci/unit/` & `ci/check_mutations.py` |
| `ci.yml` → `qml-assets` | ubuntu | every literal `assets/…`/`config/…` path in QML/Python resolves to a file; every relative QML directory import resolves |
| `ci.yml` → `deploy-read-only` | ubuntu | `deploy.sh` no-arg is a dry-run that writes **nothing** (HOME snapshot compared byte-for-byte); `--rollback` of a missing journal fails; `install-fedora.sh` preview is print-only; `deploy.sh --install` refuses to run as root |
| `fedora.yml` → `qmllint` | `fedora:44` container | every QML file passes the Qt 6 qmllint with `--max-warnings 0` (any warning fails) and the real Quickshell + Qt6 modules installed (Quickshell from the documented COPR when absent from official repos); scope of what counts as a warning is the calibrated `.qmllint.ini` — see "qmllint scope" |
| `fedora.yml` → `fedora-contract` | `fedora:44` container | `config/niri/lme-shell.kdl` passes `niri validate`; deploy dry-run exits cleanly with a real niri present; every REQUIRED package in `requirements-fedora.txt` resolves via `dnf repoquery`; one choose-one power provider resolves |
| `release.yml` | ubuntu, on `v*` tags | tag is `vX.Y.Z`; CHANGELOG `## Unreleased` is non-empty; the tagged tree carries no secret signatures; archive + `SHA256SUMS.txt` built; **draft** release created with the Unreleased bullets as notes |

Pinned to stock images (`ubuntu-latest`, `fedora:44`) and
`actions/checkout@v4`; `permissions: contents: read` everywhere except the
Release workflow's single job (`contents: write`, needed only to create the
draft release). No repository secrets are used by any job.

## Known limits — what CI can NOT prove here

Stated plainly, per the zero-fake-green policy; none of these is simulated:

- **Rendering and compositor behaviour**: GPU/Wayland rendering, niri blur
  (incl. the full-screen popup-blur dependency on niri ≥ 26.04), layer-shell
  placement, animations. Needs a live compositor and display.
- **Session hardware**: PipeWire/Serpantinum audio, BlueZ devices, battery
  sysfs (Lenovo charge helper), fcitx5 IME, swaylock/swayidle, swayidle
  laptop idle profiles, screenshot/recording pipelines.
- **Runtime QML semantics that static lint cannot see**: `FileView.text`
  being a method rather than a property, `Quickshell.env` returning null for
  unset variables, UPower percentage normalisation. These were real defect
  classes in this repository's history and are exactly the kind of thing a
  headless lint cannot catch — they need the on-machine gates.
- **Live IPC/startup**: the G1–G6 gate machinery of the local working set
  remains the authority for these on a real session.
- **Dynamic path references**: only fully-literal quoted `assets/`/`config/`
  paths are checked in `qml-assets`; dynamically composed paths are out of
  reach of any static check.
- **Secret detection is signature-based** (PAT/token shapes, private-key
  blocks, credential-bearing URLs, the public tunnel hosts this project has
  leaked before). A bare random password with no recognisable shape is not
  detected; gitleaks is not packaged for Fedora and the scanner is stdlib
  Python on purpose.

These stay the responsibility of the on-machine gate runs and manual
hardware testing, as `AGENTS.md` already prescribes ("Hardware-only checks
must say 'needs real-session check'").

## Tool choices and severity policy

- `shellcheck -S error` — style noise on a long-lived script set hides real
  defects; raising severity is an explicit future decision.
- `ruff --select F821,E9` — exactly the rules where a hit is a defect (an
  undefined name, unparsable code). F401 unused imports are real but
  stylistic debt; enabling them is a deliberate future widening, not a
  default.
- `qmllint --max-warnings 0` with the shipped `.qmllint.ini` defining what
  counts as a warning — every exclusion is calibrated, counted and listed in
  the "qmllint scope" table below. (Qt 6.10/6.11 qmllint has no
  `--fail-on-warnings`; the equivalent is `--max-warnings 0`.) Syntax errors
  are always fatal and cannot be suppressed by the ini. The Qt6 binary is
  discovered via `rpm -ql qt6-qtdeclarative-devel` and its version asserted,
  because a Qt5-era `qmllint` (a bare syntax checker) can shadow `/usr/bin`
  on developer machines and would silently fake a green run.
- `gitleaks` is not in Fedora repositories; the stdlib signature scanner
  above replaces it. Its rule set lives in `ci/ci_lib.py` with unit tests in
  `ci/unit/`.

## qmllint scope — calibrated exclusions

The first full Qt 6.11.2 qmllint run over the 207 shipped QML files (real
Quickshell modules, real Qt 6) produced 221 warnings, 13 infos and 1 error.
Each exclusion in `.qmllint.ini` exists because of exactly these findings:

| Category | Findings | Level shipped | Why it is not gated today |
| --- | --- | --- |
| `UnqualifiedAccess` | 82 | `info` (printed every run) | pre-existing repo-wide debt; still visible in every CI log; flip to `warning` to start gating |
| `MissingProperty` | 32 | `disable` | Quickshell/C++ properties not exposed in qmltypes — not fixable from this repository |
| `BadSignalHandlerParameters` | 28 | `disable` | C++ enum signal parameters missing from qmltypes — outside repo control |
| `Quick.LayoutsPositioning` | 28 | `info` | pre-existing layout debt, visible every run |
| `UnresolvedType` | 18 | `disable` | qmltypes coverage gap for Quickshell types |
| `UnusedImports` | 13 | default `info` | visible, not gated |
| `PropertyOverride` | 11 | `info` | pre-existing naming debt, visible |
| `UncreatableType` | 10 | `disable` | Quickshell qmltypes marks types (e.g. PanelWindow) uncreatable |
| `MissingType` | 8 | `disable` | qmltypes gap |
| `IncompatibleType` | 3 | `disable` | qmltypes gap |
| `StalePropertyRead` | 1 | `info` | visible |
| `syntax.duplicate-ids` | 1 | **error, not suppressible** | real defect — fixed in this PR (duplicate `id: slider` in `LiquidGlassSettings.qml`) |
| `ImportFailure`/plugin/qmldir/compiler | 0 | defaults (live gate) | the import-resolution classes that historically killed startup stay fully gated — zero findings today means the gate is green AND armed |

### The debt ratchet (P5)

`ci/qml_ratchet.py` turns the visible-but-ungated info trail into a one-way
gate. `scan` parses Qt 6.11 `qmllint --json -` dict output, fingerprints every
finding as `category | relative path | normalized message` (line/column, numbers
and quoted names stripped, multiplicity kept), and writes a baseline JSON
(e.g. `ci/qml_lint_baseline.json`) with the qmllint version in its header.
`check`, run by `ci/fedora_qmllint.sh` after the `--max-warnings 0` pass,
fails on any finding that is not in the baseline — even when the total count
went down — and prints the three numbers that matter: `baseline`, `new`,
`fixed`. A qmllint version change refuses to compare (re-baseline in its own
PR). Inline `// qmllint disable` comments are counted against a one-entry
allowlist (`qml/services/BluetoothState.qml`, the shipped suppression); a new
inline suppression outside it fails the run. A Qt5-era qmllint (reports
"qmllint 1.0", syntax-checks only — observed on a developer host) is refused
before it can write a zero-finding baseline. The committed
`ci/qml_lint_baseline.json` (`211` findings across `207` files) arms the
ratchet in `check` mode, and `scan()` parallelizes per-file `qmllint --json`
runs with deterministic sorted aggregation.

Info-level diagnostics do not count toward `--max-warnings 0` (verified
empirically on Qt 6.11.2): they are printed in every CI log as a live audit
trail but do not fail the run. Tightening the gate later means changing
entries here from `disable`/`info` to `warning` — one line, no script edits.

## Release conventions

Tags are `vX.Y.Z`. The release workflow creates a **draft** release with the
CHANGELOG `## Unreleased` bullets as notes, plus `lme-shell-X.Y.Z.tar.gz`
(git archive of the tag) and its `SHA256SUMS.txt`. The owner reviews and
publishes — the same manual step as today. Cutting a release therefore means:
move `## Unreleased` content into the new version heading first (the workflow
refuses an empty Unreleased section).

## Calibration status (first landing)

What was actually executed locally before this branch was proposed, versus
what only runs on GitHub Actions:

- Executed locally on the clean checkout: `bash -n` + `shellcheck -S error`
  on all shipped `.sh`; python parse + `ruff --select F821,E9` on
  `scripts/` + `ci/`; the CI-helper unit tests; the full repo-hygiene check
  (JSON/YAML/secrets/home-paths/requirements drift/doc references); the
  qml-assets check; the deploy read-only contract cases that do not need
  sudo (dry-run snapshot diff, rollback failure, install-fedora
  preview/help/bad-arg); release gates and notes with throwaway local tags.
- Executed on a real Fedora 44 host (Quickshell 0.3.2, Qt 6.11.2, niri
  26.04) via the on-machine agent, in a throwaway clone of this branch:
  full qmllint over all 207 QML files (the 221/13/1 findings and the
  category table above), the `.qmllint.ini` semantics (values are
  `disable|info|warning|error`; info does not trip `--max-warnings 0`), and
  Quickshell module discovery (`/usr/lib64/qt6/qml/Quickshell`).
- Executed on GitHub Actions (six runs of this PR, each failure diagnosed
  from its job log): all ubuntu jobs and `fedora-contract` green from run 1
  (niri validate, dnf resolver, dry-run in the real container). `qmllint`
  went green on run 6 after four evidence-driven fixes — the wrong option
  name (`--fail-on-warnings` does not exist on Qt 6.10/6.11), the Qt6
  binary being off PATH in a minimal container, the Quickshell module
  discovery (the official quickshell 0.2.1 package owns no directory
  entries), and a missing module: nothing in the repository declared
  `qt6-qt5compat` even though LockMediaWidget.qml imports
  `Qt5Compat.GraphicalEffects`. Final green run evidence: 207 QML files
  lint clean, 0 failures, 204 info lines (the visible-but-ungated debt
  trail), Quickshell 0.3.2 from the documented COPR.

Bugs this pipeline found on its first runs, fixed in this PR:
- `scripts/perf/run.py` caught `ProbeError` without importing it (ruff F821)
  — the handler would have raised `NameError` at exactly the failure it
  exists to handle.
- `qml/settings/LiquidGlassSettings.qml` declared `id: slider` twice in two
  delegates (qmllint `syntax.duplicate-ids`, a hard error) — the second
  delegate's slider and its references are renamed to `compSlider`.
- Environment drift, worked around in the workflow: the official Fedora 44
  updates repository now ships **quickshell 0.2.1** (a git snapshot) while
  the shell targets Quickshell 0.3.2+. The qmllint job enables the
  documented COPR deliberately so dnf resolves to the newer EVR; the
  official 0.2.1 package also owns no directory entries, so the module-path
  discovery now cuts at `/Quickshell` instead of matching a bare directory
  line. NOTE for the owner: `install-fedora.sh`'s probe-first logic
  installs whatever quickshell official repos carry (0.2.1 today) — the
  0.3.2+ requirement is not version-checked anywhere; that is a repo-side
  decision, recorded here rather than silently patched.

The `deploy --install as root` refusal case needs `sudo -n` and runs on the
GitHub runner; it was not locally executable (sandbox sudo policy) and is
DECLARED-skipped in that script's output, never silently dropped.
