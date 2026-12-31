# Packaging

## pip (supported)

```
pip install .                      # installs the package and the `server-boot-kit` command
python -m pip wheel . --no-deps    # builds a wheel instead (written to the current folder)
```

No runtime dependencies. Build needs `setuptools>=61` (pulled in automatically by pip's build isolation, which
needs network access, or install it yourself and pass `--no-build-isolation`).

## Release zip and checksums

```
python tools/build_release.py      # -> dist/server-boot-kit-<version>.zip and dist/SHA256SUMS
cd dist && sha256sum -c SHA256SUMS
```

`dist/` is git-ignored. If you also build a wheel into `dist/` (`python -m pip wheel . --no-deps -w dist`) before
running the script, the wheel is listed in `SHA256SUMS` too. Nothing is uploaded.

## PyInstaller (OPTIONAL, untested)

A single-file executable is not required and PyInstaller is **not** a dependency of this project. The recipe below
is a starting point only: it has **not been run** by the maintainers, on any OS. `*.spec` files are git-ignored,
so keep your own copy outside version control.

`launcher.py` (PyInstaller needs a plain script; `__main__.py` uses a relative import):

```python
from server_boot_kit.__main__ import run
raise SystemExit(run())
```

`server-boot-kit.spec`:

```python
# python -m PyInstaller server-boot-kit.spec
a = Analysis(["launcher.py"], pathex=["src"], hiddenimports=["tkinter"])
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, a.binaries, a.datas, name="server-boot-kit", console=True)
```

Notes: keep `console=True` so the CLI keeps working; a frozen build must still be started as root/Administrator for
a real write; `lsblk`, `sgdisk`/`parted`, `mkfs.vfat` (Linux) or PowerShell (Windows) are used from the host and
are not bundled.
