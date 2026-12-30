# Changelog

All notable changes. Format: [Keep a Changelog](https://keepachangelog.com/).

## [Unreleased]

### Added
- Dark tkinter wizard (`python -m game_iso_installer gui`; default on Windows when run with no arguments): Choose ISO (browse + library cards), Verify checksum, Plan (installer, missing-runtime badges, per-drive free-space bars, shortcut options, Simulate), Install (eased gradient progress + live log), Done (open folder, launch, unmount).
- Custom Canvas widgets and vector icons; hover and easing animations.
- Display-free view-model (wizard state machine, progress tracker, plan summary), easing and layout maths with unit tests; optional window smoke test (skipped without a display).
- `tools/render_screenshots.py` and real screenshots under `docs/screenshots/` (Linux/Xvfb, synthetic inputs).
- Branding (`assets/logo.svg`, `assets/banner.svg`), SVG mockups, bilingual README, CONTRIBUTING, SECURITY, `build_exe.md`, CI template `ci/github-workflows/ci.yml`.

## [0.1.0]
- Core logic, CLI, redistributable catalog and tests (part 1).
