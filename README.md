# Game ISO Installer

**Español** — Herramienta gratuita y de código abierto (MIT) para Windows que instala **tus propios** ISOs de juegos: monta la imagen con `Mount-DiskImage`, detecta el instalador, lo ejecuta, añade VC++/DirectX/.NET faltantes desde descargas oficiales de Microsoft (verificadas), elige el disco con más espacio libre, crea accesos directos y desmonta. Sin ISOs, claves, cracks ni elusión de DRM. Sin telemetría ni cuentas.

**English** — Free, open-source (MIT) Windows tool that installs **your own** game ISOs: mounts the image with `Mount-DiskImage`, detects the installer, runs it, adds missing VC++/DirectX/.NET from official Microsoft downloads (verified), picks the drive with the most free space, creates shortcuts and dismounts. No ISOs, keys, cracks or DRM bypass. No telemetry, no accounts.

> Status / Estado: part 1 of 2 — core logic + CLI + tests. GUI and full README come in part 2. **Not yet verified on real Windows, with a real ISO mount or real installers** / **aún no verificado en Windows real, con montaje de ISO real ni instaladores reales.**

## Usage / Uso (Python 3.9+, stdlib only)

```
python -m game_iso_installer scan    D:\            # or an .iso
python -m game_iso_installer plan    "C:\Games\My Game.iso"
python -m game_iso_installer install "C:\Games\My Game.iso" --simulate   # prints the plan, changes nothing
python -m game_iso_installer install "C:\Games\My Game.iso"
python -m game_iso_installer library [list|remove NAME|path]
python -m game_iso_installer verify  file.iso <sha256-or-md5>
```

Tests / Pruebas: `python -m unittest discover -s tests -t .` (also collectable by pytest).

See [LEGAL.md](LEGAL.md). © 2026 Anthony Atencio / ElementX Corporation — MIT.
