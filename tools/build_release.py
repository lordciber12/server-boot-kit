"""Build a release zip (source + assets) and a SHA256SUMS file in ``dist/``.

Standard library only; run from anywhere:

    python tools/build_release.py [--out-dir DIR]

* ``dist/server-boot-kit-<version>.zip``: the source tree (package, tests, docs, assets, tools, CI templates and
  top-level files) under a ``server-boot-kit-<version>/`` folder. Caches, ``dist/``, ``build/``, ``.git`` and
  ``*.egg-info`` are left out. Entries are sorted and carry a fixed timestamp, so the same tree gives the same zip.
* ``dist/SHA256SUMS``: ``<sha256>  <name>`` (GNU format, check with ``sha256sum -c SHA256SUMS``) for every file in the
  output folder except SHA256SUMS itself, so a wheel built into ``dist/`` is covered too.

Nothing is uploaded or published.
"""
import argparse
import hashlib
import os
import re
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INCLUDE = ("src", "tests", "docs", "assets", "ci", "tools", "README.md", "README.es.md", "LICENSE", "CHANGELOG.md",
           "SECURITY.md", "CONTRIBUTING.md", "pyproject.toml", ".gitignore", ".gitattributes")
SKIP_DIRS = {"__pycache__", "dist", "build", ".git", ".pytest_cache", ".tox", ".venv", "venv"}
SKIP_SUFFIXES = (".pyc", ".pyo")
ZIP_TIME = (2026, 1, 1, 0, 0, 0)
NAME = "server-boot-kit"


def read_version(root=ROOT):
    with open(os.path.join(root, "src", "server_boot_kit", "__init__.py"), encoding="utf-8") as fh:
        m = re.search(r"^__version__\s*=\s*[\"']([^\"']+)[\"']", fh.read(), re.M)
    if not m:
        raise SystemExit("cannot find __version__")
    return m.group(1)


def source_files(root=ROOT):
    """Sorted relative paths (with '/') of the files that go into the release zip."""
    found = []
    for entry in INCLUDE:
        full = os.path.join(root, entry)
        if os.path.isfile(full):
            found.append(entry)
        elif os.path.isdir(full):
            for dirpath, dirnames, filenames in os.walk(full):
                dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS and not d.endswith(".egg-info"))
                for fn in sorted(filenames):
                    if not fn.endswith(SKIP_SUFFIXES):
                        found.append(os.path.relpath(os.path.join(dirpath, fn), root).replace(os.sep, "/"))
    return sorted(found)


def build_zip(out_dir, root=ROOT):
    version = read_version(root)
    prefix = "%s-%s" % (NAME, version)
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, prefix + ".zip")
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        for rel in source_files(root):
            with open(os.path.join(root, *rel.split("/")), "rb") as fh:
                data = fh.read()
            info = zipfile.ZipInfo(prefix + "/" + rel, ZIP_TIME)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            zf.writestr(info, data)
    return path


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def write_sums(out_dir):
    path = os.path.join(out_dir, "SHA256SUMS")
    names = sorted(n for n in os.listdir(out_dir)
                   if n != "SHA256SUMS" and os.path.isfile(os.path.join(out_dir, n)))
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        for n in names:
            fh.write("%s  %s\n" % (sha256_file(os.path.join(out_dir, n)), n))
    return path


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out-dir", default=os.path.join(ROOT, "dist"), help="default: dist/ in the repository")
    a = ap.parse_args(argv)
    zip_path = build_zip(a.out_dir)
    sums = write_sums(a.out_dir)
    print("wrote " + zip_path)
    print("wrote " + sums)
    with open(sums, encoding="utf-8") as fh:
        sys.stdout.write(fh.read())
    return 0


if __name__ == "__main__":
    sys.exit(main())
