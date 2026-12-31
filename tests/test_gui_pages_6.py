"""GUI smoke for the Write page and a walk through all 7 pages in SIMULATION with fake devices and a fake ISO.
Skipped without tkinter/display.

    xvfb-run -a python -m unittest tests.test_gui_pages_6

Named so that it runs BEFORE test_gui_smoke, whose tearDownModule destroys the shared Tk root.
"""
import unittest
from unittest import mock

from . import helpers
from .test_gui_app import pump
from .test_gui_pages_45 import HASH, KEY, fake_devices
from .test_gui_smoke import _ROOT, _SKIP, tk
from server_boot_kit import verify
from server_boot_kit.gui.wizard import STEPS


def texts(widget):
    """Every label text under ``widget`` (and Text widget contents), for assertions on what is on screen."""
    out = []
    for w in widget.winfo_children():
        if isinstance(w, tk.Label):
            out.append(w.cget("text"))
        elif isinstance(w, tk.Text):
            out.append(w.get("1.0", "end"))
        out += texts(w)
    return out


@unittest.skipIf(_SKIP, _SKIP)
class WritePageTests(unittest.TestCase):
    def make(self, lang="en", env=None, simulation=True, options=None):
        from server_boot_kit.gui.app import Shell
        from server_boot_kit.gui.pages.usb import UsbPage
        from server_boot_kit.gui.pages.write import WritePage
        from server_boot_kit.gui.wizard import WizardController, WizardState
        UsbPage.lister = staticmethod(fake_devices)
        UsbPage.asker = staticmethod(lambda device_id, detail: device_id)       # types the exact id
        WritePage.options = dict(pace=0.0)
        WritePage.options.update(options or {})
        self.addCleanup(lambda: (setattr(UsbPage, "lister", None), setattr(UsbPage, "asker", None),
                                 setattr(WritePage, "options", {})))
        self.top = tk.Toplevel(_ROOT)
        self.addCleanup(self.top.destroy)
        state = WizardState(distro="ubuntu", iso_path="/fake/ubuntu.iso", iso_verified=True,
                            iso_check=verify.CHECKSUM_VERIFIED, hostname="web01", username="tony", ssh_keys=[KEY],
                            password_hash=HASH, timezone="Europe/Madrid", keyboard="es", simulation=simulation)
        self.ctl = WizardController(state, environ=env if env is not None else {})
        self.sh = Shell(tk, self.top, self.ctl, lang, pulse=False, animate=False)
        return self.sh

    def to_write(self):
        sh = self.sh
        for step in ("iso", "identity", "review", "usb"):
            self.assertTrue(sh.go_next(), sh.current)
            self.assertEqual(sh.current, step)
        sh.pages["usb"].select("/dev/sdb")
        self.assertTrue(sh.go_next())                       # typed confirmation through the asker
        self.assertEqual(sh.current, "write")
        pump(self.top, 0.05)
        return sh.pages["write"]

    def finish(self, page, until):
        pump(self.top, 20, until=until)
        pump(self.top, 0.1)

    # -- tests ----------------------------------------------------------------------------------
    def test_walk_all_seven_pages_in_simulation(self):
        from server_boot_kit.gui.pages.write import WritePage
        sh = self.make()
        self.top.deiconify()
        seen = [sh.current]
        self.assertEqual(seen, ["welcome"])
        page = None
        for _ in range(5):
            self.assertTrue(sh.go_next())
            seen.append(sh.current)
            if sh.current == "usb":
                sh.pages["usb"].select("/dev/sdb")
        self.assertEqual(sh.current, "write")
        page = sh.pages["write"]
        self.assertIsInstance(page, WritePage)
        pump(self.top, 0.1)
        self.assertFalse(sh.next_btn.enabled)                # gated until the write finished
        self.assertTrue(page.start_btn.enabled)
        self.assertIn("SIMULATION", page.mode.cget("text"))
        with mock.patch("subprocess.run", side_effect=AssertionError("subprocess")), \
                mock.patch("subprocess.Popen", side_effect=AssertionError("subprocess")):
            page.on_start()
            self.finish(page, lambda: page.wc.state == "success")
        self.assertEqual(page.wc.state, "success")
        self.assertTrue(page.wc.simulated)
        self.assertEqual(page.bar.target, 1.0)
        shown = "\n".join(texts(page.success))
        self.assertIn("ONLY A SIMULATION", shown)
        self.assertIn("NOT written or changed", shown)
        self.assertIn("How you would boot from the USB", shown)
        self.assertIn("boot menu", shown)
        self.assertTrue(page.success.winfo_ismapped())
        self.assertFalse(page.main.winfo_ismapped())
        self.assertTrue(sh.next_btn.enabled)
        self.assertTrue(sh.go_next())
        seen.append(sh.current)
        self.assertEqual(seen, list(STEPS))
        self.assertFalse(sh.back_btn.enabled)                # done: no way back

    def test_progress_checklist_and_log_while_running(self):
        sh = self.make(options={"pace": 0.15})
        page = self.to_write()
        page.on_start()
        pump(self.top, 0.5)
        self.assertEqual(page.wc.state, "running")
        self.assertFalse(page.start_btn.enabled)
        self.assertTrue(page.cancel_btn.enabled)
        self.assertFalse(sh.back_btn.enabled)
        steps = page.steps_text.get("1.0", "end")
        self.assertIn("Prepare the files", steps)
        self.assertIn("Format /dev/sdb1 as FAT32", steps)
        self.assertIn("\u2713", steps)                       # something already ticked
        self.assertIn("NOT executed", page.log_text.get("1.0", "end"))
        self.assertGreater(page.bar.target, 0.0)
        self.assertIn("Step", page.status.cget("text"))
        page.on_cancel()
        self.finish(page, lambda: not page.wc.active)

    def test_cancel_shows_cancelled_state_and_retry_works(self):
        sh = self.make(options={"pace": 0.2})
        page = self.to_write()
        page.on_start()
        pump(self.top, 0.3)
        page.on_cancel()
        self.finish(page, lambda: page.wc.state == "cancelled")
        self.assertEqual(page.wc.state, "cancelled")
        self.assertIn("Cancelled", page.result_title.cget("text"))
        self.assertEqual(page.start_btn.text, "Try again")
        self.assertFalse(sh.next_btn.enabled)
        self.assertTrue(sh.back_btn.enabled)
        page.wc.pace = 0.0
        page.on_start()
        self.finish(page, lambda: page.wc.state == "success")
        self.assertEqual(page.wc.state, "success")

    def test_missing_root_is_a_clear_error_and_nothing_runs(self):
        calls = []
        sh = self.make(simulation=False, options={
            "privileged": False, "run": lambda *a, **k: calls.append(a), "inspector": lambda *a: {},
            "stager": mock.Mock(), "staging_factory": lambda: "/tmp/sbk-never-created"})
        self.ctl.update(simulation=False)
        page = self.to_write()
        self.assertIn("REAL WRITE", page.mode.cget("text"))
        self.assertEqual(page.start_btn.text, "Write the USB stick")
        with mock.patch("shutil.rmtree"):
            page.on_start()
            self.finish(page, lambda: page.wc.state == "failed")
        self.assertEqual(page.wc.state, "failed")
        self.assertEqual(calls, [])
        self.assertIn("root", page.result_title.cget("text"))
        body = page.result_text.cget("text")
        self.assertIn("sudo", body)
        self.assertIn("never raises its own privileges", body)
        self.assertEqual(page.start_btn.text, "Try again")
        self.assertFalse(sh.next_btn.enabled)

    def test_real_mode_needs_the_typed_confirmation_to_still_be_in_state(self):
        calls = []
        sh = self.make(simulation=False, options={"privileged": True, "run": lambda *a, **k: calls.append(a),
                                                  "inspector": lambda *a: {}})
        self.ctl.update(simulation=False)
        page = self.to_write()
        self.ctl.state.device_confirm_text = ""
        page.on_start()
        pump(self.top, 0.2)
        self.assertEqual(calls, [])
        self.assertEqual(page.wc.state, "failed")

    def test_env_lock_keeps_simulation_and_says_so(self):
        sh = self.make(env={"SERVER_BOOT_KIT_SIMULATE": "1"}, simulation=False)
        page = self.to_write()
        self.assertIn("SERVER_BOOT_KIT_SIMULATE=1", page.mode.cget("text"))
        self.assertTrue(self.ctl.state.simulation)

    def test_going_back_discards_the_result(self):
        sh = self.make()
        page = self.to_write()
        page.on_start()
        self.finish(page, lambda: page.wc.state == "success")
        self.assertTrue(sh.go_back())
        self.assertEqual(sh.current, "usb")
        self.assertEqual(page.wc.state, "idle")
        self.assertEqual(self.ctl.progress.status, "idle")
        self.assertTrue(page.wc is sh.write_ctl)

    def test_language_switch_keeps_the_result_and_is_translated(self):
        sh = self.make()
        page = self.to_write()
        page.on_start()
        self.finish(page, lambda: page.wc.state == "success")
        sh.set_lang("es")
        pump(self.top, 0.1)
        page = sh.pages["write"]
        shown = "\n".join(texts(page.success))
        self.assertIn("SOLO UNA SIMULACI", shown)
        self.assertIn("men\u00fa de arranque", shown)

    def test_spanish_page_builds_and_mode_banner_is_spanish(self):
        sh = self.make(lang="es")
        page = self.to_write()
        self.assertIn("SIMULACI", page.mode.cget("text"))
        self.assertEqual(page.start_btn.text, "Empezar")


if __name__ == "__main__":
    unittest.main()
