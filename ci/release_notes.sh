#!/usr/bin/env bash
# ci/release_notes.sh TAG -> release notes on stdout.
# The notes are the CHANGELOG "## Unreleased" bullets verbatim: the
# convention this repository already releases by. No transformation, so the
# release page says exactly what the changelog says.
set -euo pipefail
TAG="${1:?usage: release_notes.sh TAG}"
python3 - "$TAG" <<'EOF'
import pathlib, re, sys
text = pathlib.Path('CHANGELOG.md').read_text(encoding='utf-8')
m = re.search(r'^## Unreleased\s*$', text, re.M)
assert m, 'no Unreleased section'
sys.stdout.write(text[m.end():].split('\n## ', 1)[0].strip() + '\n')
EOF
