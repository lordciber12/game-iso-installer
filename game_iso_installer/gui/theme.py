"""Colours and colour maths for the GUI. Pure Python: no tkinter import."""
from __future__ import annotations

from typing import List, Sequence

BG = "#0f1115"
CARD = "#171a21"
CARD_HOVER = "#1e222c"
BORDER = "#262b36"
TEXT = "#e7e9ee"
MUTED = "#8b93a7"
ACCENT = "#7c5cff"
ACCENT2 = "#22d3ee"
OK = "#34d399"
WARN = "#fbbf24"
ERR = "#f87171"

FOOTER_TEXT = "Only your own legally obtained ISOs. No keys, no cracks."


def hex_to_rgb(color: str) -> tuple:
    c = color.lstrip("#")
    if len(c) != 6:
        raise ValueError("expected #rrggbb, got %r" % color)
    return int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16)


def rgb_to_hex(rgb: Sequence[float]) -> str:
    return "#%02x%02x%02x" % tuple(max(0, min(255, int(round(v)))) for v in rgb)


def lerp_color(a: str, b: str, t: float) -> str:
    t = max(0.0, min(1.0, t))
    ra, rb = hex_to_rgb(a), hex_to_rgb(b)
    return rgb_to_hex([x + (y - x) * t for x, y in zip(ra, rb)])


def gradient(a: str, b: str, steps: int) -> List[str]:
    """`steps` colours from a to b inclusive."""
    if steps <= 1:
        return [a]
    return [lerp_color(a, b, i / (steps - 1)) for i in range(steps)]
