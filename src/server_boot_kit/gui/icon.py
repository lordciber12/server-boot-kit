"""Logo / window-icon rendering with the pure-Python rasteriser (no Pillow).

The geometry below is in a 512x512 design space and mirrors ``assets/logo.svg``:
a server rack (three slabs), a boot arrow pointing up into it, and a USB stick,
teal (#19d3c5) to violet (#7c5cff) on dark (#0e1117).
"""
from . import raster as R

TEAL = "#19d3c5"
VIOLET = "#7c5cff"
DARK = "#0e1117"
DESIGN = 512.0


def render_logo(size=512, background=True):
    """Return a :class:`raster.Image` of the logo at ``size`` x ``size`` pixels."""
    s = size / DESIGN
    img = R.Image(size, size)
    grad = R.linear_gradient(TEAL, VIOLET, (96 * s, 64 * s), (416 * s, 448 * s))
    grad_soft = R.linear_gradient(TEAL, VIOLET, (96 * s, 64 * s), (416 * s, 448 * s), alpha=0.55)

    def box(cx, cy, hw, hh, m=2.0):
        return ((cx - hw) * s - m, (cy - hh) * s - m, (cx + hw) * s + m, (cy + hh) * s + m)

    if background:
        img.fill_shape(R.sd_rrect(256 * s, 256 * s, 256 * s, 256 * s, 112 * s),
                       R.solid(DARK), (0, 0, size, size))
        img.fill_shape(R.outline(R.sd_rrect(256 * s, 256 * s, 249 * s, 249 * s, 108 * s), 6 * s),
                       grad_soft, (0, 0, size, size))
    for cy in (100, 166, 232):                                   # server rack
        img.fill_shape(R.outline(R.sd_rrect(256 * s, cy * s, 124 * s, 26 * s, 13 * s), 9 * s),
                       grad, box(256, cy, 130, 32))
        img.fill_shape(R.sd_circle(166 * s, cy * s, 7 * s), grad, box(166, cy, 9, 9))
        img.fill_shape(R.sd_segment(206 * s, cy * s, 340 * s, cy * s, 3.5 * s), grad_soft,
                       box(273, cy, 72, 8))
    img.fill_shape(R.sd_segment(256 * s, 318 * s, 256 * s, 366 * s, 9 * s), grad,   # boot arrow
                   box(256, 342, 14, 36))
    img.fill_shape(R.sd_polygon([(256 * s, 280 * s), (222 * s, 324 * s), (290 * s, 324 * s)]),
                   grad, box(256, 302, 40, 28))
    img.fill_shape(R.sd_rrect(300 * s, 418 * s, 92 * s, 36 * s, 16 * s), grad,      # USB stick
                   box(300, 418, 98, 42))
    img.fill_shape(R.outline(R.sd_rrect(166 * s, 418 * s, 44 * s, 24 * s, 8 * s), 9 * s), grad,
                   box(166, 418, 50, 30))
    for x in (150, 182):
        img.fill_shape(R.sd_circle(x * s, 418 * s, 5.5 * s), grad, box(x, 418, 8, 8))
    img.fill_shape(R.sd_circle(352 * s, 418 * s, 8 * s), R.solid(DARK), box(352, 418, 10, 10))
    return img


def logo_png(size=512, background=True):
    return render_logo(size, background).to_png()


def window_icon_png(size=64):
    """PNG bytes for the window icon (generated at runtime, nothing shipped)."""
    return logo_png(size)
