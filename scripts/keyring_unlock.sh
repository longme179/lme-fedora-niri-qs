#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
# Role: unlock the login keyring with the password PAM just accepted (Phase 3 caller:
# qml/services/LockState.qml; Phase 0 of the lock port ships it uncalled).
# Vendored from snowarch/iNiR v3.1.0 scripts/keyring/{unlock,is_unlocked}.sh @ edca6cc
# (GPL-3.0, itself based on https://unix.stackexchange.com/a/602935); the two helpers
# are inlined into one standalone script. Requires UNLOCK_PASSWORD in the environment;
# never prompts, so a caller bug cannot block the unlock path.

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
        exit 0  # already unlocked
    fi
fi

# Unlock an already-running daemon non-destructively (never kill systemd's
# gnome-keyring-daemon.service or spawn a detached daemon inside a subshell
# whose D-Bus/SSH exports would be discarded on exit).
if command -v pgrep >/dev/null 2>&1 && pgrep -u "$(id -u)" -x gnome-keyring-daemon >/dev/null 2>&1; then
    printf '%s' "${pw}" | gnome-keyring-daemon --unlock >/dev/null 2>&1 || true
fi
