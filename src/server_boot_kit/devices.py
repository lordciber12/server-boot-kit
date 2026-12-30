"""Device model, ``lsblk`` / PowerShell parsers and the SAFETY DETECTOR.

Rules (enforced by :meth:`Device.eligibility`):

* a disk that holds the running system is NEVER offered, whatever the flags:
  Linux: any partition/LVM/LUKS child mounted on ``/``, ``/boot``, ``/boot/efi``,
  ``/home``, ``/usr``, ``/var`` (or swap, or the live medium); Windows: ``IsBoot``/``IsSystem`` or a
  partition with drive letter ``C``;
* fixed (non-removable, non-USB/SD) disks only with ``allow_fixed_disk=True``;
* loop/ram/optical/zram devices are never disks, and empty (0 byte) readers are skipped.

Parsers only read data; running ``lsblk``/PowerShell (:func:`list_devices`) is
read-only.  Nothing here has been run against real hardware.
"""
import collections
import json
import re
import subprocess

from .errors import OperationError, ValidationError

SYSTEM_MOUNTS = ("/", "/boot", "/boot/efi", "/efi", "/home", "/usr", "/var", "[SWAP]",
                 "/cdrom", "/run/live/medium", "/run/archiso/bootmnt")   # live media we booted from
LSBLK_ARGV = ["lsblk", "--json", "-b", "-o",
              "NAME,PATH,SIZE,MODEL,VENDOR,TRAN,RM,HOTPLUG,TYPE,MOUNTPOINTS,PKNAME"]
POWERSHELL_SCRIPT = (
    "$p = @(Get-Partition | Select-Object DiskNumber,DriveLetter); "
    "$d = @(Get-Disk | Select-Object Number,FriendlyName,Model,Manufacturer,Size,BusType,"
    "IsBoot,IsSystem,IsOffline,IsReadOnly,PartitionStyle); "
    "@{Disks=$d; Partitions=$p} | ConvertTo-Json -Depth 4 -Compress")
POWERSHELL_ARGV = ["powershell", "-NoProfile", "-NonInteractive", "-Command", POWERSHELL_SCRIPT]

# Get-Disk BusType may print as a name or (older JSON) as the numeric enum
_BUS_NUM = {7: "USB", 17: "NVMe", 11: "SATA", 10: "SAS", 8: "RAID", 3: "ATA", 12: "SD", 13: "MMC", 14: "MMC"}
_EXTERNAL_BUS = ("USB", "SD", "MMC")

Eligibility = collections.namedtuple("Eligibility", "ok reason")


class Device(object):
    """One physical disk.  ``id`` is what the user must type to confirm
    (``/dev/sdb`` or ``PhysicalDrive1``)."""

    def __init__(self, id, platform, size=0, model="", vendor="", transport="",
                 removable=False, hotplug=False, mountpoints=(), partitions=(),
                 system_reasons=(), read_only=False, offline=False):
        self.id, self.platform = id, platform
        self.size, self.model, self.vendor = size, model, vendor
        self.transport = (transport or "").lower()
        self.removable, self.hotplug = bool(removable), bool(hotplug)
        self.mountpoints = list(mountpoints)
        self.partitions = list(partitions)          # partition device paths
        self.system_reasons = list(system_reasons)
        self.read_only, self.offline = read_only, offline

    @property
    def is_system(self):
        return bool(self.system_reasons)

    @property
    def external(self):
        """Removable media, or attached over USB/SD/MMC (also USB-attached SSDs)."""
        return self.removable or self.hotplug or self.transport in ("usb", "sd", "mmc")

    @property
    def description(self):
        name = " ".join(x for x in (self.vendor, self.model) if x) or "unknown model"
        return "%s  %s  %.1f GiB  [%s]" % (self.id, name, self.size / 1024.0 ** 3,
                                          self.transport or ("removable" if self.removable else "fixed"))

    def eligibility(self, allow_fixed_disk=False):
        if self.is_system:
            return Eligibility(False, "err.device.system")
        if self.size <= 0:
            return Eligibility(False, "err.device.empty")
        if self.read_only or self.offline:
            return Eligibility(False, "err.device.unavailable")
        if not self.external and not allow_fixed_disk:
            return Eligibility(False, "err.device.fixed")
        return Eligibility(True, "")


def _int(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return 0


def _bool(v):
    if isinstance(v, str):
        return v.strip().lower() in ("1", "true", "yes")
    return bool(v)


def _load(doc):
    if isinstance(doc, (str, bytes)):
        try:
            return json.loads(doc)
        except ValueError:
            raise ValidationError("err.device.bad_json")
    return doc


def _flatten(nodes, parent=None, out=None):
    out = [] if out is None else out
    for n in nodes or ():
        out.append((n, parent))
        _flatten(n.get("children"), n, out)
    return out


def _mounts(node):
    mps = node.get("mountpoints")
    if mps is None:
        mps = [node.get("mountpoint")]
    return [m for m in mps if m]


def is_system_mount(mp):
    return mp in SYSTEM_MOUNTS or mp.startswith("/boot/")


def parse_lsblk(doc):
    """Disks (type ``disk``) from ``lsblk --json -b`` output, tree or flat form."""
    data = _load(doc)
    if not isinstance(data, dict) or not isinstance(data.get("blockdevices"), list):
        raise ValidationError("err.device.bad_json")
    flat = _flatten(data["blockdevices"])
    by_name = {n.get("name"): n for n, _ in flat if n.get("name")}
    parent_of = {id(n): p for n, p in flat}

    def root_disk(n):
        for _ in range(32):
            p = parent_of.get(id(n))
            if p is None and n.get("pkname"):
                p = by_name.get(n["pkname"])
            if p is None:
                return n
            n = p
        return n

    disks, groups = [], collections.OrderedDict()
    for n, _ in flat:
        if n.get("type") == "disk":
            groups[id(n)] = (n, [])
    for n, _ in flat:
        if n.get("type") == "disk":
            continue
        r = root_disk(n)
        if id(r) in groups:
            groups[id(r)][1].append(n)
    for n, kids in groups.values():
        mps = _mounts(n) + [m for k in kids for m in _mounts(k)]
        reasons = sorted(set(m for m in mps if is_system_mount(m)))
        name = n.get("path") or ("/dev/" + (n.get("name") or ""))
        disks.append(Device(
            name, "linux", _int(n.get("size")), (n.get("model") or "").strip(),
            (n.get("vendor") or "").strip(), n.get("tran") or "", _bool(n.get("rm")),
            _bool(n.get("hotplug")), [m for m in mps if not m.startswith("[")],
            [k.get("path") or "/dev/" + k.get("name", "") for k in kids if k.get("type") == "part"],
            ["mounted:" + m for m in reasons]))
    return disks


def _letter(v):
    if isinstance(v, int):                       # PowerShell serialises [char] as a number
        return chr(v).upper() if 65 <= v <= 122 else ""
    v = (v or "").strip() if isinstance(v, str) else ""
    return v[:1].upper() if v and v[0].isalpha() else ""


def parse_windows(doc):
    """Disks from PowerShell ``Get-Disk`` / ``Get-PhysicalDisk`` JSON.

    Accepts a list, a single object (``ConvertTo-Json`` unwraps one-element lists)
    or ``{"Disks": [...], "Partitions": [{"DiskNumber", "DriveLetter"}]}``.
    """
    data = _load(doc)
    parts = []
    if isinstance(data, dict) and ("Disks" in data or "Partitions" in data):
        parts, data = data.get("Partitions") or [], data.get("Disks") or []
    if isinstance(data, dict):
        data = [data]
    if not isinstance(data, list):
        raise ValidationError("err.device.bad_json")
    if isinstance(parts, dict):
        parts = [parts]
    letters = collections.defaultdict(list)
    for p in parts:
        if isinstance(p, dict) and _letter(p.get("DriveLetter")):
            letters[_int(p.get("DiskNumber"))].append(_letter(p["DriveLetter"]))
    out = []
    for d in data:
        if not isinstance(d, dict):
            raise ValidationError("err.device.bad_json")
        num = d.get("Number", d.get("DeviceId"))
        if num is None or not str(num).isdigit():
            continue
        num = int(num)
        bus = d.get("BusType")
        bus = _BUS_NUM.get(bus, str(bus)) if isinstance(bus, int) else str(bus or "")
        mine = letters.get(num, []) + [_letter(x) for x in d.get("DriveLetters") or [] if _letter(x)]
        reasons = []
        if _bool(d.get("IsBoot")):
            reasons.append("IsBoot")
        if _bool(d.get("IsSystem")):
            reasons.append("IsSystem")
        if "C" in mine:
            reasons.append("drive C:")
        ext = bus.upper() in _EXTERNAL_BUS
        out.append(Device(
            "PhysicalDrive%d" % num, "windows", _int(d.get("Size")),
            (d.get("Model") or d.get("FriendlyName") or "").strip(),
            (d.get("Manufacturer") or "").strip(), bus, ext, False,
            [l + ":\\" for l in mine], (), reasons,
            _bool(d.get("IsReadOnly")), _bool(d.get("IsOffline"))))
    return out


def eligible_devices(devices, allow_fixed_disk=False):
    return [d for d in devices if d.eligibility(allow_fixed_disk).ok]


def find_device(devices, device_id):
    for d in devices:
        if d.id == device_id:
            return d
    return None


def list_devices(platform, runner=None):
    """Run the read-only listing command for ``platform`` ("linux"/"windows") and parse it."""
    runner = runner or subprocess.run          # looked up at call time
    argv = LSBLK_ARGV if platform == "linux" else POWERSHELL_ARGV
    try:
        p = runner(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                   universal_newlines=True, timeout=60)
    except (OSError, subprocess.SubprocessError):
        raise OperationError("err.device.list_failed")
    if p.returncode != 0:
        raise OperationError("err.device.list_failed")
    return parse_lsblk(p.stdout) if platform == "linux" else parse_windows(p.stdout)
