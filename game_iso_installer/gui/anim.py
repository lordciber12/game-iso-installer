"""Easing functions and a tiny after()-driven tween. Easing is pure; Tween only needs `.after`."""
from __future__ import annotations

import time
from typing import Callable, Optional


def clamp01(t: float) -> float:
    return 0.0 if t < 0 else 1.0 if t > 1 else t


def ease_out_cubic(t: float) -> float:
    t = clamp01(t)
    return 1 - (1 - t) ** 3


def ease_in_out_cubic(t: float) -> float:
    t = clamp01(t)
    return 4 * t ** 3 if t < 0.5 else 1 - (-2 * t + 2) ** 3 / 2


def ease_out_back(t: float) -> float:
    t = clamp01(t)
    c1, c3 = 1.70158, 2.70158
    return 1 + c3 * (t - 1) ** 3 + c1 * (t - 1) ** 2


def smooth_toward(current: float, target: float, dt: float, rate: float = 6.0) -> float:
    """Frame-rate independent exponential approach (never overshoots)."""
    if dt <= 0:
        return current
    k = 1 - 2.718281828459045 ** (-rate * dt)
    value = current + (target - current) * k
    return target if abs(target - value) < 1e-4 else value


class Tween:
    """Run fn(eased_progress) about 60 times a second for `duration` seconds."""

    def __init__(self, widget, duration: float, fn: Callable[[float], None],
                 easing: Callable[[float], float] = ease_out_cubic, on_done: Optional[Callable[[], None]] = None,
                 clock: Callable[[], float] = time.monotonic):
        self.widget, self.duration, self.fn, self.easing, self.on_done, self.clock = widget, duration, fn, easing, on_done, clock
        self._job = None
        self._start = clock()
        self._tick()

    def _tick(self) -> None:
        t = 1.0 if self.duration <= 0 else (self.clock() - self._start) / self.duration
        try:
            self.fn(self.easing(t))
            if t >= 1.0:
                self._job = None
                if self.on_done:
                    self.on_done()
            else:
                self._job = self.widget.after(16, self._tick)
        except Exception:  # widget destroyed mid-animation (TclError) - just stop
            self._job = None

    def cancel(self) -> None:
        if self._job is not None:
            try:
                self.widget.after_cancel(self._job)
            except Exception:
                pass
            self._job = None
