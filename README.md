# server-boot-kit

Free, open-source (MIT) Windows + Linux tool: official Ubuntu/Debian/Rocky/Alma server ISO → verified → USB with unattended install (user, SSH keys, network preconfigured). No telemetry, no accounts, no bundled ISOs.

**Status: early development (steps 1A + 1B).** Everything is unit-tested or simulated only: not verified on real USB devices, servers, ISOs, Windows, the real network or a real boot. `write` only prints a plan unless you pass `--write` (root/Administrator, typed device id); set `SERVER_BOOT_KIT_SIMULATE=1` to force simulation.

Running `python -m server_boot_kit` with no arguments opens the GUI shell (step 2A: look, widgets and step logic only; the wizard pages arrive in 2B). Widget gallery: `python -m server_boot_kit.gui.demo`.

![widget gallery](docs/screenshots/widgets.png)

Commands: `generate`, `catalog`, `download`, `verify`, `list-devices`, `write` (see `--help`).

Run the tests (Python >= 3.8, standard library only):

    python -m unittest discover -s tests -t .

Copyright (c) 2026 Anthony Atencio / ElementX Corporation. MIT License.
