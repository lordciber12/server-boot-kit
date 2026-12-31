"""Write page logic (headless): progress model, cancel, error mapping, and that simulation executes NOTHING."""
import subprocess
import threading
import unittest
from unittest import mock

from . import helpers
from server_boot_kit import runner, verify
from server_boot_kit.devices import Device
from server_boot_kit.errors import OperationError, SafetyError
from server_boot_kit.gui import write_logic as W
from server_boot_kit.gui.wizard import WizardController, WizardState
from server_boot_kit.validate import ValidationError

GB = 1000 ** 3
HASH = "$6$saltsalt$" + "Ab3./" * 17


def fake_devices():
    return [Device("/dev/sda", "linux", 500 * GB, model="NVMe", transport="sata", system_reasons=["mounted:/"]),
            Device("/dev/sdb", "linux", 16 * GB, vendor="SanDisk", model="Cruzer", transport="usb", removable=True)]


def make_ctl(simulation=True, confirm="/dev/sdb", env=None):
    st = WizardState(distro="ubuntu", iso_path="/fake/ubuntu.iso", iso_verified=True,
                     iso_check=verify.CHECKSUM_VERIFIED, hostname="web01", username="tony",
                     ssh_keys=[helpers.make_key()], password_hash=HASH, timezone="Europe/Madrid", keyboard="es",
                     device="/dev/sdb", device_confirm_text="/dev/sdb", simulation=simulation)
    ctl = WizardController(st, environ=env if env is not None else {})
    while ctl.step != "write":
        assert ctl.next(), ctl.step
    ctl.state.device_confirm_text = confirm            # may now differ: a later change must still be caught
    return ctl


class Recorder(object):
    """Fake ``subprocess.run`` for REAL-mode tests: records argv, never executes anything."""

    def __init__(self, fail_at=None):
        self.calls, self.fail_at = [], fail_at

    def __call__(self, argv, shell=False):
        self.calls.append(list(argv))
        return mock.Mock(returncode=1 if self.fail_at == len(self.calls) else 0)


def controller(ctl, **kw):
    kw.setdefault("pace", 0.0)
    return W.WriteController(ctl, fake_devices, **kw)


class Trap(object):
    """Make any process creation raise, so a test proves nothing was executed."""

    def __enter__(self):
        boom = mock.Mock(side_effect=AssertionError("a subprocess was started"))
        self.patches = [mock.patch(n, boom, create=True) for n in
                        ("subprocess.run", "subprocess.Popen", "subprocess.call", "subprocess.check_call",
                         "subprocess.check_output", "os.system", "os.popen", "os.execv", "os.posix_spawn")]
        for p in self.patches:
            p.start()
        self.boom = boom
        return self

    def __exit__(self, *a):
        for p in self.patches:
            p.stop()


class SimulationTests(unittest.TestCase):
    def test_simulation_runs_whole_plan_and_executes_no_subprocess(self):
        ctl = make_ctl()
        wc = controller(ctl)
        with Trap() as trap:
            self.assertTrue(wc.start(threaded=False))
        trap.boom.assert_not_called()
        self.assertEqual(wc.state, W.SUCCESS)
        self.assertTrue(wc.simulated)
        self.assertTrue(ctl.progress.succeeded)
        self.assertEqual(ctl.progress.completed, ctl.progress.total)
        self.assertEqual(len(wc.items), ctl.progress.total)
        self.assertEqual(wc.item_states(), ["done"] * len(wc.items))
        text = "\n".join(wc.log)
        self.assertIn("NOT executed", text)
        self.assertIn("mkfs.vfat", text)
        self.assertIn("Simulation finished", text)

    def test_simulation_goes_through_runner_with_execute_false(self):
        wc = controller(make_ctl())
        with mock.patch.object(runner, "run_plan", wraps=runner.run_plan) as rp:
            wc.start(threaded=False)
        self.assertEqual(rp.call_count, 1)
        self.assertFalse(rp.call_args[1].get("execute", False))

    def test_env_lock_forces_simulation_even_if_switch_is_off(self):
        ctl = make_ctl(simulation=False, env={runner.SIMULATE_ENV: "1"})
        self.assertTrue(ctl.state.simulation)            # the controller already locks it ON
        rec = Recorder()
        wc = controller(ctl, run=rec, privileged=True)
        ctl.state.simulation = False                      # even a forced-off state cannot reach a real write
        with Trap():
            self.assertTrue(wc.start(threaded=False))
        self.assertTrue(wc.simulated)
        self.assertEqual(rec.calls, [])

    def test_progress_model_is_monotonic_and_ends_at_one(self):
        ctl = make_ctl()
        wc = controller(ctl)
        seen = []
        ctl.subscribe(lambda c: seen.append((c.progress.completed, round(wc.display_fraction, 3))))
        wc.start(threaded=False)
        self.assertEqual([s[0] for s in seen], sorted(s[0] for s in seen))
        fractions = [s[1] for s in seen]
        self.assertEqual(fractions, sorted(fractions))
        self.assertEqual(fractions[-1], 1.0)
        self.assertTrue(all(f < 1.0 for f in fractions[:-1]))
        self.assertEqual(wc.display_fraction, 1.0)

    def test_display_fraction_counts_half_for_the_running_step(self):
        ctl = make_ctl()
        wc = controller(ctl)
        self.assertEqual(wc.display_fraction, 0.0)
        ctl.begin_write(4)
        ctl.write_step_started("a")
        self.assertAlmostEqual(wc.display_fraction, 0.125)
        ctl.write_step_done()
        ctl.write_step_started("b")
        self.assertAlmostEqual(wc.display_fraction, 0.375)

    def test_threaded_run_updates_only_through_drain(self):
        ctl = make_ctl()
        wc = controller(ctl, pace=0.01)
        with Trap():
            self.assertTrue(wc.start())
            self.assertFalse(wc.start())                  # already running: second start refused
            wc.wait(20)
        self.assertEqual(wc.state, W.SUCCESS)
        self.assertFalse(wc.active)

    def test_step_checklist_follows_the_plan_steps(self):
        ctl = make_ctl()
        wc = controller(ctl)
        wc.start(threaded=False)
        self.assertIn("Prepare", wc.items[0])
        self.assertTrue(any("Format /dev/sdb1 as FAT32" in i for i in wc.items))
        self.assertTrue(any("Copy answer files" in i for i in wc.items))

    def test_staging_is_not_created_in_simulation(self):
        stager = mock.Mock()
        factory = mock.Mock()
        wc = controller(make_ctl(), stager=stager, staging_factory=factory)
        wc.start(threaded=False)
        stager.assert_not_called()
        factory.assert_not_called()


class CancelTests(unittest.TestCase):
    def test_cancel_before_next_step_in_simulation(self):
        ctl = make_ctl()
        wc = controller(ctl, pace=0.0)
        orig = wc._begin
        count = [0]

        def begin(desc):
            count[0] += 1
            if count[0] == 3:
                wc.cancel_flag_for_test()
            orig(desc)
        wc.cancel_flag_for_test = wc._cancel.set
        wc._begin = begin
        with Trap():
            wc.start(threaded=False)
        self.assertEqual(wc.state, W.CANCELLED)
        self.assertTrue(wc.cancelled)
        self.assertEqual(ctl.progress.status, "failed")
        self.assertLess(ctl.progress.completed, ctl.progress.total)
        self.assertEqual(ctl.progress.completed, 3)       # steps 1-3 finished, step 4 never started
        self.assertIn("todo", wc.item_states())
        self.assertNotEqual(wc.item_states()[ctl.progress.completed], "failed")
        self.assertTrue(ctl.issues())                     # Next stays blocked

    def test_cancel_threaded_stops_quickly(self):
        ctl = make_ctl()
        wc = controller(ctl, pace=5.0)                   # would take minutes
        with Trap():
            wc.start()
            self.assertTrue(wc.cancel())
            wc.wait(10)
        self.assertEqual(wc.state, W.CANCELLED)
        self.assertFalse(wc.active)

    def test_cancel_when_idle_does_nothing(self):
        self.assertFalse(controller(make_ctl()).cancel())

    def test_real_cancel_stops_between_steps_and_never_kills_a_command(self):
        ctl = make_ctl(simulation=False)
        rec = Recorder()
        wc = controller(ctl, run=rec, privileged=True, stager=mock.Mock(), inspector=lambda *a: {},
                        staging_factory=lambda: "/tmp/x-not-created")
        orig = rec.__call__

        def run(argv, shell=False):
            res = orig(argv, shell=shell)
            if len(rec.calls) == 2:
                wc.cancel_flag()
            return res
        wc.cancel_flag = wc._cancel.set
        wc.run = run
        with mock.patch("shutil.rmtree"):
            wc.start(threaded=False)
        self.assertEqual(len(rec.calls), 2)               # the 2nd command completed, the 3rd never started
        self.assertEqual(wc.state, W.CANCELLED)

    def test_discard_resets_a_finished_result(self):
        ctl = make_ctl()
        wc = controller(ctl)
        wc.start(threaded=False)
        self.assertTrue(wc.discard())
        self.assertEqual(wc.state, W.IDLE)
        self.assertEqual(ctl.progress.status, "idle")
        self.assertTrue(ctl.issues())


class RealModeTests(unittest.TestCase):
    """REAL mode with a fake runner: commands are recorded, nothing touches a disk."""

    def real(self, ctl=None, **kw):
        ctl = ctl or make_ctl(simulation=False)
        rec = kw.pop("rec", None) or Recorder()
        kw.setdefault("stager", mock.Mock())
        kw.setdefault("inspector", lambda distro, iso, label: {})
        kw.setdefault("staging_factory", lambda: "/tmp/sbk-never-created")
        return ctl, rec, controller(ctl, run=rec, privileged=True, **kw)

    def test_real_write_runs_plan_through_runner(self):
        ctl, rec, wc = self.real()
        with mock.patch("shutil.rmtree") as rm:
            self.assertTrue(wc.start(threaded=False))
        self.assertEqual(wc.state, W.SUCCESS)
        self.assertFalse(wc.simulated)
        self.assertEqual(len(rec.calls), len(wc.items) - 1)   # every plan step, after the prepare step
        self.assertIn(["wipefs", "--all", "/dev/sdb"], rec.calls)
        rm.assert_called_with("/tmp/sbk-never-created", ignore_errors=True)
        self.assertEqual(wc.stager.call_count, 1)

    def test_real_write_refused_without_typed_confirmation(self):
        for typed in ("", "yes", "/dev/sdc", "/dev/SDB"):
            ctl = make_ctl(simulation=False, confirm=typed)
            rec = Recorder()
            wc = controller(ctl, run=rec, privileged=True)
            self.assertFalse(wc.start(threaded=False), typed)
            self.assertEqual(rec.calls, [])
            self.assertIn(wc.error.kind, ("safety", "invalid"))

    def test_confirmation_removed_after_gate_blocks_real_write(self):
        ctl = make_ctl(simulation=False)
        ctl.state.device_confirm_text = ""
        rec = Recorder()
        wc = controller(ctl, run=rec, privileged=True)
        self.assertFalse(wc.start(threaded=False))
        self.assertEqual(rec.calls, [])

    def test_missing_privileges_is_a_clear_error_and_runs_nothing(self):
        ctl = make_ctl(simulation=False)
        rec = Recorder()
        stager = mock.Mock()
        wc = controller(ctl, run=rec, privileged=False, stager=stager, inspector=lambda *a: {},
                        staging_factory=lambda: "/tmp/sbk-never-created")
        with mock.patch("shutil.rmtree"):
            wc.start(threaded=False)
        self.assertEqual(wc.state, W.FAILED)
        self.assertEqual(wc.error.kind, "privileges")
        self.assertEqual(wc.error.key, "err.priv.root")
        self.assertEqual(rec.calls, [])
        stager.assert_not_called()
        self.assertIn("sudo", wc.error_message("en"))
        self.assertIn("never elevates", wc.error_message("en"))
        self.assertEqual(ctl.progress.status, "failed")

    def test_step_failure_stops_the_plan_and_is_mapped(self):
        ctl, rec, wc = self.real(rec=Recorder(fail_at=3))
        with mock.patch("shutil.rmtree"):
            wc.start(threaded=False)
        self.assertEqual(wc.state, W.FAILED)
        self.assertEqual(wc.error.kind, "step")
        self.assertEqual(wc.error.params["code"], 1)
        self.assertEqual(len(rec.calls), 3)
        self.assertEqual(wc.item_states()[3], "failed")      # prepare + 2 ok steps done, the 3rd failed
        self.assertEqual(ctl.progress.completed, 3)
        self.assertIn("exit code 1", wc.error_message("en"))

    def test_staging_failure_is_mapped_and_cleaned(self):
        stager = mock.Mock(side_effect=OSError(28, "No space left on device"))
        ctl, rec, wc = self.real(stager=stager)
        with mock.patch("shutil.rmtree") as rm:
            wc.start(threaded=False)
        self.assertEqual(wc.error.kind, "io")
        self.assertIn("No space", wc.error_message("en"))
        self.assertEqual(rec.calls, [])
        rm.assert_called_once()

    def test_device_unplugged_before_start(self):
        ctl = make_ctl()
        wc = W.WriteController(ctl, lambda: [fake_devices()[0]], pace=0.0)
        self.assertFalse(wc.start(threaded=False))
        self.assertEqual(wc.error.key, "err.device.not_found")
        self.assertEqual(ctl.progress.status, "idle")

    def test_system_disk_is_refused_by_the_plan_even_if_listed(self):
        ctl = make_ctl()
        ctl.state.device = "/dev/sda"
        ctl.state.device_confirm_text = "/dev/sda"
        wc = controller(ctl)
        self.assertFalse(wc.start(threaded=False))
        self.assertEqual(wc.error.kind, "safety")


class RealIsoTests(unittest.TestCase):
    """A real (tiny, synthetic) ISO: boot-config patching and staging are exercised without any device."""

    def setUp(self):
        import os
        import shutil
        import tempfile
        from .clibase import ISO_FILES
        from .isobuilder import build_iso
        self.tmp = tempfile.mkdtemp(prefix="sbk-test-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.iso = os.path.join(self.tmp, "ubuntu.iso")
        with open(self.iso, "wb") as fh:
            fh.write(build_iso(ISO_FILES, rock_ridge=True))
        self.os = os

    def test_simulation_with_a_real_iso_includes_patched_configs_and_extracts_nothing(self):
        ctl = make_ctl()
        ctl.state.iso_path = self.iso
        wc = controller(ctl)
        with Trap():
            self.assertTrue(wc.start(threaded=False))
        self.assertTrue(any("Copy patched boot configs" in i for i in wc.items))
        self.assertEqual(self.os.listdir(self.tmp), ["ubuntu.iso"])

    def test_real_flow_stages_files_runs_fake_runner_and_cleans_staging(self):
        ctl = make_ctl(simulation=False)
        ctl.state.iso_path = self.iso
        staging = self.os.path.join(self.tmp, "stage")
        self.os.mkdir(staging)
        seen = {}

        def stager(stage, iso, answers, patched):
            W.stage_files(stage, iso, answers, patched)
            seen["files"] = sorted(self.os.path.relpath(self.os.path.join(r, f), stage)
                                   for r, _, fs in self.os.walk(stage) for f in fs)
        rec = Recorder()
        wc = controller(ctl, run=rec, privileged=True, stager=stager, staging_factory=lambda: staging)
        self.assertTrue(wc.start(threaded=False))
        self.assertEqual(wc.state, W.SUCCESS)
        self.assertTrue(any(f.replace("\\", "/").startswith("answer/") for f in seen["files"]), seen)
        self.assertTrue(any(f.replace("\\", "/").startswith("patched/") for f in seen["files"]), seen)
        self.assertTrue(any(f.replace("\\", "/").startswith("iso/") for f in seen["files"]), seen)
        self.assertFalse(self.os.path.exists(staging))
        self.assertGreater(len(rec.calls), 5)

    def test_unreadable_but_existing_iso_is_an_error_even_in_simulation(self):
        ctl = make_ctl()
        ctl.state.iso_path = self.os.path.join(self.tmp, "bad.iso")
        with open(ctl.state.iso_path, "wb") as fh:
            fh.write(b"not an iso" * 10000)
        wc = controller(ctl)
        self.assertFalse(wc.start(threaded=False))
        self.assertEqual(wc.error.kind, "operation")


class ErrorMappingTests(unittest.TestCase):
    def test_kinds(self):
        self.assertEqual(W.map_error(SafetyError("err.priv.root")).kind, "privileges")
        self.assertEqual(W.map_error(SafetyError("err.priv.admin")).kind, "privileges")
        self.assertEqual(W.map_error(SafetyError("err.confirm.declined")).kind, "safety")
        self.assertEqual(W.map_error(OperationError("err.run.step_failed", step="s", code=2)).kind, "step")
        self.assertEqual(W.map_error(OperationError("err.write.no_bootcfg")).kind, "operation")
        self.assertEqual(W.map_error(ValidationError("err.device.not_found", value="x")).kind, "invalid")
        self.assertEqual(W.map_error(PermissionError(13, "Permission denied")).kind, "io")
        info = W.map_error(RuntimeError("boom"))
        self.assertEqual(info.kind, "unexpected")
        self.assertIn("RuntimeError: boom", W.error_text(info))

    def test_messages_exist_in_both_languages(self):
        for exc in (SafetyError("err.priv.admin"), OperationError("err.run.step_failed", step="s", code=2),
                    OSError(5, "I/O error"), RuntimeError("x")):
            info = W.map_error(exc)
            en, es = W.error_text(info, "en"), W.error_text(info, "es")
            self.assertTrue(en and es)
            self.assertNotEqual(en, info.key)

    def test_unexpected_error_in_worker_does_not_escape(self):
        ctl = make_ctl()
        wc = controller(ctl, inspector=mock.Mock(side_effect=KeyError("x")))
        ctl.state.iso_path = __file__                  # an existing file -> the inspector is used
        wc.start(threaded=False)
        self.assertEqual(wc.error.kind, "unexpected")
        self.assertEqual(wc.state, W.FAILED)


if __name__ == "__main__":
    unittest.main()
