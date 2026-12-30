"""Wizard state additions of step 2B-1b: unverified opt-in, iso_check, timezone, keyboard."""
import unittest

from . import helpers
from server_boot_kit.gui.wizard import WizardController

KEY = helpers.make_key()


def ctl(**f):
    c = WizardController(environ={})
    c.update(**f)
    return c


class IsoGateTests(unittest.TestCase):
    def test_defaults(self):
        c = ctl()
        self.assertEqual((c.state.iso_check, c.state.iso_unverified_ok, c.state.timezone, c.state.keyboard),
                         ("", False, "UTC", "us"))

    def test_unverified_blocks_until_explicit_opt_in(self):
        c = ctl(distro="debian", iso_path="/x.iso")
        self.assertEqual([i.field for i in c.issues("iso")], ["iso_verified"])
        c.update(iso_unverified_ok=True)
        self.assertEqual(c.issues("iso"), [])

    def test_opt_in_without_a_file_still_blocks(self):
        c = ctl(distro="debian", iso_unverified_ok=True)
        self.assertEqual([i.field for i in c.issues("iso")], ["iso_path"])

    def test_changing_path_or_distro_resets_check_and_opt_in(self):
        for change in ({"iso_path": "/y.iso"}, {"distro": "rocky"}):
            c = ctl(distro="debian", iso_path="/x.iso", iso_verified=True, iso_check="checksum-verified",
                    iso_unverified_ok=True)
            c.update(**change)
            self.assertEqual((c.state.iso_verified, c.state.iso_check, c.state.iso_unverified_ok),
                             (False, "", False), change)

    def test_same_path_keeps_check(self):
        c = ctl(distro="debian", iso_path="/x.iso", iso_verified=True, iso_check="checksum-verified")
        c.update(iso_path="/x.iso")
        self.assertTrue(c.state.iso_verified)

    def test_explicit_values_win_over_reset(self):
        c = ctl(distro="debian")
        c.update(iso_path="/x.iso", iso_verified=True, iso_check="signature-verified", iso_unverified_ok=False)
        self.assertEqual((c.state.iso_verified, c.state.iso_check), (True, "signature-verified"))


class IdentityGateTests(unittest.TestCase):
    def base(self, **f):
        return ctl(hostname="srv", username="admin", ssh_keys=[KEY], **f)

    def test_timezone_and_keyboard_validated(self):
        self.assertEqual(self.base().issues("identity"), [])
        self.assertEqual([i.field for i in self.base(timezone="bad zone").issues("identity")], ["timezone"])
        self.assertEqual([i.field for i in self.base(keyboard="X").issues("identity")], ["keyboard"])
        self.assertEqual(self.base(timezone="Europe/Madrid", keyboard="es").issues("identity"), [])


if __name__ == "__main__":
    unittest.main()
