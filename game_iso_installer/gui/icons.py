"""Vector icons drawn on a tk.Canvas (no image files). draw(canvas, name, cx, cy, size, color, tag)."""
from __future__ import annotations

import math

from .layout import rounded_rect_points


def _poly(c, pts, tag, **kw):
    return c.create_polygon(pts, tags=tag, **kw)


def disc(c, cx, cy, s, color, tag, bg):
    r = s / 2
    c.create_oval(cx - r, cy - r, cx + r, cy + r, outline=color, width=max(2, s // 10), tags=tag)
    c.create_oval(cx - r * .62, cy - r * .62, cx + r * .62, cy + r * .62, outline=color, width=1, tags=tag)
    c.create_oval(cx - r * .22, cy - r * .22, cx + r * .22, cy + r * .22, fill=bg, outline=color, width=2, tags=tag)
    c.create_arc(cx - r * .82, cy - r * .82, cx + r * .82, cy + r * .82, start=105, extent=50, style="arc",
                 outline=color, width=2, tags=tag)


def folder(c, cx, cy, s, color, tag, bg):
    w, h = s * .95, s * .7
    x1, y1 = cx - w / 2, cy - h / 2
    _poly(c, [x1, y1 + 3, x1 + w * .38, y1 + 3, x1 + w * .48, y1 + h * .16 + 3, x1 + w, y1 + h * .16 + 3,
              x1 + w, y1 + h, x1, y1 + h], tag, fill=color, outline=color)


def check(c, cx, cy, s, color, tag, bg):
    c.create_line(cx - s * .32, cy + s * .02, cx - s * .08, cy + s * .26, cx + s * .34, cy - s * .24,
                  fill=color, width=max(3, s // 7), capstyle="round", joinstyle="round", tags=tag)


def cross(c, cx, cy, s, color, tag, bg):
    d = s * .27
    for a, b in (((-d, -d), (d, d)), ((-d, d), (d, -d))):
        c.create_line(cx + a[0], cy + a[1], cx + b[0], cy + b[1], fill=color, width=max(3, s // 7), capstyle="round", tags=tag)


def shield(c, cx, cy, s, color, tag, bg):
    w, h = s * .8, s * .95
    _poly(c, [cx, cy - h / 2, cx + w / 2, cy - h * .32, cx + w / 2, cy + h * .08, cx, cy + h / 2,
              cx - w / 2, cy + h * .08, cx - w / 2, cy - h * .32], tag, fill="", outline=color, width=max(2, s // 12))
    check(c, cx, cy - s * .02, s * .6, color, tag, bg)


def drive(c, cx, cy, s, color, tag, bg):
    w, h = s, s * .5
    c.create_polygon(rounded_rect_points(cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2, 5), smooth=True,
                     fill="", outline=color, width=2, tags=tag)
    c.create_oval(cx + w * .26, cy + h * .08, cx + w * .38, cy + h * .2, fill=color, outline=color, tags=tag)
    c.create_line(cx - w * .36, cy + h * .14, cx + w * .1, cy + h * .14, fill=color, width=2, tags=tag)


def download(c, cx, cy, s, color, tag, bg):
    c.create_line(cx, cy - s * .32, cx, cy + s * .14, fill=color, width=max(3, s // 8), capstyle="round", tags=tag)
    c.create_line(cx - s * .22, cy - s * .08, cx, cy + s * .16, cx + s * .22, cy - s * .08, fill=color,
                  width=max(3, s // 8), capstyle="round", joinstyle="round", tags=tag)
    c.create_line(cx - s * .32, cy + s * .34, cx + s * .32, cy + s * .34, fill=color, width=max(3, s // 8), capstyle="round", tags=tag)


def warning(c, cx, cy, s, color, tag, bg):
    _poly(c, [cx, cy - s * .42, cx + s * .46, cy + s * .36, cx - s * .46, cy + s * .36], tag, fill="", outline=color,
          width=max(2, s // 10), joinstyle="round")
    c.create_line(cx, cy - s * .12, cx, cy + s * .1, fill=color, width=max(2, s // 10), capstyle="round", tags=tag)
    c.create_oval(cx - 1.5, cy + s * .2, cx + 1.5, cy + s * .2 + 3, fill=color, outline=color, tags=tag)


def play(c, cx, cy, s, color, tag, bg):
    _poly(c, [cx - s * .22, cy - s * .32, cx + s * .36, cy, cx - s * .22, cy + s * .32], tag, fill=color, outline=color,
          joinstyle="round")


def chip(c, cx, cy, s, color, tag, bg):
    r = s * .3
    c.create_rectangle(cx - r, cy - r, cx + r, cy + r, outline=color, width=2, tags=tag)
    c.create_rectangle(cx - r * .45, cy - r * .45, cx + r * .45, cy + r * .45, fill=color, outline=color, tags=tag)
    for k in (-.5, 0, .5):
        for sx, sy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            px, py = cx + (r * k if sy else sx * r), cy + (r * k if sx else sy * r)
            c.create_line(px, py, px + sx * s * .14, py + sy * s * .14, fill=color, width=2, tags=tag)


def cube(c, cx, cy, s, color, tag, bg):
    r = s * .36
    pts = [(math.cos(math.radians(a)) * r, math.sin(math.radians(a)) * r) for a in range(30, 390, 60)]
    _poly(c, [v for p in pts for v in (cx + p[0], cy + p[1])], tag, fill="", outline=color, width=2, joinstyle="round")
    for p in (pts[1], pts[3], pts[5]):
        c.create_line(cx, cy, cx + p[0], cy + p[1], fill=color, width=1, tags=tag)


def star(c, cx, cy, s, color, tag, bg):
    pts = []
    for i in range(10):
        rr = s * (.42 if i % 2 == 0 else .18)
        a = math.radians(-90 + 36 * i)
        pts += [cx + rr * math.cos(a), cy + rr * math.sin(a)]
    _poly(c, pts, tag, fill=color, outline=color)


def eject(c, cx, cy, s, color, tag, bg):
    _poly(c, [cx, cy - s * .34, cx + s * .36, cy + s * .06, cx - s * .36, cy + s * .06], tag, fill=color, outline=color)
    c.create_rectangle(cx - s * .36, cy + s * .2, cx + s * .36, cy + s * .34, fill=color, outline=color, tags=tag)


def sparkle(c, cx, cy, s, color, tag, bg):
    r = s * .42
    _poly(c, [cx, cy - r, cx + r * .22, cy - r * .22, cx + r, cy, cx + r * .22, cy + r * .22, cx, cy + r,
              cx - r * .22, cy + r * .22, cx - r, cy, cx - r * .22, cy - r * .22], tag, fill=color, outline=color)


ICONS = {f.__name__: f for f in (disc, folder, check, cross, shield, drive, download, warning, play, chip, cube, star,
                                  eject, sparkle)}
FAMILY_ICON = {"vc": "chip", "directx": "cube", "dotnet-fx": "cube", "dotnet-desktop": "cube"}


def draw(canvas, name: str, cx: float, cy: float, size: float, color: str, tag: str = "icon", bg: str = "#171a21"):
    ICONS.get(name, sparkle)(canvas, cx, cy, size, color, tag, bg)
