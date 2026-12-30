"""Build and execute an install plan. Every system-changing step is listed explicitly."""
from __future__ import annotations

import os
import re
import shutil
import tempfile
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Sequence

from . import redists as rd
from .detect import Candidate, detect_installers
from .disks import DriveInfo, choose_install_drive, default_install_dir
from .downloader import DownloadError, download_redist
from .library import Library
from .mounting import MountError, dismount_iso, mount_iso
from .runner import CommandError, CommandRunner
from .shortcuts import ShortcutError, create_shortcut, find_game_exe


@dataclass
class Step:
    kind: str
    description: str
    changes_system: bool
    params: dict = field(default_factory=dict)


@dataclass
class Plan:
    name: str
    source: str
    root: Optional[str]            # None = ISO not mounted yet (abstract plan)
    install_dir: Optional[str]
    drive: Optional[DriveInfo]
    steps: List[Step] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    iso_path: Optional[str] = None

    @property
    def abstract(self) -> bool:
        return self.root is None

    def changing_steps(self) -> List[Step]:
        return [s for s in self.steps if s.changes_system]

    def render(self) -> str:
        lines = ["Plan for '%s'%s" % (self.name, "  [ISO not mounted yet: details resolved at run time]" if self.abstract else ""),
                 "Source: %s" % self.source]
        if self.install_dir:
            extra = " (drive %s: %.1f GB free)" % (self.drive.letter, self.drive.free / 1024 ** 3) if self.drive else ""
            lines.append("Suggested install directory: %s%s" % (self.install_dir, extra))
        for i, s in enumerate(self.steps, 1):
            lines.append("%2d. [%s] %s" % (i, "CHANGES SYSTEM" if s.changes_system else "read-only", s.description))
        for w in self.warnings:
            lines.append("WARNING: %s" % w)
        n = len(self.changing_steps())
        lines.append("%d step(s) change the system." % n)
        return "\n".join(lines)


def is_iso(path: str) -> bool:
    return os.fspath(path).lower().endswith(".iso")


def installer_argv(cand: Candidate, install_dir: Optional[str]) -> List[str]:
    if cand.kind == "msi":
        return ["msiexec", "/i", cand.path] + (["INSTALLDIR=" + install_dir] if install_dir else [])
    if cand.kind == "inno" and install_dir:
        return [cand.path, "/DIR=" + install_dir]
    return [cand.path]


def _covered(entry: rd.RedistEntry, bundled: Sequence[rd.BundledRedist]) -> bool:
    for b in bundled:
        if entry.family == "vc" and b.kind == "vc" and b.arch == entry.arch:
            return True
        if entry.family == "directx" and b.kind in ("dxsetup", "directx-package"):
            return True
        if entry.family == "dotnet-fx" and b.kind == "dotnet-fx":
            return True
    return False


def _dx_steps(path_params: dict, tmp: str, label: str) -> List[Step]:
    p = dict(path_params, tmp=tmp)
    return [
        Step("dx_extract", "Extract %s silently to %s (/Q /T:)" % (label, tmp), True, p),
        Step("dx_setup", "Run DXSETUP.exe /silent from %s" % tmp, True, {"tmp": tmp}),
    ]


def build_plan(source: str, *, root: Optional[str] = None, name: Optional[str] = None,
               registry: Optional[rd.RegistryReader] = None, catalog: Optional[Sequence[rd.RedistEntry]] = None,
               drives=None, disk_usage: Callable = shutil.disk_usage, install_dir: Optional[str] = None,
               include_redists: bool = True, extra_runtimes: Sequence[str] = (),
               mounted_letter: Optional[str] = None, tmp_dir: Optional[str] = None) -> Plan:
    """Pure planning: reads files/registry/disk sizes, never changes anything."""
    source = os.fspath(source)
    iso = is_iso(source)
    if not iso:
        root = source
    name = name or os.path.splitext(re.split(r"[\\/]", source.rstrip("\\/"))[-1])[0] or "Game"
    registry = registry or rd.StaticRegistryReader()
    catalog = list(catalog) if catalog is not None else rd.load_catalog()
    tmp_dir = tmp_dir or os.path.join(tempfile.gettempdir(), "game-iso-installer")

    exclude = [mounted_letter] if mounted_letter else []
    drive = choose_install_drive(drives, disk_usage, exclude=exclude)
    if install_dir is None and drive is not None:
        install_dir = default_install_dir(drive, name)
    plan = Plan(name, source, root, install_dir, drive, iso_path=source if iso else None)
    if drive is None and install_dir is None:
        plan.warnings.append("no usable drive found; choose the install folder inside the installer")
    steps = plan.steps

    if plan.abstract:
        steps.append(Step("mount", "Mount %s with Mount-DiskImage" % source, True, {"iso": source}))
        steps.append(Step("detect_installer", "Detect the installer on the mounted volume (autorun.inf, setup.exe, ...)", False))

    bundled: List[rd.BundledRedist] = []
    cand: Optional[Candidate] = None
    if not plan.abstract:
        cands = detect_installers(root)
        cand = cands[0] if cands else None
        if cand is None:
            plan.warnings.append("no installer found in %s" % root)
        if include_redists:
            bundled = rd.find_bundled_redists(root)

    if include_redists:
        if plan.abstract:
            steps.append(Step("detect_redists", "Look for the ISO's own redistributables (_CommonRedist, Redist, DirectX, vcredist, Support)", False))
        dxtmp = os.path.join(tmp_dir, "directx")
        for b in bundled:
            if b.kind == "directx-package":
                steps += _dx_steps({"path": b.path}, dxtmp, "bundled " + b.relative)
            elif b.kind == "dxsetup":
                steps.append(Step("run_redist", "Run bundled %s %s" % (b.relative, " ".join(b.args)), True,
                                  {"path": b.path, "args": list(b.args)}))
            else:
                steps.append(Step("run_redist", "Run bundled %s %s" % (b.relative, " ".join(b.args)), True,
                                  {"path": b.path, "args": list(b.args)}))
        wanted_ids = set(extra_runtimes)
        unknown = wanted_ids - {e.id for e in catalog}
        for u in sorted(unknown):
            plan.warnings.append("unknown runtime id: %s" % u)
        for e in rd.missing_entries(catalog, registry):
            if e.id not in wanted_ids and not (e.default and not _covered(e, bundled)):
                continue
            if not e.url:
                plan.warnings.append("%s is missing but has no official download URL; install it manually" % e.name)
                continue
            how = "SHA-256 pinned" if e.sha256 else "Authenticode check + your confirmation"
            note = " (skipped if the ISO bundles it)" if plan.abstract and e.default else ""
            steps.append(Step("download", "Download %s from %s [%s]%s" % (e.name, e.url, how, note), True, {"entry": e}))
            if e.family == "directx":
                steps += _dx_steps({"entry_id": e.id}, dxtmp, e.name)
            else:
                steps.append(Step("run_redist", "Install %s silently (%s)" % (e.name, " ".join(e.silent_args)), True,
                                  {"entry_id": e.id, "args": list(e.silent_args)}))

    if cand is not None:
        argv = installer_argv(cand, install_dir)
        steps.append(Step("run_installer", "Run installer %s (%s) - interactive" % (cand.relative, cand.reason), True,
                          {"argv": argv, "cwd": os.path.dirname(cand.path)}))
    elif plan.abstract:
        steps.append(Step("run_installer", "Run the detected installer - interactive", True, {}))
    if cand is not None or plan.abstract:
        steps.append(Step("create_shortcut", "Create a Desktop shortcut for the installed game (WScript.Shell)", True,
                          {"install_dir": install_dir, "name": name}))
        steps.append(Step("library_add", "Remember '%s' in the library file" % name, True,
                          {"name": name, "iso_path": plan.iso_path or "", "install_dir": install_dir or ""}))
    if plan.iso_path and (plan.abstract or mounted_letter):
        steps.append(Step("dismount", "Dismount %s with Dismount-DiskImage" % plan.iso_path, True, {"iso": plan.iso_path}))
    return plan


@dataclass
class StepResult:
    step: Step
    status: str   # ok | failed | skipped
    message: str = ""


def execute_plan(plan: Plan, runner: CommandRunner, *, fetcher=None, confirm: Optional[Callable] = None,
                 library: Optional[Library] = None, out: Callable[[str], None] = print) -> List[StepResult]:
    """Run a concrete plan. Never call this in simulate mode."""
    if plan.abstract:
        raise ValueError("cannot execute an abstract plan; mount the ISO first")
    results: List[StepResult] = []
    paths: Dict[str, str] = {}
    failed_ids = set()
    installer_ok = True
    workdir = tempfile.mkdtemp(prefix="giinstaller-")

    def done(step, status, msg=""):
        results.append(StepResult(step, status, msg))
        out("  [%s] %s%s" % (status, step.description, (" - " + msg) if msg else ""))

    def run_exe(step, path, args, cwd=None):
        try:
            res = runner.run_process([path] + list(args), changes_system=True, cwd=cwd)
        except CommandError as exc:
            done(step, "failed", str(exc))
            return False
        if res.returncode in rd.ACCEPTED_EXIT_CODES:
            done(step, "ok", "" if res.returncode == 0 else "exit code %d" % res.returncode)
            return True
        done(step, "failed", "exit code %d" % res.returncode)
        return False

    try:
        for step in plan.steps:
            p = step.params
            k = step.kind
            if k in ("detect_redists", "detect_installer"):
                continue
            if k == "download":
                e = p["entry"]
                try:
                    paths[e.id] = download_redist(e, workdir, fetcher=fetcher, runner=runner, confirm=confirm)
                    done(step, "ok")
                except (DownloadError, CommandError) as exc:
                    failed_ids.add(e.id)
                    done(step, "failed", str(exc))
            elif k in ("run_redist", "dx_extract"):
                path = p.get("path") or paths.get(p.get("entry_id", ""))
                if not path:
                    failed_ids.add("dx")
                    done(step, "skipped", "download unavailable")
                    continue
                if k == "run_redist":
                    run_exe(step, path, p["args"], os.path.dirname(path))
                else:
                    os.makedirs(p["tmp"], exist_ok=True)
                    if not run_exe(step, path, list(rd.DIRECTX_EXTRACT_ARGS) + ["/T:" + p["tmp"]]):
                        failed_ids.add("dx")
            elif k == "dx_setup":
                if "dx" in failed_ids:
                    done(step, "skipped", "extraction failed")
                    continue
                run_exe(step, os.path.join(p["tmp"], "DXSETUP.exe"), rd.DXSETUP_SILENT, p["tmp"])
            elif k == "run_installer":
                argv = p["argv"]
                installer_ok = run_exe(step, argv[0], argv[1:], p.get("cwd"))
            elif k == "create_shortcut":
                if not installer_ok:
                    done(step, "skipped", "installer did not finish successfully")
                    continue
                exe = find_game_exe(p["install_dir"]) if p.get("install_dir") else None
                if not exe:
                    done(step, "skipped", "game executable not found (installed elsewhere?)")
                    continue
                try:
                    create_shortcut(runner, exe, p["name"])
                    done(step, "ok", exe)
                except ShortcutError as exc:
                    done(step, "failed", str(exc))
            elif k == "library_add":
                if not installer_ok or library is None:
                    done(step, "skipped")
                    continue
                library.load()
                library.add(p["name"], p["iso_path"], p["install_dir"])
                library.save()
                done(step, "ok")
            elif k == "dismount":
                try:
                    dismount_iso(runner, p["iso"])
                    done(step, "ok")
                except MountError as exc:
                    done(step, "failed", str(exc))
    finally:
        shutil.rmtree(workdir, ignore_errors=True)
        # make sure an ISO we mounted is released even if something above raised
        if plan.iso_path and not any(r.step.kind == "dismount" for r in results):
            try:
                dismount_iso(runner, plan.iso_path)
            except MountError:
                pass
    return results


def run_install(source: str, runner: CommandRunner, *, simulate: bool = False,
                confirm_plan: Optional[Callable[[Plan], bool]] = None, confirm_download=None,
                fetcher=None, library: Optional[Library] = None, out: Callable[[str], None] = print,
                **plan_kwargs):
    """High level install. With simulate=True the runner is never asked to do anything."""
    if simulate:
        plan = build_plan(source, **plan_kwargs)
        out(plan.render())
        out("Simulation only: nothing was mounted, downloaded, run or written.")
        return plan, []
    letter = None
    if is_iso(source):
        letter = mount_iso(runner, source)
        out("Mounted %s as %s:" % (source, letter))
        plan_kwargs = dict(plan_kwargs, root="%s:\\" % letter, mounted_letter=letter)
    try:
        plan = build_plan(source, **plan_kwargs)
        out(plan.render())
        if confirm_plan is not None and not confirm_plan(plan):
            out("Cancelled.")
            if letter:
                dismount_iso(runner, source)
            return plan, []
    except BaseException:
        if letter:
            try:
                dismount_iso(runner, source)
            except MountError:
                pass
        raise
    return plan, execute_plan(plan, runner, fetcher=fetcher, confirm=confirm_download, library=library, out=out)
