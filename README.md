# server-boot-kit

Free, open-source (MIT) Windows + Linux tool: official Ubuntu/Debian/Rocky/Alma server ISO → verified → USB with unattended install (user, SSH keys, network preconfigured). No telemetry, no accounts, no bundled ISOs.

**Status: early development (steps 1A, 1B, 2B).** Everything is unit-tested or simulated only: not verified on real USB devices, servers, ISOs, Windows, the real network or a real boot. `write` only prints a plan unless you pass `--write` (root/Administrator, typed device id); set `SERVER_BOOT_KIT_SIMULATE=1` to force simulation.

Running `python -m server_boot_kit` with no arguments opens the GUI (`server-boot-kit gui` does the same; without tkinter or a display it prints a message and exits with code 2). Steps 2B-1a to 2B-2a: app window and the Welcome, ISO, Identity, Review and USB pages; the Write and Done pages are placeholders. Widget gallery: `python -m server_boot_kit.gui.demo`.

![widget gallery](docs/screenshots/widgets.png)

![welcome page](docs/screenshots/page-1-welcome.png)

![ISO page](docs/screenshots/page-2-iso.png)

![identity page](docs/screenshots/page-3-identity.png)

![review page](docs/screenshots/page-4-review.png)

![USB page](docs/screenshots/page-5-usb.png)

The ISO, identity, review and USB screenshots use simulated data (fake downloader, sample key, fake devices).

Commands: `generate`, `catalog`, `download`, `verify`, `list-devices`, `write` (see `--help`).

Run the tests (Python >= 3.8, standard library only):

    python -m unittest discover -s tests -t .

Copyright (c) 2026 Anthony Atencio / ElementX Corporation. MIT License.
