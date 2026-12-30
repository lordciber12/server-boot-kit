import unittest

from . import helpers  # noqa: F401
from server_boot_kit import bootpatch as bp
from server_boot_kit.validate import ValidationError

# Small synthetic fixtures written for these tests (not copied from any ISO).
UBUNTU_GRUB = """set timeout=30
menuentry "Install Server" {
\tset gfxpayload=keep
\tlinux\t/casper/vmlinuz quiet splash ---
\tinitrd\t/casper/initrd
}
menuentry "HWE" {
\tlinux\t/casper/hwe-vmlinuz  ---
\tinitrd\t/casper/hwe-initrd
}
menuentry "Memory test" {
\tlinux16 /boot/memtest86+.bin
}
# linux /casper/vmlinuz commented ---
"""
UBUNTU_ISOLINUX = "label live\r\n  menu label Install\r\n  kernel /casper/vmlinuz\r\n  append   initrd=/casper/initrd quiet ---\r\n"

DEBIAN_GRUB = """menuentry 'Install' {
    set background_color=black
    linux    /install.amd/vmlinuz vga=788 --- quiet
    initrd   /install.amd/initrd.gz
}
menuentry 'Rescue mode' {
    linux    /install.amd/vmlinuz vga=788 rescue/enable=true --- quiet
    initrd   /install.amd/initrd.gz
}
"""
DEBIAN_ISOLINUX = "label install\n\tmenu label ^Install\n\tkernel /install.amd/vmlinuz\n\tappend vga=788 initrd=/install.amd/initrd.gz --- quiet\n"

RHEL_GRUB = """set default="1"
menuentry 'Install Rocky Linux 9' --class fedora {
\tlinuxefi /images/pxeboot/vmlinuz inst.stage2=hd:LABEL=Rocky-9-3-x86_64-dvd quiet
\tinitrdefi /images/pxeboot/initrd.img
}
menuentry 'Troubleshooting' {
\tlinuxefi /images/pxeboot/vmlinuz inst.stage2=hd:LABEL=Rocky-9-3-x86_64-dvd inst.rescue quiet
}
"""
RHEL_ISOLINUX = "label linux\n  menu label ^Install\n  kernel vmlinuz\n  append initrd=initrd.img inst.stage2=hd:LABEL=AlmaLinux-9-3-x86_64-dvd quiet\n"

UB = "autoinstall ds=nocloud\\;s=/cdrom/nocloud/"


class UbuntuTests(unittest.TestCase):
    def test_grub(self):
        r = bp.patch_ubuntu(UBUNTU_GRUB)
        self.assertEqual((r.matched, r.changed), (2, 2))
        self.assertIn("/casper/vmlinuz quiet splash %s ---" % UB, r.text)
        self.assertIn("/casper/hwe-vmlinuz  %s ---" % UB, r.text)

    def test_untouched_lines(self):
        r = bp.patch_ubuntu(UBUNTU_GRUB)
        self.assertIn("linux16 /boot/memtest86+.bin\n", r.text)
        self.assertIn("# linux /casper/vmlinuz commented ---\n", r.text)
        self.assertIn("initrd\t/casper/initrd\n", r.text)

    def test_isolinux_preserves_crlf(self):
        r = bp.patch_ubuntu(UBUNTU_ISOLINUX)
        self.assertEqual(r.changed, 1)
        self.assertIn("quiet %s ---\r\n" % UB, r.text)
        self.assertEqual(r.text.count("\r\n"), 4)

    def test_no_separator_appends(self):
        r = bp.patch_ubuntu("linux /casper/vmlinuz quiet\n")
        self.assertEqual(r.text, "linux /casper/vmlinuz quiet %s\n" % UB)

    def test_idempotent(self):
        for src in (UBUNTU_GRUB, UBUNTU_ISOLINUX):
            once = bp.patch_ubuntu(src)
            twice = bp.patch_ubuntu(once.text)
            self.assertEqual(once.text, twice.text)
            self.assertEqual((twice.matched, twice.changed), (once.matched, 0))

    def test_partial_existing_param_completed(self):
        r = bp.patch_ubuntu("linux /casper/vmlinuz autoinstall ---\n")
        self.assertEqual(r.text.count("autoinstall"), 1)
        self.assertIn("ds=nocloud", r.text)

    def test_no_match_reports_zero(self):
        self.assertEqual(bp.patch_ubuntu("set timeout=5\n").matched, 0)
        self.assertEqual(bp.patch_ubuntu("").text, "")


class DebianTests(unittest.TestCase):
    def test_grub_skips_rescue(self):
        r = bp.patch_debian(DEBIAN_GRUB)
        self.assertEqual((r.matched, r.changed), (1, 1))
        self.assertIn("vga=788 auto=true priority=critical file=/cdrom/preseed.cfg --- quiet", r.text)
        self.assertEqual(r.text.count("preseed.cfg"), 1)

    def test_isolinux(self):
        r = bp.patch_debian(DEBIAN_ISOLINUX)
        self.assertIn("append vga=788 initrd=/install.amd/initrd.gz auto=true priority=critical "
                      "file=/cdrom/preseed.cfg --- quiet", r.text)
        self.assertIn("kernel /install.amd/vmlinuz\n", r.text)

    def test_idempotent(self):
        for src in (DEBIAN_GRUB, DEBIAN_ISOLINUX):
            once = bp.patch_debian(src).text
            self.assertEqual(bp.patch_debian(once).text, once)


class RhelTests(unittest.TestCase):
    def test_grub_label_and_ks(self):
        r = bp.patch_rhel(RHEL_GRUB, "SBKUSB")
        self.assertEqual((r.matched, r.changed), (1, 1))
        self.assertIn("inst.stage2=hd:LABEL=SBKUSB quiet inst.ks=hd:LABEL=SBKUSB:/ks.cfg\n", r.text)
        self.assertNotIn("Rocky-9-3-x86_64-dvd quiet", r.text)

    def test_rescue_entry_untouched(self):
        r = bp.patch_rhel(RHEL_GRUB, "SBKUSB")
        self.assertIn("LABEL=Rocky-9-3-x86_64-dvd inst.rescue quiet\n", r.text)

    def test_isolinux(self):
        r = bp.patch_rhel(RHEL_ISOLINUX, "ALMAUSB")
        self.assertIn("inst.stage2=hd:LABEL=ALMAUSB quiet inst.ks=hd:LABEL=ALMAUSB:/ks.cfg", r.text)

    def test_idempotent(self):
        for src in (RHEL_GRUB, RHEL_ISOLINUX):
            once = bp.patch_rhel(src, "SBKUSB").text
            twice = bp.patch_rhel(once, "SBKUSB")
            self.assertEqual(twice.text, once)
            self.assertEqual(twice.changed, 0)

    def test_replaces_existing_ks_and_label_change(self):
        first = bp.patch_rhel(RHEL_ISOLINUX, "OLDLBL").text
        second = bp.patch_rhel(first, "NEWLBL").text
        self.assertNotIn("OLDLBL", second)
        self.assertEqual(second.count("inst.ks="), 1)

    def test_keeps_path_suffix_after_label(self):
        r = bp.patch_rhel("linux /vmlinuz inst.stage2=hd:LABEL=X-1:/images/install.img\n", "USB1")
        self.assertIn("inst.stage2=hd:LABEL=USB1:/images/install.img", r.text)

    def test_bad_label_rejected(self):
        for bad in ["", "lower", "WAY_TOO_LONG_LABEL", "A B"]:
            with self.assertRaises(ValidationError):
                bp.patch_rhel(RHEL_GRUB, bad)


class DispatchTests(unittest.TestCase):
    def test_dispatch(self):
        self.assertIn("autoinstall", bp.patch_boot_config("ubuntu", UBUNTU_GRUB).text)
        self.assertIn("auto=true", bp.patch_boot_config("Debian", DEBIAN_GRUB).text)
        self.assertIn("inst.ks=", bp.patch_boot_config("rocky", RHEL_GRUB, "SBK").text)
        self.assertIn("inst.ks=", bp.patch_boot_config("almalinux", RHEL_GRUB, "SBK").text)
        with self.assertRaises(ValidationError):
            bp.patch_boot_config("arch", "")


if __name__ == "__main__":
    unittest.main()
