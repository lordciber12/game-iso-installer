"""Create .lnk shortcuts through WScript.Shell (via PowerShell)."""
from __future__ import annotations

import os
import re
from typing import Optional

from .disks import safe_dirname
from .runner import CommandRunner, CommandError, ps_quote

_BAD_EXE = re.compile(r"^(unins\d*|uninstall.*|crashreport.*|dxsetup|vc_?redist.*|vcredist.*|dotnetfx.*)\.exe$", re.I)


class ShortcutError(Exception):
    pass


def find_game_exe(install_dir, listdir=os.listdir, getsize=os.path.getsize) -> Optional[str]:
    """Heuristic: the largest non-uninstaller .exe at the top level (or one level down)."""
    install_dir = os.fspath(install_dir)
    best = (-1, None)
    try:
        top = listdir(install_dir)
    except OSError:
        return None
    dirs = [install_dir] + [os.path.join(install_dir, d) for d in top
                            if os.path.isdir(os.path.join(install_dir, d))]
    for d in dirs:
        try:
            names = listdir(d)
        except OSError:
            continue
        for n in names:
            if n.lower().endswith(".exe") and not _BAD_EXE.match(n):
                p = os.path.join(d, n)
                try:
                    size = getsize(p)
                except OSError:
                    continue
                if size > best[0] or (size == best[0] and best[1] and p < best[1]):
                    best = (size, p)
    return best[1]


def build_shortcut_script(target: str, name: str, lnk_path: Optional[str] = None,
                          working_dir: Optional[str] = None, arguments: str = "") -> str:
    if "\x00" in target + name:
        raise ShortcutError("invalid characters")
    if lnk_path:
        lnk = ps_quote(lnk_path)
    else:
        lnk = "(Join-Path ([Environment]::GetFolderPath('Desktop')) %s)" % ps_quote(safe_dirname(name) + ".lnk")
    wd = working_dir if working_dir is not None else os.path.dirname(target)
    return (
        "$ErrorActionPreference = 'Stop'; "
        "$s = (New-Object -ComObject WScript.Shell).CreateShortcut(%s); "
        "$s.TargetPath = %s; $s.Arguments = %s; $s.WorkingDirectory = %s; "
        "$s.IconLocation = %s; $s.Save()" % (lnk, ps_quote(target), ps_quote(arguments), ps_quote(wd), ps_quote(target + ",0"))
    )


def create_shortcut(runner: CommandRunner, target: str, name: str, lnk_path: Optional[str] = None,
                    working_dir: Optional[str] = None, arguments: str = "") -> None:
    script = build_shortcut_script(target, name, lnk_path, working_dir, arguments)
    try:
        res = runner.run_powershell(script, changes_system=True)
    except CommandError as exc:
        raise ShortcutError(str(exc))
    if not res.ok:
        raise ShortcutError("shortcut creation failed: %s" % (res.stderr.strip() or res.stdout.strip()))
