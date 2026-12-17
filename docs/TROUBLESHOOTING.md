# Troubleshooting

## Liquid glass blur is missing

The shell draws a simple translucent tint, grain, and edge highlight; it does
not sample the wallpaper. Blur comes only from the niri compositor. On niri
26.04+, save the blur snippet in **Appearance → Liquid glass material** and
include `~/.config/lme-shell/liquid-blur.kdl` after the `lme-shell.kdl` blur
section in your niri config, then run `niri validate`. See [GLASS.md](GLASS.md).

If the background is too visible through glass, raise **Panel tint opacity**, or
increase compositor **Blur passes** / **Blur spread** after saving the snippet.

Start with `./scripts/doctor.sh` inside the target niri session, then run
`quickshell -c lme-shell` from a terminal to read startup errors.

## Quickshell cannot find the configuration

Confirm that `~/.config/quickshell/lme-shell/shell.qml` exists and that the
symlink points to the current checkout. Moving or deleting the checkout breaks
the installed link. Rerun `./scripts/install.sh`; use `--replace` only for an
empty or linked target, since non-empty directories are refused. If
`XDG_CONFIG_HOME` is set, Quickshell and the installer must use the same config home.

## A QML type or module is unavailable

Check `quickshell --version` and use Quickshell 0.3.2 or newer. Install Fedora's
`qt6-qtdeclarative`, `qt6-qtwayland`, and `qt6-qtsvg` packages with a Quickshell
binary built for the same distribution Qt version. A QML import failure after a
Qt update can indicate an incompatible custom or development Quickshell build;
update or rebuild that package rather than disabling checks or substituting
random libraries.

The wrappers and backend support both `quickshell` and `qs`. Settings launched
from the shell uses the running shell's executable, including custom builds.

The expanded shell also needs Quickshell's PipeWire, Polkit and Wayland idle
inhibitor modules. Distribution builds normally include them; enable
`SERVICE_PIPEWIRE`, `SERVICE_POLKIT` and Wayland support for a custom build.

## The shell starts but has no desktop state

The shell must run in the current niri user's Wayland and D-Bus session. A cloud
terminal, root shell, SSH session, or an unrelated GNOME session cannot provide
the target niri socket. Check:

```bash
niri msg --json outputs
niri msg --json workspaces
python3 scripts/platform_ops.py --op platformRefresh
```

The platform probe JSON includes compositor version and hardware availability. Missing
tools produce unavailable controls. Demo mode intentionally shows sample data
and does not execute desktop actions.

## Firefox or another app closes with `gio timed out`

Older Launcher code ran `gio launch` as a bounded control command. A newly
started app could inherit its output pipes; the runner then waited until its
three-second deadline and terminated the process group, including the app.
Update to the Launcher lifetime fix and restart the shell. Desktop entries now
use detached launching with Gio; terminal selection and desktop-file metadata
are preserved. Other control-command timeouts keep their existing behavior.

While using an older checkout, launch Firefox directly with `firefox` in a
terminal. After updating, check a cold launch with Firefox previously closed.
Launcher success acknowledges dispatch to Gio; it does not monitor the app's
subsequent startup or lifetime. If Firefox still exits, run it in a terminal
and collect its own error output.

## Duplicate bars or panels reserve too much screen space

Keep one startup entry for LME Shell and remove the previous bar's startup
entry when you switch. Do not run one instance by named configuration and
another by a different source path at the same time. Check `niri msg layers`
to inspect layer-shell surfaces and their namespaces.

## Notifications do not appear

Only one notification server can own `org.freedesktop.Notifications` on the
session bus. Check whether an existing daemon such as Dunst, Mako, or another
shell is active and remove its autostart entry if LME Shell is taking over.
Then restart the shell and send a test:

```bash
notify-send "LME Shell" "Desktop notifications are working."
```

Install `libnotify` if `notify-send` is missing. Turn Do Not Disturb off when
testing popups. A missing popup while DND is enabled is expected; check the
notification center instead.

## Audio, Wi-Fi, Bluetooth, or power profiles are unavailable

Test the same read-only commands the shell uses:

```bash
wpctl get-volume @DEFAULT_AUDIO_SINK@
nmcli radio wifi
bluetoothctl show
busctl --system get-property org.freedesktop.UPower.PowerProfiles \
  /org/freedesktop/UPower/PowerProfiles org.freedesktop.UPower.PowerProfiles ActiveProfile
brightnessctl --class=backlight get
```

For audio, inspect the user's `pipewire` and `wireplumber` service state. For
radios, inspect NetworkManager and Bluetooth service state. An unavailable
Bluetooth adapter, hard rfkill block, unsupported firmware power profile, or
missing backlight device cannot be solved by a QML refresh.

Use Control Center → Devices to scan and pair Bluetooth devices, enter a PIN or confirm a passkey. Native pairing needs `python3-gobject-base`; enable it in Settings → Behavior. Scan stops after 60 seconds or when Devices closes. Closing Devices also cancels an unfinished pairing. A missing service/adapter or rejected PIN is shown in the panel; Retry restarts the agent. `blueman-manager` remains available through External device settings. Use `nm-connection-editor` for enterprise Wi-Fi authentication.

### BlueZ fails to power on

The shell enumerates BlueZ adapters, writes the selected adapter's `Powered`
property and verifies the resulting state. It no longer treats a zero
`bluetoothctl` exit code as success if BlueZ reports an error. If Bluetooth is
software-blocked, it retries after unblocking only Bluetooth rfkill entries;
hardware blocks require the laptop's radio switch or airplane-mode controls.
It never runs sudo or changes service configuration.

Read these diagnostics inside the niri desktop session:

```bash
bluetoothctl show
rfkill list bluetooth
systemctl status bluetooth --no-pager
journalctl -b -u bluetooth --no-pager
journalctl -b -k --no-pager | grep -Ei 'bluetooth|btusb|mt7921|firmware'
```

Choose the correct adapter in Control center → Devices if more than one is
listed. Install `util-linux` if `rfkill` is absent. A soft block can also be
cleared deliberately with `rfkill unblock bluetooth`; permission failures need
Fedora's existing device/session policy. The shell includes a Polkit agent;
see [authentication setup](AUTHENTICATION.md) if it is not registered.
If BlueZ still reports `org.bluez.Error.Failed`, the service or MediaTek firmware
may be responsible; keep the command output when reporting the issue. A shell
update cannot establish the cause without the laptop's logs.

### Audio devices or app sliders are missing

The Audio tab uses Quickshell's native PipeWire service. `wpctl status` should
show the same hardware and streams; check that PipeWire and WirePlumber are
running in this user's session. An application appears when it has an audio
stream, even if its window is open before playback starts. Selecting a default
device requests WirePlumber's configured default; final routing follows the
audio session's policy. In public demo/preview mode the native mixer is disabled.

### Overview or window movement is unavailable

Use niri 25.11+ and launch the shell inside that session so `NIRI_SOCKET` is
inherited. Left-click the overview button for actual window previews rendered
by niri. Right-click for the QML board, which uses app icons and titles. A failed
native overview request opens that board and shows the error. Drag a window
card onto a workspace or use its selector; menus include output names when
workspaces on separate monitors have the same number. A closed window or
removed workspace is rejected rather than moving another window.


Recent Fedora installations use TuneD/`tuned-ppd`; `power-profiles-daemon` is
an alternative. Both expose compatible power-profile D-Bus APIs. Do not run
competing providers or replace a working TuneD setup just to install this shell.
An older provider may expose only the legacy `net.hadess.PowerProfiles` name and
`/net/hadess/PowerProfiles` path; the backend also checks that API. Optional
`powerprofilesctl` can inspect a compatible provider if already installed.

If `brightnessctl` cannot write the laptop backlight, inspect Fedora's existing
device permissions and login/session membership. Do not run the whole shell
with sudo or make `/sys` writable globally.

## Pointer jumps when selecting a workspace

Update the installed shell and restart it. Workspace clicks now send one
`FocusWorkspace` request with its stable ID through `NIRI_SOCKET`, instead of
calling `focus-monitor` first. The redundant monitor action centered the pointer
even when selecting another workspace on the same display. Stable IDs also avoid
confusing equal workspace numbers on different displays.

If the pointer still moves, check `input` in your niri configuration and any
included files. Remove or comment out `warp-mouse-to-focus` if enabled, then run
`niri validate`; niri reloads saved valid configuration automatically. This is
a compositor-wide policy, with no per-action skip flag in niri 26.04. Switching
focus to a different display also follows niri's monitor pointer policy. The
shell does not silently rewrite your niri configuration.

## Wallpaper changes fail

Verify that both `awww` and `awww-daemon` are installed and that `awww query` responds
in the current Wayland session. Select an existing raster image. The bundled
SVG is artwork source, not an input format for `awww`; use the PNG.
Settings starts the daemon when needed and waits for readiness. An apply error
appears in the UI and does not replace your saved path.
The start wrapper restores an existing saved image and continues starting the
shell if the optional wallpaper tool is unavailable.

## Screenshot behavior

Prefer niri's built-in screenshot actions and bindings; they follow the
compositor's screenshot path configuration. Third-party tools can depend on
Wayland capture protocols that your installed niri version does not expose.
The shell closes its panels and launches flameshot: **Print** captures an area,
**Ctrl+Print** the whole screen. Saved files are private and land in
`~/Pictures/Screenshots`. See [requirements and behavior](CAPTURE_NIGHT_MOTION.md).

If Night Light stays neutral, open **Settings → Night Light** for gamma errors.
Install `wlsunset`, restart the shell, and stop other gamma controllers. Nested
or headless outputs may not support gamma even if the protocol is present.

## Lock or suspend fails

Install `swaylock` for the shell's fallback lock action and test it directly from a
terminal. Suspend and system power operations use `systemctl` under the current
desktop user's normal policy. The shell releases exclusive panel focus, waits for
the native lock surface to load and settle before invoking `systemctl suspend`,
and listens for `systemd-logind` `PrepareForSleep(false)` while locked (even when
`swayidle` is disabled) to power displays back on and refocus lock input.

### Lock screen freezes after suspend/resume on hybrid-GPU or `s2idle` laptops

If waking from suspend leaves the lock screen or desktop frozen with an unresponsive
pointer or keyboard (often accompanied by `niri::backend::tty: removing device` /
`error creating DrmNode` or `NVRM: Attempting to remove device ... with non-zero
usage count` in `journalctl -b -1` / `-b -2`):

1. **Recover without a hard reset:** Press `Ctrl+Alt+F3` to switch to a TTY,
   log in, and run `niri msg action quit` (or restart your display session). If
   a kernel DRM/modeset deadlock blocks VT switching, a hard reboot is required.
2. **Pin the primary iGPU and ignore BOTH dGPU DRM nodes in `~/.config/niri/config.kdl`
   (`niri#3993`, `niri 26.04+`):**
   On hybrid AMD/Intel iGPU + NVIDIA dGPU laptops, `niri` continues holding
   `/dev/nvidia*` file descriptors open unless **both** the dGPU `-card` and
   `-render` devices are ignored. Use stable `/dev/dri/by-path/` symlinks (check
   yours with `ls -l /dev/dri/by-path/`):
   ```kdl
   debug {
       render-drm-device "/dev/dri/by-path/pci-0000:05:00.0-render"
       ignore-drm-device "/dev/dri/by-path/pci-0000:01:00.0-card"
       ignore-drm-device "/dev/dri/by-path/pci-0000:01:00.0-render"
       force-disable-connectors-on-resume
   }
   ```
   `force-disable-connectors-on-resume` (added in `niri 26.04`) forces a clean
   modeset on resume. Validate with `niri validate` and restart `niri` for debug
   DRM device changes to take effect. If you need a physical HDMI port wired
   directly to the NVIDIA dGPU, comment out the two `ignore-drm-device` lines and
   restart `niri` (laptop `eDP-1` and iGPU-wired USB-C DisplayPort remain active
   either way).
3. **NVIDIA open kernel modules on Linux `7.3.x` (`NVIDIA/open-gpu-kernel-modules#1507`,
   `#1535`, `#1569`):**
   `nvidia-open 620.73.04` on kernel `7.3.x` breaks Runtime D3 (`Runtime D3 status:
   Disabled by default` in `/proc/driver/nvidia/gpus/*/power`) and can deadlock
   DRM/modeset on `s2idle` resume when a compositor holds the dGPU open (`non-zero
   usage count`). Upgrade `nvidia-open` to **`>= 620.85.02`** as soon as it is
   available for your distribution. Also check `/proc/driver/nvidia/params`: if
   `EnableS0ixPowerManagement: 0` on an `s2idle` laptop, test
   `options nvidia NVreg_EnableS0ixPowerManagement=1` in `/etc/modprobe.d/` and
   regenerate initramfs if needed.
4. **NVIDIA dGPU disappears after suspend (`nvidia-smi` reports `No devices were found`):**
   Some AMD/Intel + NVIDIA `s2idle` laptops (for example Lenovo IdeaPad Gaming 3
   / Legion / LOQ) expose the soldered dGPU PCIe slot to `acpiphp`. On resume,
   firmware ACPI events can trigger `kacpi_hotplug` to hot-remove the dGPU
   (`[drm] [nvidia-drm] ... Removing device` followed by
   `NVRM: Attempting to remove device ... with non-zero usage count!`).
   Confirm that your laptop has no external Thunderbolt/USB4 PCIe hotplug dock
   (`ls /sys/bus/thunderbolt/devices/`), then disable `acpiphp` and enable S0ix
   power management:
   ```bash
   sudo grubby --update-kernel=ALL --args="acpiphp.disable=1"
   printf 'options nvidia NVreg_EnableS0ixPowerManagement=1\n' | sudo tee /etc/modprobe.d/nvidia-s0ix.conf
   sudo dracut --force
   ```
   Reboot and verify `/sys/module/acpiphp/parameters/disable` reports `Y` and
   `/proc/driver/nvidia/params` reports `EnableS0ixPowerManagement: 1`. Do not
   apply `acpiphp.disable=1` on machines that rely on Thunderbolt or eGPU PCIe
   hotplug.

## Niri rejects the integration fragment

The expanded shell requires niri 25.11 or newer. Check for duplicate keys,
especially `Mod+Tab`, `Mod+Comma` and `Mod+Shift+E`, then run `niri validate`
again. Optional effects
from newer niri documentation may be unsupported by older installed versions.

## The glass appearance is subtle

The glass is a translucent tint with grain and an edge highlight. Blur comes
from the niri compositor (≥ 26.04, snippet applied). Increase **Panel tint
opacity** for legibility, adjust **Blur passes/spread** for stronger compositor
blur, and disable animations if you prefer reduced motion or lower GPU work.
See [GLASS.md](GLASS.md).

## Settings app or typography

Run `./scripts/settings.sh` from the permanent checkout in your Wayland session.
It uses `settings.qml`, independently of the shell. The bar and Super+Comma open
the same application; `--page topbar` navigates an existing instance rather than
starting another. Register the launcher with `./scripts/install-settings.sh`.
If you moved the checkout, rerun it with `--replace` to back up the old entry.

For a config installed as `gpt`, run
`bash ~/.config/quickshell/gpt/scripts/settings.sh --page appearance` in a
terminal to see that application's own startup log. The main shell also logs
errors from its Settings launcher. Check the terminal environment matches your
niri session and uses Quickshell 0.3.2 or newer. Closing the native Settings
window ends its instance, allowing a fresh open instead of reusing a hidden
native window. The independent app also supports `--page elements`.

Quickshell 0.3.2 can return exit status `0` for an IPC failure such as
"Target not found" or "Function not found". The Settings launcher requires an
explicit `true` reply confirming a visible, unminimized window. If an older or
unhealthy Settings instance cannot confirm this, the launcher reports that it
is restarting and stops only the matching Settings configuration before opening
a fresh window. It keeps the main shell and saved preferences running intact.
This also handles an older hidden Settings process named `quickshell` that
`killall qs` did not stop.

Warnings about an existing `org.freedesktop.Notifications` service or Polkit
agent describe another process owning that service. They do not by themselves
identify a Settings load failure. Keep one notification server and one Polkit
agent in your session; use their own diagnostics when those services fail.

Install `google-roboto-fonts` and check `fc-match Roboto` if text uses a fallback.
After installing fonts, restart the existing Quickshell applications so Qt can
resolve the new family. Bar text size can be changed in Settings → Top bar.
Per-class color and font overrides are in Elements and fonts; Reset restores
their inherited values. See [Personalization](PERSONALIZATION.md).

A preference error appears inside Settings. Layouts accept only the documented
module IDs and unique modules across the three zones. External JSON edits reload
within the normal two-second poll; malformed JSON retains the previous running
state. If the app is tiled, review the floating-window rule in the niri fragment.
Stock niri is not assumed to blur the background: translucent flat fills remain
visible without a blur protocol.


## Weather does not load or shows the wrong city

Automatic location uses your public IP, so a VPN or network gateway may place
it in a nearby or different city. Use Settings → Weather → Detect now, or search
and select a city to switch to a fixed location. The refresh button updates both
location and forecast in automatic mode. No GPS permission or API key is needed.
Allow HTTPS to `ipwho.is`, `api.open-meteo.com` and
`geocoding-api.open-meteo.com`. Offline/service errors are shown in the widget;
the last good forecast is retained and retries occur after two minutes.
Settings does not automatically poll location/forecast services while open.

## Charge controls are disabled or do not show 85%

Run `python3 scripts/charge_control.py status` to inspect capability without
changing anything. No interface means the current kernel/BIOS does not expose
supported control. An available interface with a setup message needs the
root-owned helper and `pkexec`; follow [CHARGING.md](CHARGING.md).
Check the shell's [built-in Polkit agent](AUTHENTICATION.md) if its password popup
does not appear. Cancelling or rejecting the prompt leaves the read-back mode visible
and reports an error.

If the UI says “Conservation” without “85%”, the kernel exposes the firmware's
fixed conservation setting. This interface cannot choose a numerical threshold;
installing the helper does not change that hardware limitation. A limit below
the current battery charge also does not discharge the battery automatically.

## Clipboard capture and Activity

Install `wl-clipboard` and restart the shell if capture/copy is unavailable.
Run inside niri with Wayland data-control support. Check Settings → Clipboard
and the panel Pause state; stop duplicate shell instances if capture is owned
elsewhere. Do not launch a separate cliphist watcher for LME history.
Activity needs an enabled Activity or Window title module, or its IPC binding;
media controls require an MPRIS-compatible player on the same session bus.
Recording status supports only the recorder processes documented in
[CLIPBOARD_ACTIVITY.md](CLIPBOARD_ACTIVITY.md).
