# Attribution and licenses

LME Shell is an original Fedora and niri implementation inspired by the desktop
interaction patterns of [end-4/dots-hyprland](https://github.com/end-4/dots-hyprland).
The upstream reference inspected during development was commit
`c4f0582cbf4ad29607dbf3c20337815de8690b34`. Its root license is GNU GPL version 3.
No upstream wallpapers, bundled fonts, icons or installation scripts have been
copied into this project. Source adaptations are credited below. The project is
distributed under AGPL-3.0-or-later (relicensed from GPL-3.0-or-later on
2026-11-13 with the owner's authorization, so AGPL and GPL-3.0-family
adaptations combine under one license); motion and lyric scheduling
adaptations retain their upstream GPL-3.0-only terms.
The full GNU Affero General Public License version 3 is in [LICENSE](LICENSE).

Quickshell, Qt, niri, and the desktop utilities are external runtime dependencies
with their own licenses. Installing this project does not redistribute them.

The kitty palette sink design is inspired by [end-4/dots-hyprland](https://github.com/end-4/dots-hyprland)
and [pctrade/end4-pC](https://github.com/pctrade/end4-pC) (both GPL-3.0); no code
was copied - the implementation here is original, written from the written
design specification. The include-line and managed-block mechanism follows
kitty's documented SIGUSR1 config reload
([sw.kovidgoyal.net/kitty/conf](https://sw.kovidgoyal.net/kitty/conf)).

The color system follows Dracula Pro's dark, purple-led visual direction. It does
not include purchased Dracula Pro files, wallpapers, fonts, or branding assets.
Palette values are editable locally; users who own a preferred Pro variant can
enter their own color values. The project is unaffiliated with Dracula Pro.

The included wallpaper and hand-drawn shell icons are original artwork. Rounded-polygon geometry and the adapted Canvas are credited in the geometric morph section below. Application
icons are resolved from the user's installed icon theme, and are not bundled.

The modular bar, searchable settings registry and Material design direction also
reference [snowarch/iNiR](https://github.com/snowarch/iNiR), inspected at commit
`48cdcecb0f6089cfbb7019054602eab28e154b3b` (root license: GNU GPL version 3).
These interaction patterns have been implemented independently for LME Shell,
with the compatible motion adaptations described below. No iNiR shaders, bundled
fonts, wallpapers or installation scripts are redistributed.
See [docs/INIR_PORT.md](docs/INIR_PORT.md) for the settings/bar mapping.

The native lock screen (Phase 0 skeleton in `qml/services/LockState.qml`, with
the PAM and keyring helpers `config/pam/fprintd.conf` and
`scripts/keyring_unlock.sh`) is a port of iNiR's `modules/shared/lock/`,
inspected at commit `edca6cc` (root license: GNU GPL version 3). The env-gate
design, the planned IPC surface (activate/prepareSleep/deactivate/status/focus)
and the keyring unlock flow follow iNiR's `Lock.qml` and `scripts/keyring/`
with attribution kept here and in each file header;
`scripts/keyring_unlock.sh` retains its upstream GPL-3.0-only terms.

The notification ingress policies in `qml/services/Notifications.qml` — the
global 20/second rate window with critical-urgency passthrough, the recurring
quiet-hours window that suppresses popups while history keeps everything, and
the per-app blocked list that stops a sender at the door — follow the policy
shape of iNiR's `services/Notifications.qml`, inspected at commit `edca6cc`
(GNU GPL version 3). They are implemented independently on LME's own
notification pipeline; no upstream source is redistributed.

The undo-first action pattern (act now, offer the way back through a transient
toast, settle on the next act or expiry — replacing confirm dialogs) in
`qml/services/UndoState.qml` and `qml/components/UndoCard.qml` is an independent
rewrite of iNiR's `services/Undo.qml`, inspected at commit `edca6cc` (root
license: GNU GPL version 3). The registry and the toast card are original LME
code: no upstream source is redistributed, so no file-level GPL header applies;
the clipboard trash batches live in `scripts/clipboard.py` alongside it.

Two clipboard ingest policies in `scripts/clipboard.py` follow the pattern of
iNiR's `services/deferred/Cliphist.qml`, inspected at commit `edca6cc` (GNU GPL
version 3), rewritten for LME's own store: browser-markup copies (Firefox's
content-type meta tag, the CF_HTML fragment markers) store as the plain text
they carry, and the watcher's echo of the shell's own copy stores nothing (a
content marker with a short window, adapted from iNiR's self-copy flag to this
SQLite engine). No upstream source is redistributed.

`qml/components/DankSocket.qml` — the unix-socket reconnect wrapper with
exponential backoff (400 ms to 15 s) and quarter-base jitter — is vendored
near-verbatim from iNiR's `services/DankSocket.qml` at commit `edca6cc`
(GPL-3.0-only). The snowarch copyright header stays at the file level and
third_party/iNiR-{LICENSE,NOTICE} apply. Beyond the attribution header, one
compat adaptation is documented in the file header: on quickshell 0.3.2 a
refused connect attempt fires no `connectionStateChanged`, so the retry chain
also arms from `onError` (deduped by a pending flag) — probed live 2026-11-14;
everything else is upstream unchanged.

The motion-token layer in `qml/theme/Motion.qml` (the pill family's durations,
the `fast`/`standard`/`morph`/`shapeshift`/`glide`/`heat`/`pulse` ladder, the
`Easing.OutCubic` / `Easing.BezierSpline` pair, the `[0.16, 1, 0.3, 1, 1, 1]`
morph curve and the small/tile radii) follows the token set of iNiR's
`modules/common/pill/PillMotion.qml`, inspected at commit `edca6cc`
(GNU GPL version 3). It is an independent rewrite on LME's own animation gate
(`Theme.animations` plus the `motionSpeed` divisor); no upstream source is
redistributed and no file-level GPL header applies.

Roboto is installed through Fedora's `google-roboto-fonts` package. The project
references it by family name and does not distribute the font files. Small shell
icons are original Canvas drawings; Material Symbols font assets are not bundled.


Wallpaper rendering uses the external [awww](https://codeberg.org/LGFae/awww.git)
client and daemon. No upstream binary or source is bundled. The CLI integration
was checked against release 0.12.1 at
`f66e12a76dbc4c669b2f1375f78bce49f5b19d66` (GNU GPL version 3).

Weather and city search are provided by [Open-Meteo](https://open-meteo.com/),
whose weather data requires attribution under CC BY 4.0. The widget displays
that attribution. Approximate automatic location uses [IPwho.is](https://ipwho.is/).
These are external network services; no provider dataset or assets are bundled.
The implementation uses the providers' public endpoints without an API key.

Clipboard history and the expandable Activity island also reference
[AvengeMedia/DankMaterialShell](https://github.com/AvengeMedia/DankMaterialShell),
inspected at `f372777829212f0db41dc623e7e495e63c8e4341` (MIT), and iNiR at the
revision above. All delivered history, storage, Activity and protocol-test code
is original. Those feature implementations do not redistribute upstream source,
assets or binaries. The later shared motion adaptations are described below.
`wl-clipboard` is an external GPL-3.0-or-later runtime dependency.

The desktop upgrade workflows were reviewed against iNiR notification grouping
and persistence, and DankMaterialShell launcher, network and niri display APIs.
Their implementation source was not vendored. The bundled emoji/symbol names
are generated with Python standard-library `unicodedata`; search aliases are
written for this project. The repository also includes the owner-supplied MIT
Ponytail skill, with its original license declaration preserved.

Shared motion now adapts these upstream implementations:

- [Caelestia StateLayer.qml](https://github.com/caelestia-dots/shell/blob/21a75375bb33123e481e796a74965038847c503d/components/StateLayer.qml),
  plus `components/Anim.qml` and `components/controls/ButtonBase.qml`, at
  `21a75375bb33123e481e796a74965038847c503d` (GPL-3.0). Press/hold/release
  sequencing is adapted in `qml/components/LiquidFeedback.qml` under
  GPL-3.0-only. The implementation uses a bounded flat pill ripple and LME's
  controls; it does not require Caelestia's plugin, shapes or assets.
- [DankMaterialShell Anims.qml](https://github.com/AvengeMedia/DankMaterialShell/blob/a1e6f6d6acae5e0688a4f04bd0e584b201ff6f68/quickshell/Common/Anims.qml)
  at `a1e6f6d6acae5e0688a4f04bd0e584b201ff6f68` (MIT). Expressive fast spatial,
  effects and exit Bézier curves are ported into `qml/theme/Theme.qml`; spatial
  overshoot is scaled by LME's existing bounce preference. Copyright (c) 2025
  Avenge Media LLC. The complete permission/copyright notice is preserved in
  [third_party/DankMaterialShell-LICENSE](third_party/DankMaterialShell-LICENSE).
- iNiR `modules/common/widgets/RippleButton.qml` at the revision above (GPL-3.0)
  informs the hue-preserving transparent hover state and shared feedback.

The ports reuse LME's preferences, controls and panel loader. No upstream binary,
plugin, font or wallpaper is bundled. Native blur remains implemented through
Quickshell/niri's existing compositor protocol.

Night Light also references iNiR's niri/wlsunset workflow. `wlsunset` is an
external runtime tool, not a bundled binary. Sunrise/sunset
calculation uses the approximate algorithm from *Almanac for Computers* (1990),
described in Ed Williams' [Sunrise/Sunset Algorithm](https://edwilliams.org/sunrise_sunset_algorithm.htm).
The Python implementation is original; it is not an astronomical ephemeris or
display calibration system.

`SpringMotion.qml` adapts DMS dank-qml-common at `bd90e4b6f2ec36035fc2cb560acdc0e418f669ac` (MIT, Copyright (c) 2025-2026 Avenge Media LLC). Modified for LME theme/loader lifecycle; full notice: [third_party/DankQmlCommon-LICENSE](third_party/DankQmlCommon-LICENSE).

### Geometric morph

Based on iNiR by snowarch (https://github.com/snowarch/inir), revision `48cdcecb0f6089cfbb7019054602eab28e154b3b`. `ShapeCanvas.qml` is modified for LME (GPL-3.0 with retained iNiR notice); rounded-polygon JS is retained under its Apache-2.0 license in `qml/components/shapes/LICENSE`. The library ports Knugel’s rounded-polygon-ts / AndroidX shape geometry, inherited through end-4. See [third_party/iNiR-NOTICE](third_party/iNiR-NOTICE) and [third_party/iNiR-LICENSE](third_party/iNiR-LICENSE). No upstream branding or assets are copied. Earlier no-vendoring descriptions apply only to the earlier feature implementations.

`StretchIndicator.qml` adapts the independent-edge movement of DCommon `DTabBar.qml` at the DCommon revision above; MIT notice retained. Navigation and controls remain LME implementations.

`FontPicker.qml` adapts installed-family enumeration from DMS `SettingsFontDropdownRow.qml` at `6640a943b30d11407bc868469910dcb0800f3254` (MIT, Copyright (c) 2025 Avenge Media LLC); notice: `third_party/DankMaterialShell-LICENSE`. Search, popup and live-preview integration use LME controls.

Pointer-origin feedback adapts DCommon `DRipple.qml` and retains `ripple.frag` at `bd90e4b6f2ec36035fc2cb560acdc0e418f669ac` (MIT ©2025-2026 Avenge Media LLC). Full notice: `third_party/DankQmlCommon-LICENSE`. Existing Caelestia GPL press/hold/release attribution is preserved.

The HSV/alpha picker workflow references DMS `ColorPickerContent.qml` and DCommon `DSaturationValuePicker.qml`; the LME implementation uses existing controls and does not vendor DMS screen-picking commands.

Privacy classification references DMS `PrivacyService.qml` (6640a943, MIT) and Noctalia `privacy_capture_classification.cpp` (8504aff8, MIT). LME aggregates active streams without the upstream early-return mute issue and reads niri cast events; implementation is original.

Settings transfer references DMS backup validation/rollback workflow (`core/internal/backup/backup.go`, 6640a943, MIT). LME uses validated JSON and existing atomic preference writes, not archive extraction or the Go backend.

Battery health/power/ETA presentation references Noctalia `battery_widget.cpp` / `upower_service.cpp` at 8504aff8 (MIT). LME retains its Linux sysfs backend, with original unit-aware calculation and explicit unavailable values.

Peripheral battery behavior was reviewed against end4-pC's
[`services/PeripheralBattery.qml`](https://github.com/pctrade/end4-pC/blob/4de3f593cb220194fd2f87c1e344b775482ad9aa/services/PeripheralBattery.qml)
and `services/BluetoothStatus.qml` at `4de3f593cb220194fd2f87c1e344b775482ad9aa`
(GPLv3). No source was copied: LME reuses its existing BlueZ snapshot and Linux
`power_supply` reads, with session-local warning latches. No UPower or Hyprland
dependency is introduced.

OSD placement/output lifecycle references DMS `DOSD.qml` / `OSDManager.qml` (6640a943, MIT) and Noctalia `osd_overlay.cpp` (8504aff8, MIT). LME reuses its spring loader, theme and backend events.

The Cava visualizer lifecycle/configuration references DMS `CavaService.qml` at 6640a943 (MIT). The Python stdlib bridge and ref-counted QML integration are original; Cava is an external runtime package.

Quick notes references DMS `NotepadStorageService.qml` / `NotepadTextEditor.qml` (6640a943, MIT). LME uses an original single-buffer implementation with Quickshell atomic writes; no Markdown/highlighter plugin is bundled.

Wallpaper palette preview references DMS `MatugenPreviewService.qml` and isolated dry-run in `core/internal/matugen/matugen.go` (6640a943, MIT). LME maps validated dark Material roles into its theme, without DMS templates/daemon or Noctalia native renderer. Matugen is an external package.

Launcher file search references DMS `DSearchService.qml` (6640a943, MIT). LME uses original bounded/cancellable Python stdlib traversal and existing launcher results, without DSearch indexing daemon.

Recording workflow references iNiR `scripts/videos/record.sh` / `RecordingOsd.qml` (48cdcecb, GPL-3.0 with NOTICE). The LME manager adapts NVIDIA-first → VAAPI → software fallback for owned processes and existing IPC. Encoder probes run only when capture starts; upstream idle NVIDIA polling and global stop logic are not used. iNiR attribution remains in README/About and `third_party/iNiR-NOTICE`.

The new screenshot pipeline uses flameshot (Fedora: `sudo dnf install flameshot`) for area/full-screen capture. flameshot is called via the existing allowlist with XDG_CURRENT_DESKTOP=sway. flameshot cannot open existing images; for that, LME uses a private temporary copy opened with xdg-open, following the old Annotation-* plumbing pattern. flameshot is not bundled; it belongs to the core Fedora install list, and Satty/Swappy are no longer used.


Display mirroring uses the external [wl-mirror](https://github.com/Ferdi265/wl-mirror)
client by Ferdinand Bachmann (GPL-3.0-or-later), inspected at
`89149973c57512b1a66aaf01a9783bd0275e2bc1` with its actual LICENSE. LME's integration follows its
fullscreen-output / fit-scaling examples; no wl-mirror source or binary is bundled.
The existing iNiR dynamic-cast toggle (`modules/bar/UtilButtons.qml`, revision
`48cdcecb0f6089cfbb7019054602eab28e154b3b`) and DMS Hyprland monitor mirroring
(`quickshell/Services/HyprlandService.qml`, revision
`a1e6f6d6acae5e0688a4f04bd0e584b201ff6f68`, MIT) were reviewed. Their backend code
is not copied: dynamic casting changes a portal stream source, while Hyprland's
monitor configuration does not run on niri. Noctalia (`02cb10745d6274e4a696a00308c8ef4cefa7416d`, MIT)
explicitly delegates mirroring to dedicated applications. LME owns one wl-mirror
child process and uses niri's supported xdg-toplevel fullscreen-output request.


Built-in color presets adapt the 35 palette arrays in
[Achno/gowall internal/image/themes.go](https://github.com/Achno/gowall/blob/d8c7e03c4b6844d459292a07dde724bec98f5a4e/internal/image/themes.go)
at `d8c7e03c4b6844d459292a07dde724bec98f5a4e`. Copyright (c) 2024 Achno,
MIT; the full notice is retained in [third_party/gowall-LICENSE](third_party/gowall-LICENSE).
The RGB arrays are adapted to LME's UI roles, with synthesized neutral surfaces
where an image palette has none and readable foregrounds for light/dark sets.
Gowall's PaleNight alpha values of 1 are normalized to opaque role colors; shell
transparency is controlled independently. No Gowall image-processing code or
binary is included. The catalog also retains LME's original Dracula palette.

Matugen's scheme/mode/contrast CLI was inspected at
`9f8c7fd583e44310a642772ff8f13b693949baf2` (4.2.0), with its actual GPLv2 LICENSE.
It remains an external optional dependency; no Matugen code is redistributed.
The integration uses an isolated template-free configuration and dry-run output.

The quick-control canvas adapts the rectangle overlap test from DankMaterialShell
[Common/GridLayout.js](https://github.com/AvengeMedia/DankMaterialShell/blob/d041ffccb0c95f2a4fd5a5d7e75512ce69cfa13d/quickshell/Common/GridLayout.js)
at `d041ffccb0c95f2a4fd5a5d7e75512ce69cfa13d`, Copyright (c) 2025 Avenge Media LLC,
MIT. The adapted JS retains that header; the full license is in
[third_party/DankMaterialShell-LICENSE](third_party/DankMaterialShell-LICENSE).
`Widgets/DEditableGridSlot.qml` informed the raised edit layer and input isolation;
its implementation is not copied. iNiR `modules/sidebarRight/quickToggles/AndroidQuickPanel.qml`
at `48cdcecb0f6089cfbb7019054602eab28e154b3b` (GPLv3) informed the one/two-cell
controls. Noctalia's C++ Control Center at `b6d1c44d44ebaafcc218b9b2e69d8c626278fdbf`
(MIT) was inspected but no C++ code was ported. These references were cloned
outside LME's checkout; they add no new runtime dependency.

The optional input-method indicator (`qml/services/ImeState.qml`, `qml/bar/ImeModule.qml`, the `inputMethod` backend action) follows the tray-identity, consumer-gated `fcitx5-remote -n` and change-detection OSD approach of DankMaterialShell `quickshell/Services/Fcitx5Service.qml` and `quickshell/Modules/OSD/InputMethodOSD.qml` at `f1507fa4fa3f25842dc73a8b25f747f98bcf55fc` (MIT, Copyright © 2025 Avenge Media LLC). LME resolves the method through its stdlib backend and reuses its own tray, OSD and theme controls; no upstream file is copied and the MIT notice remains in `third_party/DankMaterialShell-LICENSE`.

The independent slider/control cleanup inspected fresh shallow checkouts of
DankMaterialShell at `c3e93ee39a3a4b79c59076176a44cde389458380` (MIT), particularly
`quickshell/Modules/ControlCenter/Widgets/CcSliderRow.qml` and `AudioSliderRow.qml`.
Their shared row, separate mute action and drag-safe value binding informed LME's
original `ControlSlider.qml`, which reuses its existing slider, IPC and theme.
iNiR's `modules/sidebarRight/quickToggles/androidStyle/AndroidPowerProfileToggle.qml`
at `48cdcecb0f6089cfbb7019054602eab28e154b3b` (GPLv3) informed capability-aware
profile cycling. These implementations were referenced, not copied; LME retains
its existing Fedora D-Bus/CLI backend and adds no runtime package dependency.

LME's optional Equalizer surfaces drive Serpantinum's external `serpantinum-audio`
daemon (`https://github.com/ilyamiro/serpantinum-audio`, master / AGPL-3.0-only,
Copyright © 2025 ilyamiro) through its local `serpantinum-audio ctl` command
interface. LME contains no Serpantinum C++ code, DSP, daemon or PipeWire graph;
it maps settings UI values to that published command protocol and starts/stops the
user-installed binary. The equalizer UI itself is an adapted port of Serpantinum
Shell's QML equalizer (band sliders, lightning sweep, presets, audio view and the
eq_state staging model) from `ilyamiro/serpantinum` at
`2aa00c378b492113181d26427399a30aff1805e5` (AGPL-3.0-or-later, Copyright © 2026
Illia Miroshnichenko); see the equalizer section of
[`third_party/Serpantinum-NOTICE`](third_party/Serpantinum-NOTICE) for the file
mapping and modification notes. The daemon remains an optional external dependency
that is never required for the shell or Settings to run.

Notification appearance and wrapping were reviewed against DankMaterialShell
`quickshell/Modules/Settings/NotificationsTab.qml`,
`Modules/Notifications/NotificationMetrics.qml` and `NotificationCard.qml` at
`a1e6f6d6acae5e0688a4f04bd0e584b201ff6f68` (MIT; actual root LICENSE inspected).
The width-constrained text, wrapping actions and shared card metrics informed
LME's original `NotificationCard.qml`; no DMS notification implementation is copied.
The rotating, visibility-gated emblem references iNiR's
`modules/common/widgets/MaterialLoadingIndicator.qml` at
`48cdcecb0f6089cfbb7019054602eab28e154b3b` (GPLv3 with its retained notice).
LME reuses the already attributed iNiR shape renderer, keeps the bell/text still,
and uses a Qt render-thread rotation instead of upstream's shape/timer sequence.
See `third_party/iNiR-NOTICE` and the existing shape licenses for that renderer.
There are no new bundled libraries or runtime dependencies.

`qml/components/WaveProgress.qml` and `qml/components/shaders/wave-progress.frag` adapt
[DCommon M3WaveProgress.qml](https://github.com/AvengeMedia/dank-qml-common/blob/50ca5ccb4913098b0b67807d9ff7f642e79067b0/DCommon/Widgets/M3WaveProgress.qml)
and `DCommon/Shaders/frag/wave_progress.frag` at
`50ca5ccb4913098b0b67807d9ff7f642e79067b0`, the submodule revision used by the
inspected DMS checkout at `a1e6f6d6acae5e0688a4f04bd0e584b201ff6f68`.
Copyright (c) 2025-2026 Avenge Media LLC, MIT; the source headers and full notice
in `third_party/DankQmlCommon-LICENSE` are retained. LME uses its own theme/motion
settings, removes unused seek-preview segments, insets endpoint markers and adds
a Canvas renderer for Qt's software backend. Its indeterminate mode shows a
full-width playback wave without a playhead when timing metadata is unavailable.
`MediaProgress.qml` composes it for Activity Island and Control Center. The
compiled shader is included; developers can rebuild it with
`bash scripts/build-shaders.sh`. The frame-based
MPRIS position refresh follows DMS `Widgets/DSeekbar.qml` at the DMS revision
above and reads Quickshell's local playback clock, without frame-rate D-Bus polls.

## Configurable bar gestures

Gesture defaults reference [Noctalia widget_gesture_defaults.cpp](https://github.com/noctalia-dev/noctalia/blob/eeea6ff75cd71f9dbcd3acea6035449fefe3c71a/src/shell/bar/widget_gesture_defaults.cpp) (MIT). LME's QML dispatcher, preference validation and settings UI are original; no C++ implementation is copied. Relative volume uses the existing wpctl backend.

## Extended media controls

`MediaActions.qml` adapts the loop/shuffle interaction in [DMS MediaPlayerTab.qml](https://github.com/AvengeMedia/DankMaterialShell/blob/8e690022f1a7c47b73aef2def4ac8be97641ada8/quickshell/Modules/DDash/MediaPlayerTab.qml) (MIT, copyright Avenge Media LLC; full license in `third_party/DankMaterialShell-LICENSE`). Seeking uses Quickshell MPRIS and LME's existing wave timeline, without the DMS daemon.

## Stable media presentation

`MediaPresentation.qml` adapts [DMS MediaPresentation.qml](https://github.com/AvengeMedia/DankMaterialShell/blob/8e690022f1a7c47b73aef2def4ac8be97641ada8/quickshell/Modules/DDash/Media/MediaPresentation.qml) (MIT ©2025 Avenge Media LLC; license retained in `third_party/DankMaterialShell-LICENSE`). The modified LME version retains a coherent cosmetic snapshot for bounded metadata/player-loss grace periods. Live capabilities and transport controls always use the real player.

## Ambient Material media shapes

`MediaAmbient.qml` adapts [Caelestia BackgroundShapes.qml](https://github.com/caelestia-dots/shell/blob/a3a8fe59aba2c0048ab02dc817748678f96076ff/modules/dashboard/media/BackgroundShapes.qml) (GPL-3.0, license retained in `third_party/Caelestia-LICENSE`). Modified for four existing LME rounded polygons, normalized positions, bounded frame deltas and visibility/playback/reduced-motion gates. No M3Shapes or Caelestia C++ plugin is required.

## Fluid motion and 2D SDF liquid blending

`qml/components/shaders/liquid-blob.frag` (compiled to `liquid-blob.frag.qsb`) and `qml/components/LiquidBlobSurface.qml` adapt circular smooth-min (`smin`) SDF fillet math from [Caelestia `plugin/src/Caelestia/Blobs/shaders/blob.frag`](https://github.com/caelestia-dots/shell/blob/main/plugin/src/Caelestia/Blobs/shaders/blob.frag) (GPL-3.0, license retained in `third_party/Caelestia-LICENSE`) and combine it with LME's Liquid Glass rim/bezel/tint/grain shading (`third_party/Serpantinum-NOTICE`). Single-container morphing and spatial vs. effects timing also drew design inspiration from Caelestia's `modules/bar/popouts/Wrapper.qml` and `components/Anim.qml`; all QML components remain pure QML/JS + `.qsb` on LME's separate `PanelWindow` surfaces without any C++ plugin.

## Native Bluetooth pairing

The pairing prompt flow references [DMS BluetoothPairingModal.qml](https://github.com/AvengeMedia/DankMaterialShell/blob/8e690022f1a7c47b73aef2def4ac8be97641ada8/quickshell/Modals/BluetoothPairingModal.qml) and [bluez/agent.go](https://github.com/AvengeMedia/DankMaterialShell/blob/8e690022f1a7c47b73aef2def4ac8be97641ada8/core/internal/server/bluez/agent.go) (MIT). The Python Gio agent and QML controls are original implementations of the [BlueZ Agent1](https://bluez.readthedocs.io/en/latest/agent-api/) and AgentManager1 APIs. LME registers a KeyboardDisplay agent only for its own Pair calls and does not request default-agent ownership. No DMS Go daemon is bundled.

## Synchronized lyrics

Lyric subscription/cancellation, bounded metadata settling and follow/manual-scroll behavior reference [DMS LyricsService.qml](https://github.com/AvengeMedia/DankMaterialShell/blob/8e690022f1a7c47b73aef2def4ac8be97641ada8/quickshell/Services/LyricsService.qml), `LyricsController.qml`, `LyricsOverlay.qml` and `core/internal/server/lyrics/handlers.go` (MIT; existing DMS license retained). LME's Python LRC parser/cache and Qt Quick view are original and do not require the DMS/dankgo daemon. Optional online results come from [LRCLIB](https://lrclib.net); lyrics remain attributed to their provider.

`qml/components/LyricsSession.qml` adapts cue-boundary scheduling and indexed line selection from [pctrade/end4-pC LyricsService.qml](https://github.com/pctrade/end4-pC/blob/8fbb6716cba628a13103e665e9538021683a7250/services/LyricsService.qml). The inspected revision is `8fbb6716cba628a13103e665e9538021683a7250`; its root [LICENSE](https://github.com/pctrade/end4-pC/blob/8fbb6716cba628a13103e665e9538021683a7250/LICENSE) is GPL-3.0, compatible with this GPL project, with the full text retained in LME's [LICENSE](LICENSE). The adaptation retains GPL-3.0-only. LME uses Quickshell's local playback clock, shared readers, visibility cancellation and its existing bounded Python lookup/cache; no end4-pC backend, dependencies or Hyprland integration is required. The upstream `modules/common/widgets/Lyrics.qml` and `scripts/lyrics/lyrics.py` were also inspected as references.

## Desktop widget canvas

Per-output records, edit mode and dragging reference [iNiR DesktopWidgetLayout.qml](https://github.com/snowarch/iNiR/blob/48cdcecb0f6089cfbb7019054602eab28e154b3b/services/DesktopWidgetLayout.qml) and `AbstractOverlayWidget.qml` (GPL-3.0 with the retained iNiR NOTICE). LME's implementation is original, uses normalized positions and atomic per-widget field patches, and reuses its own notes/media controls. Each widget is a bounded native layer surface rather than a desktop-sized input overlay.

## Optional Liquid glass renderer

`qml/components/GlassOptics.qml` and `shaders/liquid-glass.frag` (including its
compiled `.qsb`) adapt Serpantinum's `LiquidGlass.qml` and `liquid_glass.frag` at
[`cfdd81039163feab0609cac76521ae62c85a2609`](https://github.com/ilyamiro/serpantinum/tree/cfdd81039163feab0609cac76521ae62c85a2609),
copyright (C) 2026 Illia Miroshnichenko, **AGPL-3.0-or-later**. Full upstream
license and modification details are retained in
[`third_party/Serpantinum-LICENSE.md`](third_party/Serpantinum-LICENSE.md) and
[`third_party/Serpantinum-NOTICE`](third_party/Serpantinum-NOTICE).

LME's current glass is a simple translucent tint with procedural grain and a
geometry-based edge highlight/rim. It does not sample the desktop background or
wallpaper; blur comes only from the niri compositor. Earlier LME modifications
that added wallpaper snapshot backdrops, compositor-yield blending, and adaptive
contrast have been removed; remaining derived portions keep AGPL attribution.
The surrounding lifecycle/integration is LME code. GPLv3 section 13 allows the
GPL/AGPL combination; the copied files retain AGPL and the combined work follows
AGPLv3's interaction requirements. No new runtime library or external service is
required.

Glass-on-glass nesting (Liquid Glass 2.0 G1) adapts Serpantinum's
[`glassNesting.js`](https://github.com/ilyamiro/serpantinum/blob/2aa00c378b492113181d26427399a30aff1805e5/src/quickshell/reusables/display/glassNesting.js)
ancestor walk as `qml/components/GlassNesting.js` (AGPL-3.0-or-later), and wires
it into LME's own `GlassMaterial` host: the level counts marked ancestor strata
(`GlassMaterial` and `GlassPanel` carry upstream's `isGlassFill` marker; the walk
skips the carrier — the child of a stratum that contains the walker — so a
marked glass container counts through its own embedded layer, never as itself)
and recomputes only on tree events (parent changes and `childrenChanged` on
watched ancestors, coalesced with `Qt.callLater`, bounded to 48 levels; the
domain stops at the host window's content item). Nested optics attenuate rim and
grain before values are passed into the renderer.

The selection-lens treatment also references Serpantinum's
[`GlassLens.qml`](https://github.com/ilyamiro/serpantinum/blob/87d3b92730d40da432b125865c67059695b6e1c6/src/quickshell/reusables/display/GlassLens.qml).
`qml/components/StretchIndicator.qml` (SPDX MIT, DMS-derived base) derives Lens
2.0 timing/behavior (OutExpo leading/trailing, lift/magnify, latch, settle; PR
#90, 4c170cc/ddef193) from that reference without copying the restartable easing
or backdrop discovery engine; it retains its existing DMS-derived spring edges
and the shared LME glass material/press lift and carries an AGPL derivation
comment pointing to `third_party/Serpantinum-NOTICE`.

## Wallpaper playlist references

Playlist scheduling/selection behavior was reviewed against end4-pC's
[`Background.qml`](https://github.com/pctrade/end4-pC/blob/4de3f593cb220194fd2f87c1e344b775482ad9aa/modules/ii/background/Background.qml)
and `services/Wallpapers.qml` (GPLv3; license retained in [LICENSE](LICENSE)).
Per-output targeting and transition behavior also reference Serpantinum's
[`WallpaperEngine.qml`](https://github.com/ilyamiro/serpantinum/blob/87d3b92730d40da432b125865c67059695b6e1c6/src/quickshell/wallpaper/WallpaperEngine.qml)
(AGPL-3.0-or-later). LME's Python scheduler and Settings integration are original;
no upstream renderer, video player, scripts, shader or installer is copied.
Rendering stays in the existing awww daemon. Its CLI was checked against
`LGFae/awww` revision `25ea4fd7a42359379da9ddadedda1c477caa4ae0` (`doc/awww-img.1.scd`
and `doc/awww-query.1.scd`); query parsing supports both namespace-prefixed and
legacy output lines.

## Launcher usage ranking

`scripts/launcher_history.py` adapts the launch-count decay in Serpantinum's
[`app_rank.py`](https://github.com/ilyamiro/serpantinum/blob/87d3b92730d40da432b125865c67059695b6e1c6/src/quickshell/launcher/app_rank.py),
copyright (C) 2026 Illia Miroshnichenko, **AGPL-3.0-or-later**. Its header and
[Serpantinum notice](third_party/Serpantinum-NOTICE) identify the adaptation.
LME adds a private bounded atomic store and preserves textual matching before
usage ranking. No focus-tracking daemon or application-title history is imported.

## Jelly-v2 motion references

The original LME `PopupElasticity.qml` and `popup-jelly.vert`/`.frag` use documented Qt Quick ShaderEffect, GridMesh and Item Layer APIs. Motion design follows the continuity principles described in [Apple WWDC23 · Animate with springs](https://developer.apple.com/videos/play/wwdc2023/10158/). No Apple or Qt implementation source was copied. The existing spring integrator retains the DCommon MIT attribution above; LME's deformation model/shaders use GPL-3.0-or-later.

## Launchpad and image utilities references

Launchpad's search integration was reviewed against end4-pC
[`SearchItem.qml`](https://github.com/pctrade/end4-pC/blob/4de3f593cb220194fd2f87c1e344b775482ad9aa/modules/ii/overview/SearchItem.qml)
and `SearchBar.qml` (GPLv3); LME reuses its own launcher and Python process/store
helpers. No end4 source was copied for this feature.

The original Gowall wrapper follows [Achno/gowall v0.2.4](https://github.com/Achno/gowall/tree/v0.2.4)
`cmd/{convert,upscale,effects,extract,root}.go`. Gowall is MIT licensed, copyright
Achno, and runs as an optional separate executable; no Go implementation or
model is bundled. Initial inspection also used revision
`c82cbaff70270345f7b739e7c8b86aac513cacfd`.

The awww adapter was checked against LGFae/awww revision
`25ea4fd7a42359379da9ddadedda1c477caa4ae0` (GPLv3), particularly
`client/src/cli.rs`, `daemon/src/animations.rs` and `common/src/ipc/types.rs`,
and exercised with awww 0.12.1. No awww renderer or daemon code is copied.

## Development-only Modularity skills

[Modularity](https://github.com/vladikk/modularity) by Vlad Khononov (`bcdca9a595764b9aa88d5d8d6020f52e7f5f1f52`)
is adapted under the [CC BY-NC-SA 4.0 license](.agents/skills/modularity/LICENSE).
Only the LME [adapter](.agents/skills/modularity/SKILL.md), [UPSTREAM.md](.agents/skills/modularity/UPSTREAM.md),
and [LICENSE](.agents/skills/modularity/LICENSE) are kept; upstream Claude-specific templates
were pruned. These are developer documentation only; the shell does not load them or
install the upstream Claude plugin. The runtime source licenses remain unchanged.
