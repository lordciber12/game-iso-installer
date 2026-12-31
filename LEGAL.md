# Legal notice / Aviso legal

Copyright © 2026 Anthony Atencio / ElementX Corporation. Released under the MIT License (see `LICENSE`).

## What this tool is for

Installing game ISOs that **you own** (for example images you made from your own discs or purchases).

## What it will never do

- It contains and distributes **no ISOs, game files, product keys, cracks or patches**.
- It does **not** bypass, remove or weaken DRM or copy protection, and does not modify game files.
- It has **no telemetry and no accounts**; it makes no network connection at import time.
- The only downloads are Microsoft/OpenAL redistributables, over HTTPS from an explicit host allowlist
  (`download.microsoft.com`, `aka.ms`, `go.microsoft.com`, `dotnet.microsoft.com`,
  `download.visualstudio.microsoft.com`, `openal.org`). Files are verified by a pinned SHA-256 when one is
  known; otherwise by an Authenticode signature check **and** your explicit confirmation.
  `data/redists.json` pins no SHA-256 values it could not confirm (they are `null`).
- Every system-changing step is listed before it runs; `--simulate` runs none of them.

## Your responsibility

You are responsible for having the right to use the software you install. Redistributable packages remain
subject to their publishers' licence terms (e.g. Microsoft's).

## No warranty

Provided "as is", without warranty of any kind (see `LICENSE`).
