"""Easing functions, colour blending and a tiny tween.  Pure, no tkinter."""
import math


def clamp(x, lo=0.0, hi=1.0):
    return lo if x < lo else hi if x > hi else x


def lerp(a, b, t):
    return a + (b - a) * t


def linear(t):
    return clamp(t)


def ease_in_quad(t):
    t = clamp(t)
    return t * t


def ease_out_quad(t):
    t = clamp(t)
    return 1 - (1 - t) * (1 - t)


def ease_in_out_quad(t):
    t = clamp(t)
    return 2 * t * t if t < 0.5 else 1 - ((-2 * t + 2) ** 2) / 2


def ease_out_cubic(t):
    t = clamp(t)
    return 1 - (1 - t) ** 3


def ease_in_out_cubic(t):
    t = clamp(t)
    return 4 * t * t * t if t < 0.5 else 1 - ((-2 * t + 2) ** 3) / 2


def ease_out_expo(t):
    t = clamp(t)
    return 1.0 if t >= 1 else 1 - 2 ** (-10 * t)


def ease_out_back(t):
    """Slight overshoot; ends exactly at 1."""
    t = clamp(t)
    c1 = 1.70158
    c3 = c1 + 1
    return 1 + c3 * (t - 1) ** 3 + c1 * (t - 1) ** 2


def ease_in_out_sine(t):
    return -(math.cos(math.pi * clamp(t)) - 1) / 2


EASINGS = {
    "linear": linear, "in_quad": ease_in_quad, "out_quad": ease_out_quad,
    "in_out_quad": ease_in_out_quad, "out_cubic": ease_out_cubic,
    "in_out_cubic": ease_in_out_cubic, "out_expo": ease_out_expo,
    "out_back": ease_out_back, "in_out_sine": ease_in_out_sine,
}


def hex_to_rgb(color):
    """'#rrggbb' or '#rgb' -> (r, g, b) ints."""
    c = color.strip().lstrip("#")
    if len(c) == 3:
        c = "".join(ch * 2 for ch in c)
    if len(c) != 6:
        raise ValueError("bad colour %r" % color)
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))


def rgb_to_hex(rgb):
    return "#%02x%02x%02x" % tuple(int(round(clamp(v, 0, 255))) for v in rgb)


def blend(c1, c2, t):
    """Blend two hex colours; t=0 -> c1, t=1 -> c2 (t is clamped)."""
    t = clamp(t)
    a, b = hex_to_rgb(c1), hex_to_rgb(c2)
    return rgb_to_hex(tuple(lerp(x, y, t) for x, y in zip(a, b)))


def gradient(c1, c2, n):
    """``n`` colours from c1 to c2 inclusive (n >= 1)."""
    if n < 1:
        return []
    if n == 1:
        return [rgb_to_hex(hex_to_rgb(c1))]
    return [blend(c1, c2, i / float(n - 1)) for i in range(n)]


def with_alpha(fg, bg, alpha):
    """Fake transparency on a flat background (Tk has no alpha): fg over bg."""
    return blend(bg, fg, alpha)


def approach(current, target, dt, speed=10.0, eps=0.0005):
    """Exponential smoothing step (frame-rate independent); snaps when close."""
    if abs(target - current) <= eps:
        return target
    k = 1 - math.exp(-speed * max(dt, 0.0))
    nxt = current + (target - current) * k
    return target if abs(target - nxt) <= eps else nxt


class Tween(object):
    """Time-driven value from ``start`` to ``end`` over ``duration`` seconds.

    The caller supplies time, so it is deterministic and testable:
    ``tw.value(now)``.  ``retarget`` restarts smoothly from the current value.
    """

    def __init__(self, start, end, duration, easing=ease_out_cubic, t0=0.0):
        self.start, self.end = float(start), float(end)
        self.duration = max(float(duration), 1e-9)
        self.easing = easing
        self.t0 = float(t0)

    def progress(self, now):
        return clamp((now - self.t0) / self.duration)

    def value(self, now):
        return lerp(self.start, self.end, self.easing(self.progress(now)))

    def finished(self, now):
        return now - self.t0 >= self.duration

    def retarget(self, end, now, duration=None):
        self.start = self.value(now)
        self.end = float(end)
        self.t0 = float(now)
        if duration is not None:
            self.duration = max(float(duration), 1e-9)
