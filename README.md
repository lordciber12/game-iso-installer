<p align="center"><img src="assets/banner.svg" alt="Game ISO Installer" width="100%"></p>

<p align="center">
  <a href="LICENSE"><img alt="MIT" src="https://img.shields.io/badge/license-MIT-7c5cff"></a>
  <img alt="Python 3.9+" src="https://img.shields.io/badge/python-3.9%2B-22d3ee">
  <img alt="Windows" src="https://img.shields.io/badge/platform-Windows-0f1115">
  <img alt="No telemetry" src="https://img.shields.io/badge/telemetry-none-34d399">
  <img alt="Stdlib only" src="https://img.shields.io/badge/dependencies-none-171a21">
</p>

<p align="center"><b>🌐 <a href="#espa%C3%B1ol">Español</a> · <a href="#english">English</a></b></p>

> **Estado / Status — v0.1.0.** Not yet verified on real Windows, with a real ISO mount or with real game installers. The 5-step wizard has been rendered and clicked through only on Linux (Xvfb) with a fake command runner. / **Aún no verificado en Windows real, con montaje de ISO real ni con instaladores reales.** El asistente de 5 pasos solo se ha renderizado y recorrido en Linux (Xvfb) con un ejecutor de comandos simulado.

---

<a id="español"></a>
# 🇪🇸 Español

<img src="assets/logo.svg" alt="logo" width="96" align="right">

**Game ISO Installer** es una herramienta gratuita y de código abierto (MIT) para Windows que instala **tus propios** juegos desde un ISO, paso a paso y con una interfaz oscura:

1. monta la imagen con `Mount-DiskImage`;
2. detecta el instalador (`autorun.inf`, `setup.exe`, MSI, Inno Setup…);
3. instala los runtimes que faltan (VC++, DirectX, .NET) desde descargas oficiales de Microsoft, verificadas;
4. propone el disco con más espacio libre;
5. ejecuta el instalador, crea el acceso directo, recuerda el juego en tu biblioteca y desmonta el ISO.

## Qué hace / qué NO hace

| ✅ Hace | ❌ No hace |
|---|---|
| Instala ISOs **que tú posees** (copias de tus discos o compras). | No incluye ni distribuye **ISOs, juegos, claves de producto, cracks ni parches**. |
| Lista cada paso que cambia el sistema **antes** de ejecutarlo; `Simulate` no cambia nada. | No evita, quita ni debilita **DRM** ni protecciones de copia; no modifica archivos del juego. |
| Descarga solo redistribuibles de Microsoft/OpenAL por HTTPS desde una lista cerrada de hosts. | **Sin telemetría, sin cuentas**, sin conexión de red al importar. |
| Verifica: SHA-256 fijado si existe; si no, firma Authenticode **y** tu confirmación. | No ejecuta nada en segundo plano ni se instala solo. |

Eres responsable de tener derecho a usar el software que instalas. Ver [LEGAL.md](LEGAL.md).

## Características

- Asistente de 5 pasos: **ISO → Verificar → Plan → Instalar → Listo**.
- Verificación opcional de checksum SHA-256 / MD5 del ISO.
- Plan visible: instalador detectado, runtimes que faltan (insignias), barras de espacio por disco, opciones de acceso directo y casilla **Simulate**.
- Barra de progreso con animación suave y registro en vivo.
- Biblioteca de juegos instalados (JSON local en `%LOCALAPPDATA%\GameIsoInstaller`).
- CLI completa (`scan`, `plan`, `install`, `library`, `verify`) y solo biblioteca estándar de Python.
- Catálogo de runtimes editable: [`data/redists.json`](game_iso_installer/data/redists.json).

## Capturas

Capturas **reales** de la aplicación, renderizadas en Linux bajo Xvfb (fuente y render de Tk de Linux; en Windows se verá algo distinto). Los datos son sintéticos: un `.iso` vacío de ejemplo, una carpeta falsa y un ejecutor falso, así que no se montó ni instaló nada. La barra de la pantalla 4 está fijada al 62 % para la captura. Se generan con [`tools/render_screenshots.py`](tools/render_screenshots.py).

| 1 · ISO | 2 · Verificar | 3 · Plan |
|---|---|---|
| ![](docs/screenshots/1-choose-iso.png) | ![](docs/screenshots/2-verify.png) | ![](docs/screenshots/3-plan.png) |

| 4 · Instalar | 5 · Listo |
|---|---|
| ![](docs/screenshots/4-install.png) | ![](docs/screenshots/5-done.png) |

### Maquetas vectoriales

> **Ilustración / maqueta, no una captura real.** Son dibujos SVG de cómo se pretende que se vea el asistente.

| 1 | 2 | 3 | 4 | 5 |
|---|---|---|---|---|
| ![](docs/mockups/1-choose-iso.svg) | ![](docs/mockups/2-verify.svg) | ![](docs/mockups/3-plan.svg) | ![](docs/mockups/4-install.svg) | ![](docs/mockups/5-done.svg) |

## Instalación y uso

Requiere Windows 10/11, Python 3.9+ con tkinter (incluido en el instalador oficial de Python). Sin dependencias externas.

```
git clone https://github.com/lordciber12/game-iso-installer
cd game-iso-installer
python -m game_iso_installer gui        # o, en Windows, sin argumentos: python -m game_iso_installer
```

Para crear un `.exe`, ver [build_exe.md](build_exe.md) (no se ha ejecutado aún).

### CLI

```
python -m game_iso_installer scan    D:\                      # carpeta/unidad o .iso
python -m game_iso_installer plan    "C:\Games\My Game.iso"   # muestra el plan, no cambia nada
python -m game_iso_installer install "C:\Games\My Game.iso" --simulate
python -m game_iso_installer install "C:\Games\My Game.iso" [--yes] [--no-redists] [--runtime ID] [--install-dir DIR]
python -m game_iso_installer library [list|remove NOMBRE|path]
python -m game_iso_installer verify  juego.iso <sha256-o-md5>
python -m game_iso_installer gui
```

Pruebas: `python -m unittest discover -s tests -t .` (también con `pytest`).

## Cómo funciona `redists.json` y cómo añadir entradas

[`game_iso_installer/data/redists.json`](game_iso_installer/data/redists.json) es el catálogo de runtimes. Cada entrada:

```json
{
  "id": "vc2015-2022-x64", "name": "Microsoft Visual C++ 2015-2022 Redistributable (x64)",
  "family": "vc", "arch": "x64",
  "url": "https://aka.ms/vs/17/release/vc_redist.x64.exe",
  "filename": "vc_redist.x64.exe",
  "sha256": null, "verify": "authenticode", "publisher": "Microsoft Corporation",
  "silent_args": ["/install", "/quiet", "/norestart"],
  "detect": { "type": "value", "key": "SOFTWARE\\Microsoft\\VisualStudio\\14.0\\VC\\Runtimes\\x64", "name": "Installed", "min": 1 },
  "default": true
}
```

- `detect`: `value` (valor de registro ≥ `min`), `uninstall` (nombre en Programas y características contiene todas las cadenas de `contains`) o `file` (existe alguna ruta de `paths`).
- `url`: `https://` y host de la lista permitida, o `null` si no hay URL oficial segura (se mostrará como “manual”).
- `sha256`: 64 hex si lo has **confirmado tú**; si es `null`, `verify` debe ser `authenticode` y el programa pedirá tu confirmación.
- `default: true` → se instala automáticamente si falta y el ISO no lo trae.
- El catálogo se valida al cargar (`validate_catalog`); una entrada inválida produce un error claro. Añade una prueba en `tests/test_redists.py` al proponer entradas nuevas.

## Alternativas

Hay otras herramientas buenas; esto es lo que cada una hace (tal como las entendemos; abre un issue si alguna descripción es inexacta) y dónde encaja la nuestra:

| Herramienta | Qué hace | Qué no hace |
|---|---|---|
| Explorador de archivos / `Mount-DiskImage` | Monta el ISO. | Solo monta: no detecta instalador ni runtimes. |
| WinCDEmu / DAEMON Tools | Unidades virtuales. | Solo unidades virtuales. |
| Jongle23/cd-game-launcher | Monta imágenes de CD antiguas en una letra fija y lanza el juego. | Sin runtimes/requisitos previos. |
| KaladinDMP/AG-WRI-GUI | Instala runtimes. | No maneja ISOs. |
| Jecobe/redinstaller | Redistribuibles para Linux/Proton. | Otro sistema (Linux/Proton). |

**Nuestro nicho:** el flujo completo en Windows para *tus* ISOs: montar → detectar instalador → completar runtimes verificados → elegir disco → instalar → acceso directo → desmontar, con un plan visible y modo de simulación.

## Hoja de ruta

- Verificar en Windows real (montaje, instaladores MSI/Inno/InstallShield, UAC).
- Fijar SHA-256 de más redistribuibles tras confirmarlos.
- Ruta de instalación elegible en la interfaz; barra de progreso por paso real.
- Empaquetado `.exe` firmado; localización de la interfaz (ES/EN).

## Privacidad

Sin telemetría, sin cuentas, sin analíticas. Solo hay red cuando **tú** aceptas descargar un redistribuible de Microsoft/OpenAL. La biblioteca vive en tu equipo.

## Contribuir

Ver [CONTRIBUTING.md](CONTRIBUTING.md), [SECURITY.md](SECURITY.md) y [CHANGELOG.md](CHANGELOG.md). No se aceptan ISOs, claves, cracks ni nada que evite DRM.

---

<a id="english"></a>
# 🇬🇧 English

<img src="assets/logo.svg" alt="logo" width="96" align="right">

**Game ISO Installer** is a free, open-source (MIT) Windows tool that installs **your own** games from an ISO, step by step, in a dark GUI:

1. mounts the image with `Mount-DiskImage`;
2. detects the installer (`autorun.inf`, `setup.exe`, MSI, Inno Setup…);
3. adds missing runtimes (VC++, DirectX, .NET) from verified official Microsoft downloads;
4. suggests the drive with the most free space;
5. runs the installer, creates the shortcut, remembers the game in your library and dismounts the ISO.

## What it does / does NOT do

| ✅ Does | ❌ Does NOT |
|---|---|
| Installs ISOs **you own** (images of your own discs or purchases). | Contain or distribute **ISOs, games, product keys, cracks or patches**. |
| Lists every system-changing step **before** it runs; `Simulate` changes nothing. | Bypass, remove or weaken **DRM** or copy protection, or modify game files. |
| Downloads only Microsoft/OpenAL redistributables over HTTPS from a fixed host allowlist. | Use **telemetry or accounts**, or touch the network at import time. |
| Verifies: pinned SHA-256 when known; otherwise Authenticode signature **and** your confirmation. | Run in the background or install itself. |

You are responsible for having the right to use the software you install. See [LEGAL.md](LEGAL.md).

## Features

- 5-step wizard: **ISO → Verify → Plan → Install → Done**.
- Optional SHA-256 / MD5 check of the ISO.
- Visible plan: detected installer, missing runtimes as badges, free-space bars per drive, shortcut options and a **Simulate** switch.
- Eased progress bar and live log.
- Library of installed games (local JSON in `%LOCALAPPDATA%\GameIsoInstaller`).
- Full CLI (`scan`, `plan`, `install`, `library`, `verify`); Python standard library only.
- Editable runtime catalog: [`data/redists.json`](game_iso_installer/data/redists.json).
- GUI built from custom `Canvas` widgets (rounded cards, step circles, gradient progress, disk bars, vector icons, hover and easing animations). Its logic lives in a display-free view-model with unit tests.

## Screenshots

**Real** screenshots of the application, rendered on Linux under Xvfb (so fonts and Tk rendering are Linux's; Windows will differ a little). Inputs are synthetic: an empty placeholder `.iso`, a fake game folder and a fake command runner, so nothing was mounted or installed. The progress bar on screen 4 is posed at 62% for the capture. Produced by [`tools/render_screenshots.py`](tools/render_screenshots.py).

| 1 · ISO | 2 · Verify | 3 · Plan |
|---|---|---|
| ![](docs/screenshots/1-choose-iso.png) | ![](docs/screenshots/2-verify.png) | ![](docs/screenshots/3-plan.png) |

| 4 · Install | 5 · Done |
|---|---|
| ![](docs/screenshots/4-install.png) | ![](docs/screenshots/5-done.png) |

### Vector mockups

> **Illustration / mockup, not a real screenshot.** These SVGs are drawings of the intended look; the real screenshots are above.

| 1 | 2 | 3 | 4 | 5 |
|---|---|---|---|---|
| ![](docs/mockups/1-choose-iso.svg) | ![](docs/mockups/2-verify.svg) | ![](docs/mockups/3-plan.svg) | ![](docs/mockups/4-install.svg) | ![](docs/mockups/5-done.svg) |

## Install and run

Needs Windows 10/11 and Python 3.9+ with tkinter (included in the official Python installer). No third-party dependencies.

```
git clone https://github.com/lordciber12/game-iso-installer
cd game-iso-installer
python -m game_iso_installer gui        # on Windows, running with no arguments also opens the GUI
```

To build an `.exe`, see [build_exe.md](build_exe.md) (not run yet).

### CLI

```
python -m game_iso_installer scan    D:\                      # folder/drive or .iso
python -m game_iso_installer plan    "C:\Games\My Game.iso"   # prints the plan, changes nothing
python -m game_iso_installer install "C:\Games\My Game.iso" --simulate
python -m game_iso_installer install "C:\Games\My Game.iso" [--yes] [--no-redists] [--runtime ID] [--install-dir DIR]
python -m game_iso_installer library [list|remove NAME|path]
python -m game_iso_installer verify  game.iso <sha256-or-md5>
python -m game_iso_installer gui
```

Tests: `python -m unittest discover -s tests -t .` (also collectable by `pytest`). GUI tests that need a window are skipped without a display; run them with `xvfb-run -a python -m unittest discover -s tests -t .`.

## How `redists.json` works and how to add entries

[`game_iso_installer/data/redists.json`](game_iso_installer/data/redists.json) is the runtime catalog. One entry (see the Spanish section for a complete example):

- `id`, `name`, `family` (`vc`, `directx`, `dotnet-fx`, `dotnet-desktop`), `arch` (`x86`, `x64`, `any`), `filename` (safe `*.exe` name), `publisher`, `silent_args`.
- `detect`: `value` (registry value ≥ `min`), `uninstall` (an Apps & features name containing every string in `contains`) or `file` (any path in `paths` exists).
- `url`: `https://` on an allowlisted host, or `null` when there is no confident official URL (shown as "manual").
- `sha256`: 64 hex chars only if **you confirmed it**; if `null`, `verify` must be `authenticode` and the app asks for your confirmation.
- `default: true`: installed automatically when missing and the ISO does not bundle it.
- The catalog is validated on load (`validate_catalog`) and bad entries fail loudly. Add a test in `tests/test_redists.py` when proposing entries.

## Alternatives

Other good tools exist. This is what each does, as we understand it (open an issue if a description is inaccurate), and where we fit:

| Tool | What it does | What it does not |
|---|---|---|
| File Explorer mount / `Mount-DiskImage` | Mounts the ISO. | Mount only: no installer or runtime handling. |
| WinCDEmu / DAEMON Tools | Virtual drives. | Virtual drives only. |
| Jongle23/cd-game-launcher | Mounts old CD images on a fixed drive letter and launches the game. | No prerequisites/runtimes. |
| KaladinDMP/AG-WRI-GUI | Installs runtimes. | No ISO handling. |
| Jecobe/redinstaller | Redistributables for Linux/Proton. | A different platform (Linux/Proton). |

**Our niche:** the whole Windows flow for *your own* ISOs — mount → detect installer → fill in verified runtimes → pick a drive → install → shortcut → dismount — with a visible plan and a simulation mode.

## Roadmap

- Verify on real Windows (mounting, MSI/Inno/InstallShield installers, UAC).
- Pin SHA-256 for more redistributables once confirmed.
- Choose the install folder in the GUI; per-step real progress.
- Signed `.exe` packaging; UI localisation (ES/EN).

## Privacy

No telemetry, no accounts, no analytics. The network is used only when **you** accept a Microsoft/OpenAL redistributable download. The library stays on your machine.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md), [SECURITY.md](SECURITY.md) and [CHANGELOG.md](CHANGELOG.md). No ISOs, keys, cracks or DRM circumvention, please.

---

© 2026 Anthony Atencio / ElementX Corporation — [MIT License](LICENSE).
