"""Layout maths for the custom canvas widgets. Pure Python, unit-tested without a display."""
from __future__ import annotations

from typing import List, Sequence, Tuple


def rounded_rect_points(x1: float, y1: float, x2: float, y2: float, r: float) -> List[float]:
    """Polygon points for create_polygon(..., smooth=True) giving a rounded rectangle."""
    r = max(0.0, min(r, (x2 - x1) / 2, (y2 - y1) / 2))
    return [x1 + r, y1, x1 + r, y1, x2 - r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y1 + r,
            x2, y2 - r, x2, y2 - r, x2, y2, x2 - r, y2, x2 - r, y2, x1 + r, y2, x1 + r, y2,
            x1, y2, x1, y2 - r, x1, y2 - r, x1, y1 + r, x1, y1 + r, x1, y1]


def step_positions(width: float, n: int, margin: float = 40) -> List[float]:
    """x centres of n step circles spread evenly across width."""
    if n <= 0:
        return []
    if n == 1:
        return [width / 2]
    span = width - 2 * margin
    return [margin + span * i / (n - 1) for i in range(n)]


def fill_width(total_width: float, fraction: float, min_visible: float = 0.0) -> float:
    """Pixel width of a bar fill. Non-zero fractions never vanish below min_visible."""
    f = max(0.0, min(1.0, fraction))
    if f == 0:
        return 0.0
    return max(min_visible, total_width * f)


def disk_fraction(free: int, total: int) -> float:
    """Used fraction of a drive (0..1)."""
    if total <= 0:
        return 0.0
    return max(0.0, min(1.0, (total - free) / total))


def flow_layout(widths: Sequence[float], max_width: float, gap: float = 8, row_height: float = 28) -> Tuple[List[Tuple[float, float]], float]:
    """Wrap items left to right. Returns ([(x, y)], total_height)."""
    pos: List[Tuple[float, float]] = []
    x = y = 0.0
    for w in widths:
        if x > 0 and x + w > max_width:
            x, y = 0.0, y + row_height + gap
        pos.append((x, y))
        x += w + gap
    return pos, (y + row_height if widths else 0.0)


def grid_columns(width: float, card_w: float, gap: float) -> int:
    """How many cards of card_w fit in width (at least 1)."""
    return max(1, int((width + gap) // (card_w + gap)))


def grid_position(index: int, cols: int, card_w: float, card_h: float, gap: float) -> Tuple[float, float]:
    return (index % cols) * (card_w + gap), (index // cols) * (card_h + gap)


def fit_text(text: str, max_chars: int) -> str:
    """Shorten the middle of long paths: C:\\Games\\...\\file.iso."""
    if max_chars < 5 or len(text) <= max_chars:
        return text
    keep = max_chars - 1
    head = keep // 2
    return text[:head] + "…" + text[-(keep - head):]


def fmt_bytes(n: float) -> str:
    n = float(n)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return ("%d %s" % (n, unit)) if unit == "B" else ("%.1f %s" % (n, unit))
        n /= 1024
    return "%.1f TB" % n
