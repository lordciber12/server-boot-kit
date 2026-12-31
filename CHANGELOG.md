# Changelog

## [Unreleased] - step 2B-2b: Write page

### Added
- `gui/pages/write.py` (step 6): animated progress bar, a step checklist ticking from the plan steps, a log pane,
  **Cancel**, a clear error state and the final success screen. The page starts only when the user presses the
  button.
  - **Simulation by default**: the plan from `plan.build_plan` goes through `runner.run_plan(execute=False)`, which
    records the commands and executes nothing. `SERVER_BOOT_KIT_SIMULATE=1` locks simulation ON.
  - **Real write only** if the simulation switch is OFF, the env lock is not set, the typed device id from the USB
    page is still in the wizard state, and the process already has root/Administrator rights. Missing rights are
    shown as a dedicated error (what to do: start the program yourself with sudo / an elevated PowerShell); the
    program never elevates itself and nothing is staged or run in that case.
  - **Success screen** with the "how to boot from the USB" steps. After a simulation it says in a banner that it
    was ONLY A SIMULATION and that the USB stick was NOT written and will not boot.
  - Cancel stops before the next step starts (a running command is never killed). After a real write was
    cancelled or failed the stick may be half-written; the page says so and offers "Try again".
  - Going Back after a finished/failed write discards the result, so it cannot satisfy a later visit.
- Non-tk logic in `gui/write_logic.py` (`WriteController`): the worker thread only posts events to a queue; the UI
  thread applies them to the wizard's `WriteProgress` (`drain()`), so the model has a single writer. Includes the
  progress model (`display_fraction`: the step in flight counts half), cancel, error mapping (`map_error`:
  privileges / safety / step / invalid / operation / io / unexpected) and ISO inspection and staging that reuse
  `iso9660` and `bootpatch`. In simulation no extraction happens and no staging folder is created.
- English and Spanish strings in `i18n_write.py`; parity/usage test `test_i18n_write`.
- Tests: `test_write_logic` (headless; includes a test that traps `subprocess`, `os.system` etc. and asserts no
  process is started in simulation, and real-mode tests with a fake runner), `test_gui_pages_6` (walks all 7 pages
  end to end in simulation with fake devices and a fake ISO; skips without a display).
- `tools/screenshot_write.py` and `docs/screenshots/page-6-write.png` (real capture under Xvfb, simulated data,
  mid-run).

### Changed
- `PlaceholderPage` now only backs the Done page (`test_gui_app` updated).

### Not verified
Real USB devices, Windows, real ISOs/network, human visual review of the screenshot, Python 3.8 (run on Python
3.13, Tk 8.6, Xvfb). The real-write path is covered only with a fake runner. The Done page (7) is still a
placeholder.

## [Unreleased] - step 2B-2a: Review page + USB page

### Added
- `gui/pages/review.py` (step 4): four summary cards (distribution, ISO verification state, host/user/access,
  network) and the generated answer file in a **read-only** Text widget with syntax highlighting (YAML, preseed,
  kickstart). The password hash is masked (`$6$********`) and SSH keys are shortened; the real values never reach
  the widget. The **"Fully unattended install"** checkbox is OFF by default (the installer asks before erasing a
  disk); turning it on shows a red warning and an extra acknowledgement that Next requires.
- `gui/pages/usb.py` (step 5): one card per device (id, size, model, bus) from `devices.py`; only safe removable
  devices are offered (system, fixed, empty, read-only disks never are), nothing is preselected, a Refresh button,
  a drawn empty state, a visible simulation switch. Selecting a card and pressing **Next** opens the `DarkModal`,
  which needs the exact device id (no "yes", no "yes to all"); the confirmation is stored in the wizard state only
  after it matched.
- Non-tk logic: `gui/review_logic.py` (`mask_secrets`, `highlight`, `summary_cards`, `ReviewController`) and
  `gui/usb_logic.py` (`UsbController`: filtering, selection gate, typed confirmation).
- Page hooks `next_enabled()`, `before_next()` and `on_refresh()` (defaults keep the old behaviour).
- English and Spanish strings in `i18n_review_usb.py`; parity test `test_i18n_review_usb`.
- Tests: `test_review_logic`, `test_usb_logic` (headless), `test_gui_pages_45` (visits pages 1-5 with fake devices
  and ISO state; skips without a display). `tools/screenshot_review_usb.py` and
  `docs/screenshots/page-4-review.png`, `page-5-usb.png` (real captures under Xvfb, simulated data).

### Not verified
Real USB devices, Windows, real ISOs/network, human visual review of the screenshots, Python 3.8 (run on Python
3.13, Tk 8.6, Xvfb). Page 6 (Write) and 7 (Done) are still placeholders; nothing is written to any device.

## [Unreleased] - step 2B-1b: ISO page + Identity page

### Added
- `gui/pages/iso.py` (step 2): choose **Download** (worker thread + `queue.Queue`, animated progress bar, speed and
  ETA, Cancel; resumes a partial download next time) or **Pick a local ISO file** (optionally checked against a pasted
  SHA-256 or checksum-file text). Verification chips: checksum verified (green), signature NOT verified (amber),
  failed (red). Next stays disabled until the ISO is verified, or until the user ticks the explicit "continue
  unverified" checkbox, which also shows a red banner. The downloader and the local verifier are injectable.
- `gui/pages/identity.py` (step 3): hostname, admin user, SSH public keys (paste, live per-line validation; private
  keys are rejected with a clear message), optional password (kept only as a `$6$` sha512-crypt hash made by
  `passwd.py`, never as plain text in the state), DHCP / static network (IP/CIDR, gateway, DNS), timezone, keyboard.
  Next is disabled until every field is valid.
- Non-tk logic in `gui/iso_logic.py` (`IsoController`, `BackgroundJob`, `SpeedTracker`, `real_downloader`) and
  `gui/identity_logic.py` (`IdentityForm`, `check_keys`); the tk pages are thin.
- `WizardState`: `iso_check`, `iso_unverified_ok`, `timezone`, `keyboard`; the ISO gate accepts the explicit opt-in
  and the identity gate validates timezone and keyboard.
- English and Spanish strings in `i18n_pages.py` (parity-tested). `tools/screenshot_pages.py` and
  `docs/screenshots/page-2-iso.png`, `page-3-identity.png` (real captures under Xvfb, simulated data).
- Tests: `test_iso_logic`, `test_identity_logic`, `test_wizard_2b1b`, `test_i18n_pages` (headless) and
  `test_gui_pages` (visits pages 1-3 under a display; skips cleanly without one).

### Not verified
Real USB, Windows, real ISOs/network (the downloader is only tested with mocked HTTP helpers), the GPG signature
path against real keys, human visual review of the screenshots, Python 3.8 (run on Python 3.13, Tk 8.6, Xvfb).
Pages 4-7 are still placeholders.

## [Unreleased] - step 2B-1a: app window + Welcome page

### Added
- `gui/app.py` main window: dark, minimum 900x600, `StepSidebar` on the left, page container on the right,
  Back/Next `RoundedButton`s at the bottom, EN/ES switch, simulation switch (ON by default, locked ON when
  `SERVER_BOOT_KIT_SIMULATE=1`), Enter = Next, Esc = Back (both respect the validation gates). Switching language
  rebuilds the window and keeps every choice (the `WizardController` state is the single source of truth).
- `gui/pages`: `Page` base class (`on_enter`, `on_leave`, `can_advance`) and a minimal placeholder page for each of
  the six steps after Welcome. `gui/transition.py`: page container with a short eased slide transition.
- `gui/pages/welcome.py`: four distro cards (Ubuntu Server, Debian, Rocky, AlmaLinux) with simple original marks
  drawn on a Canvas (`gui/distro_icons.py`, brand colours), hover glow, selection stored in `WizardState.distro`.
  Next is disabled until a distro is chosen (new `validate_welcome` gate in `wizard.py`).
- `gui/switch.py`: `Switch` (lockable) and `Segmented` controls.
- `server-boot-kit gui` sub-command. English and Spanish strings for all of the above (parity-tested).
- Tests: `tests/test_launch.py` (monkeypatched launch paths, headless), `tests/test_gui_app.py` (builds the app
  and visits Welcome; skips cleanly without tkinter/display). `tools/screenshot_welcome.py` and
  `docs/screenshots/page-1-welcome.png` (real capture under Xvfb, simulation mode).

### Changed
- `python -m server_boot_kit` with no arguments (and `server-boot-kit gui`) without tkinter or a display now prints a
  friendly message on stderr and exits with code 2 (was 1). With a display it opens the app.
- The old step-2A `Shell` window (header + progress bar) is replaced by the new app window.

### Not verified
Real USB, Windows, real ISOs/network, human visual review of the screenshot, Python 3.8 (run on Python 3.13 with
Tk 8.6 under Xvfb, no window manager). Pages 2-7 are placeholders.

## [Unreleased] - step 2A: GUI foundation (no wizard pages yet)

### Added
- `assets/logo.svg` and `assets/logo.png` (USB stick + boot arrow + server rack, teal #19d3c5 to violet #7c5cff on
  dark #0e1117). The PNG is rendered by the project's own pure-Python anti-aliased rasteriser + PNG encoder
  (`gui/raster.py`, driven by `tools/make_logo.py`); no Pillow. `gui/icon.py` renders the window icon at runtime.
- `gui` package: `theme` (palette, font choice, dark ttk style), `icons` (10 vector icons drawn on a Canvas),
  `anim` (easing functions, colour blending, smoothing, tween; pure), `widgets` (RoundedButton with hover/press
  animation, Card with hover glow, AnimatedProgressBar with eased fill, StatusChip, StepSidebar with
  done/active/todo states, DarkModal with typed confirmation, Toast), `wizard` (pure state machine, see below),
  `app` (shell window), `demo` (`python -m server_boot_kit.gui.demo`, widget gallery).
- `wizard`: `WizardController` / `WizardState` / `WriteProgress` for the steps welcome, iso, identity, review, usb,
  write, done. Next is gated by validation (`validate.py`, `answerfiles.NetworkConfig`): verified ISO, hostname,
  user, SSH public keys or password hash, static network, acknowledgement for fully unattended installs, exact
  typed device id, finished write. Changing the ISO/distro clears the "verified" flag; changing the device clears
  the typed confirmation. Simulation defaults to ON and `SERVER_BOOT_KIT_SIMULATE=1` locks it ON. No tkinter import.
- `python -m server_boot_kit` with no arguments opens the GUI shell; without tkinter or a display it prints a clear
  message (exit code 1) and the CLI keeps working.
- English and Spanish `gui.*` strings (parity-tested).
- Tests: easing/blend, wizard gating, simulation lock, i18n parity, PNG validity (signature, CRCs, pixels), icon
  drawing, headless import, and a GUI smoke test that skips cleanly without a display.
- `tools/screenshot_demo.py` and `docs/screenshots/widgets.png` (real capture of the gallery under Xvfb).

### Not verified
Only run on Linux under Xvfb with Tk 8.6, with no window manager, no Windows, no HiDPI/scaling, no real
GPU. The step pages and the wiring to the real engine do not exist yet (step 2B).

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
