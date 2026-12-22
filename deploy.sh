#!/usr/bin/env bash
# SPDX-License-Identifier: AGPL-3.0-or-later
# REL: scripts/deploy.py, docs/WORKSPACE_MAP.md
set -euo pipefail
repo_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
exec python3 "$repo_dir/scripts/deploy.py" "$@"
