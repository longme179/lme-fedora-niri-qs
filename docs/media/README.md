# README media

The screenshots, GIFs and the tour video on the front page are real captures of
the shell running on the maintainer's laptop, not renders. Nothing in this
folder is generated from QML with sample data; the older sample-data renders
stay in [`../previews`](../previews/README.md).

## Setup the captures come from

| | |
| --- | --- |
| Machine | Lenovo IdeaPad Gaming 3 15ARH7 (Ryzen 5 7535HS, hybrid AMD/NVIDIA graphics) |
| System | Fedora 44 Workstation, niri 26.04, Quickshell 0.3.2 (COPR build) |
| Output | eDP-1, 1920×1080 at 120 Hz, scale 1 |
| Captured | 2026-12-02, on the second workspace with no application windows open |

The wallpaper is from the maintainer's own collection and is not distributed
with the repository.

## Files

| File | What it shows | How it was made |
| --- | --- | --- |
| `desktop.jpg` | Default desktop with the bar, Activity island and two workspaces | `grim`, full output |
| `control-center.jpg`, `launcher.jpg`, `power-menu.jpg`, `notification.jpg`, `volume-osd.jpg` | Stills of each surface | `grim` with the surface open |
| `settings-appearance.jpg`, `settings-wallpaper.jpg`, `settings-topbar.jpg` | The standalone Settings window on three pages | `grim` after `settings openPage` |
| `lock-screen.jpg` | Lock screen, cropped to the centre | `grim`, then cropped to x 410–1510, y 100–1080 |
| `launcher.gif`, `control-center.gif`, `notification.gif`, `volume-osd.gif`, `power-menu.gif` | The same surfaces opening and in use | `wf-recorder` at 60 fps, cropped and re-encoded at 10 fps |
| `demo.mp4` | A 35-second tour of the shell | `wf-recorder` at 60 fps, re-encoded at 30 fps (H.264, CRF 24) |
| `tour-poster.jpg` | The frame at 0:10 of the tour, Control Center open; links to the video from the README | Extracted from `demo.mp4`, scaled to 1280×720 |

The tour is linked through a poster image rather than embedded: GitHub only
keeps a `<video>` tag in a README when its source is a URL created by GitHub's
own editor upload (a browser session is needed for that), and drops the tag for
repository files and release assets.

The GIFs and the video were cropped or framed to start below the top bar, so
the Activity island's recording indicator (shown whenever a recorder runs) is
only visible in `demo.mp4`. The lock screen is cropped because the full screen
also shows the connected Wi-Fi network and the local weather.

## Re-capturing

Panels are opened and closed over IPC, for example:

```bash
quickshell -c lme-shell ipc call shell toggle launcher
quickshell -c lme-shell ipc call shell close
```

Two shell settings matter while recording:

- The wallpaper playlist rotates the wallpaper and recolors the accent with it.
  Pause it for the duration of a capture session.
- **Settings → Behavior → Silence popups while sharing** hides notification
  popups whenever a recorder is running, so a notification toast only appears
  in a recording with that switch turned off. Turn it back on afterwards.
