<p align="center">
  <img src="docs/media/hero-banner.svg" alt="LME Desktop Shell — Fedora 44, niri, and Quickshell" width="100%">
</p>

<p align="center">
  <a href="#three-surface-engines"><img src="https://img.shields.io/badge/Surface_Engines-Smoked_%7C_Liquid_Glass_%7C_Claude_Editorial-cc785c?style=for-the-badge" alt="3 Surface Engines"></a>
  <img src="https://img.shields.io/badge/Fedora-44-51a2da?style=for-the-badge&logo=fedora&logoColor=white" alt="Fedora 44">
  <img src="https://img.shields.io/badge/niri-26.04%2B-80ffea?style=for-the-badge" alt="niri 26.04+">
  <img src="https://img.shields.io/badge/Quickshell-0.3.2%2B-9580ff?style=for-the-badge" alt="Quickshell 0.3.2+">
  <img src="https://img.shields.io/badge/License-AGPL--3.0--or--later-5db872?style=for-the-badge" alt="AGPL-3.0-or-later">
</p>

<p align="center">
  <a href="#three-surface-engines"><strong>Surface Styles</strong></a> ·
  <a href="#motion--activity-island"><strong>Fluid Motion</strong></a> ·
  <a href="#feature-gallery"><strong>Gallery</strong></a> ·
  <a href="#quick-install"><strong>Install</strong></a> ·
  <a href="#shortcuts"><strong>Shortcuts</strong></a> ·
  <a href="#documentation"><strong>Docs</strong></a> ·
  <a href="CHANGELOG.md"><strong>Changelog</strong></a>
</p>

<br>

> **One Wayland desktop shell. Three distinct design languages.**
> Built for **Fedora 44 + niri** with **Quickshell & Qt6/QML**, LME Shell gives you a modular top bar, an animated Activity Island, a drag-and-drop Control Center, multi-country VPN split tunneling, a 2-column Audio Mixer with a 10-band equalizer, a 9-role Typography Scale, and a native Wayland lock screen — without ever forcing you to hand-edit QML.

<p align="center">
  <img src="docs/media/pillars-art.svg" alt="LME Shell Four Architectural Pillars" width="100%">
</p>

---

## Three Surface Engines

Switch live in **Settings → Appearance** between **Smoked Material**, **Liquid Glass**, and **Claude Editorial** (both **Warm Cream** light and **Warm Charcoal** dark). Every mode is non-destructive: your saved palette, opacity, glass tuning, and font overrides stay untouched and return the instant you switch back.

<p align="center">
  <img src="docs/media/surface-styles.gif" alt="Live surface style transition: Smoked Material to Liquid Glass to Claude Editorial Warm Cream to Warm Charcoal" width="940">
</p>
<p align="center"><sub><em>Live Quickshell render cycling across Smoked Material, Refractive Liquid Glass, Claude Editorial Warm Cream, and Warm Charcoal.</em></sub></p>

<table>
  <tr>
    <th width="50%">Claude Editorial · Warm Charcoal</th>
    <th width="50%">Claude Editorial · Warm Cream</th>
  </tr>
  <tr>
    <td><img src="docs/media/showcase-claude-dark.jpg" alt="Claude Editorial Warm Charcoal surface style with warm dark paper surfaces, 1px hairlines, coral accents and serif typography" width="100%"></td>
    <td><img src="docs/media/showcase-claude-light.jpg" alt="Claude Editorial Warm Cream surface style with parchment canvas, 1px hairlines, coral accents and Activity Island" width="100%"></td>
  </tr>
  <tr>
    <td><sub>Opaque warm charcoal (<code>#181715</code> / <code>#252320</code>), crisp 1 px hairlines, 8/12/16 px corners, editorial serif typography, and calm non-rippling controls.</sub></td>
    <td><sub>Tinted cream parchment (<code>#FAF9F5</code> / <code>#EFE9DE</code>), deep warm ink (<code>#141413</code>), restrained coral CTAs (<code>#CC785C</code>), and zero visual noise.</sub></td>
  </tr>
  <tr>
    <th width="50%">Refractive Liquid Glass</th>
    <th width="50%">Live Desktop · Smoked Material</th>
  </tr>
  <tr>
    <td><img src="docs/media/showcase-liquid-glass.jpg" alt="Liquid Glass surface style with frosted niri backdrop blur, specular edges and translucent panels" width="100%"></td>
    <td><img src="docs/media/desktop.jpg" alt="Real Fedora 44 laptop desktop running LME Shell in Smoked Material mode" width="100%"></td>
  </tr>
  <tr>
    <td><sub>Qt6 <code>.qsb</code> optical edge shader + native niri 26.04+ scoped <code>BackgroundEffect</code> blur. Clear, Frosted, and Vivid material presets.</sub></td>
    <td><sub>Material 3 Expressive pills, 35 Gowall palettes + LME Dracula, or dynamic Material palettes extracted directly from your wallpaper via <code>matugen</code>.</sub></td>
  </tr>
</table>

---

## Motion & Activity Island

LME ships **7 distinct motion engines** in [`config/motion-presets.json`](config/motion-presets.json) — from critically damped **Editorial** slides to **Fluid**, which combines continuous container morphing with a custom 2D SDF (`smin`) liquid-blending fragment shader and zero idle GPU cost once springs settle.

<table>
  <tr>
    <td width="46%" align="center" valign="middle">
      <img src="docs/media/activity-island-motion.gif" alt="Activity Island running live Cava spectrum, sinusoidal wave progress bar, and drifting ambient shapes" width="380">
      <br><sub><em>Activity Island: live Cava spectrum, sinusoidal wave scrubber, drifting ambient shapes, focus timer &amp; lyrics.</em></sub>
    </td>
    <td width="54%" valign="top">

| Motion Preset | Character |
| --- | --- |
| **Fluid** | Continuous panel morphing + 2D SDF circular `smin` liquid droplet detach on Activity Island and bar islands |
| **Editorial** | Short local travel, critically damped, zero bounce — pairs seamlessly with Claude Editorial |
| **Aperture** | Origin-anchored optical unfurl with taut springs and swift zero-overshoot exit |
| **Jelly-v2** | Lively low-damping springs paired with GPU mesh-shear elasticity |
| **Jelly** | Expressive squash-and-stretch spring curves |
| **Expressive** | Material 3 spring slides with tunable speed and bounce |
| **Smooth** | Calm, predictable critically damped motion |

All shaders and animations unload automatically when panels are parked (`maxPages: 0` retained trees for instant reopens at 0 idle wakeups) or when **Battery Saver** is enabled.

  </td>
  </tr>
</table>

---

## Feature Gallery

<table>
  <tr>
    <th width="50%">2-Column Audio Mixer &amp; 10-Band Equalizer</th>
    <th width="50%">Multi-Country VPN &amp; Split Tunneling</th>
  </tr>
  <tr>
    <td><img src="docs/media/showcase-audio-mixer.jpg" alt="Control Center 2-column Audio Mixer paired with the 10-band Serpantinum Equalizer panel" width="100%"></td>
    <td><img src="docs/media/showcase-vpn-split.jpg" alt="Multi-country VPN panel and split-tunneling Settings page in Claude Dark mode" width="100%"></td>
  </tr>
  <tr>
    <td><sub>Per-app PipeWire routing, hardware port &amp; profile switching, and an optional 10-band Serpantinum equalizer with balance, dynamics, and presets.</sub></td>
    <td><sub>WireGuard, OpenVPN, Tailscale, and free multi-country presets with cgroup-scoped per-app inclusive split tunneling and fail-closed kill switch.</sub></td>
  </tr>
  <tr>
    <th width="50%">Unified 9-Role Typography Scale</th>
    <th width="50%">Native Wayland Lock Screen</th>
  </tr>
  <tr>
    <td><img src="docs/media/showcase-typography.jpg" alt="Elements and fonts settings page with live FontShowcase and 9 semantic font-size sliders" width="100%"></td>
    <td><img src="docs/media/lock-screen.jpg" alt="Native Wayland session lock screen with large clock, date and unlock prompt" width="100%"></td>
  </tr>
  <tr>
    <td><sub>9 independent size roles (Body, Headings, Captions, Buttons, Top Bar up to 26 px with auto-height, Monospace, Hero Clocks, Notification Title/Body) — zero hardcoded UI pixel sizes anywhere in QML.</sub></td>
    <td><sub>Built on <code>ext-session-lock</code> with PAM + fingerprint support, lock media controls, battery/weather status, and pre-sleep suspend handshake.</sub></td>
  </tr>
</table>

### Live Desktop Clips (Captured on Fedora 44 · niri 26.04 · 120 Hz)

| Launcher & Calculator | Modular Control Center |
| --- | --- |
| <img src="docs/media/launcher.gif" alt="Fuzzy app launcher with calculator, emoji, windows and file search" width="420"> | <img src="docs/media/control-center.gif" alt="Control Center sliding in with drag-and-drop tiles, weather, media and system monitor" width="420"> |
| Fuzzy app search, instant JS math calculator, `:emoji`, open windows, and file search. | Drag-and-drop 4- or 8-column tile grid, hardware sliders, weather, charging &amp; system monitor. |

| Notifications &amp; Volume OSD | Power Menu |
| --- | --- |
| <img src="docs/media/notification.gif" alt="Notification toast sliding in" width="380"><br><br><img src="docs/media/volume-osd.gif" alt="Volume OSD below the Activity Island" width="400"> | <img src="docs/media/power-menu.gif" alt="Power menu with Lock, Suspend, Log out, Restart and Shut down" width="360"> |
| Grouped persistent notifications, timed DND, and non-blocking OSDs. | Instant session actions with NVIDIA-safe suspend &amp; lock handshake. |

<p align="center">
  <a href="docs/media/demo.mp4"><strong>Watch the 35-second full desktop tour (MP4)</strong></a> ·
  <a href="docs/previews/README.md"><strong>Browse the complete preview archive</strong></a>
</p>

---

## Quick Install

Supported target: **Fedora 44** running a **niri 26.04+** Wayland session (basic integration works from niri 25.11).

### One-command journalled deployment (recommended)

```bash
git clone https://github.com/longme179/LME-Desktop-Shell.git ~/lme-fedora-niri-qs
cd ~/lme-fedora-niri-qs

# 1. Inspect the read-only deployment plan first (writes nothing)
./deploy.sh

# 2. Install packages, link the shell, validate niri config, and start
./deploy.sh --install --copr --start
```

- **Safe & reversible:** Every deploy validates `niri validate` before publishing and writes a rollback journal (`./deploy.sh --rollback <REPORT_DIR>`).
- **Conflict-aware:** `scripts/install-fedora.sh` automatically coexists with RPM Fusion `ffmpeg` and existing browsers, and skips `sudo dnf` entirely when dependencies are already installed.
- **Optional privileged helpers:** Add `--charge-helper` (Lenovo charging thresholds) and/or `--vpn-helper` (multi-country split-tunnel helper) as needed.

<details>
<summary><strong>Manual setup, niri include snippet &amp; requirements</strong></summary>

#### Alternative setup without modifying `niri/config.kdl`

```bash
./scripts/setup.sh            # Dry-run preview
./scripts/setup.sh --install  # Install packages + link shell & Settings entry
./scripts/doctor.sh           # Verify runtime & tools inside niri
./scripts/start.sh            # Launch in foreground (or --preview for demo window)
```

Add the integration fragment to `~/.config/niri/config.kdl` and verify with `niri validate`:

```kdl
include "~/.config/quickshell/lme-shell/config/niri/lme-shell.kdl"
```

When using **Liquid Glass**, save the blur snippet from **Settings → Appearance → Liquid glass material** and include it after `lme-shell.kdl`:

```kdl
include "~/.config/lme-shell/liquid-blur.kdl"
```

#### Core requirements ([`requirements-fedora.txt`](requirements-fedora.txt))

| Requirement | Purpose |
| --- | --- |
| **Quickshell 0.3.2+** | Shell runtime (with PipeWire, Polkit, and Wayland `BackgroundEffect`) |
| **Qt 6** | Qt Quick, Wayland, SVG, ImageFormats, Qt5Compat |
| **Python 3 (stdlib)** | Fast one-shot helpers &amp; deployment tooling (no persistent Python daemon) |
| **Fedora desktop services** | NetworkManager, BlueZ, PipeWire/WirePlumber, `tuned-ppd` or `power-profiles-daemon` |

</details>

---

## Shortcuts

Active once `config/niri/lme-shell.kdl` is included (`Mod` = `Super`):

| Shortcut | Action | Shortcut | Action |
| --- | --- | --- | --- |
| `Mod+Space` | Application launcher | `Mod+A` | Control Center |
| `Mod+Comma` | Settings window | `Mod+Shift+A` | Activity Island |
| `Mod+N` / `Mod+V` | Notifications / Clipboard | `Mod+Tab` / `Mod+Shift+Tab` | niri Overview / Workspace Board |
| `Mod+Shift+E` | Power menu | `Super+L` | Native Wayland Lock Screen |
| `Print` / `Ctrl+Print` | Area / Fullscreen Flameshot | `Escape` | Close open shell panel |

---

## Everything Included

<details>
<summary><strong>Full feature catalog &amp; optional integrations</strong></summary>

| Area | Highlights |
| --- | --- |
| **Modular Top Bar** | Connected bar or 3 independent islands (top/bottom), per-module left/right/middle/scroll gestures, custom corners, shadows, workspaces, tray dropdown, optional fcitx5 IME indicator. |
| **Activity Island &amp; Media** | MPRIS controls (seek, shuffle, repeat), live 60 fps Cava spectrum, sinusoidal wave timeline, synced LRC + optional LRCLIB lyrics, focus/break Pomodoro timer, stopwatch, screen recording indicator. |
| **Control Center** | Drag-and-drop 4- or 8-column tile grid, 2-column Audio Mixer (PipeWire ports, profiles, per-app streams), Bluetooth pairing &amp; peripheral battery levels, calendar/tasks/quick notes, live CPU/RAM/process monitor. |
| **VPN &amp; Networking** | Wi-Fi, Ethernet, hotspot with IP/DNS editor, WireGuard/OpenVPN/Tailscale controls, free multi-country presets, and cgroup-based inclusive split tunneling with fail-closed kill switch. |
| **Wallpaper &amp; Color Studio** | `awww` playlists with shader transitions, per-display wallpapers, 35 Gowall palettes + LME Dracula, `matugen` wallpaper palette extraction, Kitty live palette sink, Gowall image upscaling &amp; theme conversion. |
| **Desktop Widgets &amp; Ambient** | Draggable/resizable clock, notes, and media widgets with click-through mode, plus optional floating wallpaper shapes that automatically pause when workspaces are covered (`AmbientPower`). |
| **Battery Saver** | Single toggle for opaque surfaces, paused shaders/blur/animations, 1080p/60 Hz display capping with exact driver timing, brightness cap, and `power-saver` profile — with journalled full restore. |
| **Zero-Friction Settings** | Standalone `./scripts/settings.sh` app sharing `~/.config/lme-shell/settings.json`, portable preset export/import, searchable keybinds viewer, and in-app Git updater (`Settings → About`). |

#### Optional integrations

- **Wallpaper transitions:** `awww` (`awww-daemon`) · **Audio spectrum / Palettes:** `cava`, `matugen`
- **Screen capture &amp; recording:** `flameshot`, `wf-recorder`, `ffmpeg` (or `ffmpeg-free`), `slurp`
- **External display mirroring:** `wl-mirror` · **Equalizer:** [`serpantinum-audio`](https://github.com/ilyamiro/serpantinum-audio) · **IME:** `fcitx5`
- **Night Light &amp; Idle:** `wlsunset`, `swayidle`, `swaylock` · **Lenovo charging:** `sudo ./scripts/install-charge-helper.sh --install`

</details>

<details>
<summary><strong>Updates, troubleshooting &amp; zero-fake-green engineering</strong></summary>

### Updates

Use **Settings → About → Shell updates** for safe fast-forward updates, or pull manually:

```bash
git pull --ff-only
./deploy.sh --install --skip-packages --start
```

For legacy ZIP installs without Git history, `scripts/shell_update.py` migrates cleanly to a tracked checkout while keeping a timestamped backup.

### Diagnostics &amp; Development CI

```bash
./scripts/doctor.sh                                    # Live session & dependency diagnostics
./scripts/check.sh                                     # 290+ unit tests + architecture boundary check
./scripts/build-shaders.sh                             # Recompile Qt6 .frag/.vert -> .qsb shaders
python3 scripts/memory_report.py --label steady        # One-shot PSS/RSS memory inventory
```

LME enforces a strict **zero-fake-green CI** contract ([`docs/CI.md`](docs/CI.md)):
- **290+ behavioral unit &amp; property tests** (`ci/unit/`) + **48/48 mutation score** (`ci/check_mutations.py`)
- **`qmllint --max-warnings 0`** + debt ratchet (`ci/fedora_qmllint.sh`)
- **Zero architecture cycles** (`scripts/check_architecture.py`) and zero hardcoded `font.pixelSize` literals in `qml/`
- **Byte-for-byte read-only deploy dry-run proof** (`ci/test_deploy_dryrun.sh`)

</details>

---

## Documentation

| Guide | Covers |
| --- | --- |
| [Installation](docs/INSTALL.md) · [Deployment](docs/DEPLOYMENT.md) | Fedora packages, niri setup, journalled deploy &amp; rollback |
| [Configuration](docs/CONFIGURATION.md) · [Personalization](docs/PERSONALIZATION.md) · [Palettes](docs/PALETTES.md) | Surface styles, profiles, typography scale, colors &amp; palettes |
| [Liquid Glass](docs/GLASS.md) · [Motion Tokens](docs/MOTION.md) · [Capture &amp; Night Light](docs/CAPTURE_NIGHT_MOTION.md) | Optical shaders, niri blur rules, Fluid SDF physics &amp; Flameshot |
| [Audio &amp; Headsets](docs/AUDIO_HEADSET.md) · [Network &amp; VPN](docs/NETWORK_CONNECTIONS.md) · [Authentication](docs/AUTHENTICATION.md) | PipeWire routes, equalizer, multi-country VPN &amp; Polkit agent |
| [Clipboard &amp; Activity](docs/CLIPBOARD_ACTIVITY.md) · [Notifications](docs/NOTIFICATIONS.md) | History, pins, Cava, lyrics, focus timer &amp; toast styling |
| [Laptop Features](docs/LAPTOP_FEATURES.md) · [Charging](docs/CHARGING.md) · [Mirroring](docs/MIRRORING.md) | System monitor, idle profiles, Lenovo charging &amp; `wl-mirror` |
| [Architecture](docs/ARCHITECTURE.md) · [Workspace Map](docs/WORKSPACE_MAP.md) · [CI Policy](docs/CI.md) · [Troubleshooting](docs/TROUBLESHOOTING.md) | Contributor map, guardrails, validation &amp; diagnostics |

---

## Credits & License

LME Shell draws inspiration from [end-4/dots-hyprland](https://github.com/end-4/dots-hyprland), [iNiR](https://github.com/snowarch/iNiR), [DankMaterialShell](https://github.com/AvengeMedia/DankMaterialShell), [Caelestia](https://github.com/caelestia-dots/shell), [Noctalia](https://github.com/noctalia-dev/noctalia), and Anthropic's warm editorial aesthetic ([getdesign.md/claude](https://getdesign.md/claude/design-md)).

It is **based on iNiR by snowarch** (https://github.com/snowarch/inir) and licensed under **AGPL-3.0-or-later**. All adapted upstream components retain their original copyright, licenses, and notices in [LICENSE](LICENSE), [THIRD_PARTY.md](THIRD_PARTY.md), and `third_party/`.
