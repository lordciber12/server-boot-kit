import json
import subprocess
import unittest

from . import helpers
from server_boot_kit import devices
from server_boot_kit.errors import OperationError
from server_boot_kit.validate import ValidationError

GiB = 1024 ** 3


def node(name, type="disk", size=100 * GiB, tran=None, rm=False, hotplug=False, mounts=(), children=None,
         model="Model", vendor="Vend", pkname=None):
    n = {"name": name, "path": "/dev/" + name, "size": size, "model": model, "vendor": vendor,
         "tran": tran, "rm": rm, "hotplug": hotplug, "type": type,
         "mountpoints": list(mounts) or [None], "pkname": pkname}
    if children:
        n["children"] = children
    return n


def lv(name, mp):
    return node(name, "lvm", mounts=[mp], model=None, vendor=None)


LSBLK = {"blockdevices": [
    # system disk: ESP, /boot, LUKS -> LVM root + home
    node("sda", tran="sata", children=[
        node("sda1", "part", mounts=["/boot/efi"]),
        node("sda2", "part", mounts=["/boot"]),
        node("sda3", "part", children=[node("cryptroot", "crypt", children=[lv("vg-root", "/"), lv("vg-home", "/home")])])]),
    # plain USB stick with an automounted partition
    node("sdb", tran="usb", rm=True, hotplug=True, size=16 * GiB, children=[node("sdb1", "part", mounts=["/media/u/KEY"])]),
    # USB-attached SSD (rm=0, hotplug=1)
    node("sdc", tran="usb", rm=False, hotplug=True, size=500 * GiB, children=[node("sdc1", "part")]),
    # empty card-reader slot
    node("sdd", tran="usb", rm=True, hotplug=True, size=0),
    # SD card in a USB reader
    node("sde", tran="usb", rm=True, hotplug=True, size=32 * GiB),
    # internal eMMC, non-removable
    node("mmcblk0", rm=False, size=64 * GiB, children=[node("mmcblk0p1", "part")]),
    # internal SD slot with a card (kernel says removable)
    node("mmcblk1", rm=True, size=32 * GiB),
    # spare NVMe, not mounted
    node("nvme0n1", tran="nvme", size=1000 * GiB, children=[node("nvme0n1p1", "part")]),
    # secondary SATA data disk, mounted somewhere harmless
    node("sdf", tran="sata", children=[node("sdf1", "part", mounts=["/data"])]),
    node("loop0", "loop", size=60 * 1024 ** 2, mounts=["/snap/core/1"], model=None, vendor=None),
    node("sr0", "rom", size=GiB, tran="sata", rm=True),
]}

DISKS = {d.id: d for d in devices.parse_lsblk(LSBLK)}


class LinuxParseTests(unittest.TestCase):
    def test_only_whole_disks_returned(self):
        self.assertEqual(set(DISKS), {"/dev/sda", "/dev/sdb", "/dev/sdc", "/dev/sdd", "/dev/sde", "/dev/mmcblk0",
                                      "/dev/mmcblk1", "/dev/nvme0n1", "/dev/sdf"})

    def test_loop_and_rom_never_offered(self):
        self.assertNotIn("/dev/loop0", DISKS)
        self.assertNotIn("/dev/sr0", DISKS)

    def test_fields(self):
        d = DISKS["/dev/sdb"]
        self.assertEqual((d.size, d.transport, d.removable, d.platform), (16 * GiB, "usb", True, "linux"))
        self.assertEqual(d.partitions, ["/dev/sdb1"])
        self.assertEqual(d.mountpoints, ["/media/u/KEY"])

    def test_system_disk_detected_through_luks_and_lvm(self):
        d = DISKS["/dev/sda"]
        self.assertTrue(d.is_system)
        self.assertIn("mounted:/", d.system_reasons)
        self.assertIn("mounted:/home", d.system_reasons)
        self.assertIn("mounted:/boot/efi", d.system_reasons)

    def test_system_disk_never_eligible_even_with_allow_fixed(self):
        for allow in (False, True):
            self.assertEqual(DISKS["/dev/sda"].eligibility(allow), (False, "err.device.system"))

    def test_system_disk_even_if_flagged_removable(self):
        d = devices.parse_lsblk({"blockdevices": [
            node("sdz", tran="usb", rm=True, hotplug=True, children=[node("sdz1", "part", mounts=["/"])])]})[0]
        self.assertEqual(d.eligibility(True).reason, "err.device.system")

    def test_usb_stick_eligible(self):
        self.assertTrue(DISKS["/dev/sdb"].eligibility().ok)

    def test_usb_attached_ssd_counts_as_external(self):
        d = DISKS["/dev/sdc"]
        self.assertFalse(d.removable)
        self.assertTrue(d.external)
        self.assertTrue(d.eligibility().ok)

    def test_sd_card_in_reader_eligible_but_empty_slot_not(self):
        self.assertTrue(DISKS["/dev/sde"].eligibility().ok)
        self.assertEqual(DISKS["/dev/sdd"].eligibility().reason, "err.device.empty")

    def test_internal_removable_flagged_mmc_ok(self):
        self.assertTrue(DISKS["/dev/mmcblk1"].eligibility().ok)

    def test_fixed_disks_need_allow_fixed_disk(self):
        for name in ("/dev/nvme0n1", "/dev/mmcblk0", "/dev/sdf"):
            self.assertEqual(DISKS[name].eligibility(False), (False, "err.device.fixed"), name)
            self.assertTrue(DISKS[name].eligibility(True).ok, name)

    def test_data_mount_alone_is_not_system(self):
        self.assertFalse(DISKS["/dev/sdf"].is_system)

    def test_eligible_devices_filter(self):
        ids = {d.id for d in devices.eligible_devices(DISKS.values())}
        self.assertEqual(ids, {"/dev/sdb", "/dev/sdc", "/dev/sde", "/dev/mmcblk1"})
        ids = {d.id for d in devices.eligible_devices(DISKS.values(), allow_fixed_disk=True)}
        self.assertEqual(ids, {"/dev/sdb", "/dev/sdc", "/dev/sde", "/dev/mmcblk1", "/dev/nvme0n1",
                               "/dev/mmcblk0", "/dev/sdf"})

    def test_lvm_spanning_two_disks_marks_both_system(self):
        doc = {"blockdevices": [
            node("sdg", tran="sata", children=[node("sdg1", "part", children=[lv("vg-root", "/")])]),
            node("sdh", tran="sata", children=[node("sdh1", "part", children=[lv("vg-root", "/")])]),
            node("sdi", tran="sata")]}
        d = {x.id: x for x in devices.parse_lsblk(doc)}
        self.assertTrue(d["/dev/sdg"].is_system and d["/dev/sdh"].is_system)
        self.assertFalse(d["/dev/sdi"].is_system)

    def test_boot_subdirectory_and_swap_and_live_media_are_system(self):
        for mp in ("/boot/grub", "[SWAP]", "/cdrom", "/var", "/usr"):
            doc = {"blockdevices": [node("sdq", tran="usb", rm=True, children=[node("sdq1", "part", mounts=[mp])])]}
            self.assertTrue(devices.parse_lsblk(doc)[0].is_system, mp)

    def test_old_lsblk_string_formats(self):
        doc = {"blockdevices": [{"name": "sdb", "size": "16000000000", "rm": "1", "hotplug": "1", "tran": "usb",
                                 "type": "disk", "mountpoint": None,
                                 "children": [{"name": "sdb1", "type": "part", "mountpoint": "/media/x"}]}]}
        d = devices.parse_lsblk(doc)[0]
        self.assertEqual((d.id, d.size, d.removable), ("/dev/sdb", 16000000000, True))
        self.assertTrue(d.eligibility().ok)
        self.assertEqual(d.mountpoints, ["/media/x"])

    def test_old_lsblk_scalar_mountpoint_root_is_system(self):
        doc = {"blockdevices": [{"name": "vda", "size": "1", "type": "disk",
                                 "children": [{"name": "vda1", "type": "part", "mountpoint": "/"}]}]}
        self.assertTrue(devices.parse_lsblk(doc)[0].is_system)

    def test_flat_listing_with_pkname(self):
        doc = {"blockdevices": [
            {"name": "sda", "type": "disk", "size": 5, "tran": "sata"},
            {"name": "sda1", "type": "part", "pkname": "sda", "mountpoints": ["/"]},
            {"name": "sdb", "type": "disk", "size": 5, "tran": "usb", "rm": True},
            {"name": "sdb1", "type": "part", "pkname": "sdb", "mountpoints": [None]}]}
        d = {x.id: x for x in devices.parse_lsblk(doc)}
        self.assertTrue(d["/dev/sda"].is_system)
        self.assertFalse(d["/dev/sdb"].is_system)

    def test_json_text_input_and_bad_input(self):
        self.assertEqual(len(devices.parse_lsblk(json.dumps(LSBLK))), 9)
        for bad in ("not json", "[]", '{"x": 1}', '{"blockdevices": 3}'):
            with self.assertRaises(ValidationError):
                devices.parse_lsblk(bad)

    def test_description_mentions_id_and_size(self):
        self.assertIn("/dev/sdb", DISKS["/dev/sdb"].description)
        self.assertIn("16.0 GiB", DISKS["/dev/sdb"].description)

    def test_find_device(self):
        self.assertIs(devices.find_device(list(DISKS.values()), "/dev/sdb"), DISKS["/dev/sdb"])
        self.assertIsNone(devices.find_device(list(DISKS.values()), "/dev/sdb1"))

    def test_lsblk_command_uses_requested_columns(self):
        self.assertEqual(devices.LSBLK_ARGV[:3], ["lsblk", "--json", "-b"])
        self.assertEqual(devices.LSBLK_ARGV[-1], "NAME,PATH,SIZE,MODEL,VENDOR,TRAN,RM,HOTPLUG,TYPE,MOUNTPOINTS,PKNAME")

    def test_list_devices_with_fake_runner(self):
        def run(argv, **kw):
            self.assertEqual(argv, devices.LSBLK_ARGV)
            return subprocess.CompletedProcess(argv, 0, json.dumps(LSBLK), "")
        self.assertEqual(len(devices.list_devices("linux", runner=run)), 9)

    def test_list_devices_failure(self):
        for run in (lambda argv, **kw: subprocess.CompletedProcess(argv, 1, "", ""),
                    lambda argv, **kw: (_ for _ in ()).throw(FileNotFoundError())):
            with self.assertRaises(OperationError):
                devices.list_devices("linux", runner=run)


WIN = {"Disks": [
    {"Number": 0, "FriendlyName": "Samsung SSD", "Size": 500 * GiB, "BusType": "NVMe", "IsBoot": True,
     "IsSystem": True, "IsOffline": False, "IsReadOnly": False},
    {"Number": 1, "FriendlyName": "SanDisk Ultra", "Size": 32 * GiB, "BusType": "USB", "IsBoot": False,
     "IsSystem": False, "IsOffline": False, "IsReadOnly": False},
    {"Number": 2, "FriendlyName": "WD Data", "Size": 2000 * GiB, "BusType": "SATA", "IsBoot": False,
     "IsSystem": False, "IsOffline": False, "IsReadOnly": False},
    {"Number": 3, "FriendlyName": "Card", "Size": 16 * GiB, "BusType": 12, "IsBoot": False, "IsSystem": False},
    {"Number": 4, "FriendlyName": "Offline USB", "Size": 8 * GiB, "BusType": "USB", "IsOffline": True},
    {"Number": 5, "FriendlyName": "Data with C", "Size": 8 * GiB, "BusType": "SATA"},
    {"Number": 6, "FriendlyName": "USB SSD", "Size": 480 * GiB, "BusType": 7},
],
    "Partitions": [{"DiskNumber": 0, "DriveLetter": 67}, {"DiskNumber": 1, "DriveLetter": 69},
                   {"DiskNumber": 2, "DriveLetter": "D"}, {"DiskNumber": 5, "DriveLetter": "c"},
                   {"DiskNumber": 1, "DriveLetter": 0}, {"DiskNumber": 2, "DriveLetter": ""}]}
WD = {d.id: d for d in devices.parse_windows(WIN)}


class WindowsParseTests(unittest.TestCase):
    def test_ids(self):
        self.assertEqual(sorted(WD), ["PhysicalDrive%d" % i for i in range(7)])

    def test_boot_system_disk_refused(self):
        d = WD["PhysicalDrive0"]
        self.assertIn("IsBoot", d.system_reasons)
        self.assertIn("IsSystem", d.system_reasons)
        self.assertIn("drive C:", d.system_reasons)
        self.assertEqual(d.eligibility(True).reason, "err.device.system")

    def test_drive_c_alone_marks_system(self):
        d = WD["PhysicalDrive5"]
        self.assertEqual(d.system_reasons, ["drive C:"])
        self.assertFalse(d.eligibility(True).ok)

    def test_usb_and_sd_eligible(self):
        for n in ("PhysicalDrive1", "PhysicalDrive3", "PhysicalDrive6"):
            self.assertTrue(WD[n].eligibility().ok, n)

    def test_sata_is_fixed(self):
        self.assertEqual(WD["PhysicalDrive2"].eligibility(), (False, "err.device.fixed"))
        self.assertTrue(WD["PhysicalDrive2"].eligibility(True).ok)

    def test_offline_refused(self):
        self.assertEqual(WD["PhysicalDrive4"].eligibility().reason, "err.device.unavailable")

    def test_drive_letters_recorded(self):
        self.assertEqual(WD["PhysicalDrive1"].mountpoints, ["E:\\"])

    def test_single_object_and_physicaldisk_style(self):
        d = devices.parse_windows(json.dumps({"DeviceId": "3", "FriendlyName": "X", "Size": 5, "BusType": "USB"}))
        self.assertEqual(d[0].id, "PhysicalDrive3")
        self.assertTrue(d[0].eligibility().ok)

    def test_plain_list_form(self):
        d = devices.parse_windows([{"Number": 1, "Size": 5, "BusType": "USB"}])
        self.assertEqual(len(d), 1)

    def test_bad_json(self):
        for bad in ("nope", "42", '{"Disks": [1]}'):
            with self.assertRaises(ValidationError):
                devices.parse_windows(bad)

    def test_powershell_command_is_read_only(self):
        script = devices.POWERSHELL_SCRIPT
        self.assertIn("Get-Disk", script)
        for verb in ("Clear-Disk", "Remove-", "Format-", "Set-", "New-"):
            self.assertNotIn(verb, script)

    def test_list_devices_windows_with_fake_runner(self):
        run = lambda argv, **kw: subprocess.CompletedProcess(argv, 0, json.dumps(WIN), "")
        self.assertEqual(len(devices.list_devices("windows", runner=run)), 7)


if __name__ == "__main__":
    unittest.main()
