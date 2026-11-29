#!/usr/bin/env bash
# ci/release_gates.sh TAG
# Gates before any release artifact is built:
#   - the tag matches vX.Y.Z (semver core, no suffixes: the archive and
#     release title derive their version from it);
#   - CHANGELOG.md carries a non-empty "## Unreleased" section - the only
#     heading convention this CHANGELOG has ever had, and the section the
#     release notes are generated from;
#   - every blob in the tagged tree carries no secret signature (the same
#     stdlib scanner as the hygiene job, run against the tag, not the
#     checkout - what is released is what is scanned).
set -euo pipefail
TAG="${1:?usage: release_gates.sh TAG}"
[[ "$TAG" =~ ^v[0-9]+\.[0-9]+\.[0-9]+$ ]] || { echo "FAIL: tag '$TAG' is not vX.Y.Z"; exit 1; }

python3 - "$TAG" <<'EOF'
import pathlib, re, subprocess, sys
sys.path.insert(0, 'ci')
import ci_lib

text = pathlib.Path('CHANGELOG.md').read_text(encoding='utf-8')
m = re.search(r'^## Unreleased\s*$', text, re.M)
assert m, 'CHANGELOG.md has no "## Unreleased" section'
section = text[m.end():].split('\n## ', 1)[0]
bullets = [l for l in section.splitlines() if l.strip().startswith('- ')]
assert bullets, '"## Unreleased" has no bullet lines; refusing an empty release'

tree = subprocess.run(['git', 'ls-tree', '-r', '--name-only', sys.argv[1]],
                      capture_output=True, text=True, check=True).stdout.split()
for path in tree:
    raw = subprocess.run(['git', 'show', f'{sys.argv[1]}:{path}'], capture_output=True).stdout
    if len(raw) > 2_000_000 or b'\0' in raw[:4096]:
        continue
    hits = ci_lib.scan_secrets(raw.decode('utf-8', 'replace'))
    assert not hits, f'secret signature in tagged file {path}: {hits}'
print(f'OK: {len(bullets)} changelog bullets; {len(tree)} tagged files scanned clean')
EOF
