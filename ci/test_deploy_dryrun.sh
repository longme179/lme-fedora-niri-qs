#!/usr/bin/env bash
# The deploy entry point's read-only contract, proven in a throwaway HOME:
#   (a) ./deploy.sh with no arguments exits 0 announcing "(dry-run; no
#       writes)" and writes NOTHING under HOME;
#   (b) --skip-packages dry-run behaves identically;
#   (c) --rollback of a nonexistent journal fails with exit 1;
#   (d) scripts/install-fedora.sh: no-argument mode is a print-only preview
#       (exit 0), --help prints usage (exit 0), unknown args fail (exit 2);
#   (e) deploy refuses --install when run as root (the documented guard).
#
# The whole point of the HOME snapshot diff: "exit 0" alone would prove
# nothing about writes - the promise under test is that dry-run does not
# touch the user's files, and that is checked byte-for-byte, not asserted.
set -euo pipefail
command -v python3 >/dev/null || { echo 'FATAL: python3 missing'; exit 3; }
command -v sudo  >/dev/null || { echo 'FATAL: sudo missing'; exit 3; }

run_case() {  # name expected_exit required_output needle -- command...
  local name="$1" want="$2" needle="$3"; shift 3
  local out rc=0
  out="$("$@" 2>&1)" || rc=$?
  [ "$rc" -eq "$want" ] || { echo "FAIL $name: exit $rc, want $want"; printf '%s\n' "$out" | tail -5; exit 1; }
  grep -qF -- "$needle" <<<"$out" || { echo "FAIL $name: output lacks: $needle"; exit 1; }
  echo "PASS $name"
}

TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT
export HOME="$TMP/home" XDG_CONFIG_HOME="$TMP/home/.config" \
       XDG_DATA_HOME="$TMP/home/.local/share" XDG_STATE_HOME="$TMP/home/.local/state"
mkdir -p "$XDG_CONFIG_HOME" "$XDG_DATA_HOME" "$XDG_STATE_HOME"

snapshot() {
  cd "$TMP"
  find . -type f -o -type l | sort
  find . -type f -exec sha256sum {} + 2>/dev/null | sort -k2
}

before=$(snapshot)
run_case "deploy default is dry-run" 0 "(dry-run; no writes)" ./deploy.sh
run_case "deploy --skip-packages dry-run" 0 "(dry-run; no writes)" ./deploy.sh --skip-packages
after=$(snapshot)
if [ "$before" != "$after" ]; then
  echo 'FAIL: dry-run wrote into HOME'
  set +e
  diff <(printf '%s\n' "$before") <(printf '%s\n' "$after")
  set -e
  exit 1
fi
echo "PASS dry-run leaves HOME untouched (snapshot identical)"

run_case "rollback of nonexistent journal fails" 1 "Deployment failed" \
  ./deploy.sh --rollback "$TMP/no-such/journal"
run_case "install-fedora preview is print-only" 0 "Preview only" bash scripts/install-fedora.sh
run_case "install-fedora --help" 0 "Usage" bash scripts/install-fedora.sh --help
run_case "install-fedora rejects unknown arg" 2 "unknown argument" bash scripts/install-fedora.sh --bogus

# The root-refusal case needs passwordless sudo. Where it is unavailable
# (developer sandboxes) it is DECLARED skipped, never silently dropped -
# the GitHub runner has NOPASSWD sudo and always runs it. This mirrors the
# repository's own convention of marking "needs real-session check".
if sudo -n true >/dev/null 2>&1; then
  out_rc=0
  out="$(sudo -n ./deploy.sh --install --skip-packages 2>&1)" || out_rc=$?
  [ "$out_rc" -eq 1 ] && grep -qF -- "not sudo" <<<"$out" || {
    echo "FAIL deploy --install as root should exit 1 with the sudo refusal (got exit $out_rc)"
    printf '%s\n' "$out" | tail -3
    exit 1
  }
  echo "PASS deploy refuses --install as root"
else
  echo "SKIP (declared): root-refusal case needs passwordless sudo; it runs on the GitHub runner"
fi
echo "deploy-read-only contract: PASS"
