import shutil
import subprocess
import unittest

from . import helpers  # noqa: F401
from server_boot_kit.passwd import sha512_crypt, verify

# Vectors verified against `openssl passwd -6 -salt ...` (OpenSSL 3.5.x).
VECTORS = [
    ("secret", "saltsalt", None,
     "$6$saltsalt$TVLlQcbpFVof5W3Yz4DTP6gRstiNuHwwTt6GLc1E5n0U0aDehy0S5knV8wiOQSpT0Y77vwPZN.Pq.H91p5hVO1"),
    ("secret", "saltsalt", 10000,
     "$6$rounds=10000$saltsalt$WowrPBpEDVlCoruBosYlrZycTCx3//TyDHYqEhX9DUHHt0XTztUqzQDDUuvUGRA8aUe9p55hcAxeGcu58sm3u."),
    (u"p\u00e4ssword", "abc", 1000,
     "$6$rounds=1000$abc$pmdT.Iy0JHnXj49NFD.bzR.jLOjkfuLDpJ1STI.kzmS0B9VZKSGzJn3.B0//pn/4iIMu57P0YkZqcRnbp5TKM/"),
    ("a-very-long-password-longer-than-sixty-four-bytes-aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
     "saltsaltsaltsalt12345", None,
     "$6$saltsaltsaltsalt$TGBsnw6und6khvqCBOoU3yHwhPdLNHnwxhwpMnVHBT.BUJNSkIlU4IUArXusp1bIOQmwq3VQrsENly/FSb5q2."),
    ("Hello World", "x", 5000,
     "$6$rounds=5000$x$cYUlQ/QSuncnl.SqNNASJCrTcYM2SiAhydHTLc0rigLhNDE0owENG2Ar1y9WW44lJBNE8F3YxwEVwS3HeaYaa1"),
]


class Sha512CryptTests(unittest.TestCase):
    def test_openssl_verified_vectors(self):
        for pw, salt, rounds, expected in VECTORS:
            self.assertEqual(sha512_crypt(pw, salt, rounds), expected)

    def test_default_rounds_omits_rounds_field(self):
        self.assertTrue(sha512_crypt("x", "abc").startswith("$6$abc$"))

    def test_explicit_rounds_in_output(self):
        self.assertTrue(sha512_crypt("x", "abc", 2000).startswith("$6$rounds=2000$abc$"))

    def test_rounds_clamped_low(self):
        self.assertTrue(sha512_crypt("x", "abc", 10).startswith("$6$rounds=1000$"))

    def test_salt_truncated_to_16(self):
        h = sha512_crypt("x", "a" * 20)
        self.assertEqual(h.split("$")[2], "a" * 16)

    def test_random_salt_differs_and_verifies(self):
        a, b = sha512_crypt("pw"), sha512_crypt("pw")
        self.assertNotEqual(a, b)
        self.assertTrue(verify("pw", a))
        self.assertFalse(verify("other", a))

    def test_verify_with_rounds(self):
        h = sha512_crypt("pw", "salt", 1500)
        self.assertTrue(verify("pw", h))

    def test_bad_salt_rejected(self):
        with self.assertRaises(ValueError):
            sha512_crypt("x", "bad$salt")

    def test_nul_rejected(self):
        with self.assertRaises(ValueError):
            sha512_crypt("a\x00b", "abc")

    def test_verify_rejects_other_schemes(self):
        with self.assertRaises(ValueError):
            verify("x", "$5$abc$def")

    @unittest.skipUnless(shutil.which("openssl"), "openssl not installed")
    def test_live_crosscheck_with_openssl(self):
        try:
            out = subprocess.run(["openssl", "passwd", "-6", "-salt", "xyz123", "pw-Test_1"],
                                 stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=30)
        except (OSError, subprocess.SubprocessError):
            self.skipTest("openssl not runnable")
        if out.returncode != 0:
            self.skipTest("openssl lacks -6")
        self.assertEqual(sha512_crypt("pw-Test_1", "xyz123"), out.stdout.decode().strip())


if __name__ == "__main__":
    unittest.main()
