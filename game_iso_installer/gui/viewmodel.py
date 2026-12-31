"""Display-free view-model: wizard state machine, plan summary and progress tracking.

Everything here is driven by the existing core modules (plan, redists, disks, library)
and is testable without tkinter or a display.
"""
from __future__ import annotations

import os
import re
import shutil
from dataclasses import dataclass, field
from typing import Callable, List, Optional, Sequence

from .. import redists as rd
from ..disks import rank_drives
from ..plan import Plan, build_plan, is_iso
from .anim import smooth_toward

# ---------------------------------------------------------------- wizard state machine

@dataclass(frozen=True)
class WizardStep:
    key: str
    title: str
    short: str


STEPS = (
    WizardStep("iso", "Choose your ISO", "ISO"),
    WizardStep("verify", "Verify checksum", "Verify"),
    WizardStep("plan", "Review the plan", "Plan"),
    WizardStep("install", "Installing", "Install"),
    WizardStep("done", "All done", "Done"),
)

VERIFY_IDLE, VERIFY_RUNNING, VERIFY_OK, VERIFY_BAD, VERIFY_SKIPPED = "idle", "running", "ok", "mismatch", "skipped"
INSTALL_IDLE, INSTALL_RUNNING, INSTALL_OK, INSTALL_FAILED = "idle", "running", "ok", "failed"


@dataclass
class Options:
    simulate: bool = False
    desktop_shortcut: bool = True
    remember: bool = True
    install_runtimes: bool = True


@dataclass
class WizardState:
    index: int = 0
    source: str = ""
    verify: str = VERIFY_IDLE
    plan_ready: bool = False
    install: str = INSTALL_IDLE
    options: Options = field(default_factory=Options)

    @property
    def key(self) -> str:
        return STEPS[self.index].key

    def set_source(self, path: str) -> None:
        if path != self.source:
            self.source = path
            self.verify = VERIFY_IDLE
            self.plan_ready = False
            self.install = INSTALL_IDLE

    def can_next(self) -> bool:
        k = self.key
        if k == "iso":
            return bool(self.source)
        if k == "verify":
            return self.verify not in (VERIFY_RUNNING, VERIFY_BAD)
        if k == "plan":
            return self.plan_ready
        if k == "install":
            return self.install == INSTALL_OK
        return False

    def can_back(self) -> bool:
        if self.index == 0 or self.key == "done":
            return False
        if self.key == "install" and self.install == INSTALL_RUNNING:
            return False
        return self.verify != VERIFY_RUNNING

    def next_label(self) -> str:
        return {"iso": "Next", "verify": "Next" if self.verify in (VERIFY_OK, VERIFY_SKIPPED) else "Skip",
                "plan": "Simulate" if self.options.simulate else "Install", "install": "Finish"}.get(self.key, "")

    def next(self) -> bool:
        if not self.can_next():
            return False
        if self.key == "verify" and self.verify == VERIFY_IDLE:
            self.verify = VERIFY_SKIPPED
        self.index += 1
        if self.key == "install":
            self.install = INSTALL_IDLE
        return True

    def back(self) -> bool:
        if not self.can_back():
            return False
        self.index -= 1
        return True

    def restart(self) -> None:
        self.index, self.source, self.verify = 0, "", VERIFY_IDLE
        self.plan_ready, self.install = False, INSTALL_IDLE


# ---------------------------------------------------------------- progress

_STEP_LINE = re.compile(r"^\s+\[(ok|failed|skipped)\]")
_COUNT_LINE = re.compile(r"^(\d+) step\(s\) change the system")


class ProgressTracker:
    """Turns the core's log lines into a 0..1 target and an eased display value."""

    CAP = 0.97

    def __init__(self, expected_steps: int = 8):
        self.total = max(1, expected_steps)
        self.done = 0
        self.finished = False
        self.failed = 0
        self.display = 0.0

    def feed(self, line: str) -> None:
        m = _COUNT_LINE.match(line)
        if m:
            self.total = max(1, int(m.group(1)) + (1 if self.done else 0))
            return
        if line.startswith("Mounted "):
            self.done += 1
            return
        m = _STEP_LINE.match(line)
        if m:
            self.done += 1
            self.failed += m.group(1) == "failed"
            if self.done > self.total:
                self.total = self.done + 1

    def finish(self) -> None:
        self.finished = True

    def target(self) -> float:
        return 1.0 if self.finished else min(self.CAP, self.done / self.total)

    def tick(self, dt: float) -> float:
        self.display = smooth_toward(self.display, self.target(), dt, rate=5.0)
        return self.display


# ---------------------------------------------------------------- plan summary

@dataclass
class RuntimeBadge:
    id: str
    label: str
    family: str
    status: str    # download | manual | optional


@dataclass
class DiskRow:
    label: str
    free: int
    total: int
    recommended: bool = False


@dataclass
class PlanView:
    plan: Plan
    name: str
    source: str
    is_iso: bool
    installer_text: str
    install_dir: str
    badges: List[RuntimeBadge]
    optional_hidden: int
    disks: List[DiskRow]
    warnings: List[str]
    changing: int
    step_lines: List[str]


def short_name(entry: rd.RedistEntry) -> str:
    n = entry.name.replace("Microsoft ", "").replace("Visual C++", "VC++").replace(" Redistributable", "")
    n = n.replace("Redistributable", "").replace("(", "").replace(")", "")
    return re.sub(r"\s+", " ", n).strip()


def disk_rows(drives=None, disk_usage: Callable = shutil.disk_usage, fallback_path: Optional[str] = None) -> List[DiskRow]:
    rows = [DiskRow("%s:" % d.letter, d.free, d.total) for d in rank_drives(drives, disk_usage)]
    if not rows:  # not on Windows: show the disk we are on, labelled with its path (never invented)
        path = fallback_path or os.path.abspath(os.sep)
        try:
            u = disk_usage(path)
            rows = [DiskRow(path, int(u[2]), int(u[0]))]
        except OSError:
            rows = []
    if rows:
        rows[0].recommended = True
    return rows


def make_plan_view(source: str, *, registry: Optional[rd.RegistryReader] = None,
                   catalog: Optional[Sequence[rd.RedistEntry]] = None, drives=None,
                   disk_usage: Callable = shutil.disk_usage, options: Optional[Options] = None) -> PlanView:
    options = options or Options()
    catalog = list(catalog) if catalog is not None else rd.load_catalog()
    registry = registry or rd.StaticRegistryReader()
    plan = build_plan(source, registry=registry, catalog=catalog, drives=drives, disk_usage=disk_usage,
                      include_redists=options.install_runtimes)
    downloads = {s.params["entry"].id for s in plan.steps if s.kind == "download"}
    badges: List[RuntimeBadge] = []
    hidden = 0
    for e in rd.missing_entries(catalog, registry):
        if e.id in downloads:
            badges.append(RuntimeBadge(e.id, short_name(e), e.family, "download"))
        elif not e.url:
            badges.append(RuntimeBadge(e.id, short_name(e), e.family, "manual"))
        else:
            hidden += 1
    if plan.abstract:
        installer = "Detected after the ISO is mounted (autorun.inf, setup.exe, ...)"
    else:
        from ..detect import detect_installers
        c = detect_installers(plan.root)
        installer = ("%s  (%s)" % (c[0].relative, c[0].reason)) if c else "No installer found"
    return PlanView(plan, plan.name, plan.source, is_iso(source), installer, plan.install_dir or "chosen in the installer",
                    badges, hidden, disk_rows(drives, disk_usage), list(plan.warnings), len(plan.changing_steps()),
                    [s.description for s in plan.steps])


def apply_options(plan: Plan, options: Options) -> Plan:
    """Drop the optional steps the user switched off (mutates and returns plan)."""
    drop = set()
    if not options.desktop_shortcut:
        drop.add("create_shortcut")
    if not options.remember:
        drop.add("library_add")
    plan.steps = [s for s in plan.steps if s.kind not in drop]
    return plan
