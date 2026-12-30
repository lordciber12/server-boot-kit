"""Build a COMMAND PLAN: an ordered list of steps (description + argv).

Building a plan executes nothing.  :mod:`server_boot_kit.runner` runs it (or,
by default, only simulates it).  Staging layout expected by the plan::

    <staging>/iso/       extracted ISO files
    <staging>/answer/    generated answer files   (e.g. nocloud/user-data, ks.cfg)
    <staging>/patched/   patched boot configs     (e.g. boot/grub/grub.cfg)

Linux: sgdisk (or parted) GPT, mkfs.vfat, mount, cp, sync, umount.
Windows: PowerShell Storage cmdlets.  Neither has been run on real hardware.
"""
import collections
import ntpath
import posixpath
import re
import shlex

from .errors import SafetyError
from .validate import ValidationError, validate_fat_label

Step = collections.namedtuple("Step", "description argv")

WIN_FAT32_PARTITION = "30GB"        # Windows refuses to format larger FAT32 volumes
WIN_FAT32_LIMIT = 32 * 1024 ** 3
_LINUX_DEV = re.compile(r"^/dev/[A-Za-z0-9._-]+$")
_WIN_DEV = re.compile(r"^PhysicalDrive(\d{1,3})$")


class Plan(object):
    def __init__(self, platform, device, label, steps):
        self.platform, self.device, self.label, self.steps = platform, device, label, list(steps)

    def render(self):
        """Human-readable text of the plan (what ``write`` prints by default)."""
        lines = ["ERASES ALL DATA ON: " + self.device.description, ""]
        for i, s in enumerate(self.steps, 1):
            lines.append("%2d. %s" % (i, s.description))
            lines.append("    " + " ".join(shlex.quote(a) for a in s.argv))
        return "\n".join(lines) + "\n"


def partition_path(dev, n=1):
    """``/dev/sdb`` -> ``/dev/sdb1``; ``/dev/nvme0n1`` / ``/dev/mmcblk0`` -> ``...p1``."""
    return "%s%s%d" % (dev, "p" if dev[-1].isdigit() else "", n)


def ps_quote(text):
    """PowerShell single-quoted literal."""
    return "'" + text.replace("'", "''") + "'"


def _ps(description, script):
    return Step(description, ["powershell", "-NoProfile", "-NonInteractive", "-Command", script])


def _check(device, allow_fixed_disk):
    ok, reason = device.eligibility(allow_fixed_disk)
    if not ok:
        raise SafetyError(reason, device=device.id)


def build_plan(device, label, staging_dir, answer_files=(), patched_files=(),
               allow_fixed_disk=False, partition_tool="sgdisk",
               mount_point="/mnt/server-boot-kit"):
    """Plan for ``device`` (a :class:`~server_boot_kit.devices.Device`).

    Re-checks the safety rules (defence in depth): an ineligible device raises
    :class:`SafetyError` and no plan is produced.
    """
    label = validate_fat_label(label)
    _check(device, allow_fixed_disk)
    if device.platform == "windows":
        return _windows(device, label, staging_dir, answer_files, patched_files)
    if partition_tool not in ("sgdisk", "parted"):
        raise ValidationError("err.plan.tool", value=partition_tool)
    return _linux(device, label, staging_dir, answer_files, patched_files, partition_tool, mount_point)


def _linux(dev, label, stage, answers, patched, tool, mnt):
    if not _LINUX_DEV.match(dev.id):
        raise ValidationError("err.device.bad_id", value=dev.id)
    d, part = dev.id, partition_path(dev.id)
    S = []
    for mp in sorted(set(dev.mountpoints), reverse=True):
        S.append(Step("Unmount %s" % mp, ["umount", mp]))
    S.append(Step("Wipe old filesystem signatures on %s" % d, ["wipefs", "--all", d]))
    if tool == "sgdisk":
        S += [Step("Clear the partition table of %s" % d, ["sgdisk", "--zap-all", d]),
              Step("Create one GPT partition (EFI System type)",
                   ["sgdisk", "--new=1:0:0", "--typecode=1:ef00", "--change-name=1:" + label, d])]
    else:
        S += [Step("Create a new GPT on %s" % d, ["parted", "-s", d, "mklabel", "gpt"]),
              Step("Create one partition", ["parted", "-s", d, "mkpart", label, "fat32", "1MiB", "100%"]),
              Step("Flag it as EFI System", ["parted", "-s", d, "set", "1", "esp", "on"])]
    S += [Step("Re-read the partition table", ["partprobe", d]),
          Step("Wait for the device node", ["udevadm", "settle"]),
          Step("Format %s as FAT32, label %s" % (part, label), ["mkfs.vfat", "-F", "32", "-n", label, part]),
          Step("Create mount point", ["mkdir", "-p", mnt]),
          Step("Mount %s" % part, ["mount", part, mnt]),
          Step("Copy the extracted ISO files",
               ["cp", "-r", "--no-preserve=all", posixpath.join(stage, "iso") + "/.", mnt + "/"])]
    if answers:
        S.append(Step("Copy answer files: " + ", ".join(sorted(answers)),
                      ["cp", "-r", "--no-preserve=all", posixpath.join(stage, "answer") + "/.", mnt + "/"]))
    if patched:
        S.append(Step("Copy patched boot configs: " + ", ".join(sorted(patched)),
                      ["cp", "-r", "--no-preserve=all", posixpath.join(stage, "patched") + "/.", mnt + "/"]))
    S += [Step("Flush writes to the device", ["sync"]),
          Step("Unmount", ["umount", mnt]),
          Step("Remove mount point", ["rmdir", mnt])]
    return Plan("linux", dev, label, S)


def _windows(dev, label, stage, answers, patched):
    m = _WIN_DEV.match(dev.id)
    if not m:
        raise ValidationError("err.device.bad_id", value=dev.id)
    n = int(m.group(1))
    size = "" if dev.size <= WIN_FAT32_LIMIT else " -Size " + WIN_FAT32_PARTITION
    letter = ("$dl = (Get-Partition -DiskNumber %d | Where-Object { $_.DriveLetter } "
              "| Select-Object -First 1).DriveLetter; " % n)

    def copy(sub):
        src = ntpath.join(stage, sub) + "\\*"
        return letter + "Copy-Item -Path %s -Destination ($dl + ':\\') -Recurse -Force" % ps_quote(src)
    S = [_ps("Erase disk %d (all partitions and data)" % n,
             "Clear-Disk -Number %d -RemoveData -RemoveOEM -Confirm:$false" % n),
         _ps("Initialise disk %d as GPT" % n, "Initialize-Disk -Number %d -PartitionStyle GPT" % n),
         _ps("Create the partition and format it FAT32, label %s" % label,
             "$p = New-Partition -DiskNumber %d%s -AssignDriveLetter; "
             "Format-Volume -Partition $p -FileSystem FAT32 -NewFileSystemLabel %s -Confirm:$false"
             % (n, size or " -UseMaximumSize", ps_quote(label))),
         _ps("Copy the extracted ISO files", copy("iso"))]
    if answers:
        S.append(_ps("Copy answer files: " + ", ".join(sorted(answers)), copy("answer")))
    if patched:
        S.append(_ps("Copy patched boot configs: " + ", ".join(sorted(patched)), copy("patched")))
    S.append(_ps("Flush writes to the volume", letter + "Write-VolumeCache -DriveLetter $dl"))
    return Plan("windows", dev, label, S)
