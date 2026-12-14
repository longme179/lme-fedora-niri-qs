#!/usr/bin/env bash
# SPDX-License-Identifier: AGPL-3.0-or-later
# Role: build-shaders.sh (unclassified) — orchestration/helper script; see docs/WORKSPACE_MAP.md.
set -euo pipefail
repo_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"
if [[ -n "${QSB_BINARY:-}" ]]; then
    qsb_binary="$QSB_BINARY"
elif command -v qsb >/dev/null 2>&1; then
    qsb_binary="qsb"
elif command -v qsb-qt6 >/dev/null 2>&1; then
    qsb_binary="qsb-qt6"
elif [[ -x /usr/lib64/qt6/bin/qsb ]]; then
    qsb_binary="/usr/lib64/qt6/bin/qsb"
else
    printf 'FATAL: Qt6 qsb shader compiler not found (tried qsb, qsb-qt6, /usr/lib64/qt6/bin/qsb)\n' >&2
    exit 1
fi
for shader in "$repo_dir"/qml/components/shaders/*.frag "$repo_dir"/qml/components/shaders/*.vert; do
    [[ -f "$shader" ]] || continue
    "$qsb_binary" --glsl "100 es,120,150" --hlsl 50 --msl 12 -o "$shader.qsb" "$shader"
done
