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
| `ci.yml` → `python` | ubuntu | every `.py` parses; no undefined names (`ruff --select F821,E9`); the CI helpers' unit tests pass |
| `ci.yml` → `repo-hygiene` | ubuntu | all JSON parses; workflow YAML parses; no secret signatures; no hardcoded `/home/...` in code; `requirements-fedora.txt` structure + no drift against `install-fedora.sh`'s required array; script references in `AGENTS.md`/`docs/` resolve |
| `ci.yml` → `qml-assets` | ubuntu | every literal `assets/…`/`config/…` path in QML/Python resolves to a file; every relative QML directory import resolves |
| `ci.yml` → `deploy-read-only` | ubuntu | `deploy.sh` no-arg is a dry-run that writes **nothing** (HOME snapshot compared byte-for-byte); `--rollback` of a missing journal fails; `install-fedora.sh` preview is print-only; `deploy.sh --install` refuses to run as root |
| `fedora.yml` → `qmllint` | `fedora:44` container | every QML file passes `qmllint --fail-on-warnings` with the real Quickshell + Qt6 modules installed (Quickshell from the documented COPR when absent from official repos) |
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
- `qmllint --fail-on-warnings` with **no shipped suppressions**: a warning
  fails the run. Any future `-i <code>` disable must be named inline with a
  reason and added to this document.
- `gitleaks` is not in Fedora repositories; the stdlib signature scanner
  above replaces it. Its rule set lives in `ci/ci_lib.py` with unit tests in
  `ci/unit/`.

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
  preview/help/bad-arg).
- Executed only on a real Fedora machine (delegated to the on-machine agent,
  results recorded in the pull request): Quickshell module path discovery,
  `niri validate` on the shipped fragment.
- Executable only on GitHub Actions (no container runtime locally):
  the `fedora:44` container jobs as such. The commands inside them use the
  same probes `scripts/install-fedora.sh` uses (`dnf repoquery`, the
  documented COPR), so their semantics is the repository's own.

The `deploy --install as root` refusal case needs `sudo -n` and runs on the
GitHub runner; it was not locally executable (sandbox sudo policy).
