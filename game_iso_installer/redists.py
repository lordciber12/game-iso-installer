"""Redistributables: bundled-in-ISO discovery, catalog (data/redists.json), missing detection."""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from typing import Dict, Iterable, List, Optional, Sequence

from .downloader import ALLOWED_HOSTS, is_allowed_url

REDIST_DIRS = {"_commonredist", "commonredist", "redist", "redistributables", "directx",
               "vcredist", "support", "dotnet", "dotnetfx"}
VC_SILENT = ("/install", "/quiet", "/norestart")
DOTNET_FX_SILENT = ("/q", "/norestart")
DIRECTX_EXTRACT_ARGS = ("/Q",)      # plus /T:<tmp>
DXSETUP_SILENT = ("/silent",)
OPENAL_SILENT = ("/silent",)
ACCEPTED_EXIT_CODES = (0, 1638, 1641, 3010)  # ok / already newer / reboot started / reboot required
DEFAULT_CATALOG = os.path.join(os.path.dirname(__file__), "data", "redists.json")
_HEX64 = re.compile(r"^[0-9a-fA-F]{64}$")
_FAMILIES = ("vc", "directx", "dotnet-fx", "dotnet-desktop")
_ARCHES = ("x86", "x64", "any")


class CatalogError(Exception):
    pass


# ---------------------------------------------------------------- bundled in ISO
@dataclass(frozen=True)
class BundledRedist:
    path: str
    relative: str
    kind: str   # vc | directx-package | dxsetup | dotnet-fx | openal
    arch: str   # x86 | x64 | any
    args: tuple


def _classify(name: str):
    n = name.lower()
    arch = "x64" if re.search(r"x64|amd64", n) else "x86"
    if re.match(r"(vc_?redist|vcredist)", n):
        return "vc", arch, VC_SILENT
    if n == "dxsetup.exe":
        return "dxsetup", "any", DXSETUP_SILENT
    if re.match(r"directx.*\.exe$", n):
        return "directx-package", "any", DIRECTX_EXTRACT_ARGS
    if re.match(r"(dotnetfx|ndp\d)", n):
        return "dotnet-fx", "any", DOTNET_FX_SILENT
    if n == "oalinst.exe":
        return "openal", "any", OPENAL_SILENT
    return None


def find_bundled_redists(root, max_depth: int = 4) -> List[BundledRedist]:
    """Find the ISO's own redistributable installers inside redist-like folders."""
    root = os.fspath(root)
    found = []
    for dirpath, dirnames, filenames in os.walk(root):
        rel_dir = os.path.relpath(dirpath, root)
        depth = 0 if rel_dir == "." else rel_dir.count(os.sep) + 1
        if depth >= max_depth:
            dirnames[:] = []
        dirnames.sort(key=str.lower)
        parts = [] if rel_dir == "." else [p.lower() for p in rel_dir.split(os.sep)]
        if not any(p in REDIST_DIRS for p in parts):
            continue
        for fn in sorted(filenames, key=str.lower):
            if not fn.lower().endswith(".exe"):
                continue
            c = _classify(fn)
            if c:
                full = os.path.join(dirpath, fn)
                found.append(BundledRedist(full, os.path.relpath(full, root).replace(os.sep, "/"), c[0], c[1], tuple(c[2])))
    return found


# ---------------------------------------------------------------- registry access
class RegistryReader:
    """Interface (HKLM only, both registry views)."""

    def read_value(self, key: str, name: str):
        return None

    def uninstall_display_names(self) -> List[str]:
        return []

    def file_exists(self, path: str) -> bool:
        return False


class WindowsRegistryReader(RegistryReader):
    def __init__(self):
        try:
            import winreg  # noqa: F401
            self._ok = True
        except ImportError:
            self._ok = False

    def _views(self):
        import winreg
        return (winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY)

    def read_value(self, key, name):
        if not self._ok:
            return None
        import winreg
        for view in self._views():
            try:
                with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, key, 0, winreg.KEY_READ | view) as k:
                    return winreg.QueryValueEx(k, name)[0]
            except OSError:
                continue
        return None

    def uninstall_display_names(self):
        if not self._ok:
            return []
        import winreg
        base = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"
        names = []
        for view in self._views():
            try:
                with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, base, 0, winreg.KEY_READ | view) as k:
                    for i in range(winreg.QueryInfoKey(k)[0]):
                        try:
                            with winreg.OpenKey(k, winreg.EnumKey(k, i)) as sub:
                                names.append(str(winreg.QueryValueEx(sub, "DisplayName")[0]))
                        except OSError:
                            continue
            except OSError:
                continue
        return names

    def file_exists(self, path):
        return os.path.isfile(os.path.expandvars(path))


class StaticRegistryReader(RegistryReader):
    """In-memory reader for tests / dry runs. values: {(key, name): value}."""

    def __init__(self, values: Optional[Dict] = None, display_names: Iterable[str] = (), files: Iterable[str] = ()):
        self.values = {(k.lower(), n.lower()): v for (k, n), v in (values or {}).items()}
        self.display_names = list(display_names)
        self.files = {f.lower() for f in files}

    def read_value(self, key, name):
        return self.values.get((key.lower(), name.lower()))

    def uninstall_display_names(self):
        return list(self.display_names)

    def file_exists(self, path):
        return path.lower() in self.files


# ---------------------------------------------------------------- catalog
@dataclass(frozen=True)
class RedistEntry:
    id: str
    name: str
    family: str
    arch: str
    url: Optional[str]
    filename: str
    sha256: Optional[str]
    verify: str
    publisher: str
    silent_args: tuple
    detect: dict
    default: bool = False


def validate_catalog(data) -> List[str]:
    """Return a list of problems (empty if the catalog is valid)."""
    errs: List[str] = []
    if not isinstance(data, dict) or not isinstance(data.get("redists"), list):
        return ["top level must be an object with a 'redists' list"]
    seen = set()
    for i, e in enumerate(data["redists"]):
        tag = "entry %d" % i
        if not isinstance(e, dict):
            errs.append("%s: not an object" % tag)
            continue
        tag = "%s (%s)" % (tag, e.get("id"))
        for k in ("id", "name", "family", "arch", "filename", "verify", "publisher"):
            if not isinstance(e.get(k), str) or not e.get(k):
                errs.append("%s: missing/invalid '%s'" % (tag, k))
        if e.get("id") in seen:
            errs.append("%s: duplicate id" % tag)
        seen.add(e.get("id"))
        if e.get("family") not in _FAMILIES:
            errs.append("%s: bad family" % tag)
        if e.get("arch") not in _ARCHES:
            errs.append("%s: bad arch" % tag)
        url = e.get("url")
        if url is not None and not (isinstance(url, str) and url.startswith("https://") and is_allowed_url(url)):
            errs.append("%s: url must be null or https on an allowlisted host (%s)" % (tag, ", ".join(ALLOWED_HOSTS)))
        sha = e.get("sha256")
        if sha is not None and not (isinstance(sha, str) and _HEX64.match(sha)):
            errs.append("%s: sha256 must be 64 hex chars or null" % tag)
        if e.get("verify") not in ("sha256", "authenticode"):
            errs.append("%s: verify must be 'sha256' or 'authenticode'" % tag)
        if e.get("verify") == "sha256" and not sha:
            errs.append("%s: verify=sha256 requires a pinned sha256" % tag)
        if sha is None and e.get("verify") != "authenticode":
            errs.append("%s: unpinned entries must use authenticode" % tag)
        if not isinstance(e.get("silent_args"), list) or not all(isinstance(a, str) for a in e.get("silent_args", [])):
            errs.append("%s: silent_args must be a list of strings" % tag)
        d = e.get("detect")
        if not isinstance(d, dict) or d.get("type") not in ("value", "uninstall", "file"):
            errs.append("%s: bad detect" % tag)
        elif d["type"] == "value" and not (isinstance(d.get("key"), str) and isinstance(d.get("name"), str)):
            errs.append("%s: detect value needs key and name" % tag)
        elif d["type"] == "uninstall" and not (isinstance(d.get("contains"), list) and d["contains"]):
            errs.append("%s: detect uninstall needs contains" % tag)
        elif d["type"] == "file" and not (isinstance(d.get("paths"), list) and d["paths"]):
            errs.append("%s: detect file needs paths" % tag)
        if not re.match(r"^[A-Za-z0-9][A-Za-z0-9._-]*\.exe$", str(e.get("filename", ""))):
            errs.append("%s: unsafe filename" % tag)
    return errs


def load_catalog(path: Optional[str] = None) -> List[RedistEntry]:
    path = path or DEFAULT_CATALOG
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError) as exc:
        raise CatalogError("cannot read catalog: %s" % exc)
    errs = validate_catalog(data)
    if errs:
        raise CatalogError("invalid catalog: " + "; ".join(errs[:5]))
    return [RedistEntry(
        id=e["id"], name=e["name"], family=e["family"], arch=e["arch"], url=e.get("url"),
        filename=e["filename"], sha256=(e["sha256"].lower() if e.get("sha256") else None),
        verify=e["verify"], publisher=e["publisher"], silent_args=tuple(e["silent_args"]),
        detect=e["detect"], default=bool(e.get("default", False))) for e in data["redists"]]


# ---------------------------------------------------------------- detection
def is_installed(entry: RedistEntry, reader: RegistryReader) -> bool:
    d = entry.detect
    if d["type"] == "value":
        v = reader.read_value(d["key"], d["name"])
        if v is None:
            return False
        try:
            return int(v) >= int(d.get("min", 1))
        except (TypeError, ValueError):
            return False
    if d["type"] == "uninstall":
        needles = [c.lower() for c in d["contains"]]
        return any(all(n in name.lower() for n in needles) for name in reader.uninstall_display_names())
    return any(reader.file_exists(p) for p in d["paths"])


def missing_entries(entries: Sequence[RedistEntry], reader: RegistryReader) -> List[RedistEntry]:
    return [e for e in entries if not is_installed(e, reader)]
