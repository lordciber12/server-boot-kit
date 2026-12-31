"""Capture a REAL screenshot of the Write page (mid-run) with SIMULATED data: fake devices, sample key and hash,
a fake ISO path.  Nothing is executed (simulation) and nothing is written anywhere except the PNG.

Needs tkinter, a display and ImageMagick's `import`:
    xvfb-run -a -s "-screen 0 1000x640x24" python tools/screenshot_write.py docs/screenshots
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
from server_boot_kit.gui.pages.usb import UsbPage                   # noqa: E402
from server_boot_kit.gui.pages.write import WritePage               # noqa: E402
from server_boot_kit.gui.wizard import WizardController, WizardState  # noqa: E402
from tests.helpers import make_key                                  # noqa: E402  (synthetic, non-secret key)
from tools.screenshot_review_usb import FAKE_HASH, fake_devices, pump  # noqa: E402


def main(argv):
    out = argv[0] if argv else os.path.join(ROOT, "docs", "screenshots")
    grab = shutil.which("import")
    if not grab:
        print("ImageMagick 'import' not found", file=sys.stderr)
        return 1
    tk, root = load_tk()
    UsbPage.lister = staticmethod(fake_devices)
    UsbPage.asker = staticmethod(lambda device_id, detail: device_id)
    WritePage.options = {"pace": 0.6}
    state = WizardState(distro="ubuntu", iso_path="/home/demo/Downloads/ubuntu-24.04.3-live-server-amd64.iso",
                        iso_verified=True, iso_check=verify.CHECKSUM_VERIFIED, hostname="web01", username="tony",
                        ssh_keys=[make_key(comment="tony@laptop")], password_hash=FAKE_HASH,
                        timezone="Europe/Madrid", keyboard="es")
    ctl = WizardController(state, environ={"SERVER_BOOT_KIT_SIMULATE": "1"})
    shell = Shell(tk, root, ctl, "en", animate=False)
    root.geometry("1000x640+0+0")
    for _ in range(4):
        shell.go_next()
    shell.pages["usb"].select("/dev/sdb")
    shell.go_next()
    page = shell.pages["write"]
    page.on_start()
    end = time.monotonic() + 30
    while ctl.progress.completed < 7 and time.monotonic() < end:
        pump(root, 0.05)
    pump(root, 0.8)                         # let the bar glide to its target
    code = subprocess.call([grab, "-window", "root", os.path.join(out, "page-6-write.png")])
    print("current page:", shell.current, "| state:", page.wc.state, "| done steps: %d/%d" % (
        ctl.progress.completed, ctl.progress.total), "| exit code:", code)
    ok = shell.current == "write" and page.wc.state == "running" and code == 0
    page.on_cancel()
    pump(root, 1.5)
    root.destroy()
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
