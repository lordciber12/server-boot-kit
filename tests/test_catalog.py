import unittest

from . import helpers
from server_boot_kit import catalog
from server_boot_kit.answerfiles import DISTROS
from server_boot_kit.errors import NetworkError

H = lambda c: c * 64

UBUNTU_SUMS = "\n".join([
    "%s *ubuntu-24.04.1-live-server-amd64.iso" % H("1"),
    "%s *ubuntu-24.04.3-live-server-amd64.iso" % H("3"),
    "%s *ubuntu-24.04.10-live-server-amd64.iso" % H("a"),
    "%s *ubuntu-24.04.3-live-server-arm64.iso" % H("4"),
    "%s *ubuntu-24.04.3-desktop-amd64.iso" % H("5"),
]) + "\n"

DEBIAN_SUMS = "\n".join([
    "%s  debian-12.9.0-amd64-DVD-1.iso" % H("6"),
    "%s  debian-12.11.0-amd64-netinst.iso" % H("7"),
    "%s  debian-12.9.0-amd64-netinst.iso" % H("8"),
]) + "\n"

ROCKY_CHECKSUM = """# Rocky-9.6-x86_64-minimal.iso: 1234 bytes
SHA256 (Rocky-9.5-x86_64-minimal.iso) = %s
SHA256 (Rocky-9.6-x86_64-minimal.iso) = %s
SHA256 (Rocky-9.6-x86_64-dvd.iso) = %s
""" % (H("b"), H("c"), H("d"))


class CatalogTests(unittest.TestCase):
    def test_entries_match_answerfile_distros(self):
        self.assertEqual(tuple(e.key for e in catalog.ENTRIES), DISTROS)

    def test_all_urls_https_and_allowlisted(self):
        for e in catalog.ENTRIES:
            for url in (catalog.checksum_url(e), catalog.iso_url(e, e.fallback_iso), catalog.signature_url(e)):
                if url:
                    self.assertTrue(catalog.is_allowed_url(url), url)

    def test_allowlist_is_exactly_the_official_hosts(self):
        self.assertEqual(set(catalog.ALLOWED_HOSTS), {
            "releases.ubuntu.com", "cdimage.debian.org", "download.rockylinux.org", "repo.almalinux.org"})

    def test_is_allowed_url_rejections(self):
        bad = ["http://releases.ubuntu.com/x", "https://evil.example/x", "https://releases.ubuntu.com.evil.example/x",
               "https://user@releases.ubuntu.com/x", "https://releases.ubuntu.com:8443/x", "ftp://releases.ubuntu.com/x",
               "https://releases.ubuntu.com@evil.example/x", "not a url", ""]
        for u in bad:
            self.assertFalse(catalog.is_allowed_url(u), u)

    def test_is_allowed_url_case_insensitive_host(self):
        self.assertTrue(catalog.is_allowed_url("https://Releases.Ubuntu.com/24.04/SHA256SUMS"))

    def test_resolve_ubuntu_picks_highest_numeric_version(self):
        r = catalog.resolve(catalog.get_entry("ubuntu"), UBUNTU_SUMS)
        self.assertEqual(r.name, "ubuntu-24.04.10-live-server-amd64.iso")
        self.assertEqual(r.sha256, H("a"))
        self.assertEqual(r.url, "https://releases.ubuntu.com/24.04/ubuntu-24.04.10-live-server-amd64.iso")
        self.assertFalse(r.from_fallback)

    def test_resolve_debian_netinst_only(self):
        r = catalog.resolve(catalog.get_entry("debian"), DEBIAN_SUMS)
        self.assertEqual(r.name, "debian-12.11.0-amd64-netinst.iso")

    def test_resolve_rocky_bsd_style(self):
        r = catalog.resolve(catalog.get_entry("rocky"), ROCKY_CHECKSUM)
        self.assertEqual((r.name, r.sha256), ("Rocky-9.6-x86_64-minimal.iso", H("c")))

    def test_resolve_alma(self):
        text = "SHA256 (AlmaLinux-9.4-x86_64-minimal.iso) = %s\n" % H("e")
        self.assertEqual(catalog.resolve(catalog.get_entry("almalinux"), text).sha256, H("e"))

    def test_resolve_no_match_raises(self):
        with self.assertRaises(NetworkError) as cm:
            catalog.resolve(catalog.get_entry("ubuntu"), DEBIAN_SUMS)
        self.assertEqual(cm.exception.key, "err.catalog.not_found")

    def test_fallback_requires_flag_and_listing(self):
        e = catalog.get_entry("ubuntu")
        text = "%s *%s\n" % (H("9"), e.fallback_iso)
        # the fallback name itself matches the pattern, so simulate a layout change instead
        e2 = e._replace(iso_regex=r"^nothing-(\d+)$")
        with self.assertRaises(NetworkError):
            catalog.resolve(e2, text)
        r = catalog.resolve(e2, text, allow_fallback=True)
        self.assertTrue(r.from_fallback)
        self.assertEqual(r.sha256, H("9"))

    def test_fallback_not_listed_still_fails(self):
        e2 = catalog.get_entry("ubuntu")._replace(iso_regex=r"^nothing-(\d+)$")
        with self.assertRaises(NetworkError):
            catalog.resolve(e2, UBUNTU_SUMS, allow_fallback=True)

    def test_fallback_only_has_no_hash_and_is_flagged(self):
        r = catalog.fallback_only(catalog.get_entry("rocky"))
        self.assertIsNone(r.sha256)
        self.assertTrue(r.from_fallback)
        self.assertIn("may be stale", catalog.FALLBACK_NOTE)

    def test_get_entry_unknown(self):
        self.assertIsNone(catalog.get_entry("arch"))


if __name__ == "__main__":
    unittest.main()
