#!/usr/bin/env bash
# SPDX-License-Identifier: AGPL-3.0-or-later
# Role: doctor.sh (unclassified) — orchestration/helper script; see docs/WORKSPACE_MAP.md.
set -uo pipefail

required_failures=0
optional_missing=0
required() {
    if command -v "$1" >/dev/null 2>&1; then
        printf 'OK       %-22s %s\n' "$1" "$(command -v "$1")"
    else
        printf 'MISSING  %-22s install %s\n' "$1" "$2"
        required_failures=$((required_failures + 1))
    fi
}
optional() {
    if command -v "$1" >/dev/null 2>&1; then
        printf 'OK       %-22s %s\n' "$1" "$(command -v "$1")"
    else
        printf 'OPTIONAL %-22s %s\n' "$1" "$2"
        optional_missing=$((optional_missing + 1))
    fi
}

printf 'LME Shell: read-only runtime checks\n\n'
qs_binary="${LME_QS_BINARY:-}"
managed_binary="${XDG_DATA_HOME:-$HOME/.local/share}/lme-shell/deployment/bin/quickshell"
if [[ -z "$qs_binary" && -x "$managed_binary" ]]; then qs_binary="$managed_binary"; fi
if [[ -z "$qs_binary" ]]; then qs_binary="$(command -v quickshell || command -v qs || true)"; fi
if [[ -n "$qs_binary" ]]; then
    printf 'OK       %-22s %s\n' Quickshell "$qs_binary"
else
    required quickshell quickshell
fi
required python3 python3
optional git 'GitHub updates in Settings > About: git'
if /usr/bin/python3 -c 'from gi.repository import Gio, GLib' >/dev/null 2>&1; then
    printf 'OK       Gio/GLib for native Bluetooth pairing\n'
else
    printf 'OPTIONAL Native Bluetooth pairing: install python3-gobject-base\n'
    optional_missing=$((optional_missing + 1))
fi
required niri niri
if command -v niri >/dev/null 2>&1; then
    if niri --version | python3 -c 'import re, sys; match = re.search(r"(\d+)\.(\d+)", sys.stdin.read()); sys.exit(0 if match and tuple(map(int, match.groups())) >= (26, 4) else 1)'; then
        printf 'OK       niri version is at least 26.04\n'
    else
        printf 'MISSING  niri 26.04 or newer for compositor blur presets\n'
        required_failures=$((required_failures + 1))
    fi
fi
required nmcli NetworkManager
required wpctl wireplumber
required brightnessctl brightnessctl
required bluetoothctl bluez
required busctl systemd
required pkexec polkit
optional rfkill 'Bluetooth software-block recovery: util-linux'
if [[ -n "$qs_binary" ]] && command -v python3 >/dev/null 2>&1; then
    if "$qs_binary" --version | python3 -c 'import re, sys; match = re.search(r"(\d+)\.(\d+)\.(\d+)", sys.stdin.read()); sys.exit(0 if match and tuple(map(int, match.groups())) >= (0, 3, 2) else 1)'; then
        printf 'OK       Quickshell version is at least 0.3.2\n'
    else
        printf 'MISSING  Quickshell 0.3.2 or newer with PipeWire, Polkit and Wayland support\n'
        required_failures=$((required_failures + 1))
    fi
fi
optional powerprofilesctl 'power-profile CLI; busctl also supports Fedora tuned-ppd'
optional swaylock 'emergency lock fallback — the native session lock is primary (Settings > Lock screen)'
optional swayidle 'laptop idle profiles; enable in Settings > Idle and sleep'
optional wlsunset 'Night Light gamma control; Settings > Night Light'
optional flameshot 'screenshot capture and editing: area (Print) and full screen (Ctrl+Print)'
optional wl-mirror 'external display mirroring: wl-mirror'
optional wf-recorder 'screen recording: wf-recorder'
optional ffmpeg 'recording encoder checks and container conversion: ffmpeg-free or a compatible full build'
optional ffprobe 'recorded audio-track validation: ffmpeg-free or a compatible full build'
optional pactl 'recording and audio ports/profiles/app outputs: pulseaudio-utils'
optional pw-dump 'verified local app audio routing: pipewire-utils'
optional pw-metadata 'explicit local app audio routing: pipewire-utils'
optional slurp 'recording region selection: slurp'
optional cava 'media audio visualization: cava'
optional matugen 'Material wallpaper palettes: matugen'
optional gowall 'image studio: gowall v0.2.4 from upstream'
optional awww 'wallpaper selection and restoration'
optional awww-daemon 'wallpaper daemon'
optional nm-connection-editor 'advanced Wi-Fi setup: network-manager-applet'
optional blueman-manager 'external Bluetooth device settings: blueman'
optional pavucontrol 'advanced audio setup: pavucontrol'
optional notify-send 'notification smoke test: libnotify'
optional kitty 'default terminal; configurable'
optional serpantinum-audio 'Serpantinum equalizer daemon; build from upstream https://github.com/ilyamiro/serpantinum-audio'
optional fcitx5-remote 'fcitx5 input-method indicator: fcitx5'
required wl-copy wl-clipboard
required wl-paste wl-clipboard

if command -v fc-match >/dev/null 2>&1; then
    if [[ "$(fc-match -f '%{family}' Roboto)" == *Roboto* ]]; then
        printf 'OK       Roboto typography available\n'
    else
        printf 'OPTIONAL Roboto font missing; install google-roboto-fonts\n'
        optional_missing=$((optional_missing + 1))
    fi
fi

printf '\nSession checks\n'
if [[ -n "${WAYLAND_DISPLAY:-}" ]]; then
    printf 'OK       WAYLAND_DISPLAY is present\n'
else
    printf 'MISSING  WAYLAND_DISPLAY; run the shell inside a niri Wayland session\n'
    required_failures=$((required_failures + 1))
fi
if [[ -n "${DBUS_SESSION_BUS_ADDRESS:-}" ]]; then
    printf 'OK       session D-Bus address is present\n'
else
    printf 'MISSING  session D-Bus address; notifications and MPRIS need session D-Bus\n'
    required_failures=$((required_failures + 1))
fi
if command -v niri >/dev/null 2>&1; then
    if niri msg --json outputs >/dev/null 2>&1; then
        printf 'OK       niri IPC responds\n'
    else
        printf 'MISSING  niri IPC; run this check inside the target niri session\n'
        required_failures=$((required_failures + 1))
    fi
fi
if [[ -n "$qs_binary" ]]; then
    "$qs_binary" --version 2>&1 || true
    printf 'INFO     Built-in authentication: run quickshell -c lme-shell ipc call shell authenticationStatus\n'
    printf 'INFO     Custom Quickshell builds need SERVICE_POLKIT=ON; see docs/AUTHENTICATION.md\n'
fi
if command -v busctl >/dev/null 2>&1; then
    if busctl --system get-property org.freedesktop.UPower.PowerProfiles \
            /org/freedesktop/UPower/PowerProfiles org.freedesktop.UPower.PowerProfiles \
            ActiveProfile >/dev/null 2>&1 ||
        busctl --system get-property net.hadess.PowerProfiles /net/hadess/PowerProfiles \
            net.hadess.PowerProfiles ActiveProfile >/dev/null 2>&1; then
        printf 'OK       a compatible power-profile provider responds\n'
    else
        printf 'OPTIONAL no power-profile provider responds; keep one working tuned-ppd or PPD service\n'
        optional_missing=$((optional_missing + 1))
    fi
fi

if [[ -r /proc/driver/nvidia/params ]]; then
    dri_cards=(/dev/dri/card*)
    if ((${#dri_cards[@]} >= 2)); then
        printf 'INFO     Hybrid GPU detected (%d DRM cards with NVIDIA driver); see docs/TROUBLESHOOTING.md for niri render/ignore-drm-device tips\n' "${#dri_cards[@]}"
        if command -v pgrep >/dev/null 2>&1; then
            niri_pid="$(pgrep -u "$(id -u)" -x niri 2>/dev/null | head -n 1 || true)"
            if [[ -n "$niri_pid" && -d "/proc/$niri_pid/fd" ]]; then
                niri_nv_fds="$(readlink /proc/"$niri_pid"/fd/* 2>/dev/null | grep -c '^/dev/nvidia' || true)"
                if ((niri_nv_fds > 0)); then
                    printf 'INFO     niri (pid %s) holds %d open /dev/nvidia* FDs on hybrid GPU; add ignore-drm-device for both dGPU -card and -render by-path nodes (niri#3993, see docs/TROUBLESHOOTING.md)\n' "$niri_pid" "$niri_nv_fds"
                fi
            fi
        fi
    fi
    if [[ -r /proc/driver/nvidia/version ]] && [[ "$(uname -r)" == 7.3.* ]]; then
        if grep -qs 'Open Kernel Module.*620\.73\.04' /proc/driver/nvidia/version &&
            grep -qs 'Runtime D3 status:[[:space:]]*Disabled by default' /proc/driver/nvidia/gpus/*/power 2>/dev/null; then
            printf 'INFO     nvidia-open 620.73.04 on Linux 7.3.x has broken Runtime D3 (NVIDIA#1507, fixed in 620.85.02); upgrade driver to avoid s2idle resume freezes\n'
        fi
    fi
    if grep -qs 'EnableS0ixPowerManagement: 0' /proc/driver/nvidia/params; then
        printf 'INFO     NVIDIA EnableS0ixPowerManagement=0; on s2idle laptops, test NVreg_EnableS0ixPowerManagement=1 if resume freezes (see docs/TROUBLESHOOTING.md)\n'
    fi
    if [[ -r /sys/power/mem_sleep ]] && grep -qs '\[s2idle\]' /sys/power/mem_sleep &&
        [[ -r /sys/module/acpiphp/parameters/disable ]] && [[ "$(cat /sys/module/acpiphp/parameters/disable)" == "N" ]]; then
        for nv_gpu in /proc/driver/nvidia/gpus/*; do
            [[ -d "$nv_gpu" ]] || continue
            nv_bdf="${nv_gpu##*/}"
            nv_slot_addr="${nv_bdf%.*}"
            if grep -qsx "$nv_slot_addr" /sys/bus/pci/slots/*/address 2>/dev/null; then
                printf 'INFO     NVIDIA GPU %s is exposed to acpiphp on s2idle; if nvidia-smi loses the GPU after suspend (kacpi_hotplug), see docs/TROUBLESHOOTING.md\n' "$nv_bdf"
                break
            fi
        done
    fi
fi

config_base="${XDG_CONFIG_HOME:-$HOME/.config}"
if [[ -f "$config_base/quickshell/lme-shell/shell.qml" ]]; then
    printf 'OK       installed Quickshell entry point\n'
else
    printf 'MISSING  installed config; run scripts/install.sh\n'
    required_failures=$((required_failures + 1))
fi
printf '\n%d required checks missing; %d optional tools unavailable.\n' "$required_failures" "$optional_missing"
printf 'No settings, services, radios, or power state were changed.\n'
if ((required_failures > 0)); then exit 1; fi
