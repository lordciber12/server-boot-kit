"""Capture a REAL screenshot of the widget gallery (needs tkinter, a display and ImageMagick's `import`).

    xvfb-run -a -s "-screen 0 1020x700x24" python tools/screenshot_demo.py docs/screenshots/widgets.png
"""
import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

from server_boot_kit.gui.app import load_tk          # noqa: E402
from server_boot_kit.gui.demo import build_gallery   # noqa: E402


def main(argv):
    out = argv[0] if argv else os.path.join(ROOT, "docs", "screenshots", "widgets.png")
    grab = shutil.which("import")
    if not grab:
        print("ImageMagick 'import' not found", file=sys.stderr)
        return 1
    tk, root = load_tk()
    build_gallery(tk, root)
    root.geometry("1020x700+0+0")
    code = []

    def shoot():
        root.update()
        code.append(subprocess.call([grab, "-window", "root", out]))
        root.destroy()

    root.after(1800, shoot)
    root.mainloop()
    print("wrote %s (exit %s)" % (out, code))
    return code[0] if code else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
