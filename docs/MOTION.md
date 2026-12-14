# Motion tokens and the animation factory

How the shell standardizes movement: one token singleton, one data-driven
preset registry, four curve roles, and factory components every new animation
is born from. User-facing preset behavior (Smooth, Expressive, Jelly, Jelly-v2,
Aperture, Fluid, speed, bounce) lives in
[CAPTURE_NIGHT_MOTION.md](CAPTURE_NIGHT_MOTION.md#motion-presets).

## Single-registry motion profiles (`config/motion-presets.json`)

All motion presets live in `config/motion-presets.json` (`version`, `default`,
and `presets`). That file is the single source of truth for:

- `scripts/desktop_features.py` (`MOTION_PRESETS`, `MOTION_PRESET_IDS`,
  `MOTION_DEFAULTS["motionPreset"]`)
- `scripts/prefs_store.py` (preference validation against `MOTION_PRESET_IDS`)
- `qml/theme/Theme.qml` (`motionPresets`, `activeMotionPreset`, `slideDuration`,
  `exitDuration`, `spatialCurve`, `fastSpatialCurve`, `deformation`,
  `springStiffness()`, `springDamping()`)
- `qml/components/SlideLoader.qml` (`travelMode`, `localTravelPx`,
  `entryAxisScale`, `entryCrossScale`, `centeredScale`, `fadeWindow`,
  `exitStiffnessScale`)
- `qml/components/PopupElasticity.qml` (`elasticity === "jelly-mesh"`)
- `qml/settings/AppearancePage.qml` (preset dropdown, description, bounce
  enablement via `supportsBounce`, and live preview replay) and
  `qml/panels/ControlDashboard.qml` (active preset label).

### Adding a new motion profile

To add a new profile (in a fork or via an automated agent), append one object
to `presets` in `config/motion-presets.json` with a unique `id` and the schema
fields below — **no QML or Python edits are required**:

| Field | Purpose |
| --- | --- |
| `id`, `label`, `description` | Stable preference ID, UI label, and Settings description |
| `supportsBounce` | Enables the Bounce slider and overshoot/damping scaling |
| `slideMs`, `exitMs` | Enter and exit durations (ms, scaled by `motionSpeed`) |
| `spatialCurve`, `fastSpatialCurve` | 6-number Qt cubic Bezier curves (`[x1, y1, x2, y2, 1, 1]`) |
| `spatialOvershoot`, `fastSpatialOvershoot` | Bounce multiplier added to `y1` of each spatial curve |
| `springStiffnessScale`, `exitStiffnessScale` | Enter and exit spring stiffness multipliers |
| `springDampingBase`, `springDampingBounce` | Spring damping ratio (`base - bounce * motionBounce`) |
| `deformation` | Squash-and-stretch scale factor (multiplied by `motionBounce`) |
| `elasticity` | `"none"` or `"jelly-mesh"` (enables GPU mesh shear in `PopupElasticity`) |
| `travelMode` | `"edge"` (screen-edge drawer flight) or `"local"` (origin-anchored unfurl) |
| `localTravelPx` | Local slide distance in pixels when `travelMode` is `"local"` or `exitToEdge` is false |
| `entryAxisScale`, `entryCrossScale`, `centeredScale` | Edge-anchored and centered starting scales for local reveals |
| `fadeWindow` | Fraction of `progress` (`(0, 1]`) over which local-reveal opacity reaches `1.0` |
| `panelSwapMode` | `"reenter"` (edge swap) or `"morph"` (continuous same-anchor container morph + fast crossfade) |
| `liquidBlend` | Boolean opt-in for 2D SDF circular `smin` liquid blending (`LiquidBlobSurface`) |

### The `Fluid` profile

`Fluid` (`id: "fluid"`) pairs Caelestia-inspired continuous same-anchor panel
morphing (`panelSwapMode: "morph"`, spatial `MotionValue` width/height springs
with a 135 ms monotonic `PageHost` opacity crossfade and capped resize
elasticity in `PopupElasticity`) with opt-in 2D SDF liquid blending
(`liquidBlend: true` via `qml/components/LiquidBlobSurface.qml` and
`qml/components/shaders/liquid-blob.frag.qsb`) on `ActivityIsland` droplet
detach and adjacent `Bar` pills. All GPU shaders unload at rest and fall back
cleanly when `!Theme.animations`, `Theme.batterySaver`, or `GraphicsInfo.Software`.

### The `Aperture` profile

`Aperture` (`id: "aperture"`) uses an origin-anchored optical glass unfurl
rather than long screen-edge flights (`travelMode: "local"`, `localTravelPx: 32`,
`entryAxisScale: 0.86`, `entryCrossScale: 0.96`, `centeredScale: 0.92`,
`fadeWindow: 0.35`, `slideMs: 380`, `exitMs: 170`, `springStiffnessScale: 1.25`,
`exitStiffnessScale: 1.35`). It relies exclusively on 2D GPU `Translate`,
`Scale`, and `opacity` transforms so `SurfaceBlurRegion` stays pixel-aligned at
120 Hz in both Liquid Glass and Smoked modes with zero idle wakeups.

## The token singleton

`qml/theme/Motion.qml` owns:

- **Pill duration tokens** — `fast` 140 ms, `glide` 260 ms, `standard` 300 ms,
  `morph` 420 ms, `pulse` 420 ms, `shapeshift` 820 ms, `heat` 1100 ms
  (iNiR PillMotion lineage; see THIRD_PARTY.md).
- **Factory duration tokens** — `fade` 180 ms, `fadeExit` 150 ms, `pop` 220 ms.
- **The curve set** — `curveSpatial` and `curveSpatialFast` (may overshoot;
  Material expressive curves ported from DMS Anims.qml, MIT), `curveEffects`
  and `curveExit` (monotonic; for colors, opacity and progress).

Every duration goes through `Motion.scaled(ms)`: it scales with the user's
motion speed and collapses to 0 when animations are off (battery saver or
Settings). Curves never change with the speed slider — the motion preset
decides which curve family applies and how much overshoot `Theme` bakes into
the spatial ones.

## Factory components

| Component | Use for | Knobs |
| --- | --- | --- |
| `MotionAnimation` | numbers that move things (x, y, size) | `role`, `large`, `ms` |
| `ColorMotion` | color changes | Theme duration token |
| `OpacityMotion` | fades (opacity, dim amounts) | `exit`, `ms` |
| `MotionPopup` | animated popups (spring + curve machine) | see the component |
| `MotionValue` | spring-driven values | stiffness/damping from Theme |

`MotionAnimation.role` picks the curve family and the token duration:
`"spatial"` (default family), `"spatialFast"`, `"effects"` (monotonic) or
`"exit"`. Leave `role` empty and set `large` for the legacy slide pairing.
`ms` overrides the token with an explicit value that still scales and gates.

## The rule for new code

New animations are born from the factory components — not from hand-rolled
`Easing.BezierSpline` blocks with local durations. Raw `NumberAnimation`/
`ColorAnimation` stays acceptable only where the factory cannot express the
case. If you need a new duration, add it as a Motion token instead of a local
constant so the animations gate and the speed slider keep working.

## Where the tokens come from

The pill tokens rewrite iNiR's PillMotion set on LME's own gate; the spatial
and effects curves are ported from DankMaterialShell's Anims.qml (MIT); both
carry notices in THIRD_PARTY.md. `Theme.qml` keeps the spring functions
(`springStiffness`, `springDamping`) because MotionPopup and the pill family
consume them through Theme today.
