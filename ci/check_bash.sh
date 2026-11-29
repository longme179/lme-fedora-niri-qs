#!/usr/bin/env bash
# Every shipped shell script must parse and lint.
#
# WHY: deploy.sh and scripts/install-fedora.sh are the owner-facing install
# path; a syntax error there breaks every install before anything else runs.
# The linter runs at error severity: style noise on a long-lived script set
# drowns the defects that matter. Raising severity is an explicit future
# decision, not a default.
set -euo pipefail
command -v shellcheck >/dev/null || { echo 'FATAL: shellcheck missing'; exit 3; }

mapfile -t scripts < <(find . -name '*.sh' -not -path './.git/*' | sort)
[ "${#scripts[@]}" -gt 0 ] || { echo 'FATAL: no .sh found - discovery is broken'; exit 3; }

fail=0
for s in "${scripts[@]}"; do
  bash -n "$s" || { echo "SYNTAX FAIL: $s"; fail=1; }
  shellcheck -S error "$s" || { echo "LINT FAIL: $s"; fail=1; }
done
[ "$fail" -eq 0 ] && echo "OK: ${#scripts[@]} scripts (bash -n + shellcheck -S error)"
exit "$fail"
