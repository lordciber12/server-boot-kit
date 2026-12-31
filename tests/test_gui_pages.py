"""Smoke + behaviour tests for the ISO and Identity pages (steps 2 and 3).  Skipped without tkinter/display.

    xvfb-run -a python -m unittest tests.test_gui_pages
"""
import gc
import hashlib
import os
import tempfile
import time
import unittest

from . import helpers
from .test_gui_app import pump
from .test_gui_smoke import _ROOT, _SKIP, tk
from server_boot_kit import verify

KEY = helpers.make_key()
PRIV = "-----BEGIN OPENSSH PRIVATE KEY-----\nb3BlbnNzaC1rZXktdjEAAAAABG5vbmU="
DATA = b"iso" * 1000
SHA = hashlib.sha256(DATA).hexdigest()


@unittest.skipIf(_SKIP, _SKIP)
class PageTests(unittest.TestCase):
    def make(self, lang="en"):
        from server_boot_kit.gui.app import Shell
        from server_boot_kit.gui.wizard import WizardController
        # Collect garbage tk Variables of earlier tests HERE (main thread). Otherwise the cyclic GC can run their
        # __del__ inside a download worker thread, where each Tcl call blocks ~1 s waiting for the main loop and
        # the 5 s wait() below times out (a latent, allocation-timing dependent flake).
        gc.collect()
        self.top = tk.Toplevel(_ROOT)
        self.addCleanup(gc.collect)
        self.addCleanup(self.top.destroy)
        self.ctl = WizardController(environ={})
        self.sh = Shell(tk, self.top, self.ctl, lang, pulse=False, animate=False)
        self.ctl.update(distro="ubuntu")
        self.top.update_idletasks()
        return self.sh

    def goto(self, step):
        for s in ("welcome", "iso", "identity"):
            if s == step:
                break
            if s == "iso":
                self.ctl.update(iso_path="/x.iso", iso_verified=True)
            self.assertTrue(self.sh.go_next(), s)
        self.assertEqual(self.sh.current, step)

    def wait(self, ic, secs=5):
        end = time.monotonic() + secs
        page = self.sh.pages["iso"]
        while ic.running and time.monotonic() < end:
            pump(self.top, 0.02)
        pump(self.top, 0.3)                       # let the page's own poll loop render the final state
        self.assertFalse(ic.running)
        return page

    # -- ISO -----------------------------------------------------------------------------
    def test_pages_1_to_3_are_visited(self):
        sh = self.make()
        self.assertEqual(sh.current, "welcome")
        self.ctl.update(iso_path="/x.iso", iso_verified=True)
        self.assertTrue(sh.go_next())
        self.assertEqual(sh.current, "iso")
        self.top.deiconify()
        pump(self.top, 0.1)
        self.assertTrue(sh.pages["iso"].frame.winfo_ismapped())
        self.assertTrue(sh.go_back() and sh.go_next())                      # back and forth keeps working
        self.assertEqual(sh.current, "iso")
        page = sh.pages["identity"]
        page.vars["hostname"].set("srv")
        page.vars["username"].set("admin")
        page.keys.insert("1.0", KEY)
        pump(self.top, 0.05)
        self.assertTrue(sh.go_next())
        self.assertEqual(sh.current, "identity")
        pump(self.top, 0.1)
        self.assertTrue(page.frame.winfo_ismapped())
        self.assertTrue(sh.next_btn.enabled)

    def test_iso_next_is_gated_and_unverified_needs_the_checkbox(self):
        sh = self.make()
        sh.go_next()
        page = sh.pages["iso"]
        self.assertFalse(sh.next_btn.enabled)
        self.assertEqual(str(page.opt.cget("state")), "disabled")           # nothing chosen yet
        self.ctl.update(iso_path="/some.iso")
        page.render()
        self.assertFalse(sh.next_btn.enabled)
        self.assertEqual(str(page.opt.cget("state")), "normal")
        self.assertFalse(page.banner.winfo_manager())
        page.opt.invoke()
        self.assertTrue(self.ctl.state.iso_unverified_ok)
        self.assertEqual(page.banner.winfo_manager(), "pack")               # red banner
        self.assertEqual(str(page.banner.cget("bg")), "#ff5d5d")
        self.assertTrue(sh.next_btn.enabled)
        page.opt.invoke()
        self.assertFalse(sh.next_btn.enabled)
        self.assertFalse(page.banner.winfo_manager())

    def test_iso_download_with_fake_downloader_shows_chips_and_enables_next(self):
        sh = self.make()
        sh.go_next()
        page = sh.pages["iso"]
        seen = []

        def fake(req, progress, cancelled):
            seen.append(req.distro)
            progress("download", 10, 100)
            time.sleep(0.15)
            progress("verify", 100, 100)
            return "/tmp/fake.iso", verify.VerifyResult(verify.CHECKSUM_VERIFIED, SHA, "")
        page.ic.downloader = fake
        page.dl_btn.invoke()
        self.assertTrue(page.ic.running)
        self.assertFalse(page.dl_btn.enabled)
        self.assertTrue(page.cancel_btn.enabled)
        self.assertFalse(sh.next_btn.enabled)
        self.wait(page.ic)
        self.assertEqual(seen, ["ubuntu"])
        self.assertEqual([c.kind for c in page.chips], ["ok", "warn"])
        self.assertIn("Checksum verified", page.chips[0].text)
        self.assertIn("NOT verified", page.chips[1].text)
        self.assertTrue(sh.next_btn.enabled)
        self.assertEqual(page.bar.target, 1.0)
        self.assertEqual(self.ctl.state.iso_path, "/tmp/fake.iso")

    def test_iso_progress_text_has_speed_and_eta_and_cancel_works(self):
        sh = self.make()
        sh.go_next()
        page = sh.pages["iso"]

        def slow(req, progress, cancelled):
            for i in range(200):
                progress("download", i * 1000, 200000)
                time.sleep(0.02)
        page.ic.downloader = slow
        page.dl_btn.invoke()
        pump(self.top, 0.6)
        self.assertEqual(page.phase.cget("text"), "Downloading")
        self.assertIn("ETA", page.detail.cget("text"))
        self.assertGreater(page.bar.target, 0)
        page.cancel_btn.invoke()
        self.wait(page.ic)
        self.assertEqual(page.ic.status, "cancelled")
        self.assertIn("Cancelled", page.error.cget("text"))
        self.assertFalse(sh.next_btn.enabled)
        self.assertTrue(page.dl_btn.enabled)

    def test_iso_failed_download_shows_red_chip_and_message(self):
        from server_boot_kit.gui import iso_logic as L

        def bad(req, progress, cancelled):
            raise L.VerifyFailed("/tmp/bad.iso", L.VerifyError("err.verify.mismatch", expected="a" * 64,
                                                               actual="b" * 64))
        sh = self.make()
        sh.go_next()
        page = sh.pages["iso"]
        page.ic.downloader = bad
        page.dl_btn.invoke()
        self.wait(page.ic)
        self.assertEqual([c.kind for c in page.chips], ["error"])
        self.assertIn("FAILED", page.chips[0].text)
        self.assertIn("...", page.error.cget("text"))
        self.assertFalse(sh.next_btn.enabled)

    def test_iso_local_file_with_checksum(self):
        sh = self.make()
        sh.go_next()
        page = sh.pages["iso"]
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "x.iso")
            with open(path, "wb") as fh:
                fh.write(DATA)
            page.mode_var.set("local")
            page.on_mode()
            self.assertEqual(page.local_frame.winfo_manager(), "pack")
            self.assertEqual(page.dl_frame.winfo_manager(), "")
            page.path_var.set(path)
            page.hash_var.set(SHA)
            page.use_btn.invoke()
            self.wait(page.ic)
        self.assertTrue(self.ctl.state.iso_verified)
        self.assertTrue(sh.next_btn.enabled)
        self.assertEqual(page.chips[0].kind, "ok")

    def test_iso_local_file_wrong_checksum_blocks(self):
        sh = self.make()
        sh.go_next()
        page = sh.pages["iso"]
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "x.iso")
            with open(path, "wb") as fh:
                fh.write(DATA)
            page.mode_var.set("local")
            page.on_mode()
            page.path_var.set(path)
            page.hash_var.set("0" * 64)
            page.use_btn.invoke()
            self.wait(page.ic)
        self.assertFalse(sh.next_btn.enabled)
        self.assertEqual(page.chips[0].kind, "error")

    def test_iso_state_survives_language_switch_and_running_job_is_kept(self):
        sh = self.make()
        sh.go_next()
        page = sh.pages["iso"]
        self.ctl.update(iso_path="/x.iso")
        page.render()
        page.opt.invoke()
        sh.lang_switch.select("es")
        page = sh.pages["iso"]
        self.assertTrue(page.opt_var.get())
        self.assertEqual(page.banner.winfo_manager(), "pack")
        self.assertIn("SIN VERIFICAR", page.banner.cget("text"))
        self.assertTrue(sh.next_btn.enabled)

    # -- Identity ----------------------------------------------------------------------------
    def fill(self, page, **vals):
        for k, v in vals.items():
            page.vars[k].set(v)
        pump(self.top, 0.02)

    def test_identity_live_validation_gates_next(self):
        sh = self.make()
        self.goto("identity")
        page = sh.pages["identity"]
        self.assertFalse(sh.next_btn.enabled)
        self.fill(page, hostname="Bad_Host", username="admin")
        self.assertIn("hostname", page.status.cget("text").lower())
        self.assertEqual(str(page.widgets["hostname"].cget("highlightbackground")), "#ff5d5d")
        self.fill(page, hostname="srv1")
        self.assertEqual(str(page.widgets["hostname"].cget("highlightbackground")), "#273142")
        self.assertFalse(sh.next_btn.enabled)                               # no key and no password yet
        page.keys.insert("1.0", KEY)
        pump(self.top, 0.05)
        self.assertIn("1 valid", page.keys_status.cget("text"))
        self.assertTrue(sh.next_btn.enabled)
        self.assertEqual(self.ctl.state.ssh_keys, [KEY])
        self.assertEqual(self.ctl.state.hostname, "srv1")

    def test_identity_rejects_private_key_with_clear_message(self):
        sh = self.make()
        self.goto("identity")
        page = sh.pages["identity"]
        self.fill(page, hostname="srv1", username="admin")
        page.keys.insert("1.0", PRIV)
        pump(self.top, 0.05)
        self.assertIn("PRIVATE", page.keys_status.cget("text"))
        self.assertEqual(self.ctl.state.ssh_keys, [])
        self.assertFalse(sh.next_btn.enabled)

    def test_identity_password_only_hash_in_state(self):
        sh = self.make()
        self.goto("identity")
        page = sh.pages["identity"]
        self.fill(page, hostname="srv1", username="admin", password="correct horse 9", password2="correct horse 9")
        self.assertTrue(self.ctl.state.password_hash.startswith("$6$"))
        self.assertTrue(sh.next_btn.enabled)                                 # a password is enough access
        self.assertNotIn("correct horse", repr(vars(self.ctl.state)))
        self.assertEqual(page.widgets["password"].cget("show"), "\u2022")
        self.fill(page, password2="different")
        self.assertEqual(self.ctl.state.password_hash, "")
        self.assertFalse(sh.next_btn.enabled)

    def test_identity_static_network_fields(self):
        sh = self.make()
        self.goto("identity")
        page = sh.pages["identity"]
        self.fill(page, hostname="srv1", username="admin")
        page.keys.insert("1.0", KEY)
        pump(self.top, 0.05)
        self.assertEqual(str(page.widgets["address"].cget("state")), "disabled")
        page.mode_var.set("static")
        page.changed("mode", "static")
        self.assertEqual(str(page.widgets["address"].cget("state")), "normal")
        self.assertFalse(sh.next_btn.enabled)
        self.fill(page, address="10.0.0.5/24", gateway="10.0.0.1", dns="1.1.1.1")
        self.assertTrue(sh.next_btn.enabled)
        self.assertEqual(self.ctl.state.network_mode, "static")
        self.fill(page, gateway="192.168.9.9")
        self.assertFalse(sh.next_btn.enabled)
        self.assertIn("gateway", page.status.cget("text").lower())

    def test_identity_survives_language_switch_and_can_remove_saved_password(self):
        sh = self.make()
        self.goto("identity")
        page = sh.pages["identity"]
        self.fill(page, hostname="srv1", username="admin", password="correct horse 9", password2="correct horse 9",
                  timezone="Europe/Madrid", keyboard="es")
        sh.lang_switch.select("es")
        page = sh.pages["identity"]
        self.assertEqual(page.vars["hostname"].get(), "srv1")
        self.assertEqual(page.vars["timezone"].get(), "Europe/Madrid")
        self.assertIn("guardado", page.pw_note.cget("text"))
        self.assertEqual(page.remove_btn.winfo_manager(), "pack")
        self.assertTrue(sh.next_btn.enabled)
        page.remove_btn.invoke()
        self.assertEqual(self.ctl.state.password_hash, "")
        self.assertFalse(sh.next_btn.enabled)

    def test_identity_spanish_messages(self):
        sh = self.make("es")
        self.goto("identity")
        page = sh.pages["identity"]
        self.fill(page, hostname="", username="admin")
        self.assertNotIn("must", page.status.cget("text"))
        self.assertTrue(page.status.cget("text"))


if __name__ == "__main__":
    unittest.main()
