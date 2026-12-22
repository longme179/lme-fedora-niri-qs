<h1 align="center">LME Shell</h1>

<p align="center"><strong>A desktop shell for Fedora and niri, built with Quickshell and QML.</strong><br>Material 3 Expressive surfaces in smoked or liquid glass.</p>

<p align="center">
  <img src="https://img.shields.io/badge/Fedora-44-51a2da?style=flat-square" alt="Fedora 44">
  <img src="https://img.shields.io/badge/niri-26.04%2B-80ffea?style=flat-square" alt="niri 26.04 or newer for all integrations">
  <img src="https://img.shields.io/badge/Quickshell-0.3.2%2B-ff80bf?style=flat-square" alt="Quickshell 0.3.2 or newer">
  <img src="https://img.shields.io/badge/license-AGPL--3.0--or--later-9cf?style=flat-square" alt="AGPL-3.0-or-later">
</p>

<p align="center">
  <a href="#in-action">In action</a> ·
  <a href="#installation">Install</a> ·
  <a href="#features">Features</a> ·
  <a href="#make-it-yours">Personalize</a> ·
  <a href="#shortcuts">Shortcuts</a> ·
  <a href="#documentation">Docs</a> ·
  <a href="CHANGELOG.md">Changelog</a>
</p>

![LME Shell on a laptop: a top bar with two workspaces on the left, an Activity island in the middle and tray, battery, volume and clock on the right, over a space wallpaper](docs/media/desktop.jpg)

LME Shell is the desktop I run on my own Fedora laptop. It is written with
Quickshell and QML/Qt Quick and lives inside a niri Wayland session: the shell
draws the bar, the panels and the Settings app, niri handles the windows. Every
screenshot and clip on this page was captured on that machine (a Lenovo IdeaPad
Gaming 3, Fedora 44, niri 26.04, 1920×1080 at 120 Hz). Nothing here is a mock-up.

A fresh install gives you one connected top bar, a centered Activity island and
a Control Center on the right. Surfaces come in smoked glass (the default) or
liquid glass, with spring animations, Dracula-inspired colors and Roboto fonts.
Panels are built in the background and kept warm after their first open, so
heavy surfaces such as the Control Center come up without a stall. Modules,
colors, fonts, spacing and motion are all set from Settings. You rarely need to
touch QML to make it yours.

## In action

<p align="center">
  <a href="docs/media/demo.mp4"><img src="docs/media/tour-poster.jpg" alt="The Control Center open over the desktop, a frame from the 35-second tour" width="960"></a>
</p>

<p align="center"><sub><a href="docs/media/demo.mp4"><strong>Watch the 35-second tour</strong></a> (MP4, 5 MB):
launcher, Control Center, a notification, the volume OSD and the power menu.
It was recorded with wf-recorder, which is why the Activity island shows its recording indicator.</sub></p>

| Launcher | Control Center |
| --- | --- |
| <img src="docs/media/launcher.gif" alt="The launcher opening, the query “te” being typed and the list narrowing to Terminal, Text Editor and four other matches" width="400"> | <img src="docs/media/control-center.gif" alt="The Control Center sliding in with quick toggles, weather, a media card, the system monitor and screen recording controls" width="380"> |
| Typing narrows the list as you go. It also does arithmetic, emoji, open windows and files. | Drag toggles, sliders and cards wherever you want them on the canvas. |

| Notifications and OSD | Power menu |
| --- | --- |
| <img src="docs/media/notification.gif" alt="A notification toast sliding in at the top right" width="360"><br><br><img src="docs/media/volume-osd.gif" alt="The volume OSD under the Activity island while the volume changes" width="420"> | <img src="docs/media/power-menu.gif" alt="The power menu opening with Lock, Suspend, Log out, Restart and Shut down" width="340"> |
| Popups stay out of the way and land in the history. | The same session actions, with the lock screen one key away. |

<details>
<summary><strong>More screenshots</strong></summary>

<table>
  <tr>
    <th width="50%">Control Center</th>
    <th width="50%">Launcher</th>
  </tr>
  <tr>
    <td valign="top"><img src="docs/media/control-center.jpg" alt="Control Center with weather, media card, battery, system monitor and screen recording" width="470"></td>
    <td valign="top"><img src="docs/media/launcher.jpg" alt="Launcher with the query “te” and its results" width="470"></td>
  </tr>
  <tr>
    <th width="50%">Notification</th>
    <th width="50%">Volume OSD</th>
  </tr>
  <tr>
    <td valign="top"><img src="docs/media/notification.jpg" alt="A notification toast at the top right of the desktop" width="470"></td>
    <td valign="top"><img src="docs/media/volume-osd.jpg" alt="The volume OSD under the Activity island" width="470"></td>
  </tr>
  <tr>
    <th width="50%">Settings: Appearance</th>
    <th width="50%">Settings: Wallpaper</th>
  </tr>
  <tr>
    <td valign="top"><img src="docs/media/settings-appearance.jpg" alt="The Appearance page of the Settings window" width="470"></td>
    <td valign="top"><img src="docs/media/settings-wallpaper.jpg" alt="The Wallpaper page of the Settings window" width="470"></td>
  </tr>
  <tr>
    <th width="50%">Settings: Top bar</th>
    <th width="50%">Lock screen</th>
  </tr>
  <tr>
    <td valign="top"><img src="docs/media/settings-topbar.jpg" alt="The Top bar page of the Settings window" width="470"></td>
    <td valign="top"><img src="docs/media/lock-screen.jpg" alt="The lock screen with a large clock, the date and the unlock hint" width="470"></td>
  </tr>
</table>

The lock screen is cropped to its center: the full screen also shows the
connected Wi-Fi network and the local weather, which I would rather not publish.
An older set of previews rendered from the QML with sample data is still in
[docs/previews](docs/previews/README.md).

</details>

## Features

| Feature | Details |
| --- | --- |
| **Modular bar** | Enable, reorder and move modules. Use one connected bar or separate islands, top or bottom, at any distance from the screen edge. Left, right and middle click and scroll can each trigger a different action per module. Workspace switching and a tray dropdown are built in. |
| **Activity island** | Seek, play/pause, shuffle and repeat where the player supports them, a focus/break timer, a stopwatch and recording controls. Audio visualization runs through Cava. |
| **Control Center** | A scrolling canvas where you drag toggles, actions and sliders. Power and Settings take 1×1 cells, power profiles cycle in 2×1, and volume, microphone and brightness each take 4×1. Hide buttons independently and arrange the detail cards as you like. |
| **Panels that stay warm** | Panels and Settings pages build in the background, so the UI never stalls, and stay mounted after closing for instant reopens. The Control Center is prewarmed shortly after startup. |
| **Launcher** | Fuzzy app search with optional usage ranking, a calculator, emoji, open windows and file/folder search. Exact matches keep priority; usage history can be turned off or cleared. |
| **Launchpad** | Save binaries or Bash scripts under a name of your choice, run them in the background or in your terminal, and reach them from the launcher. |
| **Shell utilities** | Gowall theme search, palette conversion, color extraction, 2×–4× upscaling and batch previews, with processed PNGs saved or set as wallpaper. Awww transition controls live under Wallpaper. |
| **Lyrics** | A scrolling transcript or the current line, following playback by default, with the synchronized line shown on the Activity island. Embedded and local LRC files work offline; LRCLIB lookup is optional. |
| **Desktop widgets** | Clock, notes and media widgets per display. Drag and resize them in Edit mode, keep them below app windows or make them click-through. |
| **Wallpaper playback** | An ordered or shuffled playlist with pause/resume, a custom interval and awww transitions. Share one image across displays or give each its own; assignments for disconnected displays are kept. |
| **Kitty palette sink** | The wallpaper palette is written into kitty's config and reloaded into running windows, with a managed include line and undo. |
| **Everyday tools** | Clipboard history for text and images with search, pins and image annotation; grouped, persistent notifications with [appearance controls](docs/NOTIFICATIONS.md); timed Do Not Disturb; calendar, tasks and autosaved notes. |
| **Laptop controls** | Weather with automatic or manual location, supported Lenovo charging modes, separate AC/battery idle profiles, system monitoring and display settings with automatic revert. |
| **Battery saver** | One switch in the Control Center for opaque surfaces, reduced motion, display modes up to 1080p/60 Hz where supported, a starting brightness cap and the system power-saving profile. Everything comes back when you switch it off. |
| **Device batteries** | Headphone, mouse and keyboard battery levels under Control Center → Devices, with low-battery alerts. Read through BlueZ and the kernel; devices that report no percentage stay marked unavailable. |
| **Audio and headsets** | Control Center → Audio lists physical ports, card profiles and per-app playback destinations, with the result read back after switching. Your existing defaults, volume and mute state are left alone. [Audio guide](docs/AUDIO_HEADSET.md). |
| **Equalizer** | An optional 10-band equalizer (band gains, balance, mono, channel swap, dynamics, bypass, dynamic EQ, presets) from the bar module, the Control Center tile, the Audio mixer or Settings. Needs the external `serpantinum-audio` daemon; disable it and audio flows straight through again. |
| **IME indicator** | An optional top-bar module for the active fcitx5 input method, with a change OSD. Off by default, and it does not poll while off. |
| **Network connections** | Wi-Fi, saved VPN and WireGuard profiles, Ethernet and hotspot activation, an IP/DNS editor and confirmed secure hotspot setup. [Network guide](docs/NETWORK_CONNECTIONS.md). |
| **Screen capture and Night Light** | Record a screen or a region. Capture an area with Print or the whole screen with Ctrl+Print and edit it in flameshot. Schedule Night Light. |
| **Liquid glass** | Simple transparent glass (tint, grain, edge highlight) with blur supplied by the niri compositor (26.04 or newer, opt-in). Clear, Frosted and Vivid presets. See [GLASS.md](docs/GLASS.md). |
| **Top bar styling** | Style the connected bar or each island on its own: corners, borders, colors, transparency and soft drop shadows under the pills, live from Settings. Popups slide in from the nearest screen edge with spring momentum and leave the same way. |
| **Themes and fonts** | Smoked glass by default, optional liquid glass, per-element colors and fonts, searchable font menus, an HSV/alpha color picker, appearance profiles, 35 Gowall palettes plus LME Dracula, and Material palettes generated from your wallpaper. |

## Installation

For a one-command Fedora deployment that includes the niri config integration:

```bash
./deploy.sh                         # Read-only plan, from your checkout
./deploy.sh --install --copr --build-quickshell --charge-helper
```

The script checks the Quickshell APIs your build actually has, backs up and
validates every niri edit it makes, and records a diff with rollback
instructions. Run it as your desktop user; DNF and sudo ask for the privileged
steps. Log out and back in afterwards so the session agents switch cleanly.
[Deployment details](docs/DEPLOYMENT.md) list exactly what changes. The
`setup.sh` route described below leaves the niri integration to you.

### Requirements

The supported target is **Fedora 44 with an existing niri Wayland session**.
niri 26.04 or newer is needed for recording and native blur behind popups;
basic shell integration works from niri 25.11. LME supplies the desktop
interface, niri manages the windows.

| Requirement | Purpose |
| --- | --- |
| Quickshell **0.3.2+** | Runs the shell. Its build needs PipeWire, Polkit and Wayland/BackgroundEffect support |
| Matching Qt 6 runtime | Qt Quick, Wayland, SVG and image support |
| Python 3 | Desktop integration, using the standard library only |
| Roboto and Noto fonts | UI typography, fallback characters and emoji |
| Fedora desktop services | NetworkManager, BlueZ, PipeWire/WirePlumber and a working power-profile provider |

[requirements-fedora.txt](requirements-fedora.txt) groups the packages by
purpose. It is a **DNF package list**, not a Python requirements file. The
setup helper installs niri as well; your Fedora login, session setup and GPU
drivers stay your own.

### 1. Keep a permanent checkout

Install Git and Python with `sudo dnf install git python3` if they are missing, then:

```bash
mkdir -p ~/src
git clone https://github.com/longme179/lme-fedora-niri-qs.git ~/src/lme-fedora-niri-qs
cd ~/src/lme-fedora-niri-qs
```

GitHub's **Code → Download ZIP** works too: extract it into a permanent
directory. Run the remaining commands from that directory and keep it after
installation, because the installed shell links to it.

### 2. Install the shell and its tools

Run this as your normal desktop user, **without `sudo` in front of the script**:

```bash
# Preview everything; no packages or files are changed.
./scripts/setup.sh

# Install packages, link the shell and add Settings to the app launcher.
./scripts/setup.sh --install
```

The installer uses DNF and asks for your administrator password when needed.
It pulls in the core and recommended tools: fonts, clipboard history, locking,
Night Light, screen capture and recording, audio visualization, Material
palettes and display mirroring. `awww` is installed when your enabled
repositories have it; otherwise setup points you to the
[wallpaper setup steps](docs/INSTALL.md#wallpaper-and-charging). Keep whichever
TuneD/tuned-ppd or power-profiles-daemon provider already works on your machine.

| Option | Use it when… |
| --- | --- |
| `--copr` | Quickshell is unavailable and you have reviewed the [Quickshell COPR](https://copr.fedorainfracloud.org/coprs/errornointernet/quickshell/) and are fine using it as a fallback |
| `--replace` | An empty or linked shell target, or an older Settings launcher, already exists. It is kept in a timestamped backup before being replaced. Non-empty directories are refused |
| `--charge-helper` | You want the privileged helper for Lenovo battery charging controls |

Options combine freely:

```bash
./scripts/setup.sh --install --copr --charge-helper
```

Preferences in `~/.config/lme-shell` are preserved. Setup prints the niri
integration steps and leaves your keybindings, GPU setup and desktop services
alone. For the individual package and link installers see
[the full guide](docs/INSTALL.md).

### 3. Test inside niri

If niri is new to this system, log out and pick **niri** on the login screen
first. Inside that session:

```bash
./scripts/doctor.sh
./scripts/start.sh
```

`doctor.sh` reports missing tools and session integration. `start.sh` restores
your saved wallpaper and display settings, then launches the shell. Keep the
terminal open while you try it; Ctrl+C stops that instance. Start it only if
LME is not already running. For a windowed demo with sample data, use
`./scripts/start.sh --preview`.

### 4. Integrate with niri

Skim [the integration fragment](config/niri/lme-shell.kdl), then add this to
`~/.config/niri/config.kdl`:

```kdl
include "~/.config/quickshell/lme-shell/config/niri/lme-shell.kdl"
```

The tilde form needs a niri release that expands the home directory in
includes. Older releases can use the relative form
`include "../quickshell/lme-shell/config/niri/lme-shell.kdl"`
(see [INSTALL](docs/INSTALL.md)).

The fragment starts LME at login, supplies its shortcuts and opens Settings and
the Screenshot studio as floating windows. Remove or rebind conflicting keys
before including it, especially `Mod+Comma` and `Mod+Shift+E` from niri's sample
config. Keep one shell startup entry and one notification server/Polkit agent in
your session; LME ships its own notification server and password popup.

For **live blur behind the bar and popups** on niri 26.04 or newer, the same
include carries the blur rules. Place it **after other background-effect
rules**, use the current file (older hand-copied snippets predate Settings and
notification toasts), and validate:

```bash
niri validate
```

Merge any existing `blur` block instead of defining a second one. The rule uses
`xray false`, so live applications stay visible beneath the blur. The dim layer
animates; native blur intensity is region-based and does not interpolate.
**Settings → Appearance** has separate **Blur behind the bar** and **Blur behind
popups** switches, both on by default. [More on capture, blur and motion](docs/CAPTURE_NIGHT_MOTION.md).

## Make it yours

Settings opens from either gear button, the application launcher, **Super+Comma**
or `./scripts/settings.sh`. It runs in its own window and shares the saved
preferences with the shell, even while the shell is stopped.

Give your desktop its own name under **Appearance → Shell name**.

**Appearance → Surface style → Liquid glass** switches to a translucent tint
with procedural grain and an edge highlight. The blur behind it comes from the
niri compositor (26.04 or newer): save the blur snippet in **Appearance → Liquid
glass material**, then include `~/.config/lme-shell/liquid-blur.kdl` after the
blur section of `lme-shell.kdl` in your niri config and run `niri validate`.
Later saves reload on their own. Turn Liquid off to return to your saved colors
and opacity.

```kdl
include "~/.config/lme-shell/liquid-blur.kdl"
```

In **Appearance → Liquid glass material** you pick the tint and adjust the
panel tint opacity, edge highlight and grain. Compositor blur passes and spread
apply once the niri snippet is saved; **Reset glass** puts the original material
back. Niri controls blur strength globally, so this also affects other windows
that request blur and Smoked mode. Lens blur only softens the refractive rim;
higher backdrop blur values cost more GPU time. Use your `XDG_CONFIG_HOME` path
if it differs from `~/.config`.

| Page | Customize |
| --- | --- |
| **Appearance** | Shell display name, accent, smoked glass opacity, density, profiles, spring/morph motion, Smooth/Expressive/Jelly/Jelly-v2 presets and bar/popup blur |
| **Elements and fonts** | Individual color roles, hex input, HSV/alpha picker, installed fonts and text size |
| **Top bar / Control center** | Module and card order, visibility, sizes, bar position/margins and panel width |
| **Displays / Idle and sleep** | Resolution, refresh, scale and output placement; AC/battery timeouts, locking and suspend |
| **Wallpaper / Weather** | Image library, playlists, transitions, per-display images, palette preview, Material palettes from the current wallpaper, automatic/manual location and units |
| **Desktop widgets** | Add clock, notes or media widgets, choose their display, enable click-through and arrange them in Edit mode |
| **Behavior** | Battery saver, lyrics and online lookup, Bluetooth pairing, privacy, OSD layout, notes, file search, recording, external editor and settings transfer |
| **Keyboard shortcuts / Clipboard** | Search niri bindings; configure history and image capture |

Jump straight to a page with `./scripts/settings.sh --page topbar`, or use
`./scripts/settings.sh --demo` for a Settings preview that saves nothing.

Preferences live in `~/.config/lme-shell/settings.json`, separate from the
Quickshell source. Updates keep them, and saved choices override the factory
defaults. If you set `XDG_CONFIG_HOME`, use that directory instead of `~/.config`.
Automatic idle management and Night Light start disabled.

**Share a preset** with **Behavior → Settings export and restore → Export
preset**. The exported JSON leaves out personal paths, location, device IDs and
tasks. Importing validates the fields and backs up your current settings first.
Private backups contain personal settings and should stay private. Clipboard
and notification history and notes are kept separately from settings backups.
[Configuration guide](docs/CONFIGURATION.md).

### Battery saver

Turn on **Battery saver** in the Control Center canvas or in **Settings →
Behavior**. If its tile is hidden in an existing layout, enable it under
**Settings → Control center** and place it with the canvas's Edit mode.

While it is on, LME uses opaque Material surfaces and stops its blur,
animations, audio spectrum and floating shapes. Your saved liquid glass,
colors, transparency and motion preferences are untouched and return when you
switch it off.

For active displays above 1920×1080 or 60 Hz, LME picks a supported mode at or
below those limits and keeps scale and position. Displays already below the
limits are left alone. Nominal 60 Hz modes may report fractional timings such
as 60.003 Hz; LME uses the exact driver timing and confirms it after switching.
It works from the driver's mode list rather than a brand list, reports modes it
cannot use, never invents custom modes, and does not re-cap a display connected
later. Finish any display preview before enabling Battery saver, and stop a
screen recording before toggling it. Wallpaper playlists pause for the duration
and manual wallpaper changes skip their transition.

The starting brightness cap defaults to **70%** and is adjustable in Behavior.
It lowers brightness once if needed and never raises a dimmer screen; the
brightness keys and sliders keep working afterwards. The system power profile
moves to `power-saver` when your TuneD/tuned-ppd or power-profiles-daemon
service supports it. No provider is replaced.

Switching Battery saver off restores the display, backlight and power values it
changed. A separate restore journal keeps the original values across shell
restarts. If a device or service is missing during the restore, Settings shows
the error and keeps the pending values: reconnect it and turn the switch off
again to retry. A new niri session discards its predecessor's temporary display
overrides, so turn Battery saver off and on to cap the new session. Keep
`battery-saver.json` beside your settings; it is not part of shared presets.
LME's own effects are what this switch controls; application and niri
animations stay under their own configuration.

### Desktop widgets

**Settings → Desktop widgets → Floating wallpaper shapes** adds theme-colored
Material shapes that drift behind apps on every display, with or without media.
Count, size, opacity, speed, shape style and rotation are on the same page.
Turning it off removes the shapes entirely; the global **Animations** switch
freezes them in place. They never intercept clicks. The option starts off and
is independent of the widgets and media-card shapes.

The widget canvas also starts disabled. To set it up:

1. Open **Settings → Desktop widgets**, enable it, then choose **Add clock**, **Add notes** or **Add media**.
2. Pick a display for each widget. Turn **Interactive** off to let clicks pass through; **Visible** hides a widget without dropping its saved layout.
3. Click **Edit on desktop**. Drag the header grip to move a widget and resize it from its lower-right corner, then press **Done**. With the grip focused, the arrow keys move it and Shift makes one-pixel adjustments.

Outside Edit mode, widgets sit below application windows, so an app can cover
them. Add a **Desktop widgets** module in **Settings → Top bar** to toggle Edit
from the bar. The canvas holds up to 12 widgets. Notes widgets share the
existing Quick notes buffer, and removing a widget leaves the note intact.

**Primary display** follows the first connected output. A widget assigned to a
named output stays saved while that output is away. If a widget goes missing,
check its Visible switch and display selection, or choose Primary display.
Moving a widget on a smaller output keeps its saved size. Layouts are part of
settings export and import; note contents are stored separately.

### Media and lyrics

Activity island, Control Center and desktop media widgets all use MPRIS. Click
or drag the timeline to seek. Shuffle and repeat stay disabled when the player
does not offer them, which is common in browsers.

Click **Lyrics** in a media card. Embedded lyrics, a local `.lrc` sidecar and
the cache all work without online lookup. To search LRCLIB, enable online lookup
under **Settings → Behavior → Lyrics**. Choose **Full transcript · scroll** or
**Current line**, and whether the transcript follows playback by default.
Scrolling by hand pauses the follow; press **Follow** to resume.

The Activity island shows the synchronized line while something plays and
falls back to the track title when lyrics or timing are unavailable; you can
turn that off separately. Online lookup is off by default. When on, it sends
track metadata whenever an open lyrics view or the playing island needs lyrics.
Matches depend on the title and artist the player supplies, so a YouTube
channel or video title may not identify a song.
[Lyrics and media guide](docs/CONFIGURATION.md#synchronized-lyrics).

## Optional integrations

| Feature | What to install or configure |
| --- | --- |
| **Wallpaper** | Setup installs `awww` when your repositories have it; check that both `awww` and `awww-daemon` are present. [Setup](docs/INSTALL.md#wallpaper-and-charging) · [Upstream](https://codeberg.org/LGFae/awww) |
| **Material palette / audio spectrum** | `matugen` / `cava`. Cava runs for visible, playing media cards at 60 fps with reduced smoothing. |
| **External display mirroring** | `wl-mirror` (Fedora: `sudo dnf install wl-mirror`). Connect and enable both outputs, then use Settings → Displays or Control Center → Devices. Choose Source and Destination and Start mirror; Stop closes only LME's mirror window. [Setup and hardware checks](docs/MIRRORING.md). |
| **Recording** | `wf-recorder`, a compatible FFmpeg/`ffprobe`, `pulseaudio-utils` for audio and `slurp` for regions. Auto tries NVIDIA NVENC, then integrated VAAPI, then CPU, probing only when a capture starts. The codecs you get depend on your driver and build. |
| **Audio ports, profiles and routes** | `pulseaudio-utils` (`pactl`), PipeWire/WirePlumber and `pipewire-utils` (`pw-dump`, `pw-metadata`) for verified local routes. Already in the Fedora package list; no extra daemon. [Guide](docs/AUDIO_HEADSET.md). |
| **Equalizer** | The external `serpantinum-audio` daemon ([upstream](https://github.com/ilyamiro/serpantinum-audio)). Build and install it yourself, then enable it in Settings → Equalizer. The feature reports “serpantinum-audio is unavailable” until the binary is on your `PATH`. |
| **IME indicator** | `fcitx5` with `fcitx5-remote` (Fedora: `sudo dnf install fcitx5`). Enable it in Settings → Behavior; it stays off and does not poll until then. |
| **Network connections** | Your existing NetworkManager/`nmcli`, systemd `busctl` and `nm-connection-editor`. Saved VPN profiles also need their NetworkManager plugin and session credentials or agent. [Guide and hotspot requirements](docs/NETWORK_CONNECTIONS.md). |
| **Screen capture / image preview** | `flameshot` (Fedora: `sudo dnf install flameshot`) for area and full-screen capture with external editing. Clipboard images preview in place and open in the default viewer through a private temporary copy (mode 0600). |
| **Night Light / idle** | `wlsunset` with working gamma control; `swayidle` and `swaylock` for idle profiles. Enable them in Settings. |
| **Lyrics** | No extra package. Optional LRCLIB lookup needs internet; player metadata, local LRC and cached lyrics work offline. |
| **Weather** | Internet access for Open-Meteo and approximate IP location, with no API key. Manual location is available. |
| **Lenovo charging** | `sudo ./scripts/install-charge-helper.sh --install`. Adjustable thresholds depend on the firmware; some machines only expose a fixed conservation mode. [Charging guide](docs/CHARGING.md) |

The optional package set covers most of the table. `ffmpeg-free` may lack NVENC
or another chosen codec, and a working GPU driver with a compatible encoder
build is required; LME does not install or replace GPU drivers. Recording
format, codec, FPS, bitrate and fallback details are in
[the feature guide](docs/FEATURE_PORTS.md).

## Shortcuts

These are active once the niri fragment is included. `Mod` is **Super/Windows**
by default.

| Shortcut | Action |
| --- | --- |
| `Mod+Space` | Application launcher |
| `Mod+A` | Control Center |
| `Mod+Comma` | Settings |
| `Mod+N` / `Mod+V` | Notification history / clipboard history |
| `Mod+Shift+A` | Activity island |
| `Mod+Tab` / `Mod+Shift+Tab` | niri live overview / themed workspace board |
| `Mod+Shift+E` | Power menu |
| `Super+L` | Lock the screen |
| `Print` / `Ctrl+Print` | Capture an area / the whole screen with flameshot |
| `Escape` | Close the open shell panel |

The bar's Overview button opens niri's live overview; right-click it for the
workspace board. The keybinding viewer in Settings reads your niri config and
its includes.

## Updates

In **Settings → About → Shell updates**, click **Check for updates** and then
**Update shell**. This fetches `origin/main` and fast-forwards a clean `main`
checkout. Local edits, untracked files and divergent commits block the update
rather than being reset or stashed. The job carries on if Settings closes or
Quickshell reloads; restart the shell and Settings when it finishes.

Git is required. For a ZIP installation, including a folder that was `git init`-ed
without commits, click **Enable Git updates**. The updater clones the official
`main` branch into a sibling folder ending in `-git`, keeps your original source
as `.backup-<timestamp>-<pid>`, and links the old path to the new checkout. Keep
the new folder; the old startup path still works. A failed download leaves the
original installation in place, and an existing Git history is never replaced.
Package changes are reviewed separately through `setup.sh`.

For a Git checkout tracking `main`, this works from the permanent source directory:

```bash
git pull --ff-only
quickshell -c lme-shell kill
./scripts/start.sh
```

Restart Settings too. If an update adds dependencies, `./scripts/setup.sh`
previews them and `./scripts/setup.sh --install` installs them. A release ZIP
installation extracts into a permanent directory and updates with
`./scripts/setup.sh --install --replace`, which backs up empty or linked default
targets.

<details>
<summary><strong>My older install reports “ambiguous argument HEAD”</strong></summary>

`git init` creates a Git folder but downloads no commits and configures no
`origin`. If **Enable Git updates** is missing, run the current updater once:

```bash
curl --fail --location https://raw.githubusercontent.com/longme179/lme-fedora-niri-qs/main/scripts/shell_update.py --output /tmp/lme-shell-updater.py
python3 /tmp/lme-shell-updater.py bootstrap --repo ~/.config/quickshell/lme-shell
```

The second command starts the backup-and-clone job described above. Read its
status with
`python3 /tmp/lme-shell-updater.py inspect --repo ~/.config/quickshell/lme-shell`,
wait for `"stage": "updated"`, then restart the shell and Settings. Substitute
your installed path if it differs, and leave the helper in place while the job
runs. This route never replaces a checkout that already has a valid commit.

</details>

<details>
<summary><strong>I use a configuration named gpt</strong></summary>

Keep the checkout outside `~/.config/quickshell/gpt`, then link it and start it
under that name:

```bash
./scripts/install.sh --target "${XDG_CONFIG_HOME:-$HOME/.config}/quickshell/gpt"
./scripts/install-settings.sh --replace
./scripts/start.sh --config gpt
```

If `gpt` is already a symlink, add `--replace` to back it up first. A non-empty
directory at that path is refused rather than moved.

Replace `lme-shell` with `gpt` in your niri includes, startup and IPC bindings;
the supplied fragment targets `lme-shell`, so adapt it before including it. To
restart this instance use `quickshell -c gpt kill` and `./scripts/start.sh --config gpt`.
Preferences still live in `lme-shell/settings.json`.

</details>

## Documentation

| Guide | Covers |
| --- | --- |
| [Installation](docs/INSTALL.md) | Fedora packages, sources, niri setup, custom paths and services |
| [Configuration](docs/CONFIGURATION.md) · [Personalization](docs/PERSONALIZATION.md) · [Palettes](docs/PALETTES.md) | Preferences, profiles, colors, typography, geometry and expressive feedback |
| [Selected feature ports](docs/FEATURE_PORTS.md) | Detailed controls, dependencies, tests and hardware limits |
| [Capture, Night Light and motion](docs/CAPTURE_NIGHT_MOTION.md) · [Motion tokens](docs/MOTION.md) | Flameshot capture and editing, schedules, animations and the tokens they are built from |
| [Laptop features](docs/LAPTOP_FEATURES.md) · [Charging](docs/CHARGING.md) · [Mirroring](docs/MIRRORING.md) | System monitor, idle profiles, keybindings, native blur, battery helpers and external displays |
| [Liquid glass](docs/GLASS.md) | The hybrid lens/compositor model, presets, niri requirements and troubleshooting |
| [Clipboard and Activity](docs/CLIPBOARD_ACTIVITY.md) · [Notifications](docs/NOTIFICATIONS.md) | History, pins, timers, media, recording status and notification appearance |
| [Audio](docs/AUDIO_HEADSET.md) · [Network connections](docs/NETWORK_CONNECTIONS.md) · [Authentication](docs/AUTHENTICATION.md) | Ports and routes, VPN, Ethernet and hotspot, password prompts |
| [Troubleshooting](docs/TROUBLESHOOTING.md) · [Validation](docs/VALIDATION.md) | Diagnosis, development checks and what has been tested |

For contributors: [Architecture](docs/ARCHITECTURE.md), [Workspace map](docs/WORKSPACE_MAP.md),
[Resource limits](docs/RESOURCE_LIMITS.md), [Release checks](docs/RELEASE_CHECKLIST.md),
[Roadmap](docs/ROADMAP.md) and the [migration log](docs/MIGRATION_LOG.md). Historical audits
([2026-11-03 defect audit](docs/archive/reviews/AUDIT_2026-11-03.md) and
[architecture audit](docs/archive/reviews/ARCHITECTURE_AUDIT.md)) are kept under `docs/archive/`.

## Troubleshooting and development

Run `./scripts/doctor.sh` first. For Settings startup errors, run
`./scripts/settings.sh --page appearance` in a terminal and confirm the
installed configuration was updated. For wallpaper-only blur, check the blur
include and `xray false`. If the pointer jumps to the focused window, remove an
enabled `warp-mouse-to-focus` rule; niri owns that policy.

A few behaviors that look like bugs are deliberate. Wi-Fi keeps the selected
network open after a connection error so you can retry. Repeated password
prompts fail early, and a 15-second authentication guard preserves the longer
timeout for IP configuration; closing the dialog during an attempt lets it
finish. Enterprise networks go through Advanced network settings. Bluetooth
connect and disconnect run in the background so the rest of the shell stays
responsive, and Wi-Fi accepts one connection, profile or radio change at a
time while scans run independently. Pair devices from Control Center → Devices,
including PIN and passkey confirmation; `python3-gobject-base` provides the
pairing agent, and Blueman and the network editor remain available for external
device settings and enterprise Wi-Fi.

[Report a problem](https://github.com/longme179/lme-fedora-niri-qs/issues) with
reproduction steps, logs, doctor output, `niri --version` and `qs --version`.

For development, `./scripts/check.sh` runs the backend regressions, script
syntax and demo state. `./scripts/check-architecture.sh` checks static
dependencies, cycles and source sizes, and `./scripts/run-gates.sh --gates G0`
runs isolated checks. Native UI checks need a private Wayland session; see
[validation details](docs/VALIDATION.md) for coverage and hardware-specific
limitations. For a one-shot RAM inventory, `python3 scripts/memory_report.py --label steady`
reports per-process PSS/RSS, every detected LME instance and detached relays
(`--json` for structured output, `--pid PID` for confirmed missing helpers).
Read the ownership notes in [release checks](docs/RELEASE_CHECKLIST.md) before
trusting a whole-shell total. The command changes nothing in the running shell.

## Credits and license

LME draws on [end-4/dots-hyprland](https://github.com/end-4/dots-hyprland),
[iNiR](https://github.com/snowarch/iNiR),
[DankMaterialShell](https://github.com/AvengeMedia/DankMaterialShell),
[Caelestia](https://github.com/caelestia-dots/shell) and
[Noctalia](https://github.com/noctalia-dev/noctalia).

It is **based on iNiR by snowarch** (https://github.com/snowarch/inir). The
upstream morph geometry and recording workflow were adapted for LME; upstream
copyright, licenses and the iNiR notice are retained.

LME is licensed under **AGPL-3.0-or-later**. It was relicensed from
GPL-3.0-or-later on 2026-11-13 so that upstream AGPL adaptations (Serpantinum's
Liquid renderer and launch-score decay by Illia Miroshnichenko, among others)
and GPL-3.0-family references could be combined under one license, which GPLv3
§13 permits. Adapted components keep their original copyright, licenses and
notices; see [LICENSE](LICENSE), [THIRD_PARTY.md](THIRD_PARTY.md) and
`third_party/`. Purchased Dracula Pro assets and fonts are not bundled. The
wallpaper in the screenshots is from my own collection and is not part of the
repository; demo wallpaper and artwork belong to their respective creators.
