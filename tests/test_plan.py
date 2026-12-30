import unittest

from . import helpers
from server_boot_kit import devices, plan
from server_boot_kit.errors import SafetyError
from server_boot_kit.validate import ValidationError

GiB = 1024 ** 3


def lin(id="/dev/sdb", size=16 * GiB, mounts=(), **kw):
    kw.setdefault("transport", "usb")
    kw.setdefault("removable", True)
    return devices.Device(id, "linux", size, "Stick", "Acme", mountpoints=mounts, **kw)


def win(n=1, size=16 * GiB, **kw):
    kw.setdefault("transport", "USB")
    kw.setdefault("removable", True)
    return devices.Device("PhysicalDrive%d" % n, "windows", size, "Stick", "Acme", **kw)


def argvs(p):
    return [s.argv for s in p.steps]


class LinuxPlanTests(unittest.TestCase):
    def build(self, dev=None, **kw):
        return plan.build_plan(dev or lin(), "SBOOT", "/tmp/stage", ["ks.cfg"], ["boot/grub/grub.cfg"], **kw)

    def test_sgdisk_sequence(self):
        a = argvs(self.build())
        self.assertIn(["sgdisk", "--zap-all", "/dev/sdb"], a)
        self.assertIn(["mkfs.vfat", "-F", "32", "-n", "SBOOT", "/dev/sdb1"], a)
        order = [x[0] for x in a]
        for before, after in (("wipefs", "sgdisk"), ("sgdisk", "mkfs.vfat"), ("mkfs.vfat", "mount"),
                              ("mount", "cp"), ("cp", "sync"), ("sync", "umount")):
            self.assertLess(order.index(before), order.index(after), (before, after))
        self.assertEqual(order[-2:], ["umount", "rmdir"])

    def test_parted_variant(self):
        a = argvs(self.build(partition_tool="parted"))
        self.assertIn(["parted", "-s", "/dev/sdb", "mklabel", "gpt"], a)
        self.assertNotIn("sgdisk", [x[0] for x in a])

    def test_unknown_tool(self):
        with self.assertRaises(ValidationError):
            self.build(partition_tool="fdisk")

    def test_copies_iso_answers_and_patched_configs_in_order(self):
        cps = [x for x in argvs(self.build()) if x[0] == "cp"]
        self.assertEqual([c[-2] for c in cps], ["/tmp/stage/iso/.", "/tmp/stage/answer/.", "/tmp/stage/patched/."])
        self.assertTrue(all("--no-preserve=all" in c for c in cps))

    def test_no_answer_steps_when_none_given(self):
        p = plan.build_plan(lin(), "SBOOT", "/tmp/s")
        self.assertEqual(len([x for x in argvs(p) if x[0] == "cp"]), 1)

    def test_existing_mounts_unmounted_first(self):
        p = self.build(lin(mounts=["/media/u/KEY"]))
        self.assertEqual(p.steps[0].argv, ["umount", "/media/u/KEY"])

    def test_partition_names(self):
        self.assertEqual(plan.partition_path("/dev/sdb"), "/dev/sdb1")
        self.assertEqual(plan.partition_path("/dev/nvme0n1"), "/dev/nvme0n1p1")
        self.assertEqual(plan.partition_path("/dev/mmcblk0"), "/dev/mmcblk0p1")

    def test_every_step_is_argv_list_of_strings_without_shell(self):
        for s in self.build().steps:
            self.assertIsInstance(s.argv, list)
            self.assertTrue(all(isinstance(x, str) for x in s.argv))
            self.assertTrue(s.description)

    def test_system_disk_refused(self):
        d = lin(system_reasons=["mounted:/"])
        for allow in (False, True):
            with self.assertRaises(SafetyError):
                self.build(d, allow_fixed_disk=allow)

    def test_fixed_disk_needs_flag(self):
        d = lin("/dev/nvme0n1", transport="nvme", removable=False)
        with self.assertRaises(SafetyError):
            self.build(d)
        self.assertIn(["mkfs.vfat", "-F", "32", "-n", "SBOOT", "/dev/nvme0n1p1"], argvs(self.build(d, allow_fixed_disk=True)))

    def test_bad_label_and_bad_id(self):
        with self.assertRaises(ValidationError):
            plan.build_plan(lin(), "bad label!", "/s")
        with self.assertRaises(ValidationError):
            plan.build_plan(lin("/dev/sdb; rm -rf /"), "OK", "/s")

    def test_render_warns_and_lists_commands(self):
        text = self.build().render()
        self.assertTrue(text.startswith("ERASES ALL DATA ON: /dev/sdb"))
        self.assertIn("sgdisk --zap-all /dev/sdb", text)


class WindowsPlanTests(unittest.TestCase):
    def build(self, dev=None):
        return plan.build_plan(dev or win(), "SBOOT", "C:\\Temp\\stage", ["ks.cfg"], ["EFI/BOOT/grub.cfg"])

    def scripts(self, p):
        for s in p.steps:
            self.assertEqual(s.argv[:4], ["powershell", "-NoProfile", "-NonInteractive", "-Command"])
        return [s.argv[4] for s in p.steps]

    def test_storage_cmdlets(self):
        sc = self.scripts(self.build())
        self.assertIn("Clear-Disk -Number 1 -RemoveData -RemoveOEM -Confirm:$false", sc[0])
        self.assertIn("Initialize-Disk -Number 1 -PartitionStyle GPT", sc[1])
        self.assertIn("New-Partition -DiskNumber 1 -UseMaximumSize -AssignDriveLetter", sc[2])
        self.assertIn("-FileSystem FAT32 -NewFileSystemLabel 'SBOOT'", sc[2])

    def test_large_disk_gets_small_fat32_partition(self):
        sc = self.scripts(self.build(win(size=128 * GiB)))
        self.assertIn("-Size 30GB", sc[2])
        self.assertNotIn("-UseMaximumSize", sc[2])

    def test_copy_steps(self):
        sc = self.scripts(self.build())
        self.assertIn("'C:\\Temp\\stage\\iso\\*'", sc[3])
        self.assertIn("stage\\answer\\*", sc[4])
        self.assertIn("stage\\patched\\*", sc[5])
        self.assertIn("Write-VolumeCache", sc[6])

    def test_boot_disk_refused(self):
        with self.assertRaises(SafetyError):
            self.build(win(0, system_reasons=["IsBoot"]))

    def test_bad_id(self):
        d = win()
        d.id = "PhysicalDrive1; Remove-Item"
        with self.assertRaises(ValidationError):
            self.build(d)

    def test_ps_quote_escapes_single_quotes(self):
        self.assertEqual(plan.ps_quote("it's"), "'it''s'")


if __name__ == "__main__":
    unittest.main()
