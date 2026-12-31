"""Choose the drive with the most free space."""
from __future__ import annotations

import os
import shutil
import string
from dataclasses import dataclass
from typing import Callable, Iterable, List, Optional


@dataclass(frozen=True)
class DriveInfo:
    letter: str
    free: int
    total: int


def list_fixed_drives() -> List[str]:
    """Letters of fixed local drives (Windows). Empty list elsewhere."""
    try:
        import ctypes
        get_type = ctypes.windll.kernel32.GetDriveTypeW  # type: ignore[attr-defined]
    except (AttributeError, ImportError, OSError):
        return []
    return [c for c in string.ascii_uppercase if get_type("%s:\\" % c) == 3]  # DRIVE_FIXED


def rank_drives(drives: Optional[Iterable[str]] = None,
                disk_usage: Callable = shutil.disk_usage,
                exclude: Iterable[str] = ()) -> List[DriveInfo]:
    """Drives sorted by free space (largest first). Unreadable drives are skipped."""
    if drives is None:
        drives = list_fixed_drives()
    excl = {e.rstrip(":\\/").upper() for e in exclude}
    out = []
    for d in drives:
        letter = d.rstrip(":\\/").upper()
        if len(letter) != 1 or letter in excl:
            continue
        try:
            u = disk_usage("%s:\\" % letter)
        except OSError:
            continue
        out.append(DriveInfo(letter, int(u[2]), int(u[0])))
    return sorted(out, key=lambda x: (-x.free, x.letter))


def choose_install_drive(drives=None, disk_usage: Callable = shutil.disk_usage,
                         exclude: Iterable[str] = (), min_free: int = 0) -> Optional[DriveInfo]:
    for info in rank_drives(drives, disk_usage, exclude):
        if info.free >= min_free:
            return info
    return None


def safe_dirname(name: str) -> str:
    cleaned = "".join("_" if (c in '<>:"/\\|?*' or ord(c) < 32) else c for c in name).strip(" .")
    return cleaned or "Game"


def default_install_dir(drive: DriveInfo, name: str) -> str:
    return "%s:\\Games\\%s" % (drive.letter, safe_dirname(name))
