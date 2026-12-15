#!/usr/bin/env bash
# SPDX-License-Identifier: AGPL-3.0-or-later
# Role: fast repo checks (architecture/catalog, unittest discovery, bash syntax, demo JSON). REL: ci/unit/.
set -euo pipefail
repo_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"
cd -- "$repo_dir"
# Child interpreters (and focused runs) need the backend modules on the path.
export PYTHONPATH="$repo_dir/scripts:$repo_dir/ci${PYTHONPATH:+:$PYTHONPATH}"
export PATH="$HOME/.local/bin:$PATH"
./scripts/check-architecture.sh
python3 scripts/feature_catalog.py --check
./ci/check_qml_assets.sh
if command -v ruff >/dev/null 2>&1; then
    ruff check --select F821,E9 --no-cache scripts/ ci/
fi
python3 -m unittest discover -s ci/unit -v
python3 ci/check_mutations.py
# tests/ is a local-only working set (untracked since the 2026-11-13 policy): run it where
# it exists, skip with a note on fresh clones.
if [ -d tests ]; then
    python3 -m unittest discover -s tests -v
else
    printf 'Tests directory absent (local-only policy) — skipping discovery.\n'
fi
for script in ./*.sh scripts/*.sh; do
    bash -n "$script"
done
python3 scripts/prefs_store.py --read | python3 -c '
import json, sys
prefs = json.load(sys.stdin)
assert prefs["ok"] and prefs["preferences"]["language"] == "en"
print("Prefs store read: valid")
'
python3 scripts/platform_ops.py --op platformRefresh | python3 -c '
import json, sys
res = json.load(sys.stdin)
assert res["ok"] and "platform" in res and "batterySaver" in res
assert "brightness" in res and "charging" in res and "rfkill" in res
print("Platform ops refresh: valid")
'
python3 scripts/local_ops.py --op calculate --payload '{"query":"2+2"}' | python3 -c '
import json, sys
res = json.load(sys.stdin)
assert res["ok"] and res["message"] == "4"
print("Local ops calculate: valid")
'
printf 'Backend tests and Bash syntax checks passed.\n'
printf 'For GUI checks, use scripts/start.sh --preview in a Wayland session.\n'
