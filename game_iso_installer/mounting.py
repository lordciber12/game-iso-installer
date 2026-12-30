"""Mount / dismount ISO images with the native Mount-DiskImage cmdlet."""
from __future__ import annotations

import os
import re

from .runner import CommandRunner, CommandError, ps_quote


class MountError(Exception):
    pass


def _check_iso(path) -> str:
    p = os.fspath(path)
    if not p.lower().endswith(".iso"):
        raise MountError("not an .iso file: %s" % p)
    return p


def mount_iso(runner: CommandRunner, iso_path) -> str:
    """Mount the ISO and return its drive letter (upper-case, e.g. ``"E"``)."""
    p = _check_iso(iso_path)
    script = (
        "$ErrorActionPreference = 'Stop'; "
        "$img = Mount-DiskImage -ImagePath %s -PassThru; "
        "($img | Get-Volume).DriveLetter" % ps_quote(p)
    )
    try:
        res = runner.run_powershell(script, changes_system=True)
    except CommandError as exc:
        raise MountError(str(exc))
    if not res.ok:
        raise MountError("Mount-DiskImage failed: %s" % (res.stderr.strip() or res.stdout.strip()))
    for line in res.stdout.splitlines():
        line = line.strip()
        if re.fullmatch(r"[A-Za-z]", line):
            return line.upper()
    raise MountError("could not determine the drive letter of the mounted image")


def dismount_iso(runner: CommandRunner, iso_path) -> None:
    p = _check_iso(iso_path)
    script = "$ErrorActionPreference = 'Stop'; Dismount-DiskImage -ImagePath %s | Out-Null" % ps_quote(p)
    try:
        res = runner.run_powershell(script, changes_system=True)
    except CommandError as exc:
        raise MountError(str(exc))
    if not res.ok:
        raise MountError("Dismount-DiskImage failed: %s" % (res.stderr.strip() or res.stdout.strip()))
