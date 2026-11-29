#!/usr/bin/env bash
# qmllint every shipped QML file with the real Quickshell QML modules
# installed (Quickshell + Qt6 from Fedora 44 / the documented COPR), so
# import and type resolution is genuine, not assumed.
#
# This is the check that catches the historical startup-killer classes this
# repository actually shipped: a singleton missing `import Quickshell`
# ("Singleton is not a type"), an unbalanced object literal the engine
# rejected, a component missing from its qmldir ("CommandRunner is not a
# type"), and unqualified delegate access ("index is not defined").
#
# It proves NOTHING about runtime semantics (FileView.text being a method,
# Quickshell.env returning null, UPower fractions) or rendering - see
# docs/CI.md for that boundary.
#
# NO warning suppressions are shipped: --fail-on-warnings means any warning
# fails the run. If a warning must be tolerated, the disable must be named
# inline with a reason and listed in docs/CI.md - never a blanket flag.
set -euo pipefail
# Locate qmllint: on a full Fedora desktop it sits at /usr/bin/qmllint, but in
# a minimal container qt6-qtdeclarative-devel puts it under /usr/lib64/qt6/bin,
# which is not on PATH - so fall back to discovering it via rpm.
QMLLINT=""
if command -v qmllint >/dev/null 2>&1; then
  QMLLINT="$(command -v qmllint)"
else
  if QMLLINT="$(rpm -ql qt6-qtdeclarative-devel | grep -m1 'bin/qmllint$')"; then
    [ -x "$QMLLINT" ] || { echo "FATAL: $QMLLINT is not executable"; exit 3; }
  else
    echo 'FATAL: qmllint not found on PATH nor in qt6-qtdeclarative-devel'; exit 3
  fi
fi
echo "qmllint binary: $QMLLINT"

# Locate the Quickshell QML module directory and derive the shared import
# root that also holds the Qt6 modules (e.g. /usr/lib64/qt6/qml).
QS_DIR=""
if QS_DIR="$(rpm -ql quickshell | grep -m1 -E 'qml/Quickshell/?$')"; then
  [ -n "$QS_DIR" ] || { echo 'FATAL: Quickshell QML module not found via rpm -ql'; exit 3; }
else
  echo 'FATAL: Quickshell QML module not found via rpm -ql'; exit 3
fi
IMPORTS=$(dirname "$(dirname "${QS_DIR%/}")")
echo "Quickshell module: ${QS_DIR%/}"
echo "Import root: $IMPORTS"

mapfile -t files < <( { find qml -name '*.qml'; find . -maxdepth 1 -name '*.qml'; } | sort -u)
[ "${#files[@]}" -gt 0 ] || { echo 'FATAL: no QML files found'; exit 3; }

fail=0
for f in "${files[@]}"; do
  # -I adds the discovered module root so 'import Quickshell' and Qt modules resolve.
  "$QMLLINT" --fail-on-warnings -I "$IMPORTS" "$f" || { echo "QMLLINT FAIL: $f"; fail=1; }
done
[ "$fail" -eq 0 ] && echo "OK: ${#files[@]} QML files lint clean"
exit "$fail"
