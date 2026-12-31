import json
import os
import subprocess
import unittest
from unittest import mock

from .clibase import Base, ISO_SHA, KEY, run
from .isobuilder import build_iso
from .clibase import ISO_FILES
from server_boot_kit import cli


class WriteCliTests(Base):
    def test_default_prints_plan_and_executes_nothing(self):
        code, out, _ = run(self.write_args())
        self.assertEqual(code, 0)
        self.assertIn("ERASES ALL DATA ON: /dev/sdb", out)
        self.assertIn("mkfs.vfat -F 32 -n SERVERBOOT /dev/sdb1", out)
        self.assertIn("Nothing was executed", out)

    def test_checksum_required_exit_2(self):
        code, _, err = run(self.write_args(sha=False))
        self.assertEqual(code, 2)
        self.assertIn("--i-know-unverified", err)

    def test_i_know_unverified_is_the_only_skip(self):
        code, out, err = run(self.write_args("--i-know-unverified", sha=False))
        self.assertEqual(code, 0)
        self.assertIn("NOT checked", err)
        self.assertIn("ERASES", out)

    def test_wrong_checksum_exit_4(self):
        self.assertEqual(run(self.write_args("--sha256", "9" * 64, sha=False))[0], 4)

    def test_checksum_file_accepted(self):
        f = self.path("SUMS", ("%s *a.iso\n" % ISO_SHA).encode())
        self.assertEqual(run(self.write_args("--checksum-file", f, sha=False))[0], 0)

    def test_system_disk_refused_exit_5(self):
        code, out, err = run(self.write_args(device="/dev/sda"))
        self.assertEqual(code, 5)
        self.assertIn("running system", err)
        self.assertNotIn("ERASES", out)

    def test_system_disk_refused_even_with_allow_fixed(self):
        self.assertEqual(run(self.write_args("--allow-fixed-disk", device="/dev/sda"))[0], 5)

    def test_fixed_disk_exit_5_without_flag_ok_with(self):
        self.assertEqual(run(self.write_args(device="/dev/nvme0n1"))[0], 5)
        self.assertEqual(run(self.write_args("--allow-fixed-disk", device="/dev/nvme0n1"))[0], 0)

    def test_unknown_device_and_partition_exit_2(self):
        self.assertEqual(run(self.write_args(device="/dev/sdzz"))[0], 2)
        self.assertEqual(run(self.write_args(device="/dev/sdb1"))[0], 2)

    def test_devices_json_with_write_refused(self):
        self.assertEqual(run(self.write_args("--write"))[0], 2)

    def test_fat32_limit_exit_3(self):
        big = self.path("big.iso", build_iso(ISO_FILES, rock_ridge=True, big_sizes={"casper/vmlinuz": 5 * 1024 ** 3}))
        a = ["write", "--iso", big, "--device", "/dev/sdb", "--distro", "ubuntu", "--devices-json", self.devjson,
             "--i-know-unverified"]
        code, _, err = run(a)
        self.assertEqual(code, 3)
        self.assertIn("4 GiB", err)

    def test_not_an_iso_exit_3(self):
        bad = self.path("bad.iso", b"\0" * 50000)
        a = ["write", "--iso", bad, "--device", "/dev/sdb", "--distro", "ubuntu", "--devices-json", self.devjson,
             "--i-know-unverified"]
        self.assertEqual(run(a)[0], 3)

    def make_answers(self):
        d = os.path.join(self.d, "answers")
        self.assertEqual(run(["generate", "--distro", "ubuntu", "--hostname", "srv1", "--username", "admin",
                              "--ssh-key", KEY, "--output-dir", d])[0], 0)
        return d

    def test_answer_files_and_patched_boot_config_in_plan(self):
        code, out, _ = run(self.write_args("--answer-dir", self.make_answers()))
        self.assertEqual(code, 0)
        self.assertIn("Copy answer files: nocloud/meta-data, nocloud/user-data", out)
        self.assertIn("Copy patched boot configs: boot/grub/grub.cfg", out)

    def test_no_kernel_line_in_iso_exit_3(self):
        iso = self.path("nok.iso", build_iso({"boot/grub/grub.cfg": b"set timeout=5\n", "x": b"1"}, rock_ridge=True))
        a = self.write_args("--answer-dir", self.make_answers(), "--i-know-unverified", sha=False)
        a[a.index("--iso") + 1] = iso
        self.assertEqual(run(a)[0], 3)

    def test_bad_answer_dir_exit_2(self):
        self.assertEqual(run(self.write_args("--answer-dir", os.path.join(self.d, "nope")))[0], 2)

    def test_bad_label_exit_2(self):
        self.assertEqual(run(self.write_args("--label", "bad label"))[0], 2)

    def test_windows_dry_run_and_boot_disk(self):
        base = ["write", "--iso", self.iso, "--distro", "ubuntu", "--sha256", ISO_SHA,
                "--devices-json", self.windjson, "--platform", "windows"]
        code, out, _ = run(base + ["--device", "PhysicalDrive1"])
        self.assertEqual(code, 0)
        self.assertIn("Clear-Disk -Number 1", out)
        self.assertEqual(run(base + ["--device", "PhysicalDrive0"])[0], 5)

    def test_parted_option(self):
        self.assertIn("parted -s /dev/sdb mklabel gpt", run(self.write_args("--partition-tool", "parted"))[1])


class WriteExecutionCliTests(Base):
    """--write paths.  The device listing comes from a fake subprocess.run."""

    def setUp(self):
        super().setUp()
        self.sp.stop()
        self.calls, self.stage_seen = [], {}

        def fake_run(argv, **kw):
            self.calls.append(argv)
            if argv[0] == "cp":
                src = argv[-2][:-2]
                self.stage_seen[os.path.basename(src)] = sorted(
                    os.path.relpath(os.path.join(r, f), src).replace(os.sep, "/")
                    for r, _, fs in os.walk(src) for f in fs)
            out = json.dumps(self.lsblk()) if argv[0] == "lsblk" else ""
            return subprocess.CompletedProcess(argv, 0, out, "")
        self.fake_run = fake_run
        self.sp = mock.patch("subprocess.run", side_effect=fake_run)
        self.sp.start()
        self.addCleanup(self.sp.stop)
        self.root = mock.patch.object(cli.runner, "is_privileged", return_value=True)

    def lsblk(self):
        from .test_devices import LSBLK
        return LSBLK

    def args(self, *extra, device="/dev/sdb"):
        return ["write", "--iso", self.iso, "--device", device, "--distro", "ubuntu", "--sha256", ISO_SHA] + list(extra)

    def cmds(self):
        return [c[0] for c in self.calls]

    def test_wrong_confirmation_exit_5_nothing_executed(self):
        with self.root, mock.patch("builtins.input", return_value="yes"):
            code, _, err = run(self.args("--write"))
        self.assertEqual(code, 5)
        self.assertIn("Nothing was written", err)
        self.assertEqual(self.cmds(), ["lsblk"])

    def test_not_root_exit_5_before_asking(self):
        with mock.patch.object(cli.runner, "is_privileged", return_value=False), \
                mock.patch("builtins.input", side_effect=AssertionError("asked")):
            code, _, err = run(self.args("--write"))
        self.assertEqual(code, 5)
        self.assertIn("sudo", err)
        self.assertEqual(self.cmds(), ["lsblk"])

    def test_typed_confirmation_executes_plan_with_staged_files(self):
        answers = os.path.join(self.d, "ans")
        run(["generate", "--distro", "ubuntu", "--hostname", "srv1", "--username", "admin", "--ssh-key", KEY,
             "--output-dir", answers])
        with self.root, mock.patch("builtins.input", return_value="/dev/sdb") as inp:
            code, out, _ = run(self.args("--write", "--answer-dir", answers))
        self.assertEqual(code, 0, out)
        self.assertIn("/dev/sdb", inp.call_args[0][0])
        for tool in ("sgdisk", "mkfs.vfat", "mount", "sync", "umount"):
            self.assertIn(tool, self.cmds())
        self.assertEqual(self.stage_seen["iso"], ["boot/grub/grub.cfg", "casper/initrd", "casper/vmlinuz"])
        self.assertEqual(self.stage_seen["answer"], ["nocloud/meta-data", "nocloud/user-data"])
        self.assertEqual(self.stage_seen["patched"], ["boot/grub/grub.cfg"])
        self.assertIn("[1/", out)

    def test_staging_removed_afterwards(self):
        with self.root, mock.patch("builtins.input", return_value="/dev/sdb"):
            run(self.args("--write"))
        cp = [c for c in self.calls if c[0] == "cp"][0]
        self.assertFalse(os.path.exists(os.path.dirname(os.path.dirname(cp[-2]))))

    def test_failing_step_exit_3_and_stops(self):
        inner = self.fake_run

        def failing(argv, **kw):
            r = inner(argv, **kw)
            return subprocess.CompletedProcess(argv, 1) if argv[0] == "mkfs.vfat" else r
        with self.root, mock.patch("builtins.input", return_value="/dev/sdb"), \
                mock.patch("subprocess.run", side_effect=failing):
            code, _, err = run(self.args("--write"))
        self.assertEqual(code, 3)
        self.assertIn("exit code 1", err)
        self.assertNotIn("mount", self.cmds())

    def test_env_simulation_with_write_executes_nothing(self):
        os.environ["SERVER_BOOT_KIT_SIMULATE"] = "1"
        with mock.patch("builtins.input", return_value="/dev/sdb"):
            code, out, _ = run(self.args("--write"))
        self.assertEqual(code, 0)
        self.assertIn("SIMULATION", out)
        self.assertEqual(self.cmds(), ["lsblk"])

    def test_env_simulation_still_requires_typed_confirmation(self):
        os.environ["SERVER_BOOT_KIT_SIMULATE"] = "1"
        with mock.patch("builtins.input", return_value="y"):
            self.assertEqual(run(self.args("--write"))[0], 5)

    def test_system_disk_never_reaches_confirmation(self):
        with self.root, mock.patch("builtins.input", side_effect=AssertionError("asked")):
            code, _, _ = run(self.args("--write", device="/dev/sda"))
        self.assertEqual(code, 5)
        self.assertEqual(self.cmds(), ["lsblk"])


if __name__ == "__main__":
    unittest.main()
