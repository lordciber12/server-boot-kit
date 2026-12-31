"""Capture REAL screenshots of the Review and USB pages with SIMULATED data (sample key and hash, fake devices).

Needs tkinter, a display and ImageMagick's `import`:
    xvfb-run -a -s "-screen 0 1000x640x24" python tools/screenshot_review_usb.py docs/screenshots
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
from server_boot_kit.devices import Device                          # noqa: E402
from server_boot_kit.gui.app import Shell, load_tk                  # noqa: E402
from server_boot_kit.gui.pages.usb import UsbPage                   # noqa: E402
from server_boot_kit.gui.wizard import WizardController, WizardState  # noqa: E402
from tests.helpers import make_key                                  # noqa: E402  (synthetic, non-secret key)

GB = 1000 ** 3
FAKE_HASH = "$6$saltsalt$" + "Ab3./" * 17                         # not a real password hash


def fake_devices():
    return [Device("/dev/sda", "linux", 500 * GB, model="Samsung SSD", transport="sata", system_reasons=["mounted:/"]),
            Device("/dev/sdb", "linux", 16 * GB, vendor="SanDisk", model="Cruzer Blade", transport="usb",
                   removable=True),
            Device("/dev/sdc", "linux", 64 * GB, vendor="Kingston", model="DataTraveler", transport="usb",
                   removable=True)]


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
    UsbPage.lister = staticmethod(fake_devices)
    state = WizardState(distro="ubuntu", iso_path="/home/demo/Downloads/ubuntu-24.04.3-live-server-amd64.iso",
                        iso_verified=True, iso_check=verify.CHECKSUM_VERIFIED, hostname="web01", username="tony",
                        ssh_keys=[make_key(comment="tony@laptop")], password_hash=FAKE_HASH,
                        timezone="Europe/Madrid", keyboard="es")
    shell = Shell(tk, root, WizardController(state, environ={"SERVER_BOOT_KIT_SIMULATE": "1"}), "en", animate=False)
    root.geometry("1000x640+0+0")
    for _ in range(3):
        shell.go_next()
    pump(root, 1.0)
    codes = [subprocess.call([grab, "-window", "root", os.path.join(out, "page-4-review.png")])]
    shell.go_next()
    shell.pages["usb"].select("/dev/sdb")
    pump(root, 1.0)
    codes.append(subprocess.call([grab, "-window", "root", os.path.join(out, "page-5-usb.png")]))
    print("current page:", shell.current, "| selected:", state.device, "| exit codes:", codes)
    root.destroy()
    return 0 if shell.current == "usb" and not any(codes) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
