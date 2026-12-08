#!/usr/bin/env bash
# Python checks. The repository's Python is stdlib-only (AGENTS.md), so the
# toolchain is just: every file must parse, no undefined names (F821), no
# syntax-level errors (E9), and the CI helpers' own unit tests must pass.
#
# Ruff's full F class includes unused imports (F401), which is real but
# stylistic debt spread across a long-lived codebase; enabling it here would
# fail CI on day one without proving any bug. The selected rules are exactly
# the ones where a hit is a defect: a name that does not exist, code that
# cannot parse. Widening is a deliberate future step, documented in docs/CI.md.
#
# No baseline, no per-file exceptions, no failure-swallowing shortcuts: a
# failure is a failure.
set -euo pipefail
command -v python3 >/dev/null || { echo 'FATAL: python3 missing'; exit 3; }
command -v node >/dev/null || { echo 'FATAL: node missing'; exit 3; }
node --version

export PATH="$HOME/.local/bin:$PATH"
if ! command -v ruff >/dev/null; then
    python3 -m pip install --user -q ruff || { echo 'FATAL: could not install ruff'; exit 3; }
fi
ruff --version

python3 - <<'EOF'
import ast, pathlib
files = sorted(pathlib.Path('scripts').rglob('*.py')) + sorted(pathlib.Path('ci').rglob('*.py'))
assert files, 'no python files found - discovery is broken'
for f in files:
    ast.parse(f.read_text(encoding='utf-8'), str(f))
print(f'OK: {len(files)} python files parse')
EOF

ruff check --select F821,E9 --no-cache scripts/ ci/
PYTHONPATH=ci python3 -m unittest discover -s ci/unit -p 'test_*.py' -v
python3 ci/check_mutations.py
