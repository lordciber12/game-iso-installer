"""Command line interface: scan, plan, install, library, verify."""
from __future__ import annotations

import argparse
import os
import sys
from typing import List, Optional

from . import __version__
from .checksum import ChecksumError, verify_file
from .detect import detect_installers
from .library import Library
from .mounting import MountError, dismount_iso, mount_iso
from .plan import build_plan, is_iso, run_install
from .redists import CatalogError, RegistryReader, WindowsRegistryReader, find_bundled_redists, StaticRegistryReader
from .runner import CommandError, CommandRunner, ReadOnlyRunner, SimulationViolation, WindowsPowerShellRunner


def _ask(prompt: str) -> bool:
    try:
        return input(prompt + " [y/N] ").strip().lower() in ("y", "yes", "s", "si", "sí")
    except EOFError:
        return False


def _confirm_download(entry, details: str) -> bool:
    print("Unpinned download: %s\n  %s\n  URL: %s" % (entry.name, details, entry.url))
    return _ask("Install this file?")


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="game-iso-installer",
                                description="Install YOUR OWN game ISOs on Windows. No cracks, keys or DRM bypass.")
    p.add_argument("--version", action="version", version="game-iso-installer " + __version__)
    sub = p.add_subparsers(dest="command", required=True)

    sc = sub.add_parser("scan", help="detect installers and bundled redistributables")
    sc.add_argument("source", help="mounted drive/folder, or an .iso (mounted temporarily)")
    sc.add_argument("--simulate", action="store_true", help="never mount; ISOs cannot be scanned")

    for cmd, hlp in (("plan", "show the install plan (changes nothing)"), ("install", "install a game")):
        sp = sub.add_parser(cmd, help=hlp)
        sp.add_argument("source", help=".iso file or folder")
        sp.add_argument("--simulate", action="store_true", help="print the plan; change nothing")
        sp.add_argument("--name", help="game name (default: file name)")
        sp.add_argument("--install-dir", help="override the suggested install folder")
        sp.add_argument("--no-redists", action="store_true", help="skip redistributables")
        sp.add_argument("--runtime", action="append", default=[], metavar="ID", help="also install this catalog runtime id")
        sp.add_argument("--library-file", help="library JSON path")
        if cmd == "install":
            sp.add_argument("--yes", action="store_true", help="do not ask to confirm the plan (downloads are still confirmed)")

    lb = sub.add_parser("library", help="list or edit remembered games")
    lb.add_argument("action", nargs="?", default="list", choices=["list", "remove", "path"])
    lb.add_argument("name", nargs="?")
    lb.add_argument("--library-file")

    sub.add_parser("gui", help="open the graphical wizard (default on Windows when no command is given)")

    vf = sub.add_parser("verify", help="compare a file's SHA-256/MD5 with an expected value")
    vf.add_argument("file")
    vf.add_argument("expected")
    vf.add_argument("--algorithm", choices=["sha256", "md5"])
    return p


def _default_registry() -> RegistryReader:
    return WindowsRegistryReader() if os.name == "nt" else StaticRegistryReader()


def _cmd_scan(a, runner) -> int:
    letter = None
    root = a.source
    if is_iso(a.source):
        if a.simulate:
            print("Simulate: an ISO must be mounted to be scanned; nothing was done.")
            return 0
        letter = mount_iso(runner, a.source)
        root = "%s:\\" % letter
    try:
        if not os.path.isdir(root):
            print("error: not a directory: %s" % root, file=sys.stderr)
            return 2
        cands = detect_installers(root)
        print("Installer candidates:" if cands else "No installer found.")
        for c in cands:
            print("  %3d  %-13s %s  (%s)" % (c.score, c.kind, c.relative, c.reason))
        for b in find_bundled_redists(root):
            print("  redist: %-15s %-4s %s" % (b.kind, b.arch, b.relative))
    finally:
        if letter:
            dismount_iso(runner, a.source)
    return 0


def _cmd_plan_install(a, runner, registry) -> int:
    kwargs = dict(name=a.name, install_dir=a.install_dir, include_redists=not a.no_redists,
                  extra_runtimes=a.runtime, registry=registry)
    if a.command == "plan" or a.simulate:
        plan = build_plan(a.source, **kwargs)
        print(plan.render())
        if a.simulate:
            print("Simulation only: nothing was mounted, downloaded, run or written.")
        return 0
    if not is_iso(a.source) and not os.path.isdir(a.source):
        print("error: source must be an .iso file or a folder", file=sys.stderr)
        return 2
    lib = Library(a.library_file)
    confirm = None if a.yes else (lambda plan: _ask("Proceed with the %d system-changing step(s)?" % len(plan.changing_steps())))
    _plan, results = run_install(a.source, runner, confirm_plan=confirm, confirm_download=_confirm_download,
                                 library=lib, **kwargs)
    return 1 if any(r.status == "failed" for r in results) else 0


def _cmd_library(a) -> int:
    lib = Library(a.library_file)
    if a.action == "path":
        print(lib.path)
        return 0
    lib.load()
    if lib.recovered_from:
        print("warning: library file was corrupt; recovered from %s" % lib.recovered_from, file=sys.stderr)
    if a.action == "remove":
        if not a.name:
            print("error: name required", file=sys.stderr)
            return 2
        if lib.remove(a.name):
            lib.save()
            print("Removed %s" % a.name)
            return 0
        print("Not found: %s" % a.name, file=sys.stderr)
        return 1
    if not lib.games:
        print("Library is empty.")
    for g in lib.games:
        print("%s | %s | %s" % (g["name"], g.get("install_dir", ""), g.get("iso_path", "")))
    return 0


def _cmd_gui() -> int:
    try:
        from .gui import run
        return run()
    except ImportError as exc:  # tkinter missing
        print("error: the GUI needs tkinter (%s). The CLI works without it." % exc, file=sys.stderr)
        return 1
    except Exception as exc:  # tk.TclError: no display
        print("error: cannot open the GUI: %s" % exc, file=sys.stderr)
        return 1


def _cmd_verify(a) -> int:
    try:
        r = verify_file(a.file, a.expected, a.algorithm)
    except (ChecksumError, OSError) as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 2
    print("%s %s: expected %s, got %s" % (r.algorithm.upper(), "OK" if r.match else "MISMATCH", r.expected, r.actual))
    return 0 if r.match else 1


def main(argv: Optional[List[str]] = None, runner: Optional[CommandRunner] = None,
         registry: Optional[RegistryReader] = None) -> int:
    if argv is None:
        argv = sys.argv[1:]
        if not argv and os.name == "nt":
            argv = ["gui"]  # run with no arguments on Windows
    a = _parser().parse_args(argv)
    if a.command == "gui":
        return _cmd_gui()
    simulate = getattr(a, "simulate", False)
    runner = runner or WindowsPowerShellRunner()
    if simulate:
        runner = ReadOnlyRunner(runner)  # belt and braces: changing calls raise
    try:
        if a.command == "scan":
            return _cmd_scan(a, runner)
        if a.command in ("plan", "install"):
            return _cmd_plan_install(a, runner, registry or _default_registry())
        if a.command == "library":
            return _cmd_library(a)
        return _cmd_verify(a)
    except (MountError, CommandError, CatalogError, SimulationViolation) as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 1
