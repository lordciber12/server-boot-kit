# Contributing

Thanks for helping. Issues and pull requests are welcome.

## Ground rules

- **Standard library only.** The package has no runtime dependencies; please keep it that way.
- **Python 3.8 compatible syntax** (for example no `match` statements and no `X | Y` type unions). The declared
  minimum is 3.8, but it has not been run on 3.8 yet: reports are welcome.
- **Safety first.** Changes in `devices.py`, `plan.py`, `runner.py`, `confirm.py` or the write path need tests that
  show unsafe input is refused. Never add a code path that executes in simulation, never weaken the typed
  device-id confirmation, never add telemetry.
- **Text goes through `i18n`** (English and Spanish, with parity tests). New user-visible strings need both.
- **Be honest in docs**: say what is verified and what is not. Do not claim hardware tests you did not run.

## Setup and tests

```
git clone https://github.com/lordciber12/server-boot-kit.git
cd server-boot-kit
python -m unittest discover -s tests -t .            # GUI tests are skipped without tkinter/display
xvfb-run -a python -m unittest discover -s tests -t .  # Linux: runs the GUI tests too (needs python3-tk, xvfb)
```

Tests never touch real devices: they use fake `lsblk`/PowerShell JSON, fake runners and ISO images built in test
code (`tests/isobuilder.py`).

## Tools

- `python tools/make_mockups.py` regenerates `docs/mockups/*.svg` (illustrations, not screenshots).
- `python tools/screenshot_*.py` regenerate the real screenshots under Xvfb with simulated data.
- `python tools/build_release.py` builds the release zip and `SHA256SUMS` into `dist/` (git-ignored).

## Pull requests

Keep them focused, add or update tests, update `CHANGELOG.md`, and describe in the PR what you ran and what you
could not run. CI is not active in the repository yet (a template is in `ci/github-workflows/tests.yml` for the
owner to enable).

By contributing you agree that your contribution is licensed under the MIT License of this project.
