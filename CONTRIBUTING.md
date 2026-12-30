# Contributing

Thanks for helping! This project installs **only the user's own, legally obtained ISOs**.

## Not accepted
ISOs or game files, product keys, cracks/patches, DRM or copy-protection circumvention, telemetry, accounts, or downloads from hosts outside the allowlist in `LEGAL.md`.

## Setup
Python 3.9+, standard library only. The GUI needs tkinter (`sudo apt install python3-tk` on Debian/Ubuntu; included on Windows).

```
python -m unittest discover -s tests -t .
xvfb-run -a python -m unittest discover -s tests -t .   # Linux only: also runs the window smoke test
```

## Guidelines
- Core logic (`plan`, `runner`, `redists`, …) must stay testable with `FakeRunner`/`StaticRegistryReader`. Never call PowerShell or the registry in tests.
- Anything that changes the system must be a plan `Step` with `changes_system=True` so it is listed and blocked by `--simulate`.
- GUI: drawing code in `gui/widgets.py`, `gui/icons.py`, `gui/app.py`; logic in `gui/viewmodel.py`, `gui/layout.py`, `gui/anim.py` (no tkinter import) with tests. Keep the dark theme (`gui/theme.py`).
- New runtime: edit `game_iso_installer/data/redists.json` (see README), only official HTTPS URLs; never invent a SHA-256 — use `null` + `authenticode`.
- Regenerate real screenshots with `tools/render_screenshots.py`; never fake them.
- Keep PRs small, with tests, and describe what you did **and did not** verify (real Windows, real ISO, …).

By contributing you agree your work is released under the MIT License.
