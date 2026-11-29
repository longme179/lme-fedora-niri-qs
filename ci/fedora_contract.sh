#!/usr/bin/env bash
# Fedora-only contracts, run in the fedora:44 container:
#   1. the shipped niri integration fragment passes `niri validate`;
#   2. the deploy dry-run still exits 0 announcing read-only mode with a
#      real niri binary present;
#   3. every package the repository declares REQUIRED resolves through
#      `dnf repoquery` (official repositories or the documented COPR) -
#      the exact probe scripts/install-fedora.sh itself uses;
#   4. the choose-one power-profile provider has at least one resolvable
#      member. Optional sections are reported, never gated: they are
#      optional by contract and availability varies by release.
set -euo pipefail
command -v niri >/dev/null || { echo 'FATAL: niri missing'; exit 3; }
command -v python3 >/dev/null || { echo 'FATAL: python3 missing'; exit 3; }

niri validate --config config/niri/lme-shell.kdl
echo "OK: config/niri/lme-shell.kdl passes niri validate ($(niri --version 2>/dev/null || niri -v 2>/dev/null || echo niri))"

TMP=$(mktemp -d)
export HOME="$TMP/home" XDG_CONFIG_HOME="$TMP/home/.config" \
       XDG_DATA_HOME="$TMP/home/.local/share" XDG_STATE_HOME="$TMP/home/.local/state"
mkdir -p "$XDG_CONFIG_HOME" "$XDG_DATA_HOME" "$XDG_STATE_HOME"
out="$(./deploy.sh --skip-packages 2>&1)" || {
  echo 'FAIL: deploy dry-run failed with niri present:'; printf '%s\n' "$out" | tail -5; exit 1
}
grep -qF -- '(dry-run; no writes)' <<<"$out" || { echo "FAIL: dry-run announcement missing"; exit 1; }
echo "PASS deploy dry-run with real niri present"

python3 - <<'EOF'
import pathlib, subprocess, sys
sys.path.insert(0, 'ci')
import ci_lib

def resolves(pkg):
    r = subprocess.run(['dnf', '-q', 'repoquery', '--qf', '%{name}', pkg],
                       capture_output=True, text=True)
    return r.returncode == 0 and pkg in r.stdout.split()

req = ci_lib.parse_requirements(pathlib.Path('requirements-fedora.txt').read_text(encoding='utf-8'))
required = req['required-shell'] + req['required-desktop-integration']
missing = [p for p in required if not resolves(p)]
assert not missing, f'REQUIRED packages unresolvable via dnf repoquery: {missing}'
choose = req['power-profile-provider-choose-one']
assert any(resolves(p) for p in choose), f'no power-profile provider resolvable: {choose}'
for sec in ('optional-tools', 'optional-selected-ports', 'optional-image-studio'):
    got = [p for p in req.get(sec, []) if resolves(p)]
    print(f'INFO {sec}: {len(got)}/{len(req.get(sec, []))} resolvable (not gated - optional by contract)')
print(f'OK: {len(required)} required packages resolve; choose-one provider satisfied')
EOF
echo "fedora-contract: PASS"
