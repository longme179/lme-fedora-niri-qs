# Documentation Index

## Start Here (for AI agents & contributors)
- [STATE.md](STATE.md) — Current baseline, approved Q6 decisions, active exceptions, and CI-enforced rules.
- [ARCHITECTURE.md](ARCHITECTURE.md) — Runtime contracts, IPC/protocol boundaries, and ownership model.
- [WORKSPACE_MAP.md](WORKSPACE_MAP.md) — Module relationships, entry points, and subsystem map.
- [CI.md](CI.md) — Automated CI workflows, qmllint scope, debt ratchet, and known limits.

## Active Migration
- [Q6_RETIREMENT_PROPOSAL.md](Q6_RETIREMENT_PROPOSAL.md) — Completed D1(b) + D2 split plan for retiring `desktop_backend.py` (Q6 complete).
- [QML_FIRST_MIGRATION_PLAN.md](QML_FIRST_MIGRATION_PLAN.md) — Multi-phase QML-first migration roadmap and target metrics.
- [MIGRATION_LOG.md](MIGRATION_LOG.md) — Reverse-chronological milestone summaries (Q0–Q5, Q6 leg 1, perf, CI).

## Living User & Feature Guides
- [INSTALL.md](INSTALL.md) — Fedora packages, sources, niri setup, custom paths, and services.
- [DEPLOYMENT.md](DEPLOYMENT.md) — `deploy.sh` install, backup, diff, and rollback semantics.
- [CONFIGURATION.md](CONFIGURATION.md) — Preferences, profiles, lyrics, and configuration keys.
- [PERSONALIZATION.md](PERSONALIZATION.md) — Colors, typography, geometry, and expressive feedback.
- [PALETTES.md](PALETTES.md) — Wallpaper palette generation and external app sinks (Kitty).
- [MOTION.md](MOTION.md) — Single-registry motion tokens (`config/motion-presets.json`) and profiles.
- [GLASS.md](GLASS.md) — Liquid glass lens/compositor model, presets, and niri requirements.
- [CAPTURE_NIGHT_MOTION.md](CAPTURE_NIGHT_MOTION.md) — Capture, editing, Night Light schedules, and animations.
- [CLIPBOARD_ACTIVITY.md](CLIPBOARD_ACTIVITY.md) — Clipboard history, pins, timers, media, and recording status.
- [NOTIFICATIONS.md](NOTIFICATIONS.md) — Grouped persistent notifications and appearance controls.
- [AUDIO_HEADSET.md](AUDIO_HEADSET.md) — PipeWire/WirePlumber ports, card profiles, and per-app routes.
- [NETWORK_CONNECTIONS.md](NETWORK_CONNECTIONS.md) — Wi-Fi, VPN/WireGuard, Ethernet, and hotspot management.
- [AUTHENTICATION.md](AUTHENTICATION.md) — Native Polkit agent and lock-screen authentication.
- [LAPTOP_FEATURES.md](LAPTOP_FEATURES.md) — System monitor, idle profiles, keybindings, and native blur.
- [CHARGING.md](CHARGING.md) — Battery thresholds and Lenovo conservation helper.
- [MIRRORING.md](MIRRORING.md) — External display mirroring via `wl-mirror`.
- [FEATURE_PORTS.md](FEATURE_PORTS.md) — Detailed feature port controls, dependencies, and limits.
- [TROUBLESHOOTING.md](TROUBLESHOOTING.md) — Diagnosis, doctor checks, and common fixes.
- [VALIDATION.md](VALIDATION.md) — Development checks, gates, and hardware verification history.
- [RELEASE_CHECKLIST.md](RELEASE_CHECKLIST.md) — Release gating, PSS inventory, and ownership checks.
- [RESOURCE_LIMITS.md](RESOURCE_LIMITS.md) — Memory/PSS monitoring and resource lifecycle notes.
- [AUDIT.md](AUDIT.md) — Active defect audit tracker.
- [ROADMAP.md](ROADMAP.md) — Project feature roadmap and acceptance status.
- [DESKTOP_UPGRADES.md](DESKTOP_UPGRADES.md) · [EQUALIZER_UI_PATTERNS.md](EQUALIZER_UI_PATTERNS.md) · [INIR_PORT.md](INIR_PORT.md) · [LAPTOP_MEMORY_WORKLOAD.md](LAPTOP_MEMORY_WORKLOAD.md) · [M4C3_NOTIFICATIONS.md](M4C3_NOTIFICATIONS.md) · [OPTIMIZATION_PLAN.md](OPTIMIZATION_PLAN.md) — Supporting feature notes and active sub-plans.

## Archive Policy
- `docs/archive/` holds historical plans (`docs/archive/plans/`), superseded reviews/audits (`docs/archive/reviews/`), and older evidence.
- **Do not read `docs/archive/`** unless answering a specific historical question.
