import os
import json
import unittest
from unittest import mock

from .clibase import Base, ISO_BYTES, ISO_SHA, KEY, run
from server_boot_kit import cli, verify
from server_boot_kit.errors import NetworkError


class CatalogCliTests(Base):
    def test_catalog_lists_all(self):
        code, out, _ = run(["catalog"])
        self.assertEqual(code, 0)
        for k in ("ubuntu", "debian", "rocky", "almalinux"):
            self.assertIn(k + ":", out)
        self.assertIn("may be stale", out)

    def test_catalog_resolve_uses_fetch(self):
        sums = "%s *ubuntu-24.04.9-live-server-amd64.iso\n%s  debian-12.1.0-amd64-netinst.iso\n" % ("a" * 64, "b" * 64)
        sums += "SHA256 (Rocky-9.9-x86_64-minimal.iso) = %s\nSHA256 (AlmaLinux-9.9-x86_64-minimal.iso) = %s\n" % ("c" * 64, "d" * 64)
        with mock.patch.object(cli, "_fetch", return_value=sums):
            code, out, _ = run(["catalog", "--resolve"])
        self.assertEqual(code, 0)
        self.assertIn("ubuntu-24.04.9-live-server-amd64.iso", out)

    def test_catalog_resolve_network_failure_exit_3(self):
        with mock.patch.object(cli, "_fetch", side_effect=NetworkError("err.download.failed", url="u", reason="x")):
            self.assertEqual(run(["catalog", "--resolve"])[0], 3)


class DownloadCliTests(Base):
    def go(self, sha, extra=(), sums=None):
        name = "debian-12.11.0-amd64-netinst.iso"
        sums = sums or "%s  %s\n" % (sha, name)

        def fake_dl(url, dest, progress=None, **kw):
            self.assertTrue(url.startswith("https://cdimage.debian.org/"))
            with open(dest, "wb") as fh:
                fh.write(ISO_BYTES)
            progress(10, 10)
            return 10
        with mock.patch.object(cli, "_fetch", return_value=sums), \
                mock.patch.object(cli.download, "download_file", fake_dl):
            return run(["download", "--distro", "debian", "--output-dir", os.path.join(self.d, "out")] + list(extra))

    def test_download_and_verify(self):
        code, out, _ = self.go(ISO_SHA)
        self.assertEqual(code, 0)
        self.assertIn("Checksum verified", out)
        self.assertIn("NOT checked", out)
        self.assertTrue(os.path.exists(os.path.join(self.d, "out", "debian-12.11.0-amd64-netinst.iso.checksums")))

    def test_download_checksum_mismatch_exit_4(self):
        code, _, err = self.go("0" * 64)
        self.assertEqual(code, 4)
        self.assertIn("MISMATCH", err)

    def test_download_no_matching_iso_exit_3(self):
        self.assertEqual(self.go("x", sums="%s  other.iso\n" % ("a" * 64))[0], 3)

    def test_fallback_flag_warns_stale(self):
        e = cli.catalog.get_entry("debian")
        sums = "%s  %s\n" % (ISO_SHA, e.fallback_iso)

        def fake_dl(url, dest, progress=None, **kw):
            with open(dest, "wb") as fh:
                fh.write(ISO_BYTES)
        with mock.patch.object(cli.catalog, "get_entry", return_value=e._replace(iso_regex=r"^zzz(\d+)$")), \
                mock.patch.object(cli, "_fetch", return_value=sums), mock.patch.object(cli.download, "download_file", fake_dl):
            code, _, err = run(["download", "--distro", "debian", "--use-fallback", "--output-dir", self.d])
        self.assertEqual(code, 0)
        self.assertIn("may be stale", err)

    def test_fingerprint_failed_signature_exit_4(self):
        with mock.patch.object(cli.verify, "verify_signature", return_value=(False, "bad sig")):
            code, out, _ = self.go(ISO_SHA, ["--fingerprint", "AB" * 20])
        self.assertEqual(code, 4)
        self.assertIn("signature was NOT verified", out)
        self.assertTrue(os.path.exists(os.path.join(self.d, "out", "debian-12.11.0-amd64-netinst.iso.checksums.sig")))

    def test_fingerprint_signature_ok(self):
        with mock.patch.object(cli.verify, "verify_signature", return_value=(True, "fine")):
            code, out, _ = self.go(ISO_SHA, ["--fingerprint", "AB" * 20])
        self.assertEqual(code, 0)
        self.assertIn("signature verified", out)


class VerifyCliTests(Base):
    def sums(self, name="a.iso"):
        return self.path("SUMS", ("%s *%s\n" % (ISO_SHA, name)).encode())

    def test_sha256_ok(self):
        code, out, _ = run(["verify", self.iso, "--sha256", ISO_SHA.upper()])
        self.assertEqual(code, 0)
        self.assertIn("Checksum verified", out)

    def test_mismatch_exit_4(self):
        self.assertEqual(run(["verify", self.iso, "--sha256", "1" * 64])[0], 4)

    def test_checksum_file_gnu_and_bsd(self):
        bsd = self.path("CHECKSUM", ("SHA256 (a.iso) = %s\n" % ISO_SHA).encode())
        self.assertEqual(run(["verify", self.iso, "--checksum-file", self.sums()])[0], 0)
        self.assertEqual(run(["verify", self.iso, "--checksum-file", bsd])[0], 0)

    def test_name_not_listed_exit_2(self):
        f = self.sums("other.iso")
        self.assertEqual(run(["verify", self.iso, "--checksum-file", f])[0], 2)
        self.assertEqual(run(["verify", self.iso, "--checksum-file", f, "--name", "other.iso"])[0], 0)

    def test_no_expected_exit_2(self):
        code, _, err = run(["verify", self.iso])
        self.assertEqual(code, 2)
        self.assertIn("--sha256", err)

    def test_signature_without_fingerprint_exit_2(self):
        self.assertEqual(run(["verify", self.iso, "--checksum-file", self.sums(), "--signature", "x.sig"])[0], 2)

    def test_signature_verified_and_not_verified(self):
        f = self.sums()
        args = ["verify", self.iso, "--checksum-file", f, "--signature", "s.sig", "--fingerprint", "AB" * 20]
        with mock.patch.object(verify, "verify_signature", return_value=(True, "ok")) as m:
            code, out, _ = run(args)
        self.assertEqual(code, 0)
        self.assertIn("signature verified", out)
        self.assertEqual(m.call_args[0][:3], (f, "AB" * 20, "s.sig"))
        with mock.patch.object(verify, "verify_signature", return_value=(False, "gpg not found")):
            code, out, _ = run(args)
        self.assertEqual(code, 4)
        self.assertIn("NOT verified", out)

    def test_bad_fingerprint_exit_2(self):
        self.assertEqual(run(["verify", self.iso, "--checksum-file", self.sums(), "--fingerprint", "123"])[0], 2)

    def test_missing_iso_exit_2(self):
        self.assertEqual(run(["verify", os.path.join(self.d, "nope.iso"), "--sha256", ISO_SHA])[0], 2)

    def test_bad_hash_value_exit_2(self):
        self.assertEqual(run(["verify", self.iso, "--sha256", "zz"])[0], 2)

    def test_spanish_output(self):
        self.assertIn("Suma verificada", run(["--lang", "es", "verify", self.iso, "--sha256", ISO_SHA])[1])
        self.assertIn("NO COINCIDE", run(["--lang", "es", "verify", self.iso, "--sha256", "1" * 64])[2])


class ListDevicesCliTests(Base):
    def ld(self, *extra):
        return run(["list-devices", "--devices-json", self.devjson, "--platform", "linux"] + list(extra))

    def test_default_shows_only_eligible(self):
        code, out, _ = self.ld()
        self.assertEqual(code, 0)
        self.assertIn("/dev/sdb", out)
        self.assertNotIn("/dev/sda ", out)
        self.assertNotIn("nvme0n1", out)

    def test_all_shows_reasons(self):
        out = self.ld("--all")[1]
        self.assertIn("[REFUSED] /dev/sda", out)
        self.assertIn("holds the running system", out)
        self.assertIn("--allow-fixed-disk", out)

    def test_allow_fixed_disk_shows_nvme_but_never_system(self):
        out = self.ld("--allow-fixed-disk")[1]
        self.assertIn("[OK]      /dev/nvme0n1", out)
        self.assertNotIn("[OK]      /dev/sda ", out)

    def test_windows_json(self):
        code, out, _ = run(["list-devices", "--devices-json", self.windjson, "--platform", "windows"])
        self.assertEqual(code, 0)
        self.assertIn("PhysicalDrive1", out)
        self.assertNotIn("PhysicalDrive0", out)

    def test_nothing_eligible_message(self):
        f = self.path("only_sys.json", json.dumps({"blockdevices": [LSBLK_FIRST]}).encode())
        self.assertIn("No eligible", run(["list-devices", "--devices-json", f, "--platform", "linux"])[1])

    def test_bad_json_exit_2(self):
        f = self.path("bad.json", b"{")
        self.assertEqual(run(["list-devices", "--devices-json", f, "--platform", "linux"])[0], 2)

    def test_listing_command_failure_exit_3(self):
        with mock.patch("subprocess.run", side_effect=FileNotFoundError()):
            self.assertEqual(run(["list-devices", "--platform", "linux"])[0], 3)


from .test_devices import LSBLK as _L
LSBLK_FIRST = _L["blockdevices"][0]


class MiscCliTests(Base):
    def test_help_mentions_new_commands(self):
        code, out, _ = run([])
        self.assertEqual(code, 1)
        for c in ("catalog", "download", "verify", "list-devices", "write"):
            self.assertIn(c, out)

    def test_exit_code_constants(self):
        from server_boot_kit import errors
        self.assertEqual((errors.EXIT_OK, errors.EXIT_FAIL, errors.EXIT_USAGE, errors.EXIT_IO,
                          errors.EXIT_VERIFY, errors.EXIT_SAFETY), (0, 1, 2, 3, 4, 5))

    def test_write_requires_iso_and_device(self):
        self.assertEqual(run(["write"])[0], 2)

    def test_existing_generate_still_works(self):
        self.assertEqual(run(["generate", "--distro", "debian", "--hostname", "a", "--username", "b",
                              "--ssh-key", KEY])[0], 0)


if __name__ == "__main__":
    unittest.main()
