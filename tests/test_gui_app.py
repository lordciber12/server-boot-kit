"""App window + welcome page smoke tests.  Skipped (not failed) without tkinter or a display.

    xvfb-run -a python -m unittest tests.test_gui_app
"""
import time
import unittest

from . import helpers  # noqa: F401

from .test_gui_smoke import _ROOT, _SKIP, tk     # share the single Tk root (and its skip reason)


def pump(top, seconds=0.0, until=None):
    end = time.monotonic() + seconds
    while True:
        top.update()
        if (until and until()) or time.monotonic() >= end:
            return
        time.sleep(0.005)


@unittest.skipIf(_SKIP, _SKIP)
class AppTests(unittest.TestCase):
    def make(self, env=None, lang="en", animate=False):
        from server_boot_kit.gui.app import Shell
        from server_boot_kit.gui.wizard import WizardController
        self.top = tk.Toplevel(_ROOT)
        self.addCleanup(self.top.destroy)
        self.ctl = WizardController(environ=env or {})
        self.sh = Shell(tk, self.top, self.ctl, lang, pulse=False, animate=animate)
        self.top.update_idletasks()
        return self.sh

    def test_window_basics_and_all_seven_pages(self):
        from server_boot_kit.gui.pages import PlaceholderPage
        from server_boot_kit.gui.pages.welcome import WelcomePage
        from server_boot_kit.gui.wizard import STEPS
        sh = self.make()
        self.assertEqual(self.top.minsize(), (900, 600))
        self.assertEqual(self.top.title(), "Server Boot Kit")
        self.assertEqual(set(sh.pages), set(STEPS))
        self.assertIsInstance(sh.pages["welcome"], WelcomePage)
        from server_boot_kit.gui.pages.identity import IdentityPage
        from server_boot_kit.gui.pages.iso import IsoPage
        self.assertIsInstance(sh.pages["iso"], IsoPage)
        self.assertIsInstance(sh.pages["identity"], IdentityPage)
        from server_boot_kit.gui.pages.review import ReviewPage
        from server_boot_kit.gui.pages.usb import UsbPage
        self.assertIsInstance(sh.pages["review"], ReviewPage)
        self.assertIsInstance(sh.pages["usb"], UsbPage)
        from server_boot_kit.gui.pages.write import WritePage
        self.assertIsInstance(sh.pages["write"], WritePage)
        for s in STEPS[6:]:
            self.assertIsInstance(sh.pages[s], PlaceholderPage)
        self.assertEqual(sh.current, "welcome")
        self.assertFalse(sh.back_btn.enabled)

    def test_welcome_has_four_cards_and_next_is_gated_by_selection(self):
        sh = self.make()
        page = sh.pages["welcome"]
        self.assertEqual(sorted(page.cards), ["almalinux", "debian", "rocky", "ubuntu"])
        self.assertFalse(sh.next_btn.enabled)
        self.assertFalse(sh.go_next())
        self.assertEqual(sh.current, "welcome")
        page.cards["debian"].on_click()
        self.assertEqual(self.ctl.state.distro, "debian")
        self.assertTrue(page.cards["debian"].selected)
        self.assertFalse(page.cards["rocky"].selected)
        self.assertIn("Debian", page.chosen.cget("text"))
        self.assertTrue(sh.next_btn.enabled)
        self.assertGreater(len(page.marks["debian"].find_all()), 1)

    def test_clicking_a_card_with_a_real_event_selects_it(self):
        sh = self.make()
        self.top.deiconify()
        pump(self.top, 0.1)
        card = sh.pages["welcome"].cards["rocky"]
        card.event_generate("<ButtonRelease-1>", x=3, y=3)
        self.assertEqual(self.ctl.state.distro, "rocky")

    def test_enter_is_next_and_escape_is_back(self):
        sh = self.make()
        sh.pages["welcome"].select("ubuntu")
        self.top.deiconify()
        self.top.focus_force()
        pump(self.top, 0.2)
        self.top.event_generate("<Return>")
        self.assertEqual(sh.current, "iso")
        self.assertTrue(sh.back_btn.enabled)
        self.assertFalse(sh.next_btn.enabled)
        self.top.event_generate("<Return>")         # gated: stays
        self.assertEqual(sh.current, "iso")
        self.top.event_generate("<Escape>")
        self.assertEqual(sh.current, "welcome")
        self.assertEqual(self.ctl.state.distro, "ubuntu")
        self.assertTrue(sh.pages["welcome"].cards["ubuntu"].selected)

    def test_page_hooks_are_called(self):
        sh = self.make()
        calls = []
        iso = sh.pages["iso"]
        iso.on_enter = lambda: calls.append("enter")
        iso.on_leave = lambda: calls.append("leave")
        sh.pages["welcome"].select("almalinux")
        sh.go_next()
        sh.go_back()
        self.assertEqual(calls, ["enter", "leave"])

    def test_simulation_switch_default_on_and_toggles(self):
        sh = self.make()
        self.assertTrue(sh.sim_switch.value and not sh.sim_switch.locked)
        self.assertEqual(sh.chip.text, "Simulation")
        self.assertTrue(sh.sim_switch.toggle())
        self.assertFalse(self.ctl.state.simulation)
        self.assertEqual(sh.chip.text, "Live write")

    def test_simulation_locked_by_env(self):
        sh = self.make({"SERVER_BOOT_KIT_SIMULATE": "1"})
        self.assertTrue(sh.sim_switch.locked and sh.sim_switch.value)
        self.assertFalse(sh.sim_switch.toggle())
        self.assertTrue(self.ctl.state.simulation)
        self.assertEqual(sh.chip.text, "Simulation (locked)")

    def test_language_switch_rebuilds_in_spanish_and_keeps_choice(self):
        sh = self.make()
        sh.pages["welcome"].select("rocky")
        sh.lang_switch.select("es")
        self.assertEqual(sh.lang, "es")
        self.assertEqual(sh.next_btn.text, "Siguiente")
        self.assertTrue(sh.pages["welcome"].cards["rocky"].selected)
        self.assertTrue(sh.next_btn.enabled)
        self.assertIn("Rocky", sh.pages["welcome"].chosen.cget("text"))
        sh.lang_switch.select("en")
        self.assertEqual(sh.next_btn.text, "Next")

    def test_animated_transition_runs_and_finishes(self):
        sh = self.make(animate=True)
        sh.pages["welcome"].select("debian")
        self.top.deiconify()
        pump(self.top, 0.05)
        self.assertTrue(sh.go_next())
        self.assertTrue(sh.container.transitioning)
        pump(self.top, 2.0, until=lambda: not sh.container.transitioning)
        self.assertFalse(sh.container.transitioning)
        self.assertEqual(sh.current, "iso")
        self.assertEqual(sh.pages["welcome"].frame.winfo_manager(), "")
        self.assertEqual(sh.pages["iso"].frame.winfo_manager(), "place")

    def test_card_hover_glow_changes_border(self):
        sh = self.make()
        card = sh.pages["welcome"].cards["ubuntu"]
        rest = str(card.cget("highlightbackground"))
        card._hover = 1.0
        card._draw()
        self.assertNotEqual(rest, str(card.cget("highlightbackground")))


if __name__ == "__main__":
    unittest.main()
