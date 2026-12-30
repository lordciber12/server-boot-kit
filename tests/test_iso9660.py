import os
import subprocess
import tempfile
import unittest

from . import helpers
from .isobuilder import build_iso
from server_boot_kit import iso9660
from server_boot_kit.errors import IsoError

FILES = {
    "boot/grub/grub.cfg": b"linux /casper/vmlinuz quiet ---\n",
    "casper/vmlinuz": b"K" * 5000,
    "README.txt": b"hello",
    "empty.bin": b"",
}


class IsoTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def make(self, name="t.iso", **kw):
        files = kw.pop("files", FILES)
        p = os.path.join(self.tmp.name, name)
        with open(p, "wb") as fh:
            fh.write(build_iso(files, **kw))
        return p

    def test_plain_iso9660_names(self):
        with iso9660.Iso9660(self.make()) as iso:
            self.assertEqual(iso.volume_label, "TESTISO")
            self.assertFalse(iso.rock_ridge or iso.joliet)
            self.assertIn("CASPER/VMLINUZ;1".split(";")[0], [p.upper() for p in iso.list()])

    def test_rock_ridge_names(self):
        with iso9660.Iso9660(self.make(rock_ridge=True)) as iso:
            self.assertTrue(iso.rock_ridge)
            self.assertEqual(iso.list(), sorted(
                ["README.txt", "boot/", "boot/grub/", "boot/grub/grub.cfg", "casper/", "casper/vmlinuz", "empty.bin"]))

    def test_rock_ridge_split_nm(self):
        with iso9660.Iso9660(self.make(rock_ridge=True, nm_split=3)) as iso:
            self.assertIn("casper/vmlinuz", iso.list())

    def test_joliet_names_when_no_rock_ridge(self):
        with iso9660.Iso9660(self.make(joliet=True)) as iso:
            self.assertTrue(iso.joliet)
            self.assertIn("boot/grub/grub.cfg", iso.list())
            self.assertIn("README.txt", iso.list())

    def test_rock_ridge_preferred_over_joliet(self):
        with iso9660.Iso9660(self.make(joliet=True, rock_ridge=True)) as iso:
            self.assertTrue(iso.rock_ridge)
            self.assertFalse(iso.joliet)
            self.assertIn("boot/grub/grub.cfg", iso.list())

    def test_read_file(self):
        with iso9660.Iso9660(self.make(rock_ridge=True)) as iso:
            self.assertEqual(iso.read("boot/grub/grub.cfg"), FILES["boot/grub/grub.cfg"])
            self.assertEqual(iso.read("casper/vmlinuz"), FILES["casper/vmlinuz"])
            self.assertEqual(iso.read("empty.bin"), b"")

    def test_read_missing_and_too_big(self):
        with iso9660.Iso9660(self.make(rock_ridge=True)) as iso:
            with self.assertRaises(IsoError):
                iso.read("nope")
            with self.assertRaises(IsoError):
                iso.read("casper/vmlinuz", max_bytes=10)

    def test_extract(self):
        dest = os.path.join(self.tmp.name, "out")
        with iso9660.Iso9660(self.make(rock_ridge=True)) as iso:
            skipped = iso.extract(dest)
        self.assertEqual(skipped, [])
        with open(os.path.join(dest, "casper", "vmlinuz"), "rb") as fh:
            self.assertEqual(fh.read(), FILES["casper/vmlinuz"])
        self.assertTrue(os.path.isfile(os.path.join(dest, "empty.bin")))

    def test_symlinks_skipped(self):
        p = self.make(rock_ridge=True, symlinks={"ubuntu": "."})
        with iso9660.Iso9660(p) as iso:
            e = [x for x in iso.walk() if x.path == "ubuntu"][0]
            self.assertTrue(e.symlink)
            skipped = iso.extract(os.path.join(self.tmp.name, "o"))
        self.assertEqual(skipped, ["ubuntu"])
        self.assertFalse(os.path.exists(os.path.join(self.tmp.name, "o", "ubuntu")))

    def test_not_an_iso(self):
        p = os.path.join(self.tmp.name, "x.iso")
        with open(p, "wb") as fh:
            fh.write(b"\x00" * 40000)
        with self.assertRaises(IsoError):
            iso9660.Iso9660(p)

    def test_truncated_iso(self):
        p = os.path.join(self.tmp.name, "x.iso")
        with open(p, "wb") as fh:
            fh.write(build_iso(FILES)[:16 * 2048 + 100])
        with self.assertRaises(IsoError):
            iso9660.Iso9660(p)

    def test_path_traversal_name_refused(self):
        p = self.make(rock_ridge=True, files={"safe.txt": b"x"})
        with open(p, "rb") as fh:
            raw = fh.read()
        marker = b"NM\x0d\x01\x00safe.txt"
        self.assertTrue(marker in raw)
        evil = raw.replace(marker, b"NM\x0d\x01\x00../e.txt")
        with open(p, "wb") as fh:
            fh.write(evil)
        with iso9660.Iso9660(p) as iso:
            with self.assertRaises(IsoError) as cm:
                iso.extract(os.path.join(self.tmp.name, "o"))
        self.assertEqual(cm.exception.key, "err.iso.bad_name")

    def test_fat32_limit_refused(self):
        big = 5 * 1024 ** 3
        p = self.make(rock_ridge=True, big_sizes={"casper/vmlinuz": big})
        with iso9660.Iso9660(p) as iso:
            over = iso9660.fat32_oversize(iso.walk())
            self.assertEqual([e.path for e in over], ["casper/vmlinuz"])
            self.assertEqual(over[0].size, big)
            self.assertEqual(len(over[0].extents), 3)
            with self.assertRaises(IsoError) as cm:
                iso.extract(os.path.join(self.tmp.name, "o"), fat32=True)
        self.assertEqual(cm.exception.key, "err.iso.fat32_limit")
        self.assertFalse(os.path.exists(os.path.join(self.tmp.name, "o")))

    def test_fat32_boundary(self):
        E = iso9660.IsoEntry
        self.assertEqual(iso9660.fat32_oversize([E("a", False, 4 * 1024 ** 3 - 1, (), False)]), [])
        self.assertEqual(len(iso9660.fat32_oversize([E("a", False, 4 * 1024 ** 3, (), False)])), 1)

    def test_extract_iso_python_path(self):
        out = os.path.join(self.tmp.name, "o")
        self.assertEqual(iso9660.extract_iso(self.make(rock_ridge=True), out), "python")

    def test_fallback_to_tool_on_unreadable_iso(self):
        bad = os.path.join(self.tmp.name, "bad.iso")
        with open(bad, "wb") as fh:
            fh.write(b"\x00" * 40000)
        calls = []

        def runner(argv, **kw):
            calls.append(argv)
            return subprocess.CompletedProcess(argv, 0, b"", b"")
        how = iso9660.extract_iso(bad, os.path.join(self.tmp.name, "o"), tool=("bsdtar", "/x/bsdtar"), runner=runner)
        self.assertEqual(how, "bsdtar")
        self.assertEqual(calls[0][:2], ["/x/bsdtar", "-xf"])

    def test_no_tool_reraises(self):
        bad = os.path.join(self.tmp.name, "bad.iso")
        with open(bad, "wb") as fh:
            fh.write(b"\x00" * 40000)
        orig = iso9660.find_tool
        iso9660.find_tool = lambda: None
        try:
            with self.assertRaises(IsoError):
                iso9660.extract_iso(bad, os.path.join(self.tmp.name, "o"))
        finally:
            iso9660.find_tool = orig

    def test_tool_failure(self):
        bad = os.path.join(self.tmp.name, "bad.iso")
        with open(bad, "wb") as fh:
            fh.write(b"\x00" * 40000)
        r = lambda argv, **kw: subprocess.CompletedProcess(argv, 1, b"", b"")
        with self.assertRaises(IsoError) as cm:
            iso9660.extract_iso(bad, os.path.join(self.tmp.name, "o"), tool=("7z", "/x/7z"), runner=r)
        self.assertEqual(cm.exception.key, "err.iso.tool_failed")

    def test_tool_argv(self):
        self.assertEqual(iso9660.tool_extract_argv(("7z", "/b/7z"), "a.iso", "d"), ["/b/7z", "x", "-y", "-od", "a.iso"])


if __name__ == "__main__":
    unittest.main()
