"""Generate the hand-authored wizard mockups docs/mockups/page-N-*.svg (no dependencies).

They mirror the layout and the palette of the real GUI (``server_boot_kit.gui.theme``) but are
ILLUSTRATIONS drawn by this script, never screenshots; every SVG carries that label in its footer.
Run:  python tools/make_mockups.py
"""
import os
from xml.sax.saxutils import escape as esc

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "docs", "mockups")
C = dict(bg="#0e1117", surface="#151a23", card="#1a212d", border="#273142", text="#e6edf3", muted="#8b98a9",
         faint="#556072", teal="#19d3c5", violet="#7c5cff", ok="#2ecc71", warn="#f5a524", error="#ff5d5d",
         on="#06121a")
STEPS = [("welcome", "Welcome"), ("iso", "Server ISO"), ("identity", "Identity & access"), ("review", "Review"),
         ("usb", "USB stick"), ("write", "Write"), ("done", "Done")]
FONT = "Segoe UI, DejaVu Sans, Arial, sans-serif"
MONO = "Consolas, DejaVu Sans Mono, monospace"
X0 = 286


class S(object):
    def __init__(self):
        self.p = []

    def add(self, x):
        self.p.append(x)

    def rect(self, x, y, w, h, fill="none", stroke=None, r=0, sw=1, extra=""):
        self.add('<rect x="%s" y="%s" width="%s" height="%s" rx="%s" fill="%s"%s %s/>' % (
            x, y, w, h, r, fill, (' stroke="%s" stroke-width="%s"' % (stroke, sw)) if stroke else "", extra))

    def text(self, x, y, t, size=11, fill=None, weight="normal", mono=False, anchor="start"):
        self.add('<text x="%s" y="%s" font-size="%s" fill="%s" font-weight="%s" font-family="%s" '
                 'text-anchor="%s">%s</text>' % (x, y, size, fill or C["text"], weight,
                                                 MONO if mono else FONT, anchor, esc(t)))

    def circle(self, cx, cy, r, fill="none", stroke=None, sw=2):
        self.add('<circle cx="%s" cy="%s" r="%s" fill="%s"%s/>' % (
            cx, cy, r, fill, (' stroke="%s" stroke-width="%s"' % (stroke, sw)) if stroke else ""))

    def btn(self, x, y, w, h, label, primary=True, enabled=True):
        if primary:
            self.rect(x, y, w, h, "url(#g)" if enabled else C["card"], r=h / 2,
                      extra='opacity="%s"' % (1 if enabled else .5))
            self.text(x + w / 2, y + h / 2 + 4, label, 12, C["on"] if enabled else C["muted"], "bold",
                      anchor="middle")
        else:
            self.rect(x, y, w, h, C["card"], C["border"], r=h / 2)
            self.text(x + w / 2, y + h / 2 + 4, label, 12, C["text"], "bold", anchor="middle")

    def chip(self, x, y, label, kind="ok"):
        w = 7 * len(label) + 22
        self.rect(x, y, w, 20, C["card"], C[kind], r=10)
        self.text(x + 11, y + 14, label, 10, C[kind], "bold")
        return w

    def entry(self, x, y, w, value="", h=28, mono=False, fg=None):
        self.rect(x, y, w, h, C["card"], C["border"], r=4)
        self.text(x + 8, y + h / 2 + 4, value, 11, fg or C["text"], mono=mono)

    def label(self, x, y, t):
        self.text(x, y, t, 10, C["muted"])

    def card(self, x, y, w, h, selected=False):
        self.rect(x, y, w, h, C["card"], C["violet"] if selected else C["border"], r=8, sw=2 if selected else 1)

    def radio(self, x, y, on):
        self.circle(x, y, 6, "none", C["teal"] if on else C["muted"])
        if on:
            self.circle(x, y, 3, C["teal"])

    def toggle(self, x, y):
        self.rect(x, y, 36, 18, C["warn"], r=9)
        self.circle(x + 27, y + 9, 7, "#ffffff")


def frame(active, title, blurb, nextlabel="Next", back=True, nxt=True):
    s = S()
    s.add('<defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="%s"/>'
          '<stop offset="1" stop-color="%s"/></linearGradient></defs>' % (C["teal"], C["violet"]))
    s.rect(0, 0, 1000, 640, C["bg"])
    s.rect(0, 0, 250, 640, C["surface"])
    s.rect(24, 28, 40, 40, C["bg"], C["teal"], r=10)
    s.text(76, 54, "Server Boot Kit", 15, C["text"], "bold")
    idx = [k for k, _ in STEPS].index(active)
    for i, (k, lab) in enumerate(STEPS):
        y = 96 + 58 * i + 29
        if i < idx:
            s.circle(40, y, 11, C["teal"])
            s.add('<path d="M35 %s l4 4 l7 -8" stroke="%s" stroke-width="2.4" fill="none"/>' % (y, C["on"]))
            col = C["text"]
        elif i == idx:
            s.circle(40, y, 12, "none", C["violet"], 2.5)
            s.circle(40, y, 4, C["violet"])
            col = C["text"]
        else:
            s.circle(40, y, 11, "none", C["faint"])
            col = C["faint"]
        s.text(66, y + 5, lab, 13, col, "bold" if i == idx else "normal")
    s.toggle(X0, 22)
    s.text(X0 + 46, 35, "Simulation", 10, C["muted"])
    s.chip(X0 + 112, 21, "Simulation", "warn")
    s.rect(854, 20, 110, 24, C["card"], C["border"], r=12)
    s.rect(858, 22, 48, 20, C["teal"], r=10)
    s.text(882, 36, "EN", 11, C["on"], "bold", anchor="middle")
    s.text(934, 36, "ES", 11, C["muted"], anchor="middle")
    s.text(X0, 84, title, 22, C["text"], "bold")
    s.text(X0, 112, blurb, 12, C["muted"])
    s.btn(814, 588, 150, 38, nextlabel + "  \u2192", True, nxt)
    if back:
        s.btn(684, 588, 120, 38, "Back", False)
    return s


def finish(name, s, caption):
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1000 668" width="1000" height="668" role="img" '
           'aria-labelledby="t d">\n<title id="t">Mockup: %s</title>\n'
           '<desc id="d">Hand-authored illustration of the wizard page layout. Not a screenshot of the running '
           'program.</desc>\n%s\n<rect x="0" y="640" width="1000" height="28" fill="#000"/>\n'
           '<text x="500" y="659" font-size="13" fill="#f5a524" font-weight="bold" font-family="%s" '
           'text-anchor="middle">MOCKUP / ILLUSTRATION \u2014 not a screenshot. %s</text>\n</svg>\n'
           % (esc(caption), "\n".join(s.p), FONT, esc(caption)))
    with open(os.path.join(OUT, name), "w", encoding="utf-8", newline="\n") as fh:
        fh.write(svg)


def welcome():
    s = frame("welcome", "Build an unattended server USB",
              "Pick an official server ISO, verify it, set the hostname, user and SSH keys, and write a USB stick.",
              back=False, nxt=False)
    s.text(X0, 150, "Choose the distribution you want to install on your server.", 15, C["text"], "bold")
    names = [("Ubuntu Server", "Popular LTS releases, unattended with", "cloud-init autoinstall."),
             ("Debian", "Stable and minimal, unattended with", "a preseed file."),
             ("Rocky Linux", "RHEL-compatible, unattended with", "a Kickstart file."),
             ("AlmaLinux", "RHEL-compatible and community run,", "unattended with Kickstart.")]
    for i, (n, d1, d2) in enumerate(names):
        x, y = X0 + (i % 2) * 346, 172 + (i // 2) * 126
        s.card(x, y, 332, 112, selected=(i == 0))
        s.circle(x + 42, y + 56, 26, "none", C["teal"], 3)
        s.text(x + 42, y + 63, n[0], 20, C["teal"], "bold", anchor="middle")
        s.text(x + 82, y + 44, n, 15, C["text"], "bold")
        s.text(x + 82, y + 66, d1, 10, C["muted"])
        s.text(x + 82, y + 80, d2, 10, C["muted"])
    s.text(X0, 450, "Selected: Ubuntu Server", 12, C["teal"])
    finish("page-1-welcome.svg", s, "Page 1: Welcome (distribution cards)")


def iso():
    s = frame("iso", "Choose and verify the server ISO",
              "Ubuntu, Debian, Rocky or AlmaLinux. The checksum must be verified before you can continue.")
    s.radio(X0 + 6, 150, True)
    s.text(X0 + 20, 155, "Download an official ISO", 12)
    s.radio(X0 + 226, 150, False)
    s.text(X0 + 240, 155, "Use a local ISO file", 12)
    s.text(X0, 188, "Downloads the current Ubuntu ISO over HTTPS from the official site and checks its SHA-256.",
           10, C["muted"])
    s.label(X0, 214, "GPG fingerprint you trust (optional, enables the signature check)")
    s.entry(X0, 222, 620, "")
    s.btn(X0, 262, 210, 38, "\u2193  Download and verify", True)
    s.btn(X0 + 220, 262, 120, 38, "Cancel", False)
    s.text(X0, 336, "Verifying the checksum", 12)
    s.rect(X0, 346, 620, 14, C["surface"], r=7)
    s.rect(X0, 346, 520, 14, "url(#g)", r=7)
    s.text(X0, 380, "(illustrative numbers)  1.9 GB of 2.1 GB", 10, C["muted"])
    s.chip(X0, 392, "Checksum verified", "ok")
    s.chip(X0 + 170, 392, "Signature NOT verified", "warn")
    s.text(X0, 442, "[ ]  I understand the risk and want to continue with an unverified ISO", 11)
    finish("page-2-iso.svg", s, "Page 2: Server ISO (download or local file, verification chips)")


def identity():
    s = frame("identity", "Who can log in, and how is the server named?",
              "Hostname, admin user, SSH PUBLIC keys and network settings.")
    lx, rx = X0, X0 + 340
    s.label(lx, 148, "Hostname")
    s.entry(lx, 154, 320, "web01.example.com")
    s.label(lx, 202, "Admin user")
    s.entry(lx, 208, 320, "admin")
    s.label(lx, 256, "Timezone")
    s.entry(lx, 262, 155, "UTC  \u25be")
    s.label(lx + 165, 256, "Keyboard layout")
    s.entry(lx + 165, 262, 155, "us  \u25be")
    s.label(lx, 310, "Password (optional)")
    s.entry(lx, 316, 155, "\u2022\u2022\u2022\u2022\u2022\u2022\u2022\u2022")
    s.label(lx + 165, 310, "Repeat the password")
    s.entry(lx + 165, 316, 155, "\u2022\u2022\u2022\u2022\u2022\u2022\u2022\u2022")
    s.text(lx, 366, "Only a sha512-crypt hash is kept, never the password itself.", 10, C["muted"])
    s.label(rx, 148, "SSH public keys (one per line)")
    s.rect(rx, 154, 338, 76, C["card"], C["border"], r=4)
    s.text(rx + 8, 176, "ssh-ed25519 AAAA...example admin@laptop", 10, mono=True)
    s.text(rx, 248, "1 valid key(s)", 10, C["ok"])
    s.text(rx, 266, "Paste PUBLIC keys only. Never paste a private key.", 10, C["muted"])
    s.text(rx, 296, "Network:", 10, C["muted"])
    s.radio(rx + 70, 292, True)
    s.text(rx + 80, 296, "Automatic (DHCP)", 10)
    s.radio(rx + 200, 292, False)
    s.text(rx + 210, 296, "Static IP", 10)
    s.label(rx, 322, "IP address / CIDR")
    s.entry(rx, 328, 165, "")
    s.label(rx + 173, 322, "Gateway")
    s.entry(rx + 173, 328, 165, "")
    s.label(rx, 376, "DNS servers (comma separated)")
    s.entry(rx, 382, 338, "")
    s.text(X0, 560, "All fields are valid.", 11, C["ok"])
    finish("page-3-identity.svg", s, "Page 3: Identity & access (host, user, SSH keys, network)")


def review():
    s = frame("review", "Review everything", "Check the settings. Nothing has been written yet.")
    cards = [("Distribution", None, ["Ubuntu Server"]),
             ("ISO", ("ok", "Checksum verified"), ["File: ubuntu-...amd64.iso"]),
             ("Host and user", None, ["Host: web01", "User: admin", "SSH keys: 1, password: no"]),
             ("Network", None, ["DHCP"])]
    for i, (h, chip, lines) in enumerate(cards):
        x = X0 + i * 171
        s.card(x, 140, 163, 100)
        s.text(x + 10, 158, h, 10, C["muted"])
        y = 172
        if chip:
            s.chip(x + 10, y - 2, chip[1], chip[0])
            y += 30
        for ln in lines:
            s.text(x + 10, y + 8, ln, 10)
            y += 15
    s.rect(X0, 262, 14, 14, C["card"], C["border"], r=3)
    s.text(X0 + 24, 274, "Fully unattended install", 11)
    s.text(X0 + 24, 292, "Off (default): the installer pauses and asks before it erases any disk.", 10, C["muted"])
    s.text(X0, 324, "Answer file (read-only; password hash masked, SSH keys shortened)", 10, C["muted"])
    s.rect(X0, 332, 678, 236, C["card"], C["border"], r=4)
    code = [("#cloud-config", C["muted"]), ("autoinstall:", C["teal"]), ("  version: 1", C["text"]),
            ("  # Installer pauses at the storage step and asks before erasing.", C["muted"]),
            ("  interactive-sections:", C["teal"]), ("    - storage", C["text"]), ("  (illustrative excerpt)", C["faint"]),
            ("  user-data:", C["teal"]), ("    hostname: web01", C["text"]),
            ("    password: \"$6$********\"", C["warn"]), ("  ssh:", C["teal"]), ("    allow-pw: false", C["text"])]
    for i, (ln, col) in enumerate(code):
        s.text(X0 + 10, 352 + 16 * i, ln, 10, col, mono=True)
    finish("page-4-review.svg", s, "Page 4: Review (summary cards, masked answer file, unattended OFF)")


def usb():
    s = frame("usb", "Pick the USB stick",
              "Everything on the chosen device will be erased. You must type its id to confirm.")
    s.btn(X0, 136, 140, 34, "Refresh", False)
    s.text(X0 + 330, 158, "Simulation", 11, C["text"])
    s.toggle(X0 + 400, 148)
    s.text(X0 + 446, 158, "ON: nothing will be written to the device.", 10, C["warn"])
    for i, (dev, sub, sel) in enumerate([("/dev/sdb", "29.8 GiB  |  Example USB stick  |  usb", True),
                                         ("/dev/mmcblk0", "58.0 GiB  |  Example SD card  |  mmc", False)]):
        y = 190 + i * 76
        s.card(X0, y, 678, 64, selected=sel)
        s.rect(X0 + 12, y + 12, 40, 40, "none", C["teal"], r=6, sw=2)
        s.text(X0 + 32, y + 36, "USB", 10, C["teal"], "bold", anchor="middle")
        s.text(X0 + 66, y + 28, dev, 15, C["text"], "bold")
        s.text(X0 + 66, y + 46, sub, 10, C["muted"])
    s.text(X0, 520, "1 other disk(s) are not offered because they are system or fixed disks.", 10, C["muted"])
    s.text(X0, 540, "Selected: /dev/sdb. Press Next to confirm by typing its id.", 10, C["muted"])
    s.rect(250, 0, 750, 640, "#05070b", extra='opacity="0.7"')
    s.rect(380, 190, 490, 250, C["surface"], C["border"], r=10)
    s.text(404, 226, "Erase this device?", 16, C["text"], "bold")
    s.text(404, 252, "ALL DATA ON THIS DEVICE WILL BE ERASED.", 11, C["error"], "bold")
    s.text(404, 272, "/dev/sdb (29.8 GiB, Example USB stick) will be erased completely.", 10, C["muted"])
    s.text(404, 288, "Only its exact id is accepted; \"yes\" does not work.", 10, C["muted"])
    s.text(404, 318, "To continue, type /dev/sdb and press Confirm.", 11)
    s.entry(404, 330, 442, "/dev/sd", mono=True)
    s.btn(596, 384, 120, 36, "Cancel", False)
    s.btn(726, 384, 120, 36, "Confirm", True, False)
    finish("page-5-usb.svg", s, "Page 5: USB stick (device cards and typed-id confirmation)")


def write():
    s = frame("write", "Writing the USB stick", "Do not unplug the device until this finishes.", nxt=False)
    s.text(X0, 142, "SIMULATION: commands are only recorded. Nothing is executed and no device is touched.",
           10, C["warn"])
    s.rect(X0, 156, 560, 14, C["surface"], r=7)
    s.rect(X0, 156, 300, 14, "url(#g)", r=7)
    s.text(X0 + 572, 168, "45%", 12)
    s.text(X0, 196, "Step 9 of 18: (illustrative)", 12)
    s.text(X0, 224, "Steps", 10, C["muted"])
    s.text(X0 + 250, 224, "Log", 10, C["muted"])
    s.rect(X0, 232, 240, 270, C["card"], C["border"], r=4)
    s.rect(X0 + 250, 232, 428, 270, C["card"], C["border"], r=4)
    items = [("done", "Prepare the files"), ("done", "Unmount"), ("done", "Wipe old signatures"),
             ("run", "Create GPT partition"), ("todo", "Format FAT32"), ("todo", "Copy files")]
    marks = {"done": ("[x]", C["ok"]), "run": ("[>]", C["teal"]), "todo": ("[ ]", C["faint"])}
    for i, (st, t_) in enumerate(items):
        m, col = marks[st]
        s.text(X0 + 10, 254 + 20 * i, m + "  " + t_, 11, col, mono=True)
    for i, ln in enumerate(["Simulation: no command will be executed.", "[1/18] Unmount ...",
                            "    (simulated, NOT executed) $ umount ...", "[2/18] Wipe old filesystem signatures",
                            "    (simulated, NOT executed) $ wipefs ..."]):
        s.text(X0 + 260, 254 + 18 * i, ln, 10, C["muted"], mono=True)
    s.btn(X0, 520, 200, 38, "Start", True, False)
    s.btn(X0 + 210, 520, 120, 38, "Cancel", False)
    finish("page-6-write.svg", s, "Page 6: Write (progress, steps, log; simulation mode)")


def done():
    s = frame("done", "All done", "Safely remove the USB stick, plug it into the server and boot from it.",
              nextlabel="Close")
    s.rect(X0, 140, 678, 40, C["card"], C["warn"], r=6)
    s.text(X0 + 12, 165, "Planned layout: this page is still a placeholder in the current code.", 11, C["warn"])
    s.text(X0, 214, "How to boot from the USB", 15, C["text"], "bold")
    for i, ln in enumerate(["Eject the USB stick safely from this computer, then unplug it.",
                            "Plug it into the server and switch the server on (or restart it).",
                            "Open the boot menu right after power-on: usually F12, F11, F10 or Esc.",
                            "Pick the USB stick, preferably the entry that starts with UEFI.",
                            "The installer starts and uses the answer file prepared here.",
                            "When it finishes, remove the USB stick and let the server restart."]):
        s.text(X0, 246 + 26 * i, "%d.  %s" % (i + 1, ln), 12)
    finish("page-7-done.svg", s, "Page 7: Done (planned; placeholder in the current code)")


def main():
    os.makedirs(OUT, exist_ok=True)
    for fn in (welcome, iso, identity, review, usb, write, done):
        fn()


if __name__ == "__main__":
    main()
