# Changelog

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
