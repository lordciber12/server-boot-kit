import contextlib
import io
import os
import subprocess
import sys
import tempfile
import unittest

from . import helpers
from server_boot_kit import __version__
from server_boot_kit.cli import main

KEY = helpers.make_key()
BASE = ["generate", "--distro", "debian", "--hostname", "srv1", "--username", "admin"]


def run(argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = main(argv)
        except SystemExit as exc:
            code = exc.code
    return code, out.getvalue(), err.getvalue()


class CliTests(unittest.TestCase):
    def test_version_value(self):
        self.assertEqual(__version__, "0.1.0")

    def test_version_command(self):
        code, out, _ = run(["version"])
        self.assertEqual((code, out.strip()), (0, "Server Boot Kit 0.1.0"))

    def test_version_spanish_lang(self):
        self.assertEqual(run(["--lang", "es", "version"])[0], 0)

    def test_no_command_prints_help(self):
        code, out, _ = run([])
        self.assertEqual(code, 1)
        self.assertIn("generate", out)

    def test_generate_stdout(self):
        code, out, _ = run(BASE + ["--ssh-key", KEY])
        self.assertEqual(code, 0)
        self.assertIn("### preseed.cfg", out)

    def test_generate_writes_files(self):
        with tempfile.TemporaryDirectory() as d:
            code, out, _ = run(["generate", "--distro", "ubuntu", "--hostname", "srv1", "--username", "admin",
                                "--ssh-key", KEY, "--output-dir", d])
            self.assertEqual(code, 0)
            self.assertTrue(os.path.isfile(os.path.join(d, "nocloud", "user-data")))
            self.assertTrue(os.path.isfile(os.path.join(d, "nocloud", "meta-data")))

    def test_key_file(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "keys.pub")
            with open(p, "w") as fh:
                fh.write("# my keys\n" + KEY + "\n\n")
            code, out, _ = run(BASE + ["--ssh-key-file", p])
            self.assertEqual(code, 0)
            self.assertIn(KEY, out)

    def test_missing_key_file(self):
        code, _, err = run(BASE + ["--ssh-key-file", "/nonexistent/keys.pub"])
        self.assertEqual(code, 2)
        self.assertIn("keys.pub", err)

    def test_private_key_refused(self):
        code, _, err = run(BASE + ["--ssh-key", "-----BEGIN OPENSSH PRIVATE KEY-----"])
        self.assertEqual(code, 2)
        self.assertIn("PRIVATE", err)

    def test_error_in_spanish(self):
        code, _, err = run(["--lang", "es", "generate", "--distro", "debian", "--hostname=-bad",
                            "--username", "admin", "--ssh-key", KEY])
        self.assertEqual(code, 2)
        self.assertIn("Etiqueta de host", err)

    def test_no_access_error(self):
        code, _, err = run(BASE)
        self.assertEqual(code, 2)
        self.assertIn("SSH", err)

    def test_static_flags(self):
        code, out, _ = run(BASE + ["--ssh-key", KEY, "--address", "10.0.0.5/24", "--gateway", "10.0.0.1",
                                   "--dns", "1.1.1.1"])
        self.assertEqual(code, 0)
        self.assertIn("get_ipaddress string 10.0.0.5", out)

    def test_fully_unattended_warns_on_stderr(self):
        code, _, err = run(BASE + ["--ssh-key", KEY, "--fully-unattended"])
        self.assertEqual(code, 0)
        self.assertIn("WITHOUT asking", err)

    def test_bad_distro_exit_code(self):
        self.assertEqual(run(["generate", "--distro", "arch", "--hostname", "a", "--username", "b"])[0], 2)

    def test_python_dash_m(self):
        env = dict(os.environ, PYTHONPATH=helpers.SRC)
        p = subprocess.run([sys.executable, "-m", "server_boot_kit", "version"], env=env,
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60)
        self.assertEqual(p.returncode, 0)
        self.assertIn(b"0.1.0", p.stdout)


if __name__ == "__main__":
    unittest.main()
