#!/usr/bin/env bash
# qmllint every shipped QML file with the real Quickshell QML modules
# installed (Quickshell + Qt6 from Fedora 44 / the documented COPR), so
# import and type resolution is genuine, not assumed.
#
# This is the check that catches the historical startup-killer classes this
# repository actually shipped: a singleton missing `import Quickshell`
# ("Singleton is not a type"), an unbalanced object literal the engine
# rejected, and a component missing from its qmldir ("CommandRunner is not a
# type"). It proves NOTHING about runtime semantics (FileView.text being a
# method, Quickshell.env returning null, UPower fractions) or rendering - see
# docs/CI.md for that boundary.
#
# SUPPRESSION POLICY (calibrated, honest): the qmllint flag set is
# --max-warnings 0 - ANY warning that is not explicitly excluded by the
# repository-root .qmllint.ini fails the run. Every exclusion there is named
# with a reason and mirrored in docs/CI.md ("qmllint scope"); widening the
# gate means removing entries from that file, never editing this script.
# (Calibration note: Qt 6.10/6.11 qmllint has no --fail-on-warnings option;
# the equivalent is --max-warnings 0.)
#
# BINARY PINNING: a Qt5 qmllint often shadows /usr/bin on developer desktops
# (verified on the calibration host: qt5-qtdeclarative-devel provides a
# featureless /usr/bin/qmllint). The rpm-discovered Qt6 binary takes priority
# over whatever is first on PATH, and its version is asserted to be Qt 6.
set -euo pipefail
# Locate qmllint: prefer the Qt6 binary shipped by qt6-qtdeclarative-devel
# (under /usr/lib64/qt6/bin, off PATH in a minimal container); fall back to
# PATH only if that package is absent - and assert Qt 6 either way.
QMLLINT=""
RPM_FILES="$(rpm -ql qt6-qtdeclarative-devel 2>/dev/null || true)"
RPM_BIN="$(grep -m1 'bin/qmllint$' <<<"$RPM_FILES" || true)"
if [ -n "$RPM_BIN" ] && [ -x "$RPM_BIN" ]; then
  QMLLINT="$RPM_BIN"
fi
if [ -z "$QMLLINT" ]; then
  if command -v qmllint >/dev/null 2>&1; then
    QMLLINT="$(command -v qmllint)"
  else
    echo 'FATAL: qmllint not found (need qt6-qtdeclarative-devel or qmllint on PATH)'; exit 3
  fi
fi
# Capture the version tolerantly (a crashing binary must still reach the
# assertion below and fail loud with its error text, not abort here).
set +e
VERSION="$("$QMLLINT" --version 2>&1)"
set -e
echo "qmllint binary: $QMLLINT ($VERSION)"
# Reject Qt5-era qmllint outright: it syntax-checks only and silently passes
# everything the Qt6 tool would flag (verified on the calibration host).
if ! grep -qE 'qmllint 6\.' <<<"$VERSION"; then
  echo "FATAL: qmllint is not the Qt 6 tool (${VERSION:-no version output}) - refusing a fake green from the Qt5 syntax-only binary"; exit 3
fi

# The Quickshell QML module must exist on disk for import resolution - that
# is the real contract. The standard Fedora Qt6 qml directory is tried first
# (both the COPR 0.3.2 and the official 0.2.1 packages install the module
# there; verified against both RPM file lists), then the qml directory
# relative to the qmllint binary itself.
# (Run 4 lesson: piping `rpm -ql quickshell | grep -m1 ...` directly has
# proven unreliable inside the Actions container even with the package
# correctly installed - so rpm output is captured whole first and used only
# as an informational line, never as the gate.)
IMPORTS=""
for CAND in "/usr/lib64/qt6/qml" "/usr/lib/qt6/qml" "$(dirname "$(dirname "$QMLLINT")")/qml"; do
  if [ -f "$CAND/Quickshell/qmldir" ]; then IMPORTS="$CAND"; break; fi
done
[ -n "$IMPORTS" ] || { echo 'FATAL: Quickshell QML module (Quickshell/qmldir) not found in the standard Qt6 qml directories'; exit 3; }
echo "Import root: $IMPORTS (Quickshell/qmldir present on disk)"
QS_ALL="$(rpm -ql quickshell 2>&1)"
echo "rpm -ql quickshell: $(grep -c . <<<"$QS_ALL" || echo 0) entries"
if grep -q 'qml/Quickshell' <<<"$QS_ALL"; then
  echo 'rpm -ql: the quickshell package owns QML files (provenance confirmed)'
else
  echo 'NOTE: rpm -ql lists no qml/Quickshell entries (package layout quirk); the on-disk check above is the gate'
fi

mapfile -t files < <( { find qml -name '*.qml'; find . -maxdepth 1 -name '*.qml'; } | sort -u)
[ "${#files[@]}" -gt 0 ] || { echo 'FATAL: no QML files found'; exit 3; }

fail=0
for f in "${files[@]}"; do
  # -I adds the discovered module root so 'import Quickshell' and Qt modules resolve;
  # --max-warnings 0 makes any warning fail the run (suppressions only via .qmllint.ini).
  "$QMLLINT" --max-warnings 0 -I "$IMPORTS" "$f" || { echo "QMLLINT FAIL: $f"; fail=1; }
done
[ "$fail" -eq 0 ] && echo "OK: ${#files[@]} QML files lint clean"

# The debt ratchet (CPU plan P5): the --max-warnings 0 pass above gates warnings
# only; info-level debt stays visible but ungated. The ratchet fingerprints every
# finding and fails on any NEW one against the tracked baseline
# ci/qml_lint_baseline.json. When the baseline is absent (first landing, or a
# deliberate re-baseline PR) the run only PRINTS what scan would record and stays
# green here; committing the baseline afterwards turns the ratchet on.
if [ -f ci/qml_lint_baseline.json ]; then
  python3 ci/qml_ratchet.py check --qmllint "$QMLLINT" --imports "$IMPORTS" || fail=1
else
  echo "NOTE: ci/qml_lint_baseline.json is absent — ratchet not armed yet."
  python3 ci/qml_ratchet.py scan --qmllint "$QMLLINT" --imports "$IMPORTS" --out /tmp/qml_lint_baseline_proposal.json
  echo "Proposal written to /tmp/qml_lint_baseline_proposal.json: commit it (reviewed) to arm the gate."
fi
exit "$fail"
