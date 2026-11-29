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
if RPM_BIN="$(rpm -ql qt6-qtdeclarative-devel 2>/dev/null | grep -m1 'bin/qmllint$')"; then
  [ -n "$RPM_BIN" ] && [ -x "$RPM_BIN" ] && QMLLINT="$RPM_BIN"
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

# Locate the Quickshell QML module and derive the shared import root that also
# holds the Qt6 modules (e.g. /usr/lib64/qt6/qml).
# The first rpm -ql line that MENTIONS qml/Quickshell can be the bare module
# directory (COPR build) or a file deep inside it (the official Fedora 44
# quickshell 0.2.1 package owns no directory entries) - both forms yield the
# same root after cutting at "/Quickshell". Verified against both packages.
QS_LINE=""
if QS_LINE="$(rpm -ql quickshell | grep -m1 'qml/Quickshell')"; then
  [ -n "$QS_LINE" ] || { echo 'FATAL: Quickshell QML module not found via rpm -ql'; exit 3; }
else
  echo 'FATAL: Quickshell QML module not found via rpm -ql (is quickshell installed?)'; exit 3
fi
IMPORTS="${QS_LINE%%/Quickshell*}"
echo "Quickshell evidence: $QS_LINE"
echo "Import root: $IMPORTS"
[ -d "$IMPORTS/Quickshell" ] || { echo "FATAL: $IMPORTS/Quickshell is not a directory on disk"; exit 3; }
[ -f "$IMPORTS/Quickshell/qmldir" ] || { echo "FATAL: $IMPORTS/Quickshell/qmldir missing - the module cannot resolve"; exit 3; }

mapfile -t files < <( { find qml -name '*.qml'; find . -maxdepth 1 -name '*.qml'; } | sort -u)
[ "${#files[@]}" -gt 0 ] || { echo 'FATAL: no QML files found'; exit 3; }

fail=0
for f in "${files[@]}"; do
  # -I adds the discovered module root so 'import Quickshell' and Qt modules resolve;
  # --max-warnings 0 makes any warning fail the run (suppressions only via .qmllint.ini).
  "$QMLLINT" --max-warnings 0 -I "$IMPORTS" "$f" || { echo "QMLLINT FAIL: $f"; fail=1; }
done
[ "$fail" -eq 0 ] && echo "OK: ${#files[@]} QML files lint clean"
exit "$fail"
