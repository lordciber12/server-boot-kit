"""ISO page logic: speed/ETA, background job, controller states, chips, opt-in, real downloader (mocked I/O)."""
import hashlib
import os
import tempfile
import threading
import time
import unittest
from unittest import mock

from . import helpers  # noqa: F401
from server_boot_kit import verify
from server_boot_kit.errors import NetworkError
from server_boot_kit.gui import iso_logic as L
from server_boot_kit.gui.wizard import WizardController
from server_boot_kit.i18n import t
from server_boot_kit.validate import ValidationError

DATA = b"fake iso bytes" * 100
SHA = hashlib.sha256(DATA).hexdigest()


def ctl(**f):
    c = WizardController(environ={})
    c.update(**dict({"distro": "ubuntu"}, **f))
    return c


def settle(ic, secs=5.0):
    end = time.monotonic() + secs
    while ic.running and time.monotonic() < end:
        ic.poll()
        time.sleep(0.005)
    ic.poll()
    return ic.status


class Clock(object):
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now


class FormatTests(unittest.TestCase):
    def test_sizes(self):
        self.assertEqual(L.format_size(0), "0 B")
        self.assertEqual(L.format_size(1536), "1.5 KiB")
        self.assertEqual(L.format_size(5 * 1024 ** 2), "5.0 MiB")
        self.assertEqual(L.format_size(3 * 1024 ** 3), "3.0 GiB")
        self.assertEqual(L.format_size(10 * 1024 ** 4), "10240.0 GiB")

    def test_speed_and_eta(self):
        self.assertEqual(L.format_speed(0), "-")
        self.assertEqual(L.format_speed(2048), "2.0 KiB/s")
        self.assertEqual(L.format_eta(None), "--:--")
        self.assertEqual(L.format_eta(-1), "--:--")
        self.assertEqual(L.format_eta(75), "01:15")
        self.assertEqual(L.format_eta(3725), "1:02:05")


class TrackerTests(unittest.TestCase):
    def test_speed_eta_and_fraction(self):
        clk = Clock()
        tr = L.SpeedTracker(clk)
        s = tr.update("download", 0, 1000)
        self.assertEqual((s.fraction, s.speed, s.eta), (0.0, 0.0, None))
        clk.now = 1.0
        s = tr.update("download", 100, 1000)
        self.assertEqual(s.speed, 100.0)
        self.assertEqual(s.eta, 9.0)
        self.assertEqual(s.fraction, 0.1)

    def test_smoothing_and_min_interval(self):
        clk = Clock()
        tr = L.SpeedTracker(clk, alpha=0.5)
        tr.update("d", 0, 1000)
        clk.now = 1.0
        tr.update("d", 100, 1000)
        clk.now = 1.1                       # under min_dt: speed unchanged
        self.assertEqual(tr.update("d", 150, 1000).speed, 100.0)
        clk.now = 2.0
        self.assertEqual(tr.update("d", 300, 1000).speed, 0.5 * 200 + 0.5 * 100)

    def test_unknown_total_and_overshoot(self):
        tr = L.SpeedTracker(Clock())
        s = tr.update("d", 50, None)
        self.assertEqual((s.fraction, s.eta), (0.0, None))
        self.assertEqual(tr.update("d", 2000, 1000).fraction, 1.0)

    def test_restart_resets_baseline(self):
        clk = Clock()
        tr = L.SpeedTracker(clk)
        tr.update("d", 500, 1000)
        clk.now = 1.0
        tr.update("d", 0, 1000)             # counter went backwards (new phase): no negative speed
        self.assertGreaterEqual(tr.speed, 0)


class JobTests(unittest.TestCase):
    def test_done_and_progress_events(self):
        def work(progress, cancelled):
            progress("download", 1, 2)
            return "result"
        job = L.BackgroundJob(work)
        job.start()
        job.thread.join(5)
        self.assertEqual(job.drain(), [("progress", ("download", 1, 2)), ("done", "result")])
        self.assertEqual(job.drain(), [])

    def test_cancel_raises_in_progress_callback(self):
        gate = threading.Event()

        def work(progress, cancelled):
            gate.wait(5)
            progress("download", 1, 2)
        job = L.BackgroundJob(work)
        job.start()
        job.cancel()
        gate.set()
        job.thread.join(5)
        self.assertEqual(job.drain(), [("cancelled", None)])

    def test_errors_are_reported_not_lost(self):
        def work(progress, cancelled):
            raise RuntimeError("boom")
        job = L.BackgroundJob(work)
        job.start()
        job.thread.join(5)
        (kind, exc), = job.drain()
        self.assertEqual(kind, "error")
        self.assertIsInstance(exc, RuntimeError)


def fake_ok(state=verify.CHECKSUM_VERIFIED, path="/tmp/fake.iso"):
    def dl(req, progress, cancelled):
        progress("resolve", 0, None)
        progress("download", 50, 100)
        progress("verify", 100, 100)
        return path, verify.VerifyResult(state, SHA, "d")
    return dl


class DownloadControllerTests(unittest.TestCase):
    def make(self, dl, **f):
        c = ctl(**f)
        return c, L.IsoController(c, downloader=dl, download_dir="/tmp/x")

    def test_success_sets_verified_state_and_chips(self):
        c, ic = self.make(fake_ok())
        self.assertTrue(ic.start_download())
        self.assertEqual(settle(ic), ic.DONE)
        st = c.state
        self.assertEqual((st.iso_path, st.iso_verified, st.iso_check), ("/tmp/fake.iso", True, "checksum-verified"))
        self.assertEqual(ic.chips(), [("ok", "gui.iso.chip.checksum_ok"),
                                      ("warn", "gui.iso.chip.signature_not_verified")])
        self.assertEqual(c.issues("iso"), [])

    def test_signature_verified_chips_both_green(self):
        c, ic = self.make(fake_ok(verify.SIGNATURE_VERIFIED))
        ic.start_download()
        settle(ic)
        self.assertEqual([k for k, _ in ic.chips()], ["ok", "ok"])

    def test_signature_failure_is_not_verified_and_shows_red_chip(self):
        c, ic = self.make(fake_ok(verify.SIGNATURE_NOT_VERIFIED))
        ic.start_download()
        settle(ic)
        self.assertFalse(c.state.iso_verified)
        self.assertEqual(ic.chips()[1], ("error", "gui.iso.chip.signature_failed"))
        self.assertTrue(c.issues("iso"))
        self.assertEqual(ic.error.key, "gui.iso.err.sig_failed")

    def test_checksum_mismatch_is_red_and_keeps_path(self):
        def dl(req, progress, cancelled):
            raise L.VerifyFailed("/tmp/bad.iso", L.VerifyError("err.verify.mismatch", expected="a", actual="b"), "failed")
        c, ic = self.make(dl)
        ic.start_download()
        self.assertEqual(settle(ic), ic.FAILED)
        self.assertEqual(ic.chips(), [("error", "gui.iso.chip.checksum_failed")])
        self.assertEqual(c.state.iso_path, "/tmp/bad.iso")
        self.assertFalse(c.state.iso_verified)
        self.assertEqual(ic.error.key, "err.verify.mismatch")
        self.assertIn("a", ic.error.message("en"))

    def test_network_error_keeps_state_clean(self):
        def dl(req, progress, cancelled):
            raise NetworkError("err.download.failed", url="u", reason="URLError")
        c, ic = self.make(dl)
        ic.start_download()
        self.assertEqual(settle(ic), ic.FAILED)
        self.assertEqual(c.state.iso_path, "")
        self.assertEqual(ic.chips(), [])
        self.assertEqual(ic.error.key, "err.download.failed")

    def test_unexpected_exception_gets_generic_message(self):
        def dl(req, progress, cancelled):
            raise KeyError("secret detail")
        c, ic = self.make(dl)
        ic.start_download()
        settle(ic)
        self.assertEqual(ic.error.key, "gui.iso.err.unexpected")
        self.assertNotIn("secret", ic.error.message("en"))
        self.assertIn("KeyError", ic.error.message("en"))

    def test_cancel(self):
        gate = threading.Event()

        def dl(req, progress, cancelled):
            gate.wait(5)
            progress("download", 1, 10)
        c, ic = self.make(dl)
        ic.start_download()
        self.assertTrue(ic.running)
        ic.cancel()
        gate.set()
        self.assertEqual(settle(ic), ic.CANCELLED)
        self.assertEqual(c.state.iso_path, "")
        self.assertFalse(ic.running)

    def test_progress_snapshot_updates_while_running(self):
        gate, seen = threading.Event(), threading.Event()

        def dl(req, progress, cancelled):
            progress("download", 30, 100)
            seen.set()
            gate.wait(5)
            return "/tmp/f.iso", verify.VerifyResult(verify.CHECKSUM_VERIFIED, SHA, "")
        c, ic = self.make(dl)
        ic.start_download()
        seen.wait(5)
        end = time.monotonic() + 5
        while ic.snapshot is None and time.monotonic() < end:
            ic.poll()
            time.sleep(0.005)
        self.assertEqual((ic.snapshot.phase, ic.snapshot.done, ic.snapshot.fraction), ("download", 30, 0.3))
        self.assertFalse(ic.start_download())          # no second job while running
        gate.set()
        settle(ic)

    def test_request_carries_distro_dir_and_normalised_fingerprint(self):
        got = []

        def dl(req, progress, cancelled):
            got.append(req)
            return "/tmp/f.iso", verify.VerifyResult(verify.CHECKSUM_VERIFIED, SHA, "")
        c, ic = self.make(dl, distro="debian")
        ic.start_download("abcd " * 10)
        settle(ic)
        self.assertEqual(got[0].distro, "debian")
        self.assertEqual(got[0].dest_dir, "/tmp/x")
        self.assertEqual(got[0].fingerprint, "ABCD" * 10)

    def test_bad_fingerprint_fails_without_starting(self):
        c, ic = self.make(fake_ok())
        self.assertFalse(ic.start_download("1234"))
        self.assertEqual(ic.status, ic.FAILED)
        self.assertEqual(ic.error.key, "err.verify.bad_fingerprint")
        self.assertIsNone(ic.job)

    def test_no_distro_no_start(self):
        c = WizardController(environ={})
        ic = L.IsoController(c, downloader=fake_ok())
        self.assertFalse(ic.start_download())

    def test_new_run_clears_previous_error(self):
        c, ic = self.make(fake_ok())
        ic.start_download("zz")
        self.assertEqual(ic.status, ic.FAILED)
        ic.start_download()
        settle(ic)
        self.assertEqual((ic.status, ic.error), (ic.DONE, None))


class LocalTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = os.path.join(self.tmp.name, "ubuntu-24.04-live-server-amd64.iso")
        with open(self.path, "wb") as fh:
            fh.write(DATA)

    def test_expected_sha256_forms(self):
        name = "a.iso"
        self.assertEqual(L.expected_sha256(SHA.upper(), name), SHA)
        self.assertEqual(L.expected_sha256("%s  a.iso\n%s  b.iso" % (SHA, "0" * 64), name), SHA)
        self.assertEqual(L.expected_sha256("SHA256 (a.iso) = %s\n" % SHA, name), SHA)
        for bad in ("", "  ", "xyz", "%s  other.iso\n%s  b.iso" % (SHA, SHA)):
            with self.assertRaises(ValidationError):
                L.expected_sha256(bad, name)

    def test_pick_without_hash_is_unverified_with_amber_chip(self):
        c = ctl()
        ic = L.IsoController(c)
        self.assertTrue(ic.start_local(self.path))
        self.assertEqual((c.state.iso_path, c.state.iso_verified), (self.path, False))
        self.assertEqual(ic.chips(), [("warn", "gui.iso.chip.unchecked")])
        self.assertTrue(c.issues("iso"))

    def test_verify_with_correct_hash(self):
        c = ctl()
        ic = L.IsoController(c)
        self.assertTrue(ic.start_local(self.path, SHA))
        self.assertEqual(settle(ic), ic.DONE)
        self.assertTrue(c.state.iso_verified)
        self.assertEqual(c.state.iso_check, verify.CHECKSUM_VERIFIED)
        self.assertEqual(c.issues("iso"), [])

    def test_verify_with_wrong_hash_is_red(self):
        c = ctl()
        ic = L.IsoController(c)
        ic.start_local(self.path, "0" * 64)
        self.assertEqual(settle(ic), ic.FAILED)
        self.assertFalse(c.state.iso_verified)
        self.assertEqual(ic.chips(), [("error", "gui.iso.chip.checksum_failed")])
        self.assertEqual(ic.error.key, "err.verify.mismatch")

    def test_missing_file_and_bad_hash_text(self):
        c = ctl()
        ic = L.IsoController(c)
        self.assertFalse(ic.start_local(os.path.join(self.tmp.name, "nope.iso"), SHA))
        self.assertEqual(ic.error.key, "err.verify.read")
        self.assertFalse(ic.start_local(self.path, "xyz"))
        self.assertEqual(ic.error.key, "err.verify.bad_hash")
        self.assertEqual(c.state.iso_path, self.path)       # file picked, still unverified
        self.assertFalse(c.state.iso_verified)

    def test_injected_verifier_and_cancel_hook(self):
        calls = []

        def ver(path, sha, progress, cancelled):
            calls.append((path, sha))
            return path, verify.VerifyResult(verify.CHECKSUM_VERIFIED, sha, "")
        ic = L.IsoController(ctl(), local_verifier=ver)
        ic.start_local(self.path, SHA)
        settle(ic)
        self.assertEqual(calls, [(self.path, SHA)])

    def test_real_verifier_progress_and_cancel(self):
        seen = []
        path, res = L.real_local_verifier(self.path, SHA, lambda *a: seen.append(a), None)
        self.assertEqual(res.state, verify.CHECKSUM_VERIFIED)
        self.assertEqual(seen[-1], ("verify", len(DATA), len(DATA)))

        def stop(*a):
            raise L.Cancelled()
        with self.assertRaises(L.Cancelled):
            L.real_local_verifier(self.path, SHA, stop, None)


class OptInTests(unittest.TestCase):
    def test_optin_only_for_chosen_unverified_file_and_gates_next(self):
        c = ctl()
        ic = L.IsoController(c)
        self.assertFalse(ic.can_opt_unverified())
        self.assertFalse(ic.set_unverified_ok(True))           # no file yet
        c.update(iso_path="/x.iso")
        self.assertTrue(c.issues("iso"))
        self.assertTrue(ic.set_unverified_ok(True))
        self.assertTrue(ic.banner_visible())
        self.assertEqual(c.issues("iso"), [])
        self.assertFalse(ic.set_unverified_ok(False))
        self.assertFalse(ic.banner_visible())
        self.assertTrue(c.issues("iso"))

    def test_optin_cleared_when_file_changes(self):
        c = ctl(iso_path="/x.iso")
        ic = L.IsoController(c)
        ic.set_unverified_ok(True)
        c.update(iso_path="/y.iso")
        self.assertFalse(c.state.iso_unverified_ok)
        self.assertFalse(ic.banner_visible())

    def test_no_banner_and_no_optin_when_verified(self):
        c = ctl(iso_path="/x.iso", iso_verified=True, iso_unverified_ok=True)
        ic = L.IsoController(c)
        self.assertFalse(ic.banner_visible())
        self.assertFalse(ic.can_opt_unverified())

    def test_optin_not_offered_while_running(self):
        gate = threading.Event()
        c = ctl(iso_path="/x.iso")

        def dl(req, progress, cancelled):
            gate.wait(5)
            return "/x", verify.VerifyResult(verify.CHECKSUM_VERIFIED, SHA, "")
        ic = L.IsoController(c, downloader=dl)
        ic.start_download()
        self.assertFalse(ic.can_opt_unverified())
        gate.set()
        settle(ic)

    def test_optin_can_continue_after_a_failed_check(self):
        def dl(req, progress, cancelled):
            raise L.VerifyFailed("/tmp/bad.iso", L.VerifyError("err.verify.mismatch", expected="a", actual="b"))
        c = ctl()
        ic = L.IsoController(c, downloader=dl)
        ic.start_download()
        settle(ic)
        self.assertTrue(c.issues("iso"))
        ic.set_unverified_ok(True)
        self.assertTrue(ic.banner_visible())
        self.assertEqual(c.issues("iso"), [])

    def test_new_verified_result_resets_optin(self):
        c = ctl(iso_path="/x.iso", iso_unverified_ok=True)
        ic = L.IsoController(c, downloader=fake_ok())
        ic.start_download()
        settle(ic)
        self.assertFalse(c.state.iso_unverified_ok)

    def test_mode_switch(self):
        ic = L.IsoController(ctl())
        self.assertEqual(ic.set_mode("local"), "local")
        self.assertEqual(ic.set_mode("bogus"), "local")


class RealDownloaderTests(unittest.TestCase):
    """The real downloader with fetch/download mocked: no network."""

    def run_it(self, fingerprint="", sig=None, existing=False, sha=SHA, fail_download=None):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        name = "ubuntu-24.04.3-live-server-amd64.iso"
        sums = "%s  %s\n" % (sha, name)
        dest = os.path.join(tmp.name, name)
        if existing:
            with open(dest, "wb") as fh:
                fh.write(DATA)
        fetched = []

        def fetch(url, *a, **k):
            fetched.append(url)
            return sums if url.endswith("SHA256SUMS") else "SIG"

        def dl(url, path, progress=None, **k):
            if fail_download:
                raise fail_download
            with open(path, "wb") as fh:
                fh.write(DATA)
            progress(len(DATA), len(DATA))
            return len(DATA)
        events = []
        with mock.patch.object(L.download, "fetch_text", fetch), \
                mock.patch.object(L.download, "download_file", dl), \
                mock.patch.object(L.verify, "verify_signature", return_value=sig) as vs:
            req = L.Request("ubuntu", tmp.name, fingerprint)
            out = L.real_downloader(req, lambda *a: events.append(a), lambda: False)
        return out, events, fetched, vs, dest

    def test_downloads_verifies_checksum(self):
        (path, res), events, fetched, vs, dest = self.run_it()
        self.assertEqual((path, res.state), (dest, verify.CHECKSUM_VERIFIED))
        self.assertEqual(events[0][0], "resolve")
        self.assertIn("download", [e[0] for e in events])
        self.assertEqual(events[-1][0], "verify")
        self.assertEqual(len(fetched), 1)                      # no signature fetch without a fingerprint
        vs.assert_not_called()

    def test_with_fingerprint_fetches_signature_and_reports_it(self):
        (path, res), events, fetched, vs, dest = self.run_it("A" * 40, sig=(True, "ok"))
        self.assertEqual(res.state, verify.SIGNATURE_VERIFIED)
        self.assertTrue(fetched[-1].endswith("SHA256SUMS.gpg"))
        (path, res), *_ = self.run_it("A" * 40, sig=(False, "bad"))
        self.assertEqual(res.state, verify.SIGNATURE_NOT_VERIFIED)

    def test_existing_file_is_not_downloaded_again(self):
        with mock.patch.object(L.download, "download_file") as dl, \
                mock.patch.object(L.download, "fetch_text", return_value="%s  ubuntu-24.04.3-live-server-amd64.iso\n" % SHA):
            tmp = tempfile.TemporaryDirectory()
            self.addCleanup(tmp.cleanup)
            with open(os.path.join(tmp.name, "ubuntu-24.04.3-live-server-amd64.iso"), "wb") as fh:
                fh.write(DATA)
            path, res = L.real_downloader(L.Request("ubuntu", tmp.name, ""), lambda *a: None, None)
        dl.assert_not_called()
        self.assertEqual(res.state, verify.CHECKSUM_VERIFIED)

    def test_mismatch_raises_verify_failed_with_path(self):
        with self.assertRaises(L.VerifyFailed) as cm:
            self.run_it(sha="0" * 64)
        self.assertTrue(cm.exception.path.endswith(".iso"))
        self.assertEqual(cm.exception.error.key, "err.verify.mismatch")

    def test_download_error_propagates(self):
        with self.assertRaises(NetworkError):
            self.run_it(fail_download=NetworkError("err.download.failed", url="u", reason="x"))

    def test_unknown_distro(self):
        with self.assertRaises(ValidationError):
            L.real_downloader(L.Request("nope", "/tmp", ""), lambda *a: None, None)

    def test_default_download_dir_exists(self):
        self.assertTrue(os.path.isdir(L.default_download_dir()))

    def test_messages_exist_for_every_chip(self):
        c = ctl(iso_path="/x")
        ic = L.IsoController(c)
        for check in ("", "failed", verify.CHECKSUM_VERIFIED, verify.SIGNATURE_VERIFIED, verify.SIGNATURE_NOT_VERIFIED):
            c.state.iso_check = check
            for _, key in ic.chips():
                for lang in ("en", "es"):
                    self.assertNotEqual(t(key, lang), key)



class ShortenTests(unittest.TestCase):
    def test_long_digests_abbreviated_only(self):
        h = "0123456789abcdef" * 4
        out = L.shorten_hashes("expected %s got %s ok" % (h, h.upper()))
        self.assertEqual(out.count("..."), 2)
        self.assertIn("0123456789ab...89abcdef", out)
        self.assertNotIn(h, out)
        self.assertEqual(L.shorten_hashes("abc123 short"), "abc123 short")
        self.assertEqual(L.shorten_hashes("x" * 80), "x" * 80)


if __name__ == "__main__":
    unittest.main()
