# Building a Windows .exe (PyInstaller) — not run yet

> This was written but **has not been executed or tested**. Try it on Windows and report what breaks.

```
py -m pip install pyinstaller
py -m PyInstaller --noconfirm --onefile --windowed --name GameISOInstaller ^
    --add-data "game_iso_installer\data\redists.json;game_iso_installer\data" ^
    tools\launch.py
```

Notes:
- `--windowed` hides the console; the GUI opens when run with no arguments. For the CLI keep a console build too (drop `--windowed`, name it `giicli`).
- `redists.json` must ship next to the package data (`--add-data` above); the loader reads `data/redists.json` relative to the package.
- `tools/launch.py` is used instead of `__main__.py` because `__main__.py` has relative imports; it opens the GUI when given no arguments. Run it from the repository root so `game_iso_installer` is importable.
- Unsigned executables trigger SmartScreen/antivirus warnings; sign the binary before distributing and publish its SHA-256.
- The GUI imports tkinter lazily; PyInstaller detects it through `game_iso_installer.gui.app`. Add `--hidden-import game_iso_installer.gui.app` if it does not.
