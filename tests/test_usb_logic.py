"""USB page logic: device filtering, selection gating, typed confirmation.  Headless."""
import unittest

from . import helpers
from server_boot_kit.devices import Device
from server_boot_kit.errors import OperationError
from server_boot_kit.gui import usb_logic as U
from server_boot_kit.gui.wizard import STEPS, WizardController, WizardState

GB = 1000 ** 3


def stick(id="/dev/sdb", size=16 * GB, **kw):
    kw.setdefault("model", "Cruzer")
    kw.setdefault("vendor", "SanDisk")
    return Device(id, "linux", size, transport="usb", removable=True, hotplug=True, **kw)


SYSTEM = Device("/dev/sda", "linux", 500 * GB, model="NVMe", transport="sata", system_reasons=["mounted:/"])
USB_SYSTEM = Device("/dev/sdz", "linux", 64 * GB, transport="usb", removable=True, system_reasons=["mounted:/boot"])
FIXED = Device("/dev/sdc", "linux", 2000 * GB, model="Archive", transport="sata")
EMPTY = Device("/dev/sdd", "linux", 0, transport="usb", removable=True)
RO = Device("/dev/sde", "linux", 8 * GB, transport="usb", removable=True, read_only=True)
SD = Device("/dev/mmcblk0", "linux", 32 * GB, transport="mmc", removable=True, model="SD32")
WIN = Device("PhysicalDrive3", "windows", 8 * GB, transport="USB", removable=True, model="Stick")


def make(devices):
    ctl = WizardController(WizardState(), environ={})
    return ctl, U.UsbController(ctl, lambda: list(devices))


class FilterTests(unittest.TestCase):
    def test_only_safe_removable_devices_are_offered(self):
        ctl, uc = make([SYSTEM, USB_SYSTEM, FIXED, EMPTY, RO, stick(), SD])
        uc.refresh()
        self.assertEqual([c.id for c in uc.cards], ["/dev/sdb", "/dev/mmcblk0"])
        self.assertEqual(uc.hidden, 5)

    def test_system_and_fixed_disks_cannot_be_selected(self):
        ctl, uc = make([SYSTEM, USB_SYSTEM, FIXED, stick()])
        uc.refresh()
        for bad in ("/dev/sda", "/dev/sdz", "/dev/sdc", "/dev/nope", "", None):
            self.assertFalse(uc.select(bad), bad)
            self.assertEqual(uc.selected, "")
            self.assertEqual(ctl.state.device, "")
        self.assertTrue(uc.select("/dev/sdb"))

    def test_card_fields(self):
        ctl, uc = make([stick(), WIN])
        uc.refresh()
        a, b = uc.cards
        self.assertEqual((a.id, a.size, a.model, a.bus), ("/dev/sdb", "16.0 GB", "SanDisk Cruzer", "USB"))
        self.assertEqual((b.id, b.bus), ("PhysicalDrive3", "USB"))

    def test_human_size(self):
        self.assertEqual(U.human_size(0), "0 B")
        self.assertEqual(U.human_size(999), "999 B")
        self.assertEqual(U.human_size(1500), "1.5 KB")
        self.assertEqual(U.human_size(15_500_000_000), "15.5 GB")
        self.assertEqual(U.human_size(2_000_000_000_000), "2.0 TB")

    def test_empty_and_error_states(self):
        ctl, uc = make([SYSTEM, FIXED])
        self.assertEqual(uc.refresh(), [])
        self.assertEqual(uc.cards, [])
        self.assertIsNone(uc.error)

        def boom():
            raise OperationError("err.device.list_failed")
        uc2 = U.UsbController(ctl, boom)
        uc2.refresh()
        self.assertEqual(uc2.cards, [])
        self.assertEqual(uc2.error[0], "err.device.list_failed")
        self.assertTrue(uc2.loaded)


class SelectionTests(unittest.TestCase):
    def test_nothing_is_preselected(self):
        ctl, uc = make([stick()])
        uc.refresh()
        self.assertEqual(uc.selected, "")
        self.assertFalse(uc.can_continue)
        self.assertIsNone(uc.begin_confirm())
        self.assertEqual(ctl.state.device, "")

    def test_stale_state_device_is_not_kept_as_preselection(self):
        ctl, uc = make([stick()])
        ctl.update(device="/dev/sdb", device_confirm_text="/dev/sdb")
        uc.refresh()
        self.assertEqual(ctl.state.device, "")
        self.assertEqual(ctl.state.device_confirm_text, "")

    def test_selecting_stores_device_but_not_a_confirmation(self):
        ctl, uc = make([stick(), SD])
        uc.refresh()
        self.assertTrue(uc.select("/dev/sdb"))
        self.assertEqual(ctl.state.device, "/dev/sdb")
        self.assertEqual(ctl.state.device_confirm_text, "")
        self.assertTrue(uc.can_continue)
        self.assertTrue(uc.select("/dev/mmcblk0"))                       # switching device
        self.assertEqual(ctl.state.device, "/dev/mmcblk0")

    def test_changing_device_drops_a_previous_confirmation(self):
        ctl, uc = make([stick(), SD])
        uc.refresh()
        uc.select("/dev/sdb")
        self.assertTrue(uc.confirm("/dev/sdb"))
        uc.select("/dev/mmcblk0")
        self.assertEqual(ctl.state.device_confirm_text, "")

    def test_refresh_drops_a_vanished_selection(self):
        devices = [stick(), SD]
        ctl = WizardController(WizardState(), environ={})
        uc = U.UsbController(ctl, lambda: list(devices))
        uc.refresh()
        uc.select("/dev/sdb")
        uc.confirm("/dev/sdb")
        devices.pop(0)
        uc.refresh()
        self.assertEqual((uc.selected, ctl.state.device, ctl.state.device_confirm_text), ("", "", ""))
        self.assertFalse(uc.can_continue)

    def test_refresh_keeps_a_still_present_selection(self):
        ctl, uc = make([stick()])
        uc.refresh()
        uc.select("/dev/sdb")
        uc.refresh()
        self.assertEqual(uc.selected, "/dev/sdb")

    def test_device_that_becomes_a_system_disk_is_dropped(self):
        devices = [stick()]
        ctl = WizardController(WizardState(), environ={})
        uc = U.UsbController(ctl, lambda: list(devices))
        uc.refresh()
        uc.select("/dev/sdb")
        devices[0] = stick(system_reasons=["mounted:/"])
        uc.refresh()
        self.assertEqual(uc.selected, "")

    def test_clear(self):
        ctl, uc = make([stick()])
        uc.refresh()
        uc.select("/dev/sdb")
        uc.clear()
        self.assertEqual((uc.selected, ctl.state.device), ("", ""))


class ConfirmTests(unittest.TestCase):
    def setUp(self):
        self.ctl, self.uc = make([stick(), WIN])
        self.uc.refresh()
        self.uc.select("/dev/sdb")

    def test_begin_confirm_returns_the_id_to_type(self):
        self.assertEqual(self.uc.begin_confirm(), "/dev/sdb")

    def test_exact_id_is_stored_only_after_matching(self):
        self.assertEqual(self.ctl.state.device_confirm_text, "")
        self.assertTrue(self.uc.confirm("/dev/sdb"))
        self.assertEqual(self.ctl.state.device_confirm_text, "/dev/sdb")
        self.assertEqual(self.ctl.issues("usb"), [])

    def test_surrounding_whitespace_is_ignored_and_not_stored(self):
        self.assertTrue(self.uc.confirm("  /dev/sdb \n"))
        self.assertEqual(self.ctl.state.device_confirm_text, "/dev/sdb")

    def test_no_yes_to_all_and_no_near_misses(self):
        for typed in ("yes", "YES", "y", "Y", "all", "yes to all", "*", "ok", "", " ", None, "/dev/sd", "/dev/sdb1",
                      "/dev/SDB", "dev/sdb", "/dev/sdb /dev/sdc", "sdb", "/dev/sda", "PhysicalDrive3", "/dev/sdb\x00"):
            self.assertFalse(self.uc.confirm(typed), repr(typed))
            self.assertEqual(self.ctl.state.device_confirm_text, "", repr(typed))
            self.assertEqual([i.field for i in self.ctl.issues("usb")], ["device_confirm_text"], repr(typed))

    def test_a_failed_attempt_clears_an_earlier_good_one(self):
        self.assertTrue(self.uc.confirm("/dev/sdb"))
        self.assertFalse(self.uc.confirm("yes"))
        self.assertEqual(self.ctl.state.device_confirm_text, "")

    def test_begin_confirm_drops_an_old_confirmation(self):
        self.uc.confirm("/dev/sdb")
        self.uc.begin_confirm()
        self.assertEqual(self.ctl.state.device_confirm_text, "")

    def test_cannot_confirm_without_a_selection_even_with_a_valid_id(self):
        self.uc.clear()
        self.assertFalse(self.uc.confirm("/dev/sdb"))
        self.assertEqual(self.ctl.state.device_confirm_text, "")

    def test_windows_id(self):
        self.assertTrue(self.uc.select("PhysicalDrive3"))
        self.assertFalse(self.uc.confirm("PhysicalDrive2"))
        self.assertTrue(self.uc.confirm("PhysicalDrive3"))

    def test_next_gating_through_the_wizard(self):
        ctl = self.ctl
        ctl.update(distro="ubuntu", iso_path="/x.iso", iso_verified=True, hostname="h", username="u",
                   ssh_keys=[helpers.make_key()])
        while ctl.step != "usb":
            self.assertTrue(ctl.next(), ctl.step)
        self.assertFalse(ctl.can_next())
        self.assertTrue(self.uc.confirm("/dev/sdb"))
        self.assertTrue(ctl.can_next())
        self.assertTrue(ctl.next())
        self.assertEqual(ctl.step, STEPS[STEPS.index("usb") + 1])


if __name__ == "__main__":
    unittest.main()
