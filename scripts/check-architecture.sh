#!/usr/bin/env bash
# REL: scripts/check_architecture.py, config/architecture.json
set -euo pipefail
exec python3 "$(dirname -- "${BASH_SOURCE[0]}")/check_architecture.py"
