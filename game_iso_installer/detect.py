"""Installer detection on a (mounted) directory tree. Read-only."""
from __future__ import annotations

import os
import re
from dataclasses import dataclass
from typing import List, Optional

SKIP_DIRS = {
    "_commonredist", "commonredist", "redist", "redistributables", "directx", "vcredist",
    "support", "dotnet", "dotnetfx", "__macosx", "$recycle.bin", "system volume information",
}
_EXCLUDE_NAME = re.compile(
    r"^(unins\d*|uninstall.*|dxsetup|dxwebsetup|vc_?redist.*|vcredist.*|dotnetfx.*|ndp\d.*|"
    r"oalinst|crashreport.*|dxupdate.*)\.(exe|msi)$", re.I)
_INSTALLSHIELD_MARKERS = ("data1.cab", "data1.hdr", "setup.ini", "setup.inx", "isetup.dll", "_inst32i.ex_", "issetup.dll")
_INNO_RE = re.compile(r"^setup-\d+[a-z]?\.bin$", re.I)


@dataclass(frozen=True)
class Candidate:
    path: str
    relative: str
    score: int
    kind: str  # autorun|setup|install|setup-dir|msi|installshield|inno|gog
    reason: str


def _listdir(path: str):
    try:
        return sorted(os.listdir(path), key=str.lower)
    except OSError:
        return []


def _find_ci(directory: str, name: str) -> Optional[str]:
    for n in _listdir(directory):
        if n.lower() == name.lower():
            return os.path.join(directory, n)
    return None


def _parse_autorun(root: str) -> Optional[str]:
    ar = _find_ci(root, "autorun.inf")
    if not ar or not os.path.isfile(ar):
        return None
    try:
        with open(ar, "r", encoding="utf-8", errors="replace") as f:
            lines = f.read().splitlines()
    except OSError:
        return None
    for line in lines:
        m = re.match(r"\s*(open|shellexecute)\s*=\s*(.+?)\s*$", line, re.I)
        if not m:
            continue
        val = m.group(2).strip()
        if val.startswith('"'):
            end = val.find('"', 1)
            target = val[1:end] if end > 0 else val[1:]
        else:
            mm = re.match(r"(.+?\.(?:exe|msi|bat|cmd))(\s|$)", val, re.I)
            target = mm.group(1) if mm else val.split(" ")[0]
        return target.replace("\\", "/").lstrip("/")
    return None


def _inside(root: str, path: str) -> bool:
    r = os.path.realpath(root)
    p = os.path.realpath(path)
    return p == r or p.startswith(r.rstrip(os.sep) + os.sep)


def _resolve_ci(root: str, rel: str) -> Optional[str]:
    cur = root
    for part in [p for p in rel.split("/") if p not in ("", ".")]:
        if part == "..":
            return None
        nxt = _find_ci(cur, part)
        if nxt is None:
            return None
        cur = nxt
    return cur if os.path.isfile(cur) and _inside(root, cur) else None


def _layout_kind(directory: str) -> Optional[str]:
    names = [n.lower() for n in _listdir(directory)]
    if any(m in names for m in _INSTALLSHIELD_MARKERS) or "installshield installation information" in names:
        return "installshield"
    if any(_INNO_RE.match(n) for n in names):
        return "inno"
    if any(n.startswith("goggame-") and n.endswith(".info") for n in names):
        return "gog"
    return None


def detect_installers(root, max_depth: int = 3) -> List[Candidate]:
    """Return installer candidates under *root*, best first."""
    root = os.fspath(root)
    best = {}  # path -> Candidate

    def add(path, score, kind, reason):
        rel = os.path.relpath(path, root).replace(os.sep, "/")
        old = best.get(path)
        if old is None or score > old.score:
            best[path] = Candidate(path, rel, score, kind, reason)

    target = _parse_autorun(root)
    if target:
        p = _resolve_ci(root, target)
        if p and not _EXCLUDE_NAME.match(os.path.basename(p)):
            add(p, 100, "autorun", "autorun.inf open= entry")

    for dirpath, dirnames, filenames in os.walk(root):
        depth = 0 if dirpath == root else os.path.relpath(dirpath, root).count(os.sep) + 1
        dirnames[:] = sorted(d for d in dirnames if d.lower() not in SKIP_DIRS) if depth < max_depth else []
        in_setup_dir = os.path.basename(dirpath).lower() == "setup" and depth >= 1
        layout = _layout_kind(dirpath)
        penalty = 5 * depth
        for fn in sorted(filenames, key=str.lower):
            low = fn.lower()
            full = os.path.join(dirpath, fn)
            if _EXCLUDE_NAME.match(fn):
                continue
            if low.endswith(".msi"):
                add(full, 60 - penalty, "msi", "Windows Installer package")
            elif low.endswith(".exe"):
                if low == "setup.exe":
                    score, kind, why = 90, "setup", "setup.exe"
                    if layout in ("installshield", "inno", "gog"):
                        score, kind, why = 95, layout, "setup.exe with %s layout" % layout
                elif low == "install.exe":
                    score, kind, why = 80, "install", "install.exe"
                elif re.match(r"^setup_.+\.exe$", low) and (layout == "gog" or depth == 0):
                    score, kind, why = 85, "gog", "GOG-style setup_*.exe"
                elif in_setup_dir:
                    score, kind, why = 70, "setup-dir", "executable inside Setup/ folder"
                else:
                    continue
                add(full, score - penalty, kind, why)

    return sorted(best.values(), key=lambda c: (-c.score, c.relative.lower()))
