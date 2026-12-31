# Security policy

## Reporting
Please report vulnerabilities **privately** (GitHub "Report a vulnerability" on the repository's Security tab, or contact the maintainer, Anthony Atencio / ElementX Corporation) rather than in a public issue. Include steps to reproduce. We aim to acknowledge reports within a few days; this is a volunteer project with no SLA.

## Scope and design notes
- The tool runs installers you choose and downloads Microsoft/OpenAL redistributables over HTTPS from an explicit host allowlist (see `LEGAL.md`). Downloads are checked by pinned SHA-256 when known, otherwise by an Authenticode check plus your confirmation.
- PowerShell arguments are quoted (`ps_quote`); every system-changing step is listed before it runs; `--simulate` and the GUI's Simulate switch use a read-only runner.
- No telemetry, no accounts, no background processes.

## Out of scope
Vulnerabilities in the games or installers you run, or in Microsoft's redistributables.

## Not yet verified
The project has not been tested on real Windows with real ISOs/installers. Treat 0.1.x as pre-release.
