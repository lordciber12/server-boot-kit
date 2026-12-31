"""GUI smoke for pages 1-5 with fake devices and a fake ISO state.  Skipped without tkinter/display.

    xvfb-run -a python -m unittest tests.test_gui_pages_45
"""
import unittest

from . import helpers
from .test_gui_app import pump
from .test_gui_smoke import _ROOT, _SKIP, tk
from server_boot_kit import verify
from server_boot_kit.devices import Device

GB = 1000 ** 3
KEY = helpers.make_key()
HASH = "$6$saltsalt$" + "Ab3./" * 17


def fake_devices():
    return [Device("/dev/sda", "linux", 500 * GB, model="NVMe", transport="sata", system_reasons=["mounted:/"]),
            Device("/dev/sdc", "linux", 2000 * GB, model="Archive", transport="sata"),
            Device("/dev/sdb", "linux", 16 * GB, vendor="SanDisk", model="Cruzer", transport="usb", removable=True),
            Device("/dev/sdd", "linux", 32 * GB, model="Ultra", transport="usb", removable=True)]


@unittest.skipIf(_SKIP, _SKIP)
class Pages45Tests(unittest.TestCase):
    def make(self, devices=fake_devices, lang="en", env=None, asker=None):
        from server_boot_kit.gui.app import Shell
        from server_boot_kit.gui.pages.usb import UsbPage
        from server_boot_kit.gui.wizard import WizardController, WizardState
        UsbPage.lister = staticmethod(devices)
        UsbPage.asker = staticmethod(asker) if asker else None
        self.addCleanup(lambda: (setattr(UsbPage, "lister", None), setattr(UsbPage, "asker", None)))
        self.top = tk.Toplevel(_ROOT)
        self.addCleanup(self.top.destroy)
        state = WizardState(distro="ubuntu", iso_path="/fake/ubuntu.iso", iso_verified=True,
                            iso_check=verify.CHECKSUM_VERIFIED, hostname="web01", username="tony", ssh_keys=[KEY],
                            password_hash=HASH, timezone="Europe/Madrid", keyboard="es")
        self.ctl = WizardController(state, environ=env if env is not None else {})
        self.sh = Shell(tk, self.top, self.ctl, lang, pulse=False, animate=False)
        return self.sh

    def to(self, step):
        if not hasattr(self, "sh"):
            self.make()
        for _ in range(5):
            if self.sh.current == step:
                break
            self.assertTrue(self.sh.go_next(), self.sh.current)
        self.assertEqual(self.sh.current, step)
        pump(self.top, 0.05)
        return self.sh.pages[step]

    def shown(self, page):
        return page.text.get("1.0", "end")

    # -- review ------------------------------------------------------------------------
    def test_visit_pages_1_to_5(self):
        sh = self.make()
        self.top.deiconify()
        for step in ("welcome", "iso", "identity", "review"):
            self.assertEqual(sh.current, step)
            if step != "review":
                self.assertTrue(sh.go_next(), step)
        pump(self.top, 0.1)
        self.assertTrue(sh.pages["review"].frame.winfo_ismapped())
        self.assertTrue(sh.go_next())
        pump(self.top, 0.1)
        self.assertEqual(sh.current, "usb")
        self.assertTrue(sh.pages["usb"].frame.winfo_ismapped())
        self.assertFalse(sh.next_btn.enabled)

    def test_review_text_is_readonly_highlighted_and_masked(self):
        page = self.to("review")
        text = self.shown(page)
        self.assertIn("autoinstall:", text)
        self.assertNotIn(HASH, text)
        self.assertNotIn(HASH.split("$")[3], text)
        self.assertNotIn(KEY.split()[1], text)
        self.assertIn("$6$********", text)
        self.assertEqual(str(page.text.cget("state")), "disabled")
        page.text.insert("1.0", "tamper")                       # ignored while disabled
        self.assertNotIn("tamper", self.shown(page))
        self.assertTrue(page.text.tag_ranges("comment"))
        self.assertTrue(page.text.tag_ranges("key"))
        self.assertTrue(page.text.tag_ranges("mask"))

    def test_review_cards_show_distro_iso_host_network(self):
        page = self.to("review")
        iso_chip, iso_lines = page.cards["iso"]
        self.assertIn("Checksum verified", iso_chip.text)
        self.assertEqual(iso_chip.kind, "ok")
        self.assertIn("ubuntu.iso", iso_lines.cget("text"))
        self.assertIn("web01", page.cards["identity"][1].cget("text"))
        self.assertIn("tony", page.cards["identity"][1].cget("text"))
        self.assertIn("DHCP", page.cards["network"][1].cget("text"))

    def test_unattended_checkbox_default_off_then_warning_and_ack_gate_next(self):
        sh = self.make()
        page = self.to("review")
        self.assertFalse(self.ctl.state.fully_unattended)
        self.assertEqual(page.warn.winfo_manager(), "")
        self.assertTrue(sh.next_btn.enabled)
        asks = self.shown(page)
        page.un_check.invoke()
        self.assertTrue(self.ctl.state.fully_unattended)
        self.assertEqual(page.warn.winfo_manager(), "pack")
        self.assertEqual(str(page.warn.cget("bg")), "#ff5d5d")
        self.assertFalse(sh.next_btn.enabled)
        self.assertFalse(sh.go_next())
        self.assertNotEqual(self.shown(page), asks)               # the answer file changed
        page.ack_check.invoke()
        self.assertTrue(sh.next_btn.enabled)
        page.un_check.invoke()                                    # off again: ack dropped
        self.assertFalse(self.ctl.state.unattended_ack)
        self.assertEqual(self.shown(page), asks)

    def test_review_with_broken_settings_shows_a_message_not_a_crash(self):
        page = self.to("review")
        self.ctl.update(hostname="")
        page.render()
        self.assertIn("cannot be built", self.shown(page))

    # -- usb -----------------------------------------------------------------------------
    def test_usb_offers_only_safe_devices_none_preselected(self):
        page = self.to("usb")
        self.assertEqual(sorted(page.cards), ["/dev/sdb", "/dev/sdd"])
        self.assertEqual(self.ctl.state.device, "")
        self.assertFalse(any(c.selected for c in page.cards.values()))
        self.assertFalse(self.sh.next_btn.enabled)
        self.assertIn("Nothing is preselected", page.hint.cget("text"))
        self.assertIn("2 other", page.note.cget("text"))

    def test_selecting_a_card_enables_next_and_marks_it(self):
        page = self.to("usb")
        self.top.deiconify()
        pump(self.top, 0.1)
        page.cards["/dev/sdb"].event_generate("<ButtonRelease-1>", x=3, y=3)
        self.assertEqual(self.ctl.state.device, "/dev/sdb")
        self.assertTrue(page.cards["/dev/sdb"].selected)
        self.assertFalse(page.cards["/dev/sdd"].selected)
        self.assertTrue(self.sh.next_btn.enabled)
        self.assertEqual(self.ctl.state.device_confirm_text, "")
        page.select("/dev/sda")                                    # system disk: refused
        self.assertEqual(self.ctl.state.device, "/dev/sdb")

    def test_next_opens_the_typed_confirmation_and_only_the_exact_id_passes(self):
        asked = []
        answers = iter(["yes", "/dev/sdd", "  /dev/sdb "])

        def asker(device_id, detail):
            asked.append((device_id, detail))
            return next(answers)
        sh = self.make(asker=asker)
        page = self.to("usb")
        page.select("/dev/sdb")
        for _ in range(2):                                         # "yes" and a different id are refused
            self.assertFalse(sh.go_next())
            self.assertEqual(sh.current, "usb")
            self.assertEqual(self.ctl.state.device_confirm_text, "")
        self.assertTrue(sh.go_next())
        self.assertEqual(sh.current, "write")
        self.assertEqual(self.ctl.state.device_confirm_text, "/dev/sdb")
        self.assertEqual([a[0] for a in asked], ["/dev/sdb"] * 3)
        self.assertIn("SanDisk Cruzer", asked[0][1])

    def test_cancelled_confirmation_stays_and_stores_nothing(self):
        sh = self.make(asker=lambda i, d: None)
        page = self.to("usb")
        page.select("/dev/sdb")
        self.assertFalse(sh.go_next())
        self.assertEqual((sh.current, self.ctl.state.device_confirm_text), ("usb", ""))

    def test_real_modal_confirm_stays_disabled_until_exact_id_typed(self):
        sh = self.make()
        page = self.to("usb")
        page.select("/dev/sdb")
        seen = {}
        self.top.after(150, lambda: self._type_in_modal(seen))     # types into the real DarkModal, then confirms
        self.assertTrue(sh.go_next())
        self.assertEqual(self.ctl.state.device_confirm_text, "/dev/sdb")
        self.assertEqual(seen["states"], [False, False, True])
        self.assertEqual(sh.current, "write")

    def _type_in_modal(self, seen):
        from server_boot_kit.gui.widgets import DarkModal
        dlg = [w for w in self.top.winfo_children() if isinstance(w, DarkModal)][0]
        seen["states"] = []
        for text in ("yes", "/dev/sd", "/dev/sdb"):
            dlg.var.set(text)
            dlg.update_idletasks()
            seen["states"].append(dlg.can_confirm)
        dlg.confirm()

    def test_refresh_button_relists_and_drops_a_removed_device(self):
        devices = fake_devices()
        sh = self.make(devices=lambda: list(devices))
        page = self.to("usb")
        page.select("/dev/sdb")
        devices.pop(2)
        page.refresh_btn.invoke()
        self.assertEqual(sorted(page.cards), ["/dev/sdd"])
        self.assertEqual(self.ctl.state.device, "")
        self.assertFalse(sh.next_btn.enabled)

    def test_empty_state_draws_an_illustration_on_a_canvas(self):
        page = self.to("usb")
        page.uc.lister = lambda: [fake_devices()[0], fake_devices()[1]]
        page.refresh_btn.invoke()
        self.assertEqual(page.cards, {})
        self.assertGreater(len(page.empty_canvas.find_all()), 5)
        self.assertEqual(page.empty_canvas.winfo_class(), "Canvas")
        self.assertFalse(self.sh.next_btn.enabled)

    def test_listing_failure_shows_an_error_state(self):
        from server_boot_kit.errors import OperationError

        def boom():
            raise OperationError("err.device.list_failed")
        self.make(devices=boom)
        page = self.to("usb")
        self.assertEqual(page.cards, {})
        self.assertIsNotNone(page.uc.error)
        self.assertFalse(self.sh.next_btn.enabled)

    def test_simulation_switch_is_visible_on_the_page_and_follows_the_wizard(self):
        sh = self.make()
        page = self.to("usb")
        self.assertTrue(self.ctl.state.simulation)
        self.assertIn("nothing will be written", page.sim_label.cget("text"))
        page.sim.toggle()
        self.assertFalse(self.ctl.state.simulation)
        self.assertIn("really writes", page.sim_label.cget("text"))
        self.assertFalse(sh.sim_switch.value)                        # the top-bar switch stays in sync

    def test_simulation_locked_by_environment(self):
        self.make(env={"SERVER_BOOT_KIT_SIMULATE": "1"})
        page = self.to("usb")
        self.assertTrue(page.sim.locked)
        self.assertFalse(page.sim.toggle())
        self.assertIn("locked", page.sim_label.cget("text"))

    def test_spanish_pages_and_language_rebuild_keep_the_selection(self):
        sh = self.make(lang="es")
        page = self.to("usb")
        page.select("/dev/sdb")
        self.assertIn("Elegido", page.hint.cget("text"))
        sh.set_lang("en")
        pump(self.top, 0.1)
        self.assertEqual(self.ctl.state.device, "/dev/sdb")
        self.assertEqual(sh.pages["usb"].uc.selected, "/dev/sdb")
        self.assertEqual(sh.current, "usb")

    def test_back_from_write_requires_a_fresh_confirmation(self):
        sh = self.make(asker=lambda i, d: i)
        page = self.to("usb")
        page.select("/dev/sdd")
        self.assertTrue(sh.go_next())
        self.assertTrue(sh.go_back())
        self.assertEqual(sh.current, "usb")
        self.assertTrue(sh.next_btn.enabled)
        sh.pages["usb"].asker = lambda i, d: "nope"
        self.assertFalse(sh.go_next())
        self.assertEqual(self.ctl.state.device_confirm_text, "")


if __name__ == "__main__":
    unittest.main()
