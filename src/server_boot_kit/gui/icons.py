"""Vector icons drawn on a tk Canvas (or anything with the same ``create_*`` methods).

Each icon is drawn in a unit box (-1..1) scaled to ``size`` pixels and centred on
(cx, cy); every item gets ``tag`` so callers can recolour/delete it.  No tkinter import.
"""
import math

NAMES = ("usb", "server", "check", "warning", "download", "key", "network", "disk", "arrow", "globe")


class _Pen(object):
    def __init__(self, canvas, cx, cy, size, color, width, tag):
        self.c, self.cx, self.cy = canvas, cx, cy
        self.k = size / 2.0
        self.color = color
        self.w = max(1.0, width)
        self.tags = (tag,) if tag else ()
        self.ids = []

    def _add(self, item):
        self.ids.append(item)
        return item

    def p(self, x, y):
        return (self.cx + x * self.k, self.cy + y * self.k)

    def line(self, *pts):
        flat = [v for x, y in pts for v in self.p(x, y)]
        return self._add(self.c.create_line(
            *flat, fill=self.color, width=self.w, capstyle="round", joinstyle="round",
            tags=self.tags))

    def rect(self, x0, y0, x1, y1, fill=False, r=0.0):
        pts = rounded_points(self.p(x0, y0), self.p(x1, y1), r * self.k)
        if fill:
            return self._add(self.c.create_polygon(
                *pts, fill=self.color, outline=self.color, smooth=True, tags=self.tags))
        return self._add(self.c.create_polygon(
            *pts, fill="", outline=self.color, width=self.w, smooth=True, tags=self.tags))

    def oval(self, cx, cy, rx, ry=None, fill=False):
        ry = rx if ry is None else ry
        x0, y0 = self.p(cx - rx, cy - ry)
        x1, y1 = self.p(cx + rx, cy + ry)
        if fill:
            return self._add(self.c.create_oval(
                x0, y0, x1, y1, fill=self.color, outline=self.color, tags=self.tags))
        return self._add(self.c.create_oval(
            x0, y0, x1, y1, outline=self.color, width=self.w, tags=self.tags))

    def arc(self, cx, cy, rx, ry, start, extent):
        x0, y0 = self.p(cx - rx, cy - ry)
        x1, y1 = self.p(cx + rx, cy + ry)
        return self._add(self.c.create_arc(
            x0, y0, x1, y1, start=start, extent=extent, style="arc", outline=self.color,
            width=self.w, tags=self.tags))

    def poly(self, *pts):
        flat = [v for x, y in pts for v in self.p(x, y)]
        return self._add(self.c.create_polygon(
            *flat, fill="", outline=self.color, width=self.w, joinstyle="round", tags=self.tags))


def rounded_points(p0, p1, r):
    """Point list for ``create_polygon(smooth=True)`` that draws a rounded rectangle."""
    (x0, y0), (x1, y1) = p0, p1
    r = max(0.0, min(r, abs(x1 - x0) / 2.0, abs(y1 - y0) / 2.0))
    return [x0 + r, y0, x0 + r, y0, x1 - r, y0, x1 - r, y0, x1, y0, x1, y0 + r, x1, y0 + r,
            x1, y1 - r, x1, y1 - r, x1, y1, x1 - r, y1, x1 - r, y1, x0 + r, y1, x0 + r, y1,
            x0, y1, x0, y1 - r, x0, y1 - r, x0, y0 + r, x0, y0 + r, x0, y0]


def _usb(p):
    p.rect(-0.4, -0.05, 0.4, 0.95, r=0.14)                 # body
    p.rect(-0.22, -0.95, 0.22, -0.05)                      # plug
    p.oval(-0.08, -0.55, 0.045, fill=True)
    p.oval(0.08, -0.55, 0.045, fill=True)
    p.line((0, 0.3), (0, 0.6))


def _server(p):
    for y in (-0.8, -0.2, 0.4):
        p.rect(-0.85, y, 0.85, y + 0.5, r=0.14)
        p.oval(-0.55, y + 0.25, 0.06, fill=True)
        p.line((-0.2, y + 0.25), (0.45, y + 0.25))


def _check(p):
    p.line((-0.7, 0.05), (-0.25, 0.55), (0.75, -0.55))


def _warning(p):
    p.poly((0, -0.85), (0.9, 0.75), (-0.9, 0.75))
    p.line((0, -0.3), (0, 0.25))
    p.oval(0, 0.5, 0.06, fill=True)


def _download(p):
    p.line((0, -0.85), (0, 0.4))
    p.line((-0.5, -0.1), (0, 0.45), (0.5, -0.1))
    p.line((-0.8, 0.85), (0.8, 0.85))


def _key(p):
    p.oval(-0.4, -0.4, 0.38)
    p.line((-0.12, -0.12), (0.85, 0.85))
    p.line((0.45, 0.45), (0.7, 0.2))
    p.line((0.7, 0.7), (0.9, 0.5))


def _network(p):
    p.line((0, -0.45), (-0.6, 0.55))
    p.line((0, -0.45), (0.6, 0.55))
    p.line((-0.6, 0.55), (0.6, 0.55))
    p.oval(0, -0.55, 0.22, fill=True)
    p.oval(-0.65, 0.6, 0.22, fill=True)
    p.oval(0.65, 0.6, 0.22, fill=True)


def _disk(p):
    p.oval(0, -0.55, 0.8, 0.3)
    p.line((-0.8, -0.55), (-0.8, 0.55))
    p.line((0.8, -0.55), (0.8, 0.55))
    p.arc(0, 0.55, 0.8, 0.3, 180, 180)
    p.arc(0, 0.0, 0.8, 0.3, 180, 180)


def _arrow(p):
    p.line((-0.8, 0), (0.8, 0))
    p.line((0.2, -0.6), (0.8, 0), (0.2, 0.6))


def _globe(p):
    p.oval(0, 0, 0.85)
    p.oval(0, 0, 0.38, 0.85)
    p.line((-0.85, 0), (0.85, 0))
    p.arc(0, -0.55, 0.75, 0.3, 200, 140)
    p.arc(0, 0.55, 0.75, 0.3, 20, 140)


ICONS = {
    "usb": _usb, "server": _server, "check": _check, "warning": _warning,
    "download": _download, "key": _key, "network": _network, "disk": _disk,
    "arrow": _arrow, "globe": _globe,
}


def draw(canvas, name, cx, cy, size=24, color="#ffffff", width=None, tag=None):
    """Draw icon ``name``; returns the list of canvas item ids it created."""
    if name not in ICONS:
        raise KeyError("unknown icon %r" % name)
    pen = _Pen(canvas, cx, cy, size, color, size / 12.0 if width is None else width, tag)
    ICONS[name](pen)
    return pen.ids
