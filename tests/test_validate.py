import unittest

from . import helpers
from server_boot_kit import validate as v
from server_boot_kit.validate import ValidationError


class HostnameTests(unittest.TestCase):
    def test_valid(self):
        for h in ["srv1", "Web-01", "a.b.example.org", "x" * 63, "1host"]:
            self.assertEqual(v.validate_hostname(h), h.lower())

    def test_invalid(self):
        for h in ["", " ", "-a", "a-", "a..b", "a_b", "a b", "x" * 64, "host.", ".a", "a" * 250 + ".bb.cc"]:
            with self.assertRaises(ValidationError, msg=h):
                v.validate_hostname(h)


class UsernameTests(unittest.TestCase):
    def test_valid(self):
        for u in ["admin", "_svc", "a-b_c9", "a" * 32]:
            self.assertEqual(v.validate_username(u), u)

    def test_invalid(self):
        for u in ["", "Admin", "9abc", "a b", "a" * 33, "-x", "a;b", "a:b"]:
            with self.assertRaises(ValidationError, msg=u):
                v.validate_username(u)

    def test_reserved(self):
        with self.assertRaises(ValidationError) as cm:
            v.validate_username("root")
        self.assertEqual(cm.exception.key, "err.username.reserved")


class SshKeyTests(unittest.TestCase):
    def test_accepts_all_types(self):
        for t in ["ssh-ed25519", "ssh-rsa", "ecdsa-sha2-nistp256", "ecdsa-sha2-nistp384",
                  "ecdsa-sha2-nistp521", "sk-ssh-ed25519@openssh.com",
                  "sk-ecdsa-sha2-nistp256@openssh.com"]:
            k = helpers.make_key(t)
            self.assertEqual(v.validate_ssh_public_key(k), k)

    def test_comment_optional_and_sanitised(self):
        k = helpers.make_key(comment="")
        self.assertEqual(v.validate_ssh_public_key(k), k)
        out = v.validate_ssh_public_key(helpers.make_key(comment="it's \"my\" key; $(x)"))
        self.assertTrue(out.split(" ", 2)[2].replace("_", "").replace(".", "") != "")
        for bad in "'\"$();`\\ ":
            self.assertNotIn(bad, out.split(" ", 2)[2])

    def test_surrounding_whitespace_stripped(self):
        k = helpers.make_key()
        self.assertEqual(v.validate_ssh_public_key("  " + k + "\n"), k)

    def test_rejects_private_keys_with_clear_message(self):
        samples = [
            "-----BEGIN OPENSSH PRIVATE KEY-----\nb3BlbnNzaC1rZXktdjEAAAAA\n-----END OPENSSH PRIVATE KEY-----",
            "-----BEGIN RSA PRIVATE KEY-----\nMIIE\n-----END RSA PRIVATE KEY-----",
            "-----BEGIN PRIVATE KEY-----",
            "PuTTY-User-Key-File-3: ssh-ed25519",
            "b3BlbnNzaC1rZXktdjEAAAAABG5vbmU",
        ]
        for s in samples:
            with self.assertRaises(ValidationError, msg=s) as cm:
                v.validate_ssh_public_key(s)
            self.assertEqual(cm.exception.key, "err.ssh.private_key")
            self.assertIn("PRIVATE", str(cm.exception))
            self.assertIn("PRIVAD", cm.exception.message("es"))

    def test_rejects_malformed(self):
        good = helpers.make_key()
        cases = ["", "   ", "ssh-ed25519", "hello world", "ssh-dss AAAA x",
                 "ssh-ed25519 not*base64! c", "ssh-ed25519 AAAA c",
                 good + "\n" + good,
                 helpers.make_key("ssh-rsa").replace("ssh-rsa", "ssh-ed25519", 1),
                 "command=\"x\" " + good]
        for c in cases:
            with self.assertRaises(ValidationError, msg=c):
                v.validate_ssh_public_key(c)


class NetworkValueTests(unittest.TestCase):
    def test_ip_valid(self):
        for ip in ["10.0.0.1", "0.0.0.0", "255.255.255.255", "::1", "2001:db8::1"]:
            self.assertEqual(str(v.validate_ip(ip)), ip)

    def test_ip_invalid(self):
        for ip in ["", "256.1.1.1", "1.2.3", "01.2.3.4", "1.2.3.4/24", "fe80::1%eth0", "abc", "1.2.3.4.5", ":::"]:
            with self.assertRaises(ValidationError, msg=ip):
                v.validate_ip(ip)

    def test_cidr_valid(self):
        self.assertEqual(str(v.validate_cidr("192.168.1.10/24")), "192.168.1.10/24")
        self.assertEqual(str(v.validate_cidr("2001:db8::5/64")), "2001:db8::5/64")

    def test_cidr_invalid(self):
        for c in ["192.168.1.10", "192.168.1.10/33", "/24", "1.2.3.4/x", "1.2.3.4/-1", "2001:db8::1/129", "300.1.1.1/8"]:
            with self.assertRaises(ValidationError, msg=c):
                v.validate_cidr(c)

    def test_dns_list(self):
        self.assertEqual(v.validate_dns_list("1.1.1.1, 9.9.9.9 1.1.1.1"), ["1.1.1.1", "9.9.9.9"])
        self.assertEqual(v.validate_dns_list(["8.8.8.8", "2001:4860:4860::8888"]),
                         ["8.8.8.8", "2001:4860:4860::8888"])

    def test_dns_invalid(self):
        for bad in ["", [], "1.1.1.1, nope"]:
            with self.assertRaises(ValidationError):
                v.validate_dns_list(bad)


class LocaleTests(unittest.TestCase):
    def test_timezone(self):
        for tz in ["UTC", "Europe/Madrid", "America/Argentina/Buenos_Aires", "Etc/GMT+5"]:
            self.assertEqual(v.validate_timezone(tz), tz)
        for tz in ["", "/etc/passwd", "../x", "Europe//Madrid", "a b", "Europe/Madrid;x", "1/2", "A/B/C/D"]:
            with self.assertRaises(ValidationError, msg=tz):
                v.validate_timezone(tz)

    def test_keyboard(self):
        for k in ["us", "es", "latam", "de-nodeadkeys", "la-latin1"]:
            self.assertEqual(v.validate_keyboard_layout(k), k)
        for k in ["", "US", "a", "us intl", "us;x", "'us'"]:
            with self.assertRaises(ValidationError, msg=k):
                v.validate_keyboard_layout(k)
        self.assertEqual(v.validate_keyboard_variant(""), "")
        self.assertEqual(v.validate_keyboard_variant("intl"), "intl")
        with self.assertRaises(ValidationError):
            v.validate_keyboard_variant("a b")

    def test_locale(self):
        self.assertEqual(v.validate_locale("en_US.UTF-8"), "en_US.UTF-8")
        self.assertEqual(v.validate_locale("es_ES"), "es_ES.UTF-8")
        for l in ["", "english", "en_us", "en_US.latin1"]:
            with self.assertRaises(ValidationError, msg=l):
                v.validate_locale(l)


class HashAndLabelTests(unittest.TestCase):
    def test_hash(self):
        self.assertEqual(v.validate_password_hash("$6$salt$abc./"), "$6$salt$abc./")
        for bad in ["", "hunter2", "$1$x$y", "$6$ sp", "$6$a:b"]:
            with self.assertRaises(ValidationError, msg=bad):
                v.validate_password_hash(bad)

    def test_fat_label(self):
        self.assertEqual(v.validate_fat_label("SBKUSB"), "SBKUSB")
        for bad in ["", "lower", "TOO_LONG_LABEL", "A B", "A:B"]:
            with self.assertRaises(ValidationError, msg=bad):
                v.validate_fat_label(bad)


if __name__ == "__main__":
    unittest.main()
