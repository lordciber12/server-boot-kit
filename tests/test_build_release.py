import hashlib
import importlib.util
import os
import tempfile
import unittest
import zipfile

from . import helpers

ROOT = os.path.dirname(helpers.SRC)
_spec = importlib.util.spec_from_file_location("build_release", os.path.join(ROOT, "tools", "build_release.py"))
br = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(br)


def _read(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


class BuildReleaseTests(unittest.TestCase):
    def build(self, out):
        import contextlib
        import io
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(br.main(["--out-dir", out]), 0)

    def test_zip_and_sums(self):
        from server_boot_kit import __version__
        with tempfile.TemporaryDirectory() as out:
            self.build(out)
            self.assertEqual(sorted(os.listdir(out)), ["SHA256SUMS", "server-boot-kit-%s.zip" % __version__])
            z = zipfile.ZipFile(os.path.join(out, "server-boot-kit-%s.zip" % __version__))
            self.assertIsNone(z.testzip())
            names = z.namelist()
            prefix = "server-boot-kit-%s/" % __version__
            self.assertTrue(all(n.startswith(prefix) for n in names))
            for want in ("README.md", "README.es.md", "LICENSE", "pyproject.toml", "assets/logo.png",
                         "src/server_boot_kit/__init__.py", "docs/mockups/page-1-welcome.svg"):
                self.assertIn(prefix + want, names)
            self.assertFalse([n for n in names if "__pycache__" in n or n.endswith(".pyc") or "/dist/" in n])
            lines = _read(os.path.join(out, "SHA256SUMS")).splitlines()
            self.assertEqual(len(lines), 1)
            digest, name = lines[0].split("  ")
            self.assertEqual(name, "server-boot-kit-%s.zip" % __version__)
            with open(os.path.join(out, name), "rb") as fh:
                self.assertEqual(digest, hashlib.sha256(fh.read()).hexdigest())

    def test_reproducible_and_extra_files_are_summed(self):
        with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
            self.build(a)
            self.build(b)
            self.assertEqual(_read(os.path.join(a, "SHA256SUMS")), _read(os.path.join(b, "SHA256SUMS")))
            with open(os.path.join(a, "extra.whl"), "wb") as fh:
                fh.write(b"x")
            br.write_sums(a)
            self.assertIn("extra.whl", _read(os.path.join(a, "SHA256SUMS")))

    def test_dist_is_gitignored(self):
        lines = [ln.strip() for ln in _read(os.path.join(ROOT, ".gitignore")).splitlines()]
        self.assertIn("dist/", lines)

    def test_version_matches_package(self):
        from server_boot_kit import __version__
        self.assertEqual(br.read_version(), __version__)


if __name__ == "__main__":
    unittest.main()
