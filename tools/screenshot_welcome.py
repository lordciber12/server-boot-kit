"""Capture a REAL screenshot of the Welcome page (simulation mode, Ubuntu pre-selected).

Needs tkinter, a display and ImageMagick's `import`:
    xvfb-run -a -s "-screen 0 1000x640x24" python tools/screenshot_welcome.py docs/screenshots/page-1-welcome.png
"""
import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

from server_boot_kit.gui.app import Shell, load_tk                 # noqa: E402
from server_boot_kit.gui.wizard import WizardController            # noqa: E402


def main(argv):
    out = argv[0] if argv else os.path.join(ROOT, "docs", "screenshots", "page-1-welcome.png")
    grab = shutil.which("import")
    if not grab:
        print("ImageMagick 'import' not found", file=sys.stderr)
        return 1
    tk, root = load_tk()
    ctl = WizardController(environ={"SERVER_BOOT_KIT_SIMULATE": "1"})
    shell = Shell(tk, root, ctl, "en", animate=False)
    shell.pages["welcome"].select("ubuntu")
    root.geometry("1000x640+0+0")
    code = []

    def shoot():
        root.update()
        code.append(subprocess.call([grab, "-window", "root", out]))
        root.destroy()

    root.after(1500, shoot)
    root.mainloop()
    print("wrote %s (exit %s)" % (out, code))
    return code[0] if code else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
