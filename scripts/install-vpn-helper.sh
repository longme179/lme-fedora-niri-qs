#!/usr/bin/env bash
# SPDX-License-Identifier: AGPL-3.0-or-later
# Role: install-vpn-helper.sh — installs the root-owned VPN helper and NM dispatcher cleanup hook.
set -euo pipefail

repo_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"
case "${1:---dry-run}" in
    --dry-run)
        printf 'Install a root-owned helper: %s -> /usr/local/libexec/lme-shell-vpn\n' "$repo_dir/scripts/vpn_control.py"
        printf 'Install NM dispatcher hook: /etc/NetworkManager/dispatcher.d/90-lme-vpn-cleanup\n'
        printf 'Run: sudo %q --install\n' "$repo_dir/scripts/install-vpn-helper.sh"
        exit 0
        ;;
    --install) ;;
    --help|-h)
        printf 'Usage: scripts/install-vpn-helper.sh [--dry-run|--install]\nDefault: preview. --install requires root. Existing helper is backed up.\n'
        exit 0
        ;;
    *)
        printf 'Error: unknown option.\n' >&2
        exit 2
        ;;
esac

if (($# != 1)); then
    printf 'Error: supply --install only.\n' >&2
    exit 2
fi
if ((EUID != 0)); then
    printf 'Error: run this installer with sudo.\n' >&2
    exit 1
fi

parent=/usr/local/libexec
target="$parent/lme-shell-vpn"
if [[ -L "$parent" || -L "$target" ]]; then
    printf 'Error: helper paths must not be symlinks.\n' >&2
    exit 1
fi
if [[ ! -d "$parent" ]]; then
    install -d -o root -g root -m 0755 "$parent"
fi
for ancestor in / /usr /usr/local "$parent"; do
    if [[ "$(stat -c %u "$ancestor")" != 0 ]] || [[ -n "$(find "$ancestor" -maxdepth 0 -perm /022 -print)" ]]; then
        printf 'Error: unsafe helper parent: %s\n' "$ancestor" >&2
        exit 1
    fi
done

if [[ -e "$target" ]]; then
    cp --preserve=all -- "$target" "$target.backup-$(date +%Y%m%d-%H%M%S)-$$"
fi
install -o root -g root -m 0755 "$repo_dir/scripts/vpn_control.py" "$target"

dispatcher_dir=/etc/NetworkManager/dispatcher.d
dispatcher_target="$dispatcher_dir/90-lme-vpn-cleanup"
if [[ -L "$dispatcher_dir" || -L "$dispatcher_target" ]]; then
    printf 'Error: dispatcher paths must not be symlinks.\n' >&2
    exit 1
fi
if [[ ! -d "$dispatcher_dir" ]]; then
    install -d -o root -g root -m 0755 "$dispatcher_dir"
fi
tmp_hook="$(mktemp)"
trap 'rm -f -- "$tmp_hook"' EXIT
cat >"$tmp_hook" <<'EOF'
#!/usr/bin/env bash
set -euo pipefail
case "${2:-}" in
    vpn-down|down)
        if [[ -n "${1:-}" ]]; then
            /usr/bin/python3 -I /usr/local/libexec/lme-shell-vpn split-iface-down --iface "$1" >/dev/null 2>&1 || true
        fi
        ;;
esac
EOF
install -o root -g root -m 0755 "$tmp_hook" "$dispatcher_target"

printf 'Installed. The shell will ask through Polkit when applying VPN kernel rules.\n'
