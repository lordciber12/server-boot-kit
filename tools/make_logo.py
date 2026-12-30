"""Render assets/logo.png with the project's pure-Python rasteriser (no Pillow needed).

Usage: python tools/make_logo.py [output.png] [size]
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

from server_boot_kit.gui.icon import logo_png    # noqa: E402


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    out = argv[0] if argv else os.path.join(ROOT, "assets", "logo.png")
    size = int(argv[1]) if len(argv) > 1 else 512
    data = logo_png(size)
    with open(out, "wb") as fh:
        fh.write(data)
    print("wrote %s (%d bytes, %dx%d)" % (out, len(data), size, size))
    return 0


if __name__ == "__main__":
    sys.exit(main())
