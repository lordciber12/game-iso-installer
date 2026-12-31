"""Command execution abstraction.

All system interaction goes through a CommandRunner so it can be faked in
tests and blocked entirely in ``--simulate`` mode.
"""
from __future__ import annotations

import subprocess
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Sequence, Union

POWERSHELL_PREFIX = (
    "powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command",
)
# PowerShell treats all of these as single-quote characters inside '...' strings.
_SINGLE_QUOTES = "'\u2018\u2019\u201a\u201b"


class CommandError(Exception):
    """A command failed or could not be started."""


class SimulationViolation(RuntimeError):
    """A system-changing command was attempted while simulating."""


def ps_quote(value) -> str:
    """Quote *value* as a PowerShell single-quoted literal (no expansion at all)."""
    text = str(value)
    if "\x00" in text:
        raise ValueError("NUL character not allowed in PowerShell argument")
    return "'" + "".join(c * 2 if c in _SINGLE_QUOTES else c for c in text) + "'"


def ps_array(values) -> str:
    """Render an iterable of strings as a PowerShell array literal."""
    return "@(" + ", ".join(ps_quote(v) for v in values) + ")"


def powershell_argv(script: str) -> List[str]:
    """Full argv used to run *script* with Windows PowerShell (no shell involved)."""
    if "\x00" in script:
        raise ValueError("NUL character not allowed in script")
    return list(POWERSHELL_PREFIX) + [script]


@dataclass
class CommandResult:
    returncode: int = 0
    stdout: str = ""
    stderr: str = ""

    @property
    def ok(self) -> bool:
        return self.returncode == 0

    def check(self) -> "CommandResult":
        if not self.ok:
            raise CommandError("command failed (%d): %s" % (self.returncode, self.stderr.strip() or self.stdout.strip()))
        return self


class CommandRunner:
    """Interface. ``changes_system`` must be True for anything that modifies the machine."""

    def run_powershell(self, script: str, changes_system: bool = True) -> CommandResult:
        raise NotImplementedError

    def run_process(self, argv: Sequence[str], changes_system: bool = True, cwd: Optional[str] = None) -> CommandResult:
        raise NotImplementedError


class WindowsPowerShellRunner(CommandRunner):
    def __init__(self, timeout: Optional[float] = None):
        self.timeout = timeout

    def _run(self, argv, cwd=None) -> CommandResult:
        try:
            p = subprocess.run(
                list(argv), capture_output=True, text=True, encoding="utf-8",
                errors="replace", timeout=self.timeout, cwd=cwd, shell=False,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            raise CommandError("cannot run %s: %s" % (argv[0], exc))
        return CommandResult(p.returncode, p.stdout or "", p.stderr or "")

    def run_powershell(self, script: str, changes_system: bool = True) -> CommandResult:
        return self._run(powershell_argv(script))

    def run_process(self, argv, changes_system: bool = True, cwd=None) -> CommandResult:
        return self._run(argv, cwd)


class ReadOnlyRunner(CommandRunner):
    """Wraps a runner and refuses every system-changing call (used by --simulate)."""

    def __init__(self, inner: CommandRunner):
        self.inner = inner

    def run_powershell(self, script, changes_system=True):
        if changes_system:
            raise SimulationViolation("blocked system-changing PowerShell call in simulate mode")
        return self.inner.run_powershell(script, changes_system=False)

    def run_process(self, argv, changes_system=True, cwd=None):
        if changes_system:
            raise SimulationViolation("blocked system-changing process in simulate mode")
        return self.inner.run_process(argv, changes_system=False, cwd=cwd)


@dataclass
class Call:
    kind: str  # "powershell" | "process"
    payload: Union[str, tuple]
    changes_system: bool
    cwd: Optional[str] = None


@dataclass
class FakeRunner(CommandRunner):
    """Records calls; answers from ``responses`` (substring -> result/callable) or a default."""

    responses: Dict[str, Union[CommandResult, Callable[[Call], CommandResult]]] = field(default_factory=dict)
    default: CommandResult = field(default_factory=CommandResult)
    calls: List[Call] = field(default_factory=list)

    def _answer(self, call: Call) -> CommandResult:
        text = call.payload if isinstance(call.payload, str) else " ".join(call.payload)
        for key, resp in self.responses.items():
            if key in text:
                return resp(call) if callable(resp) else resp
        return self.default

    def run_powershell(self, script, changes_system=True):
        c = Call("powershell", script, changes_system)
        self.calls.append(c)
        return self._answer(c)

    def run_process(self, argv, changes_system=True, cwd=None):
        c = Call("process", tuple(argv), changes_system, cwd)
        self.calls.append(c)
        return self._answer(c)

    @property
    def changing_calls(self) -> List[Call]:
        return [c for c in self.calls if c.changes_system]
