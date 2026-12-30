"""Capture REAL screenshots of the ISO and Identity pages with SIMULATED data (fake downloader, sample key).

Needs tkinter, a display and ImageMagick's `import`:
    xvfb-run -a -s "-screen 0 1000x640x24" python tools/screenshot_pages.py docs/screenshots
"""
import os
import shutil
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "src"))

from server_boot_kit import verify                                  # noqa: E402
from server_boot_kit.gui.app import Shell, load_tk                  # noqa: E402
from server_boot_kit.gui.wizard import WizardController             # noqa: E402
from tests.helpers import make_key                                  # noqa: E402  (synthetic, non-secret key)

FAKE_SHA = "0123456789abcdef" * 4


def fake_downloader(req, progress, cancelled):
    progress("download", 100, 100)
    return ("/home/demo/Downloads/ubuntu-24.04.3-live-server-amd64.iso",
            verify.VerifyResult(verify.CHECKSUM_VERIFIED, FAKE_SHA, "simulated"))


def pump(root, seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        root.update()
        time.sleep(0.01)


def main(argv):
    out = argv[0] if argv else os.path.join(ROOT, "docs", "screenshots")
    grab = shutil.which("import")
    if not grab:
        print("ImageMagick 'import' not found", file=sys.stderr)
        return 1
    tk, root = load_tk()
    shell = Shell(tk, root, WizardController(environ={"SERVER_BOOT_KIT_SIMULATE": "1"}), "en", animate=False)
    root.geometry("1000x640+0+0")
    shell.pages["welcome"].select("ubuntu")
    shell.go_next()
    page = shell.pages["iso"]
    page.ic.downloader = fake_downloader
    page.dl_btn.invoke()
    while page.ic.running:
        pump(root, 0.05)
    pump(root, 1.5)
    codes = [subprocess.call([grab, "-window", "root", os.path.join(out, "page-2-iso.png")])]
    shell.go_next()
    page = shell.pages["identity"]
    for name, value in (("hostname", "web01"), ("username", "tony"), ("timezone", "Europe/Madrid"),
                        ("keyboard", "es"), ("password", "demo-password-1"), ("password2", "demo-password-1")):
        page.vars[name].set(value)
    page.keys.insert("1.0", make_key(comment="tony@laptop"))
    page.mode_var.set("static")
    page.changed("mode", "static")
    for name, value in (("address", "192.168.1.20/24"), ("gateway", "192.168.1.1"), ("dns", "1.1.1.1, 9.9.9.9")):
        page.vars[name].set(value)
    pump(root, 1.5)
    print("identity status:", page.status.cget("text"), "| keys:", page.keys_status.cget("text"))
    codes.append(subprocess.call([grab, "-window", "root", os.path.join(out, "page-3-identity.png")]))
    root.destroy()
    print("exit codes:", codes)
    return max(codes)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
