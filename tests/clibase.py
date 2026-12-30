import contextlib
import hashlib
import io
import json
import os
import tempfile
import unittest
from unittest import mock

from . import helpers
from .isobuilder import build_iso
from .test_devices import LSBLK, WIN
from server_boot_kit import cli

KEY = helpers.make_key()
GRUB = b"menuentry 'Install' {\n  linux /casper/vmlinuz quiet ---\n  initrd /casper/initrd\n}\n"
ISO_FILES = {"boot/grub/grub.cfg": GRUB, "casper/vmlinuz": b"K" * 3000, "casper/initrd": b"I" * 100}
ISO_BYTES = build_iso(ISO_FILES, rock_ridge=True)
ISO_SHA = hashlib.sha256(ISO_BYTES).hexdigest()


def run(argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = cli.main(argv)
        except SystemExit as exc:
            code = exc.code
    return code, out.getvalue(), err.getvalue()


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.d = self.tmp.name
        self.iso = self.path("a.iso", ISO_BYTES)
        self.devjson = self.path("lsblk.json", json.dumps(LSBLK).encode())
        self.windjson = self.path("win.json", json.dumps(WIN).encode())
        env = mock.patch.dict(os.environ)
        env.start()
        self.addCleanup(env.stop)
        os.environ.pop("SERVER_BOOT_KIT_SIMULATE", None)
        # NOTHING in these tests may run a real command
        self.sp = mock.patch("subprocess.run", side_effect=AssertionError("subprocess.run called"))
        self.sp.start()
        self.addCleanup(self.sp.stop)

    def path(self, name, data):
        p = os.path.join(self.d, name)
        with open(p, "wb") as fh:
            fh.write(data)
        return p

    def write_args(self, *extra, device="/dev/sdb", sha=True):
        a = ["write", "--iso", self.iso, "--device", device, "--distro", "ubuntu", "--devices-json", self.devjson]
        if sha:
            a += ["--sha256", ISO_SHA]
        return a + list(extra)
