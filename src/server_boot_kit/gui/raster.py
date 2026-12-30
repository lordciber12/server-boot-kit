"""Tiny pure-Python anti-aliased rasteriser + PNG encoder (no Pillow).

Shapes are described by signed distance functions (negative = inside); the
pixel coverage is derived from the distance, which gives smooth edges without
supersampling.  Used by ``tools/make_logo.py`` and ``gui/icon.py``.
"""
import math
import struct
import zlib


# ---- signed distance functions -------------------------------------------------

def sd_rrect(cx, cy, hw, hh, r):
    """Rounded rectangle (half sizes hw, hh; corner radius r)."""
    r = min(r, hw, hh)

    def f(x, y):
        qx = abs(x - cx) - hw + r
        qy = abs(y - cy) - hh + r
        return math.hypot(max(qx, 0.0), max(qy, 0.0)) + min(max(qx, qy), 0.0) - r
    return f


def sd_circle(cx, cy, r):
    return lambda x, y: math.hypot(x - cx, y - cy) - r


def sd_segment(ax, ay, bx, by, r):
    """Capsule: a line with round caps and half-width r."""
    dx, dy = bx - ax, by - ay
    ll = dx * dx + dy * dy

    def f(x, y):
        h = 0.0 if ll == 0 else max(0.0, min(1.0, ((x - ax) * dx + (y - ay) * dy) / ll))
        return math.hypot(x - ax - dx * h, y - ay - dy * h) - r
    return f


def sd_polygon(points):
    pts = list(points)
    n = len(pts)

    def f(x, y):
        d = float("inf")
        inside = False
        j = n - 1
        for i in range(n):
            xi, yi = pts[i]
            xj, yj = pts[j]
            ex, ey = xj - xi, yj - yi
            wx, wy = x - xi, y - yi
            ll = ex * ex + ey * ey
            h = 0.0 if ll == 0 else max(0.0, min(1.0, (wx * ex + wy * ey) / ll))
            d = min(d, math.hypot(wx - ex * h, wy - ey * h))
            if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
                inside = not inside
            j = i
        return -d if inside else d
    return f


def outline(sdf, width):
    """Turn a filled shape into a stroke of the given width, centred on its edge."""
    half = width / 2.0
    return lambda x, y: abs(sdf(x, y)) - half


# ---- paints --------------------------------------------------------------------

def _hex(c):
    c = c.lstrip("#")
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))


def solid(color, alpha=1.0):
    r, g, b = _hex(color) if isinstance(color, str) else color
    return lambda x, y: (r, g, b, alpha)


def linear_gradient(c1, c2, p0, p1, alpha=1.0):
    a, b = _hex(c1), _hex(c2)
    dx, dy = p1[0] - p0[0], p1[1] - p0[1]
    ll = (dx * dx + dy * dy) or 1.0

    def paint(x, y):
        t = max(0.0, min(1.0, ((x - p0[0]) * dx + (y - p0[1]) * dy) / ll))
        return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t,
                a[2] + (b[2] - a[2]) * t, alpha)
    return paint


# ---- image ---------------------------------------------------------------------

class Image(object):
    """RGBA 8-bit raster; pixels are composited with source-over."""

    def __init__(self, width, height):
        self.width, self.height = int(width), int(height)
        self.data = bytearray(self.width * self.height * 4)     # transparent black

    def fill_shape(self, sdf, paint, bbox):
        """Composite ``paint`` through ``sdf``; ``bbox`` = (x0, y0, x1, y1) bound (with margin)."""
        x0 = max(0, int(math.floor(bbox[0])))
        y0 = max(0, int(math.floor(bbox[1])))
        x1 = min(self.width, int(math.ceil(bbox[2])))
        y1 = min(self.height, int(math.ceil(bbox[3])))
        w, data = self.width, self.data
        for py in range(y0, y1):
            row = py * w
            for px in range(x0, x1):
                cov = 0.5 - sdf(px + 0.5, py + 0.5)
                if cov <= 0.0:
                    continue
                if cov > 1.0:
                    cov = 1.0
                r, g, b, a = paint(px + 0.5, py + 0.5)
                sa = cov * a
                if sa <= 0.0:
                    continue
                i = (row + px) * 4
                da = data[i + 3] / 255.0
                oa = sa + da * (1 - sa)
                for k, s in enumerate((r, g, b)):
                    d = data[i + k]
                    data[i + k] = int(round((s * sa + d * da * (1 - sa)) / oa))
                data[i + 3] = int(round(oa * 255))

    def to_png(self):
        return encode_png(self.width, self.height, bytes(self.data))


def encode_png(width, height, rgba):
    """Encode 8-bit RGBA pixels (len == w*h*4) as a PNG file."""
    if len(rgba) != width * height * 4:
        raise ValueError("pixel buffer size mismatch")
    stride = width * 4
    raw = b"".join(b"\x00" + rgba[y * stride:(y + 1) * stride] for y in range(height))

    def chunk(kind, body):
        return (struct.pack(">I", len(body)) + kind + body
                + struct.pack(">I", zlib.crc32(kind + body) & 0xFFFFFFFF))
    return (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 9))
            + chunk(b"IEND", b""))
