import os
import subprocess
import unittest
from unittest import mock

from . import helpers
from server_boot_kit import confirm, devices, plan, runner
from server_boot_kit.errors import OperationError, SafetyError

GiB = 1024 ** 3


def make_plan(platform="linux"):
    if platform == "linux":
        d = devices.Device("/dev/sdb", "linux", 16 * GiB, "Stick", "A", "usb", True)
    else:
        d = devices.Device("PhysicalDrive1", "windows", 16 * GiB, "Stick", "A", "USB", True)
    return plan.build_plan(d, "SBOOT", "/tmp/stage")


class SimulationTests(unittest.TestCase):
    def test_default_is_simulation_and_executes_nothing(self):
        p = make_plan()
        with mock.patch("subprocess.run", side_effect=AssertionError("run")) as run, \
                mock.patch("subprocess.Popen", side_effect=AssertionError("popen")) as popen, \
                mock.patch("subprocess.call", side_effect=AssertionError("call")), \
                mock.patch("os.system", side_effect=AssertionError("system")):
            res = runner.run_plan(p)
        run.assert_not_called()
        popen.assert_not_called()
        self.assertTrue(res.simulated)
        self.assertEqual([s for s, _ in res.records], p.steps)
        self.assertTrue(all(rc is None for _, rc in res.records))

    def test_env_forces_simulation_even_when_execute_requested(self):
        called = []
        res = runner.run_plan(make_plan(), execute=True, environ={"SERVER_BOOT_KIT_SIMULATE": "1"},
                              run=lambda *a, **k: called.append(a), privileged=True)
        self.assertTrue(res.simulated)
        self.assertEqual(called, [])

    def test_env_forced_simulation_never_touches_subprocess(self):
        with mock.patch("subprocess.run", side_effect=AssertionError("run")), \
                mock.patch.dict(os.environ, {"SERVER_BOOT_KIT_SIMULATE": "1"}):
            self.assertTrue(runner.run_plan(make_plan(), execute=True, privileged=True).simulated)

    def test_simulation_needs_no_privileges(self):
        self.assertTrue(runner.run_plan(make_plan(), privileged=False).simulated)

    def test_only_value_1_forces(self):
        self.assertFalse(runner.simulation_forced({"SERVER_BOOT_KIT_SIMULATE": "0"}))
        self.assertFalse(runner.simulation_forced({}))
        self.assertTrue(runner.simulation_forced({"SERVER_BOOT_KIT_SIMULATE": "1"}))


class ExecutionTests(unittest.TestCase):
    def test_executes_in_order_without_shell(self):
        p, seen = make_plan(), []

        def fake(argv, **kw):
            seen.append((argv, kw))
            return subprocess.CompletedProcess(argv, 0)
        res = runner.run_plan(p, execute=True, environ={}, run=fake, privileged=True)
        self.assertFalse(res.simulated)
        self.assertEqual([a for a, _ in seen], [s.argv for s in p.steps])
        self.assertTrue(all(kw.get("shell") is False for _, kw in seen))

    def test_stops_at_first_failure(self):
        p, seen = make_plan(), []

        def fake(argv, **kw):
            seen.append(argv)
            return subprocess.CompletedProcess(argv, 1 if argv[0] == "mkfs.vfat" else 0)
        with self.assertRaises(OperationError) as cm:
            runner.run_plan(p, execute=True, environ={}, run=fake, privileged=True)
        self.assertEqual(cm.exception.key, "err.run.step_failed")
        self.assertEqual(seen[-1][0], "mkfs.vfat")
        self.assertNotIn("mount", [a[0] for a in seen])

    def test_not_root_runs_nothing_and_explains(self):
        seen = []
        with self.assertRaises(SafetyError) as cm:
            runner.run_plan(make_plan(), execute=True, environ={}, run=lambda *a, **k: seen.append(a), privileged=False)
        self.assertEqual((cm.exception.key, seen), ("err.priv.root", []))
        self.assertIn("sudo", cm.exception.message("en"))
        self.assertIn("never elevates", cm.exception.message("en"))

    def test_not_admin_on_windows(self):
        with self.assertRaises(SafetyError) as cm:
            runner.run_plan(make_plan("windows"), execute=True, environ={}, run=None, privileged=False)
        self.assertEqual(cm.exception.key, "err.priv.admin")
        self.assertIn("Administrator", cm.exception.message("en"))

    def test_on_step_callback(self):
        n = []
        runner.run_plan(make_plan(), execute=True, environ={}, privileged=True,
                        run=lambda a, **k: subprocess.CompletedProcess(a, 0), on_step=n.append)
        self.assertEqual(len(n), len(make_plan().steps))

    def test_is_privileged_matches_euid(self):
        if hasattr(os, "geteuid"):
            with mock.patch("os.geteuid", return_value=0):
                self.assertTrue(runner.is_privileged("linux"))
            with mock.patch("os.geteuid", return_value=1000):
                self.assertFalse(runner.is_privileged("linux"))

    def test_source_never_elevates(self):
        src = os.path.join(helpers.SRC, "server_boot_kit")
        for name in ("runner.py", "plan.py", "cli.py", "confirm.py", "devices.py"):
            with open(os.path.join(src, name), encoding="utf-8") as fh:
                text = fh.read()
            for bad in ('"sudo"', '"pkexec"', '"runas"', "ShellExecute", "-Verb RunAs", "os.setuid"):
                self.assertNotIn(bad, text, (name, bad))


class ConfirmTests(unittest.TestCase):
    DEV = devices.Device("/dev/sdb", "linux", 16 * GiB, "Stick", "A", "usb", True)

    def ask(self, answer):
        out = []
        ok = confirm.confirm_device(self.DEV, input_fn=lambda prompt: (out.append(prompt), answer)[1], out=out.append)
        return ok, out

    def test_exact_id_confirms(self):
        ok, out = self.ask("/dev/sdb")
        self.assertTrue(ok)
        self.assertIn("/dev/sdb", out[0])
        self.assertIn("/dev/sdb", out[1])

    def test_surrounding_whitespace_tolerated(self):
        self.assertTrue(self.ask("  /dev/sdb \n")[0])

    def test_everything_else_rejected(self):
        for ans in ("", "y", "yes", "YES", "Y", "all", "/dev/SDB", "sdb", "/dev/sdc", "/dev/sdb1", "/dev/sdb /dev/sdc", "ok"):
            self.assertFalse(self.ask(ans)[0], ans)

    def test_eof_and_interrupt_reject(self):
        for exc in (EOFError, KeyboardInterrupt):
            def raiser(prompt, exc=exc):
                raise exc()
            self.assertFalse(confirm.confirm_device(self.DEV, input_fn=raiser, out=lambda s: None))

    def test_windows_id(self):
        d = devices.Device("PhysicalDrive3", "windows", GiB, "x", "y", "USB", True)
        self.assertTrue(confirm.confirm_device(d, input_fn=lambda p: "PhysicalDrive3", out=lambda s: None))
        self.assertFalse(confirm.confirm_device(d, input_fn=lambda p: "3", out=lambda s: None))

    def test_spanish_prompt(self):
        out = []
        confirm.confirm_device(self.DEV, lang="es", input_fn=lambda p: out.append(p) or "", out=out.append)
        self.assertIn("BORRARÁN", out[0])


if __name__ == "__main__":
    unittest.main()
