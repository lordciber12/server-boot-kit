# How it works

This page describes what the code in `src/server_boot_kit/` does. Nothing below has been run against a real USB
stick, server, ISO or Windows host (see "Verified vs NOT verified" in the [README](../README.md)).

## Pipeline

```
catalog -> download -> verify -> iso9660 (read) -> answerfiles (generate) -> bootpatch -> plan -> runner
```

| Module | Job |
|---|---|
| `catalog.py` | the four known ISOs, their official checksum URLs, and the host allow-list. The current ISO name is read from the vendor's checksum file; a pinned fallback name may be stale |
| `download.py` | HTTPS-only, allow-listed (also for every redirect), resumable download (`.part` + `Range`) |
| `verify.py` | SHA-256 check; optional GPG check of the checksum file against a fingerprint you supply |
| `iso9660.py` | pure-Python ISO 9660 reader (Rock Ridge and Joliet names); extraction; refuses files over 4 GiB for FAT32; falls back to `7z`/`bsdtar` if the reader cannot cope |
| `answerfiles.py` + `validate.py` + `passwd.py` | validated input -> Ubuntu / Debian / Rocky-Alma answer files; SHA-512 crypt for passwords |
| `bootpatch.py` | idempotent patching of the ISO's boot configs |
| `devices.py` | `lsblk` / PowerShell parsers and the safety detector |
| `plan.py` | builds the ordered command plan (executes nothing) |
| `runner.py` | simulates the plan (default) or executes it (root/admin + not forced to simulate) |
| `confirm.py` | the typed device-id confirmation (CLI) |
| `gui/` | the tkinter wizard; same logic modules, plus a worker thread for the write |

## The USB layout ("extract to FAT32")

The ISO is **not** written to the stick as a raw image. Instead:

1. The stick is wiped (`wipefs`) and given a new **GPT** with **one partition** of type *EFI System* (`sgdisk`, or
   `parted` with `--partition-tool parted`).
2. The partition is formatted **FAT32** with your label (1-11 characters of `A-Z 0-9 _ -`, default `SERVERBOOT`).
3. The **contents of the ISO** are extracted to a staging folder and copied to the root of the stick.
4. The **answer files** are copied on top.
5. The **patched boot configs** are copied on top, replacing the originals.
6. `sync`, unmount.

Staging folder layout used by the plan: `iso/` (extracted ISO), `answer/` (generated files), `patched/` (patched
boot configs). On Windows the same steps use PowerShell (`Clear-Disk`, `Initialize-Disk`, `New-Partition`,
`Format-Volume`, `Copy-Item`); disks larger than 32 GiB get a 30 GB partition because Windows will not format
larger FAT32 volumes.

Consequences worth knowing: the layout targets **UEFI** boot (GPT + EFI System partition); a FAT32 volume cannot
hold a file over 4 GiB, so such an ISO is refused with a clear message; the ISO is extracted, so the installer
runs from the USB files.

## Answer files

| Distro | Files on the stick | Installer mechanism |
|---|---|---|
| Ubuntu Server | `nocloud/user-data`, `nocloud/meta-data` | autoinstall (cloud-init NoCloud) |
| Debian | `preseed.cfg` | preseed |
| Rocky / AlmaLinux | `ks.cfg` | Kickstart |

They contain: hostname, admin user, **SSH public keys**, optional **password hash** (never the password), timezone,
locale, keyboard, network (DHCP or static) and whether SSH password login is allowed (off by default). All values
are validated before they are embedded.

**Disk handling.** By default the install **pauses and asks** before touching any disk (Ubuntu:
`interactive-sections: [storage]`; Debian: no partitioning answers; Kickstart: no storage commands). With the
"fully unattended" option the files partition and **erase a disk without any confirmation** (Ubuntu: Subiquity's
default layout, largest disk; Debian/Kickstart: first non-removable disk; best effort, unverified on real hardware).

## Boot patching

For each boot config in the ISO (`grub.cfg`, `txt.cfg`, `adtxt.cfg`, `gtk.cfg`, `adgtk.cfg`, `isolinux.cfg`,
`syslinux.cfg`) the kernel lines (`linux`, `linuxefi`, `linux16`, `append`) are edited:

| Distro | Parameters added |
|---|---|
| Ubuntu | `autoinstall ds=nocloud\;s=/cdrom/nocloud/` |
| Debian | `auto=true priority=critical file=/cdrom/preseed.cfg` (rescue entries skipped) |
| Rocky / Alma | `inst.ks=hd:LABEL=<usb label>:/ks.cfg`; `inst.stage2=`/`inst.repo=` `hd:LABEL=` rewritten to the USB label (rescue entries skipped) |

Parameters are inserted before a `---` separator when there is one. Running the patcher twice changes nothing. If
an answer file is used and no boot config contains a recognisable kernel line, the write is refused.

## Safety checks in the write path

1. Checksum: an ISO needs a verified SHA-256, unless you pass `--i-know-unverified` / tick the GUI opt-in.
2. Device: found in the parsed device list; `Device.eligibility()` rejects system disks (always), fixed disks
   (unless `--allow-fixed-disk`, CLI only), empty readers and read-only/offline disks.
3. `plan.build_plan()` checks eligibility again (defence in depth) and validates the device id format.
4. Without `--write` the plan is printed and nothing else happens. With it, root/Administrator is required, and the
   exact device id must be typed.
5. `SERVER_BOOT_KIT_SIMULATE=1` forces simulation at the runner level, whatever the caller asked.
6. Real execution stops at the first failing step. After a cancelled or failed real write the stick may be
   half-written.

## Network

Only `releases.ubuntu.com`, `cdimage.debian.org`, `download.rockylinux.org` and `repo.almalinux.org`, over HTTPS
on the default port, no credentials in URLs. A redirect to any other host is refused. The request carries a
`User-Agent` of `server-boot-kit/<version>`; nothing else is sent. No telemetry.

## Booting the finished stick

Open the server's boot menu right after power-on (usually F12, F11, F10 or Esc), pick the stick (preferably the
entry starting with *UEFI*). The installer starts and reads the answer file. Unless you chose fully unattended, it
asks before erasing a disk.
