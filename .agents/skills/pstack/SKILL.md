---
name: pstack
description: >-
  Main engineering workflow and principles for maintaining LME Desktop Shell,
  adapted from cursor/plugins/pstack (Lauren Tan / poteto). Use for all
  non-trivial bug fixes, features, refactors, reviews, comment audits, and
  verification in this repository.
---

# pstack for LME Desktop Shell

This repository uses [pstack](https://github.com/cursor/plugins/tree/main/pstack)
(MIT) as its sole agent workflow skill. When the full `pstack` plugin is
installed locally, load its playbooks, leaf principles, and subagents directly:

- **Antigravity:** `~/.gemini/config/plugins/pstack/` (read `docs/harness/antigravity.md` first)
- **Cursor:** `~/.cursor/plugins/` (`skills/poteto-mode/SKILL.md`)
- **Claude Code:** `~/.claude/plugins/` (`docs/harness/claude-code.md`)

On a clean clone without the global plugin installed, follow the core workflow
and principles summarized below.

## Core workflow (`poteto-mode`)

1. **Restate the goal and pick the smallest complete change** before editing
   (`principle-laziness-protocol`).
2. **Subtract before you add** (`principle-subtract-before-you-add`): delete
   dead weight, stale shims, and redundant scaffolding first; migrate callers
   and remove legacy APIs in the same wave
   (`principle-migrate-callers-then-delete-legacy-apis`).
3. **Trace symptoms to root causes** (`principle-fix-root-causes`): fix the
   first place the system went wrong; never paper over broken state with guards
   or excuse comments.
4. **Name the data shape and boundaries first** (`principle-foundational-thinking`,
   `principle-boundary-discipline`): validate untrusted input at OS/IPC/config
   boundaries and keep internal logic pure and small.
5. **Encode lessons in structure** (`principle-encode-lessons-in-structure`):
   prefer types, lints, runtime checks, or behavioral tests over prose rules.
6. **Sequence verifiable units** (`principle-sequence-verifiable-units`): keep
   commits and PRs small, green at every step, and easy to review.

## Comments (`/no-comments` / Comment Sicko)

Ban narration, section banners, commented-out code, and workaround/excuse
sermons. Future agents treat excuse comments as law and propagate bad patterns.

Keep comments **only** for:
- Legal / SPDX license headers.
- Proven external-system `WHY` constraints we cannot reshape (Qt/Quickshell,
  Niri/Wayland, PipeWire, BlueZ, kernel/nftables), naming the removal condition
  if temporary.
- Public API contracts and CI-verified `REL:` file links.

If a comment says `do not remove` or `workaround` about our own code, reshape
the code or encode the constraint in a behavioral test instead of keeping prose.

## Testing & Verification (`prove-it-works` + `test-behavior-not-implementation`)

- **Test observable behavior, not implementation:** assert return values,
  errors, persisted files, CLI/IPC outputs, and side effects at real boundaries
  (`tempfile.TemporaryDirectory`, Node.js execution of `qml/**/*.js`, real
  Python modules). Do **not** add `read_text()` source-grep tests that pin
  internal QML variable names or formatting.
- **Red before Green (`/tdd`):** for every bug fix or new check, observe the
  test failing against the bug (or an injected mutant) before reporting pass.
- **Prove it against the real artifact:** run the repository CI gates
  (`./scripts/check.sh`, `./ci/check_repo.sh`, `./ci/check_qml_assets.sh`,
  `./ci/fedora_qmllint.sh`, `./ci/test_deploy_dryrun.sh`,
  `python3 ci/check_mutations.py`) and verify live Wayland/Qt/hardware changes
  on the running shell when possible; otherwise explicitly report what could
  not be verified headlessly.
- **Never tamper with quality gates:** do not add skips/tautologies, widen
  `config/architecture.json` or `.qmllint.ini`, inflate
  `ci/qml_lint_baseline.json`, or reduce `ci/check_mutations.py`.
