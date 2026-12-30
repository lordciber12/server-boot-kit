# Changelog

## [Unreleased] - step 1B: catalog, download, verify, ISO reader, devices, plan, write

### Added
- `catalog`: data-driven list of official Ubuntu Server LTS, Debian stable netinst, Rocky and AlmaLinux ISOs;
  `ALLOWED_HOSTS` allow-list (no mirrors); resolver that finds the current ISO name in the vendor's checksum
  file; pinned fallback names clearly marked "may be stale" (usable only if the checksum file lists them).
- `download`: HTTPS only, allow-list enforced on every redirect, resumable (`Range`), progress callback.
- `verify`: GNU and BSD-style `SHA256` checksum files, SHA-256 of files, tri-state result (checksum verified /
  signature verified / signature NOT verified). GPG is used only when a `gpg` binary exists AND the user
  supplies the expected fingerprint; no fingerprints are built in.
- `iso9660`: pure-Python reader (PVD, directory records, Rock Ridge and Joliet names, list/read/extract),
  fallback to `7z`/`bsdtar`, refusal of files over the FAT32 limit (4 GiB - 1).
- `devices`: device model; parsers for `lsblk --json -b` and PowerShell `Get-Disk` JSON; safety detector that
  never offers the system/boot disk (also through LUKS/LVM) and offers fixed disks only with `allow_fixed_disk`.
- `plan`: command plans (Linux: sgdisk or parted, mkfs.vfat, mount, cp, sync, umount; Windows: PowerShell
  Storage cmdlets).
- `runner`: executes plans; SIMULATION by default (`SERVER_BOOT_KIT_SIMULATE=1` forces it); detects missing
  root/Administrator and explains, never elevates.
- `confirm`: the exact device id (`/dev/sdb`, `PhysicalDriveN`) must be typed; no default, no yes-to-all.
- CLI: `catalog`, `download`, `verify`, `list-devices`, `write` (prints the plan; executes only with `--write`
  plus typed confirmation; `--allow-fixed-disk`; `--i-know-unverified` is the only way to skip the checksum).
  Exit codes: 0 ok, 1 no command, 2 invalid input, 3 network/file/ISO failure, 4 verification failed, 5 refused
  for safety.
- English and Spanish strings for all of the above (parity-tested).

### Not verified
Unit-tested and simulated only (fixture checksum files, a local `http.server`, ISO images built in test code,
fake `lsblk`/PowerShell JSON, fake command runners). NOT verified: real USB devices, servers, ISOs, Windows,
real network access (catalog URLs are unchecked against the live sites; official hosts that redirect to
mirrors outside the allow-list will be refused), GPG, or real boot.

## [Unreleased] - 0.1.0 (step 1A: pure logic)

### Added
- `server-boot-kit` CLI with `version` and `generate` subcommands.
- `validate`: hostname (RFC 1123), username, SSH public keys (private keys are
  rejected with a clear message), IPv4/IPv6/CIDR, DNS lists, timezone, keyboard, locale.
- `passwd`: pure-Python SHA-512 crypt (`$6$`, `rounds=N`), checked against `openssl passwd -6`.
- `answerfiles`: Ubuntu autoinstall, Debian preseed and Rocky/AlmaLinux kickstart
  generators. Installs pause before erasing disks unless `fully_unattended=True`.
- `bootpatch`: idempotent grub/isolinux patchers for an extract-to-FAT32 USB layout.
- `i18n`: English/Spanish string table.
- Unit tests (standard library `unittest`) and a CI workflow template in `ci/github-workflows/`.

### Not yet verified
Everything is unit-tested only. No real USB, server, ISO, Windows host or boot was tested.
