"""Simple original distro marks drawn on a Canvas (no trademarked artwork, no tkinter import).

Each drawer paints into a unit box (-1..1) scaled to ``size`` and centred on (cx, cy).
"""
import math

BRAND = {"ubuntu": "#e95420", "debian": "#d70a53", "rocky": "#10b981", "almalinux": "#2aa7e0"}
KEYS = tuple(sorted(BRAND))


def _pt(cx, cy, k, x, y):
    return (cx + x * k, cy + y * k)


def _ring(c, cx, cy, k, r, col, w, tag):
    c.create_oval(cx - r * k, cy - r * k, cx + r * k, cy + r * k, outline=col, width=w, tags=tag)


def _dot(c, cx, cy, k, x, y, r, col, tag):
    px, py = _pt(cx, cy, k, x, y)
    c.create_oval(px - r * k, py - r * k, px + r * k, py + r * k, fill=col, outline=col, tags=tag)


def _ubuntu(c, cx, cy, k, col, bg, w, tag):
    _ring(c, cx, cy, k, 0.62, col, w, tag)
    for a in (90, 210, 330):
        rad = math.radians(a)
        _dot(c, cx, cy, k, 0.62 * math.cos(rad), -0.62 * math.sin(rad), 0.2, col, tag)


def _debian(c, cx, cy, k, col, bg, w, tag):
    pts = []
    for i in range(0, 121):
        t = i / 120.0
        a = 1.0 + t * 4.6 * math.pi
        r = 0.08 + 0.85 * t
        pts.extend(_pt(cx, cy, k, r * math.cos(a), r * math.sin(a)))
    c.create_line(*pts, fill=col, width=w, smooth=True, capstyle="round", tags=tag)


def _rocky(c, cx, cy, k, col, bg, w, tag):
    _dot(c, cx, cy, k, 0, 0, 0.9, col, tag)
    peaks = [(-0.6, 0.45), (-0.2, -0.3), (0.05, 0.1), (0.3, -0.5), (0.65, 0.45)]
    pts = []
    for x, y in peaks:
        pts.extend(_pt(cx, cy, k, x, y))
    c.create_polygon(*pts, fill=bg, outline=bg, tags=tag)


def _almalinux(c, cx, cy, k, col, bg, w, tag):
    for x, y, shade in ((-0.42, -0.42, 1.0), (0.42, -0.42, 0.75), (-0.42, 0.42, 0.75), (0.42, 0.42, 1.0)):
        r = 0.38
        px, py = _pt(cx, cy, k, x, y)
        c.create_oval(px - r * k, py - r * k, px + r * k, py + r * k,
                      fill=col if shade == 1.0 else bg, outline=col, width=w, tags=tag)


DRAWERS = {"ubuntu": _ubuntu, "debian": _debian, "rocky": _rocky, "almalinux": _almalinux}


def draw(canvas, key, cx, cy, size=56, color=None, bg="#1a212d", tag=None):
    """Draw the mark for ``key``; unknown keys raise KeyError."""
    DRAWERS[key](canvas, cx, cy, size / 2.0, color or BRAND[key], bg, max(2.0, size / 14.0), tag or ())
