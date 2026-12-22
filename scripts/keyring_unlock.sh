#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
# Vendored from snowarch/iNiR v3.1.0 scripts/keyring/{unlock,is_unlocked}.sh @ edca6cc
# (GPL-3.0, based on https://unix.stackexchange.com/a/602935).

set -euo pipefail
pw=""
trap 'unset pw UNLOCK_PASSWORD' EXIT

if [[ -n "${UNLOCK_PASSWORD:-}" ]]; then
    pw="${UNLOCK_PASSWORD}"
elif [[ ! -t 0 ]]; then
    IFS= read -r pw || true
fi

if [[ -z "${pw}" ]]; then
    printf 'keyring_unlock.sh: password on stdin (or UNLOCK_PASSWORD) is required\n' >&2
    exit 2
fi

if ! command -v gnome-keyring-daemon >/dev/null 2>&1; then
    exit 0
fi

if command -v busctl >/dev/null 2>&1; then
    locked_state=$(busctl --user get-property org.freedesktop.secrets \
        /org/freedesktop/secrets/collection/login \
        org.freedesktop.Secret.Collection Locked 2>/dev/null || true)
    if [[ "${locked_state}" == "b false" ]]; then
        exit 0
    fi
fi

# Unlock the running daemon without killing systemd's gnome-keyring-daemon.service
# or spawning a subshell daemon whose D-Bus/SSH exports disappear on exit.
if command -v pgrep >/dev/null 2>&1 && pgrep -u "$(id -u)" -x gnome-keyring-daemon >/dev/null 2>&1; then
    printf '%s' "${pw}" | gnome-keyring-daemon --unlock >/dev/null 2>&1 || true
fi
