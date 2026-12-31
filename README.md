<p align="center"><img src="assets/logo.png" alt="Server Boot Kit logo" width="140"></p>

<h1 align="center">Server Boot Kit</h1>

<p align="center">
  <a href="LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-blue.svg"></a>
  <img alt="Python 3.8+" src="https://img.shields.io/badge/python-3.8%2B-3776ab.svg">
  <img alt="Platform: Windows | Linux" src="https://img.shields.io/badge/platform-Windows%20%7C%20Linux-lightgrey.svg">
</p>

**English** | [Español](README.es.md)

Server Boot Kit turns an **official server ISO** into a **USB stick that installs the server by itself**: it
downloads and checks the ISO, generates the answer file (hostname, admin user, SSH public keys, network), and
writes everything to a FAT32 USB stick. It has a 7-page graphical wizard and a command line. Free, MIT licensed,
no telemetry, no accounts, no bundled ISOs, no third-party Python dependencies.

> **Status: 0.1.0, not yet tested on real hardware.** See [Verified vs NOT verified](#verified-vs-not-verified)
> before you point it at a real USB stick or server.

## Features

- Distributions: **Ubuntu Server** (cloud-init autoinstall), **Debian** (preseed), **Rocky Linux** and
  **AlmaLinux** (Kickstart).
- Downloads the current official ISO over HTTPS from an allow-list of four vendor hosts, with resume, and
  **verifies the SHA-256** (optionally also the GPG signature of the checksum file, against a fingerprint *you*
  supply).
- Generates the answer files, with validated input; accepts only a password **hash**, never a plaintext password.
- Patches the ISO's boot configs so the installer finds the answer file on the USB stick.
- Safety first: typed device id, never the system disk, simulation by default (see [Safety model](#safety-model)).
- GUI wizard (tkinter) in **English and Spanish**; CLI messages in both languages (`--lang es`).
- Pure Python standard library: includes its own ISO 9660 reader and SHA-512-crypt implementation.
- Windows and Linux hosts (the write plan uses `sgdisk`/`parted` + `mkfs.vfat` on Linux, PowerShell Storage
  cmdlets on Windows).

## How it works

1. **Choose and verify** an ISO: download the current official one, or use a local file. The checksum must match
   before you can continue.
2. **Describe the server**: hostname, admin user, SSH public keys, optional password, timezone, keyboard, DHCP or
   static network.
3. **Review** the generated answer file (password hash masked) and decide on the "fully unattended" option
   (off by default).
4. **Pick the USB stick**: only removable, non-system disks are offered; you type its exact id to confirm.
5. **Write**: the plan (wipe, GPT, FAT32, copy ISO files, copy answer file, copy patched boot configs) is
   printed. By default it is only **simulated**.
6. Boot the server from the stick; the installer reads the answer file.

Details of the USB layout, answer files and boot patching: [docs/HOW_IT_WORKS.md](docs/HOW_IT_WORKS.md).

## Screenshots and mockups

### Real screenshots

These seven images are **screenshots** of the real GUI captured under Xvfb with simulated data (fake downloader,
sample key, fake devices, simulated write). They have not had a human visual review.

| | |
|---|---|
| ![screenshot: welcome page](docs/screenshots/page-1-welcome.png) | ![screenshot: ISO page](docs/screenshots/page-2-iso.png) |
| ![screenshot: identity page](docs/screenshots/page-3-identity.png) | ![screenshot: review page](docs/screenshots/page-4-review.png) |
| ![screenshot: USB page](docs/screenshots/page-5-usb.png) | ![screenshot: write page, simulation mid-run](docs/screenshots/page-6-write.png) |

![screenshot: widget gallery](docs/screenshots/widgets.png)

### Mockups (illustrations, not screenshots)

Hand-authored SVG drawings of the seven wizard pages, mirroring the layout and colours of the GUI. They are
**mockups / illustrations, not screenshots**, and show example values only. The Done page is still a
placeholder in the code; its mockup shows the planned content. (Regenerate with `python tools/make_mockups.py`.)

| | |
|---|---|
| ![mockup / illustration, not a screenshot: page 1 welcome](docs/mockups/page-1-welcome.svg) | ![mockup / illustration, not a screenshot: page 2 ISO](docs/mockups/page-2-iso.svg) |
| ![mockup / illustration, not a screenshot: page 3 identity](docs/mockups/page-3-identity.svg) | ![mockup / illustration, not a screenshot: page 4 review](docs/mockups/page-4-review.svg) |
| ![mockup / illustration, not a screenshot: page 5 USB](docs/mockups/page-5-usb.svg) | ![mockup / illustration, not a screenshot: page 6 write](docs/mockups/page-6-write.svg) |
| ![mockup / illustration, not a screenshot: page 7 done](docs/mockups/page-7-done.svg) | |

## Install

Needs Python 3.8 or newer (Python 3.13 is what the tests were run on). The GUI needs tkinter (on Debian/Ubuntu:
`sudo apt install python3-tk`); the command line does not.

```
git clone https://github.com/lordciber12/server-boot-kit.git
cd server-boot-kit
pip install .
```

Run it (installed or straight from the source tree):

```
python -m server_boot_kit            # no arguments: opens the GUI
server-boot-kit --help               # the command line
```

Without tkinter or a display, the GUI prints a message and exits with code 2; use the command line instead.

A **real write needs root (Linux) or an elevated Administrator shell (Windows)**. The program never raises its own
privileges: start it yourself, for example `sudo python3 -m server_boot_kit ...` (use the same interpreter or
virtual environment where you installed it) or from an "Run as administrator" PowerShell. Running a GUI as root
may need extra display permissions on your desktop (not tested); the CLI works from any root shell.

## Command line

Global option before the subcommand: `--lang en|es`. Exit codes: 0 ok, 1 nothing to do, 2 invalid input (or no
GUI), 3 network/file/ISO failure, 4 verification failed, 5 refused for safety.

```
# version, GUI
server-boot-kit version
server-boot-kit gui

# list the official ISOs the tool knows (--resolve fetches the checksum files to show the current names)
server-boot-kit catalog
server-boot-kit catalog --resolve

# generate answer files: print them, or write them to a folder
server-boot-kit generate --distro ubuntu --hostname web01 --username admin \
    --ssh-key-file ~/.ssh/id_ed25519.pub --output-dir ./answer
server-boot-kit generate --distro rocky --hostname db01.example.com --username admin \
    --ssh-key "ssh-ed25519 AAAA... me@laptop" \
    --address 192.0.2.10/24 --gateway 192.0.2.1 --dns 192.0.2.53
# --password-hash takes a crypt hash ($6$...), e.g. from `openssl passwd -6`; the GUI makes the hash for you
# --fully-unattended is DANGEROUS: it erases a server disk without asking

# download the current official ISO (HTTPS, allow-listed hosts) and verify it
server-boot-kit download --distro debian --output-dir ./isos
server-boot-kit download --distro ubuntu --output-dir ./isos \
    --fingerprint <GPG-fingerprint-you-trust> --keyfile ./vendor-key.asc

# verify a file you already have
server-boot-kit verify ./ubuntu.iso --sha256 <64-hex-digits>
server-boot-kit verify ./ubuntu.iso --checksum-file ./SHA256SUMS

# list the disks the tool would offer (read-only); --all also shows refused disks and why
server-boot-kit list-devices
server-boot-kit list-devices --all

# write: prints the plan only (nothing is executed) ...
server-boot-kit write --iso ./ubuntu.iso --device /dev/sdX --distro ubuntu \
    --answer-dir ./answer --checksum-file ./SHA256SUMS
# ... until you add --write (root/Administrator, then you must type the exact device id)
sudo server-boot-kit write --iso ./ubuntu.iso --device /dev/sdX --distro ubuntu \
    --answer-dir ./answer --checksum-file ./SHA256SUMS --write
```

On Windows the device is written as `PhysicalDriveN`. `SERVER_BOOT_KIT_SIMULATE=1` forces simulation everywhere,
even with `--write`.

## How the unattended USB works

In short (full detail in [docs/HOW_IT_WORKS.md](docs/HOW_IT_WORKS.md)):

- **Extract-to-FAT32 layout**: the ISO is *extracted* (not written as a raw image) onto one FAT32 partition on a
  GPT disk (EFI System type). Files larger than 4 GiB cannot be stored on FAT32; such an ISO is refused.
- **Answer file**: copied to where the installer looks for it: `nocloud/user-data` + `nocloud/meta-data`
  (Ubuntu), `preseed.cfg` (Debian), `ks.cfg` (Rocky/AlmaLinux).
- **Boot patching**: the kernel lines of the ISO's `grub.cfg` / isolinux configs get the parameters that point
  the installer at the answer file (Ubuntu: `autoinstall ds=nocloud\;s=/cdrom/nocloud/`; Debian:
  `auto=true priority=critical file=/cdrom/preseed.cfg`; Rocky/Alma: `inst.ks=hd:LABEL=<label>:/ks.cfg`, and the
  ISO label in `inst.stage2=` is rewritten to the USB label). Debian and Rocky/Alma rescue entries are left alone, patching is
  idempotent, and when an answer file is used, ISO boot configs with no recognisable kernel line are an error.

By default the generated install **pauses and asks before it touches any disk**.

## Safety model

- **Typed device id.** Before anything is written you must type the exact device id (`/dev/sdb`,
  `PhysicalDrive1`). No default, no "yes", no "all". The GUI uses a modal dialog; the CLI a prompt.
- **Never the system disk.** A disk holding `/`, `/boot`, `/home`, `/usr`, `/var`, swap or the live medium
  (Windows: boot/system disk or drive `C:`) is never offered or accepted, whatever the flags.
- **Fixed disks are refused** unless you pass `--allow-fixed-disk` (CLI only; the GUI does not offer them).
  Treat that flag as dangerous.
- **Simulation by default.** `write` prints the plan; the GUI starts with Simulation ON. Real execution needs
  `--write` (or Simulation switched OFF in the GUI), root/Administrator, and the typed id.
  `SERVER_BOOT_KIT_SIMULATE=1` locks simulation on.
- **Checksum mandatory.** `write` refuses an ISO without a verified checksum. The only way around it is the
  loudly named `--i-know-unverified` (CLI) or an explicit opt-in checkbox in the GUI.
  A checksum proves the file matches the checksum file you used; it proves authenticity only if the checksum
  file is genuine (use the optional GPG fingerprint check for that).
- **No telemetry.** The only network traffic is the ISO/checksum download you ask for, over HTTPS to
  `releases.ubuntu.com`, `cdimage.debian.org`, `download.rockylinux.org` and `repo.almalinux.org`. No accounts.
- **What is on the USB stick.** The answer file contains your **SSH PUBLIC keys** and, if you set one, a
  **password HASH** (not the password). Private keys are rejected. Anyone who gets the stick can read the hash
  and try to crack it: keep the stick safe and prefer key-only login.
- **The unattended install ERASES the server's disk** if you tick "Fully unattended install" (`--fully-unattended`):
  it partitions and erases a disk on the target server **without asking**. Keep the default (**the installer asks**)
  unless the target machine holds nothing you need. Disk choice in that mode is best-effort.
- **Writing the stick erases the stick.** Everything on the chosen USB device is destroyed.

Security reports: [SECURITY.md](SECURITY.md).

## Verified vs NOT verified

**Verified** (in the development environment: Python 3.13, Tk 8.6, Linux):

- Unit tests, run in **simulation** (fake `lsblk`/PowerShell JSON, fake command runners, ISO images built in test
  code, a local test HTTP server, fixture checksum files).
- A GUI smoke run of the wizard under **xvfb** (`xvfb-run`), including the screenshots above.

**NOT verified**:

- Writing a **real USB** stick.
- Installing a **real server** from the stick, or any real boot.
- A **real Windows** host.
- **Real ISOs** (the ISO reader is tested against ISO images the tests build themselves).
- **Real network downloads** (the catalog URLs and file names have not been checked against the live sites).
- **Python 3.8** (the declared minimum; the code is written for it but it has not been run on it).
- A **human visual review** of the GUI, screenshots and mockups.
- **CI**: no workflow is active in the repository (see [CI note](#ci-note)).

## Prior art / why this exists

Checked on 30 Dec 2026 by the maintainer (not re-verified since; corrections welcome):

- **Rufus**, **balenaEtcher** and **Ventoy** write or boot images; they do not generate unattended-install
  answer files for Linux servers.
- **Ventoy**'s `auto_install` plugin can feed a kickstart/preseed/cloud-init file to an ISO, but you must write
  that file by hand and there is no wizard. **If you want one stick with many ISOs, Ventoy is the better
  tool**; Server Boot Kit does one ISO per stick.
- **ubuntu-autoinstall-iso-generator**, **pxeless** and the **covertsh** generator are Ubuntu-only bash scripts,
  without USB-safety checks or a GUI.
- **rtulke/isobuilder** is a CLI ISO builder.
- **fjacquet/linux-generators** is a browser form that generates Kickstart files.

What Server Boot Kit adds: one wizard that covers verify, answer file, boot patching and a safe USB write for
four server distributions, on Windows and Linux hosts.

## Roadmap

Not implemented yet; ideas in no particular order:

- Fedora Server
- openSUSE (AutoYaST)
- Proxmox
- TrueNAS
- Windows Server
- A real Done page (placeholder today) and verification on real hardware

## Contributing

Issues and pull requests are welcome: see [CONTRIBUTING.md](CONTRIBUTING.md). Run the tests with
`python -m unittest discover -s tests -t .` (and under `xvfb-run -a` for the GUI tests). Release notes:
[CHANGELOG.md](CHANGELOG.md).

## Support the project

Server Boot Kit is free and MIT licensed. If it saves you time you can support it; these links are **not set up
yet**, the owner still has to fill them in:

- GitHub Sponsors: **TODO** (link to be added by the owner)
- Ko-fi: **TODO** (link to be added by the owner)
- PayPal: **TODO** (link to be added by the owner)

A template for GitHub's "Sponsor" button is in [ci/FUNDING.yml.example](ci/FUNDING.yml.example). `.github/` is
protected in this workflow, so the owner must copy it to `.github/FUNDING.yml` and fill in the real accounts.

## CI note

A test workflow template is in [ci/github-workflows/tests.yml](ci/github-workflows/tests.yml). It is **not
active**: the owner must copy it to `.github/workflows/tests.yml`. Until then, no CI runs.

## Packaging

`pip install .` builds from `pyproject.toml`. `python tools/build_release.py` creates a release zip and a
`SHA256SUMS` file in `dist/`. An optional, untested PyInstaller recipe is in [docs/PACKAGING.md](docs/PACKAGING.md).

## License

MIT, copyright (c) 2026 Anthony Atencio / ElementX Corporation. See [LICENSE](LICENSE).
