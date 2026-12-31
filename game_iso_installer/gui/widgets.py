"""Custom Canvas widgets: buttons, toggles, cards, step indicator, progress and disk bars, badges."""
from __future__ import annotations

import math
import tkinter as tk
import tkinter.font as tkfont
from typing import Callable, List, Optional

from . import icons, theme as T
from .anim import Tween, ease_out_cubic, smooth_toward
from .layout import disk_fraction, fill_width, flow_layout, fmt_bytes, rounded_rect_points, step_positions

_family: Optional[str] = None


def font(size: int = 10, bold: bool = False):
    global _family
    if _family is None:
        have = set(tkfont.families())
        _family = next((f for f in ("Segoe UI", "Inter", "Helvetica Neue", "DejaVu Sans", "Liberation Sans") if f in have),
                       tkfont.nametofont("TkDefaultFont").actual("family"))
    return (_family, size, "bold") if bold else (_family, size)


def text_width(text: str, size: int = 10, bold: bool = False) -> int:
    return tkfont.Font(font=font(size, bold)).measure(text)


class _Canvas(tk.Canvas):
    def __init__(self, master, w, h, bg=T.BG, **kw):
        super().__init__(master, width=w, height=h, bg=bg, highlightthickness=0, bd=0, **kw)
        self.w, self.h, self.base_bg = w, h, bg
        self._tweens: dict = {}

    def run_tween(self, key, duration, fn, **kw):
        old = self._tweens.pop(key, None)
        if old:
            old.cancel()
        self._tweens[key] = Tween(self, duration, fn, **kw)

    def rounded(self, x1, y1, x2, y2, r, **kw):
        return self.create_polygon(rounded_rect_points(x1, y1, x2, y2, r), smooth=True, **kw)


class Button(_Canvas):
    def __init__(self, master, text, command: Callable, kind="primary", w=140, h=40, bg=T.BG):
        super().__init__(master, w, h, bg)
        self.text, self.command, self.kind, self.enabled, self.hover = text, command, kind, True, 0.0
        self.bind("<Enter>", lambda e: self._hover(1.0))
        self.bind("<Leave>", lambda e: self._hover(0.0))
        self.bind("<Button-1>", lambda e: self.enabled and self.command())
        self.draw()

    def _hover(self, to):
        start = self.hover
        self.run_tween("hover", .18, lambda t: self._set_hover(start + (to - start) * t))
        self.configure(cursor="hand2" if (to and self.enabled) else "")

    def _set_hover(self, v):
        self.hover = v
        self.draw()

    def set_enabled(self, on: bool):
        self.enabled = on
        self.draw()

    def set_text(self, text: str):
        self.text = text
        self.draw()

    def draw(self):
        self.delete("all")
        r = self.h / 2
        if not self.enabled:
            self.rounded(1, 1, self.w - 1, self.h - 1, r, fill="#1b1f27", outline="#232834")
            fg = "#555d70"
        elif self.kind == "primary":
            n = 24  # banded gradient inside a rounded outline
            self.rounded(1, 1, self.w - 1, self.h - 1, r, fill=T.lerp_color(T.ACCENT, T.ACCENT2, .25 + .5 * self.hover),
                         outline="")
            cols = T.gradient(T.lerp_color(T.ACCENT, "#ffffff", .1 * self.hover),
                              T.lerp_color(T.ACCENT2, "#ffffff", .1 * self.hover), n)
            bw = (self.w - 2 * r) / n
            for i, col in enumerate(cols):
                self.create_rectangle(r + i * bw, 2, r + (i + 1) * bw + 1, self.h - 2, fill=col, outline="")
            self.create_oval(2, 2, 2 * r - 2, self.h - 2, fill=cols[0], outline="")
            self.create_oval(self.w - 2 * r + 2, 2, self.w - 2, self.h - 2, fill=cols[-1], outline="")
            fg = "#0b0d12"
        else:
            self.rounded(1, 1, self.w - 1, self.h - 1, r, fill=T.lerp_color(T.CARD, T.CARD_HOVER, self.hover),
                         outline=T.lerp_color(T.BORDER, T.ACCENT, self.hover))
            fg = T.TEXT
        self.create_text(self.w / 2, self.h / 2, text=self.text, fill=fg, font=font(10, True))


class Toggle(_Canvas):
    """Switch with a label; knob slides with easing."""

    def __init__(self, master, label, value=True, on_change: Optional[Callable[[bool], None]] = None, w=380, bg=T.CARD,
                 hint=""):
        super().__init__(master, w, 34 if not hint else 44, bg)
        self.label, self.hint, self.value, self.on_change, self.pos = label, hint, bool(value), on_change, 1.0 if value else 0.0
        self.bind("<Button-1>", lambda e: self.set(not self.value))
        self.configure(cursor="hand2")
        self.draw()

    def set(self, v: bool):
        if v == self.value:
            return
        self.value = v
        start, end = self.pos, 1.0 if v else 0.0
        self.run_tween("knob", .22, lambda t: self._at(start + (end - start) * t), easing=ease_out_cubic)
        if self.on_change:
            self.on_change(v)

    def _at(self, p):
        self.pos = p
        self.draw()

    def draw(self):
        self.delete("all")
        cy = 17
        self.rounded(2, cy - 11, 46, cy + 11, 11, fill=T.lerp_color("#2a2f3b", T.ACCENT, self.pos), outline="")
        kx = 13 + 22 * self.pos
        self.create_oval(kx - 8, cy - 8, kx + 8, cy + 8, fill="#ffffff", outline="")
        self.create_text(60, cy, anchor="w", text=self.label, fill=T.TEXT, font=font(10))
        if self.hint:
            self.create_text(60, cy + 17, anchor="w", text=self.hint, fill=T.MUTED, font=font(8))


class Card(_Canvas):
    """Rounded card. Optional hover glow and click."""

    def __init__(self, master, w, h, command: Optional[Callable] = None, bg=T.BG, radius=16, hoverable=None):
        super().__init__(master, w, h, bg)
        self.command, self.radius, self.hover, self.selected = command, radius, 0.0, False
        self.hoverable = bool(command) if hoverable is None else hoverable
        if self.hoverable:
            self.bind("<Enter>", lambda e: self._hover(1.0))
            self.bind("<Leave>", lambda e: self._hover(0.0))
        if command:
            self.bind("<Button-1>", lambda e: command())
            self.configure(cursor="hand2")
        self.paint_frame()

    def _hover(self, to):
        start = self.hover
        self.run_tween("hover", .16, lambda t: self._set(start + (to - start) * t))

    def _set(self, v):
        self.hover = v
        self.paint_frame()

    def select(self, on: bool):
        self.selected = on
        self.paint_frame()

    def paint_frame(self):
        self.delete("frame")
        border = T.ACCENT if self.selected else T.lerp_color(T.BORDER, T.ACCENT, self.hover)
        self.rounded(1, 1, self.w - 1, self.h - 1, self.radius, fill=T.lerp_color(T.CARD, T.CARD_HOVER, self.hover),
                     outline=border, width=2 if self.selected else 1, tags="frame")
        self.tag_lower("frame")

    def title(self, text, x=20, y=18, icon: Optional[str] = None, color=T.ACCENT2):
        if icon:
            icons.draw(self, icon, x + 10, y, 20, color, "title")
            x += 28
        self.create_text(x, y, anchor="w", text=text, fill=T.TEXT, font=font(11, True), tags="title")

    def embed(self, widget, x, y):
        self.create_window(x, y, anchor="nw", window=widget)


class StepIndicator(_Canvas):
    def __init__(self, master, titles: List[str], w=900, h=74):
        super().__init__(master, w, h)
        self.titles, self.current, self.shown = titles, 0, 0.0
        self.xs = step_positions(w, len(titles), 70)
        self.draw()

    def set_current(self, i: int):
        start = self.shown
        self.current = i
        self.run_tween("move", .5, lambda t: self._at(start + (i - start) * t), easing=ease_out_cubic)

    def _at(self, v):
        self.shown = v
        self.draw()

    def draw(self):
        self.delete("all")
        cy, r = 26, 15
        for i in range(len(self.xs) - 1):
            x1, x2 = self.xs[i] + r + 6, self.xs[i + 1] - r - 6
            self.create_line(x1, cy, x2, cy, fill=T.BORDER, width=3, capstyle="round")
            f = max(0.0, min(1.0, self.shown - i))
            if f > 0:
                self.create_line(x1, cy, x1 + (x2 - x1) * f, cy, fill=T.lerp_color(T.ACCENT, T.ACCENT2, f), width=3, capstyle="round")
        for i, (x, title) in enumerate(zip(self.xs, self.titles)):
            reach = max(0.0, min(1.0, self.shown - i + 1))   # 0 future .. 1 reached
            done = self.shown - i >= 1 - 1e-6
            if reach > 0:
                self.create_oval(x - r - 4, cy - r - 4, x + r + 4, cy + r + 4, outline=T.lerp_color(T.BG, T.ACCENT, .35 * reach),
                                 width=2) if not done else None
            self.create_oval(x - r, cy - r, x + r, cy + r, fill=T.lerp_color(T.CARD, T.ACCENT, reach),
                             outline=T.lerp_color(T.BORDER, T.ACCENT2 if not done else T.ACCENT, reach), width=2)
            if done:
                icons.draw(self, "check", x, cy, 20, "#ffffff", "s", T.ACCENT)
            else:
                self.create_text(x, cy, text=str(i + 1), fill=T.lerp_color(T.MUTED, "#ffffff", reach), font=font(10, True))
            self.create_text(x, cy + 30, text=title, fill=T.lerp_color(T.MUTED, T.TEXT, reach), font=font(9, reach > .5))


class GradientProgress(_Canvas):
    """Gradient bar with eased fill and a travelling shimmer while active."""
    SLICE = 4

    def __init__(self, master, w=860, h=18, bg=T.BG):
        super().__init__(master, w, h, bg)
        self.r = h / 2
        self.target = self.value = 0.0
        self.active = False
        self.phase = 0.0
        self._job = None
        self._last = None
        n = max(1, int((w - 2 * self.r) // self.SLICE) + 1)
        self.cols = T.gradient(T.ACCENT, T.ACCENT2, n)
        self.rounded(0, 0, w, h, self.r, fill="#20242e", outline="", tags="track")
        self.cap_l = self.create_oval(0, 0, h, h, fill=self.cols[0], outline="", state="hidden")
        self.slices = [self.create_rectangle(self.r + i * self.SLICE, 0, self.r + (i + 1) * self.SLICE + 1, h,
                                             fill=c, outline="", state="hidden") for i, c in enumerate(self.cols)]
        self.cap_r = self.create_oval(0, 0, h, h, fill=self.cols[0], outline="", state="hidden")
        self.set_value(0, animate=False)

    def set_target(self, v: float):
        self.target = max(0.0, min(1.0, v))
        self._ensure_loop()

    def set_value(self, v: float, animate=True):
        if animate:
            self.set_target(v)
        else:
            self.target = self.value = max(0.0, min(1.0, v))
            self._render()

    def set_active(self, on: bool):
        self.active = on
        self._ensure_loop()

    def _ensure_loop(self):
        if self._job is None:
            self._last = None
            self._job = self.after(16, self._frame)

    def _frame(self):
        import time
        now = time.monotonic()
        dt = 0.016 if self._last is None else now - self._last
        self._last = now
        self.value = smooth_toward(self.value, self.target, dt, 5.0)
        self.phase = (self.phase + dt * .9) % 1.6
        self._render()
        if self.active or self.value != self.target:
            self._job = self.after(16, self._frame)
        else:
            self._job = None

    def _render(self):
        fw = fill_width(self.w, self.value, self.h)
        r = self.r
        if fw <= 0:
            for it in (self.cap_l, self.cap_r, *self.slices):
                self.itemconfigure(it, state="hidden")
            return
        self.itemconfigure(self.cap_l, state="normal")
        right = max(fw - 2 * r, 0)
        self.coords(self.cap_r, right, 0, right + 2 * r, self.h)
        last_i = int(len(self.cols) - 1) if fw >= self.w - 0.5 else min(len(self.cols) - 1, int(max(0, fw - 2 * r) // self.SLICE))
        end_col = self.cols[max(0, last_i)]
        self.itemconfigure(self.cap_r, state="normal" if fw > self.h else "hidden", fill=end_col)
        shimmer_at = self.phase * (self.w + 120) - 60
        for i, it in enumerate(self.slices):
            x = r + i * self.SLICE
            if x + self.SLICE <= fw - r + 1 and fw > self.h:
                col = self.cols[i]
                if self.active:
                    d = abs(x - shimmer_at)
                    if d < 60:
                        col = T.lerp_color(col, "#ffffff", .35 * (1 - d / 60))
                self.itemconfigure(it, state="normal", fill=col)
            else:
                self.itemconfigure(it, state="hidden")


class DiskBar(_Canvas):
    def __init__(self, master, label, free, total, recommended=False, w=400, h=58, bg=T.CARD):
        super().__init__(master, w, h, bg)
        self.label, self.free, self.total, self.recommended = label, free, total, recommended
        self.frac = disk_fraction(free, total)
        self.shown = 0.0
        self.draw()
        self.after(60, lambda: self.run_tween("fill", .9, self._at))

    def _at(self, t):
        self.shown = t
        self.draw()

    def draw(self):
        self.delete("all")
        self.create_text(0, 10, anchor="w", text=self.label, fill=T.TEXT, font=font(11, True))
        self.create_text(self.w, 10, anchor="e", text="%s free of %s" % (fmt_bytes(self.free), fmt_bytes(self.total)),
                         fill=T.MUTED, font=font(9))
        if self.recommended:
            x = 12 + text_width(self.label, 11, True)
            tw = text_width("most free space", 8, True)
            self.rounded(x, 1, x + tw + 30, 19, 9, fill="#1f1b3a", outline=T.ACCENT)
            icons.draw(self, "star", x + 11, 10, 11, T.ACCENT2, "st")
            self.create_text(x + 21, 10, anchor="w", text="most free space", fill=T.ACCENT2, font=font(8, True))
        y1, y2 = 30, 44
        self.rounded(0, y1, self.w, y2, 7, fill="#20242e", outline="")
        fw = fill_width(self.w, self.frac * self.shown, 14)
        if self.frac * self.shown > 0:
            hot = self.frac > .9
            a, b = (T.WARN, T.ERR) if hot else (T.ACCENT, T.ACCENT2)
            n = 20
            self.rounded(0, y1, fw, y2, 7, fill=a, outline="")
            for i, col in enumerate(T.gradient(a, b, n)):
                x1 = 7 + (fw - 14) * i / n
                self.create_rectangle(x1, y1, 7 + (fw - 14) * (i + 1) / n + 1, y2, fill=col, outline="")
            self.create_oval(fw - 14, y1, fw, y2, fill=b, outline="")
        self.create_text(0, 53, anchor="w", text="used %d%%" % round(self.frac * 100), fill=T.MUTED, font=font(8))


class BadgeFlow(_Canvas):
    """Pills with a vector icon, wrapped across rows; they pop in one after another."""
    ROW = 30

    def __init__(self, master, badges, w=400, bg=T.CARD):
        self.items = [(b, 40 + text_width(b.label, 9, True)) for b in badges]
        pos, height = flow_layout([wd for _, wd in self.items], w, 8, self.ROW)
        super().__init__(master, w, max(int(height), 4), bg)
        self.pos = pos
        self.shown = 0
        self._pop()

    def _pop(self):
        self.shown += 1
        self.delete("all")
        for k, ((b, wd), (x, y)) in enumerate(zip(self.items, self.pos)):
            if k >= self.shown:
                break
            col = {"download": T.ACCENT2, "manual": T.WARN}.get(b.status, T.MUTED)
            self.rounded(x, y, x + wd, y + self.ROW, 15, fill="#12151b", outline=col)
            icons.draw(self, icons.FAMILY_ICON.get(b.family, "chip"), x + 17, y + 15, 16, col, "bi")
            self.create_text(x + 31, y + 15, anchor="w", text=b.label, fill=T.TEXT, font=font(9, True))
        if self.shown < len(self.items):
            self.after(45, self._pop)
