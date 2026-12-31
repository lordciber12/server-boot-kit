import hashlib
import os
import subprocess
import tempfile
import unittest

from . import helpers
from server_boot_kit import verify
from server_boot_kit.errors import VerifyError
from server_boot_kit.validate import ValidationError

DATA = b"not really an iso" * 1000
SHA = hashlib.sha256(DATA).hexdigest()
FPR = "A" * 40


def fake_gpg(returncode=0, status="", import_rc=0):
    calls = []

    def run(argv, **kw):
        calls.append(argv)
        if "--import" in argv:
            return subprocess.CompletedProcess(argv, import_rc, "", "")
        return subprocess.CompletedProcess(argv, returncode, status, "")
    run.calls = calls
    return run


class ParseTests(unittest.TestCase):
    def test_gnu_binary_and_text_marker(self):
        t = "%s *a.iso\n%s  b.iso\n" % ("a" * 64, "B" * 64)
        self.assertEqual(verify.parse_checksums(t), {"a.iso": "a" * 64, "b.iso": "b" * 64})

    def test_bsd_style(self):
        t = "SHA256 (x y.iso) = %s\n" % ("c" * 64)
        self.assertEqual(verify.parse_checksums(t), {"x y.iso": "c" * 64})

    def test_ignores_other_algorithms_comments_and_armour(self):
        t = ("-----BEGIN PGP SIGNED MESSAGE-----\nHash: SHA256\n\n# comment\n"
             "SHA512 (a.iso) = %s\nSHA256 (a.iso) = %s\n%s  short\n-----BEGIN PGP SIGNATURE-----\n"
             % ("d" * 128, "e" * 64, "f" * 40))
        self.assertEqual(verify.parse_checksums(t), {"a.iso": "e" * 64})

    def test_crlf_and_path_prefix(self):
        t = "%s  ./sub/a.iso\r\n" % ("1" * 64)
        self.assertEqual(verify.parse_checksums(t), {"a.iso": "1" * 64})

    def test_empty_and_none(self):
        self.assertEqual(verify.parse_checksums(""), {})
        self.assertEqual(verify.parse_checksums(None), {})

    def test_normalize_sha256(self):
        self.assertEqual(verify.normalize_sha256(" " + "A" * 64 + "\n"), "a" * 64)
        for bad in ("", "abc", "g" * 64, None):
            with self.assertRaises(ValidationError):
                verify.normalize_sha256(bad)

    def test_normalize_fingerprint(self):
        self.assertEqual(verify.normalize_fingerprint("abcd " * 10), "ABCD" * 10)
        with self.assertRaises(ValidationError):
            verify.normalize_fingerprint("1234")


class FileTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = os.path.join(self.tmp.name, "a.iso")
        with open(self.path, "wb") as fh:
            fh.write(DATA)

    def test_sha256_file_and_progress(self):
        seen = []
        self.assertEqual(verify.sha256_file(self.path, seen.append, chunk=4096), SHA)
        self.assertEqual(seen[-1], len(DATA))

    def test_checksum_verified_when_no_signature_requested(self):
        r = verify.verify_file(self.path, SHA)
        self.assertEqual((r.state, r.sha256), (verify.CHECKSUM_VERIFIED, SHA))

    def test_mismatch_raises(self):
        with self.assertRaises(VerifyError) as cm:
            verify.verify_file(self.path, "0" * 64)
        self.assertEqual(cm.exception.key, "err.verify.mismatch")

    def test_signature_verified(self):
        r = verify.verify_file(self.path, SHA, (True, "ok"))
        self.assertEqual(r.state, verify.SIGNATURE_VERIFIED)

    def test_signature_not_verified(self):
        r = verify.verify_file(self.path, SHA, (False, "bad"))
        self.assertEqual((r.state, r.detail), (verify.SIGNATURE_NOT_VERIFIED, "bad"))

    def test_signature_not_requested_tuple(self):
        self.assertEqual(verify.verify_file(self.path, SHA, (None, "x")).state, verify.CHECKSUM_VERIFIED)

    def test_mismatch_beats_good_signature(self):
        with self.assertRaises(VerifyError):
            verify.verify_file(self.path, "1" * 64, (True, "ok"))


class GpgTests(unittest.TestCase):
    GOOD = "[GNUPG:] GOODSIG 1234 someone\n[GNUPG:] VALIDSIG %s 2026-01-01 1 0 4 0 1 10 00 %s\n" % (FPR, FPR)

    def test_no_fingerprint_means_not_requested(self):
        run = fake_gpg()
        self.assertEqual(verify.verify_signature("s", None, gpg="/bin/gpg", runner=run)[0], None)
        self.assertEqual(run.calls, [])

    def test_fingerprint_without_gpg_binary_is_not_verified(self):
        orig = verify.find_gpg
        verify.find_gpg = lambda: None
        try:
            ok, detail = verify.verify_signature("s", FPR, runner=fake_gpg())
        finally:
            verify.find_gpg = orig
        self.assertFalse(ok)
        self.assertIn("gpg", detail)

    def test_invalid_fingerprint_rejected_before_running(self):
        run = fake_gpg()
        with self.assertRaises(ValidationError):
            verify.verify_signature("s", "nothex", gpg="/bin/gpg", runner=run)
        self.assertEqual(run.calls, [])

    def test_valid_signature_with_expected_fingerprint(self):
        run = fake_gpg(0, self.GOOD)
        ok, _ = verify.verify_signature("sums", FPR.lower(), "sums.sig", gpg="/bin/gpg", runner=run)
        self.assertTrue(ok)
        self.assertEqual(run.calls[0][-3:], ["--verify", "sums.sig", "sums"])
        self.assertNotIn("--homedir", run.calls[0])

    def test_clearsigned_has_single_file_arg(self):
        run = fake_gpg(0, self.GOOD)
        verify.verify_signature("CHECKSUM", FPR, None, gpg="/bin/gpg", runner=run)
        self.assertEqual(run.calls[0][-2:], ["--verify", "CHECKSUM"])

    def test_wrong_fingerprint_is_rejected(self):
        run = fake_gpg(0, self.GOOD.replace(FPR, "B" * 40))
        ok, detail = verify.verify_signature("s", FPR, "s.sig", gpg="/bin/gpg", runner=run)
        self.assertFalse(ok)
        self.assertIn("not by the expected", detail)

    def test_goodsig_alone_is_not_enough(self):
        run = fake_gpg(0, "[GNUPG:] GOODSIG 1234 someone\n")
        self.assertFalse(verify.verify_signature("s", FPR, "s.sig", gpg="/bin/gpg", runner=run)[0])

    def test_nonzero_exit_is_failure(self):
        run = fake_gpg(1, self.GOOD)
        self.assertFalse(verify.verify_signature("s", FPR, "s.sig", gpg="/bin/gpg", runner=run)[0])

    def test_primary_key_fingerprint_matches(self):
        sub = "[GNUPG:] VALIDSIG %s d 1 0 4 0 1 10 00 %s\n" % ("C" * 40, FPR)
        run = fake_gpg(0, sub)
        self.assertTrue(verify.verify_signature("s", FPR, "s.sig", gpg="/bin/gpg", runner=run)[0])

    def test_keyfile_uses_throwaway_homedir_and_cleans_up(self):
        run = fake_gpg(0, self.GOOD)
        ok, _ = verify.verify_signature("s", FPR, "s.sig", keyfile="k.asc", gpg="/bin/gpg", runner=run)
        self.assertTrue(ok)
        imp, ver = run.calls
        self.assertIn("--import", imp)
        home = imp[imp.index("--homedir") + 1]
        self.assertEqual(home, ver[ver.index("--homedir") + 1])
        self.assertFalse(os.path.exists(home))

    def test_key_import_failure(self):
        run = fake_gpg(0, self.GOOD, import_rc=2)
        self.assertFalse(verify.verify_signature("s", FPR, "s.sig", keyfile="k", gpg="/bin/gpg", runner=run)[0])

    def test_no_builtin_fingerprints(self):
        import re
        with open(os.path.join(helpers.SRC, "server_boot_kit", "verify.py"), encoding="utf-8") as fh:
            src = fh.read()
        self.assertIsNone(re.search(r"[0-9A-Fa-f]{40}", src))


if __name__ == "__main__":
    unittest.main()
