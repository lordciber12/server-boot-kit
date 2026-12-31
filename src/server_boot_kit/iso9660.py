"""Pure-Python ISO 9660 reader: PVD, directory records, Rock Ridge and Joliet names.

Read-only, no dependencies.  Names come from Rock Ridge ``NM`` when the image
has it, else from the Joliet tree, else plain ISO names (``;1`` stripped).
Not supported: Rock Ridge continuation areas (``CE``), extended attributes,
symlink targets (symlinks are listed and skipped on extract), UDF-only images.
Extraction refuses names that would escape the destination directory.
When the reader cannot cope, :func:`extract_iso` falls back to ``7z`` or
``bsdtar`` if one is installed.
"""
import collections
import io
import os
import shutil
import struct
import subprocess

from .errors import IsoError

SECTOR = 2048
FAT32_MAX_FILE = 4 * 1024 ** 3 - 1
_MAX_DEPTH = 64

IsoEntry = collections.namedtuple("IsoEntry", "path is_dir size extents symlink")


def fat32_oversize(entries):
    """Entries too big for FAT32 (> 4 GiB - 1 byte)."""
    return [e for e in entries if not e.is_dir and e.size > FAT32_MAX_FILE]


def check_fat32(entries):
    """Refuse (raise) if any file cannot be stored on FAT32."""
    big = fat32_oversize(entries)
    if big:
        raise IsoError("err.iso.fat32_limit", path=big[0].path, size=big[0].size)


def _rr_names(su):
    """(name or None, is_symlink, has_SP) from a Rock Ridge system-use area."""
    name, sym, sp = [], False, False
    i = 0
    while i + 4 <= len(su):
        sig, ln = su[i:i + 2], su[i + 2]
        if ln < 4 or i + ln > len(su):
            break
        body = su[i + 4:i + ln]
        if sig == b"SP":
            sp = True
        elif sig == b"NM" and body:
            if body[0] & 0x06 == 0:               # not CURRENT/PARENT markers
                name.append(body[1:])
        elif sig == b"SL":
            sym = True
        i += ln
    return (b"".join(name).decode("utf-8", "replace") if name else None), sym, sp


def _both(b, off):
    return struct.unpack_from("<I", b, off)[0]


class Iso9660(object):
    """Open an ISO image (path); use as a context manager or call :meth:`close`."""

    def __init__(self, path):
        self._fh = open(path, "rb")
        try:
            self._load()
        except IsoError:
            self.close()
            raise
        except (struct.error, IndexError, OSError):
            self.close()
            raise IsoError("err.iso.corrupt")

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def close(self):
        self._fh.close()

    def _sector(self, n, count=1):
        self._fh.seek(n * SECTOR)
        data = self._fh.read(SECTOR * count)
        if len(data) < SECTOR * count:
            raise IsoError("err.iso.corrupt")
        return data

    def _load(self):
        self.volume_label, self.joliet, self.rock_ridge = "", False, False
        pvd = svd = None
        for n in range(16, 16 + 32):
            d = self._sector(n)
            if d[1:6] != b"CD001":
                raise IsoError("err.iso.not_iso")
            if d[0] == 1 and pvd is None:
                pvd = d
            elif d[0] == 2 and d[88:91] in (b"%/@", b"%/C", b"%/E"):
                svd = d
            elif d[0] == 255:
                break
        if pvd is None:
            raise IsoError("err.iso.not_iso")
        self.volume_label = pvd[40:72].decode("ascii", "replace").strip()
        self._root = pvd[156:190]
        # Rock Ridge shows as an SP entry in the root's own ('.') record
        root_dir = self._read_dir(self._root, False)
        self.rock_ridge = root_dir[0]
        if svd is not None and not self.rock_ridge:
            self.joliet = True
            self._root = svd[156:190]

    def _read_dir(self, rec, joliet):
        """-> (has_rock_ridge, [(name, flags, lba, size, symlink)]) for a directory record."""
        lba, size = _both(rec, 2), _both(rec, 10)
        data = b"".join(self._sector(lba + i) for i in range((size + SECTOR - 1) // SECTOR))[:size]
        out, rr, pos = [], False, 0
        while pos < len(data):
            ln = data[pos]
            if ln == 0:                                # padding up to the next sector
                pos = (pos // SECTOR + 1) * SECTOR
                continue
            r = data[pos:pos + ln]
            pos += ln
            if len(r) < 34:
                raise IsoError("err.iso.corrupt")
            nlen = r[32]
            raw = r[33:33 + nlen]
            su = r[33 + nlen + (1 - nlen % 2):]
            nm, sym, sp = _rr_names(su)
            rr = rr or sp
            if raw in (b"\x00", b"\x01"):
                out.append((None, r[25], _both(r, 2), _both(r, 10), False))
                continue
            if joliet:
                name = raw.decode("utf-16-be", "replace")
            else:
                name = nm if nm is not None else raw.decode("ascii", "replace")
            if ";" in name and nm is None:
                name = name.rsplit(";", 1)[0]
            if name.endswith(".") and nm is None and len(name) > 1:
                name = name[:-1]
            out.append((name, r[25], _both(r, 2), _both(r, 10), sym))
        return rr, out

    def walk(self):
        """All entries (files, dirs, symlinks) as :class:`IsoEntry`, sorted by path."""
        res = []
        seen = set()

        def rec(dir_rec, prefix, depth):
            if depth > _MAX_DEPTH:
                raise IsoError("err.iso.corrupt")
            key = _both(dir_rec, 2)
            if key in seen:
                raise IsoError("err.iso.corrupt")      # directory loop
            seen.add(key)
            _, items = self._read_dir(dir_rec, self.joliet)
            pending = None
            for name, flags, lba, size, sym in items:
                if name is None:
                    continue
                if "/" in name or "\\" in name or "\x00" in name or name in (".", ".."):
                    raise IsoError("err.iso.bad_name", name=name)
                path = prefix + name
                if flags & 2:
                    res.append(IsoEntry(path, True, 0, (), False))
                    rec(self._dir_record(lba, size), path + "/", depth + 1)
                    continue
                ext = (lba, size)
                if pending is not None:
                    pending = (pending[0], pending[1] + (ext,), pending[2])
                else:
                    pending = (path, (ext,), sym)
                if flags & 0x80:                         # more extents follow
                    continue
                res.append(IsoEntry(pending[0], False, sum(s for _, s in pending[1]), pending[1], pending[2]))
                pending = None
            seen.discard(key)

        rec(self._root, "", 0)
        return sorted(res, key=lambda e: e.path)

    @staticmethod
    def _dir_record(lba, size):
        b = bytearray(34)
        struct.pack_into("<I", b, 2, lba)
        struct.pack_into("<I", b, 10, size)
        return bytes(b)

    def list(self):
        return [e.path + ("/" if e.is_dir else "") for e in self.walk()]

    def _copy(self, entry, out, progress=None):
        for lba, size in entry.extents:
            self._fh.seek(lba * SECTOR)
            left = size
            while left > 0:
                b = self._fh.read(min(left, 1 << 20))
                if not b:
                    raise IsoError("err.iso.corrupt")
                out.write(b)
                left -= len(b)
                if progress:
                    progress(len(b))

    def read(self, path, max_bytes=8 << 20):
        """Bytes of one (small) file by its path inside the image."""
        for e in self.walk():
            if e.path == path.strip("/") and not e.is_dir:
                if e.size > max_bytes:
                    raise IsoError("err.iso.too_big", path=path)
                buf = io.BytesIO()
                self._copy(e, buf)
                return buf.getvalue()
        raise IsoError("err.iso.no_such_file", path=path)

    def extract(self, dest, fat32=False, progress=None):
        """Extract everything under ``dest``.  Symlinks are skipped (returned in
        the list of skipped paths).  ``fat32=True`` refuses first if a file is too big."""
        entries = self.walk()
        if fat32:
            check_fat32(entries)
        root = os.path.realpath(dest)
        os.makedirs(root, exist_ok=True)
        skipped = []
        for e in entries:
            target = os.path.realpath(os.path.join(root, *e.path.split("/")))
            if target != root and not target.startswith(root + os.sep):
                raise IsoError("err.iso.bad_name", name=e.path)
            if e.is_dir:
                os.makedirs(target, exist_ok=True)
            elif e.symlink:
                skipped.append(e.path)
            else:
                os.makedirs(os.path.dirname(target), exist_ok=True)
                with open(target, "wb") as out:
                    self._copy(e, out, progress)
        return skipped


def find_tool():
    """``('7z'|'bsdtar', path)`` for the first available extractor, else None."""
    for name in ("7z", "bsdtar"):
        p = shutil.which(name)
        if p:
            return name, p
    return None


def tool_extract_argv(tool, iso, dest):
    name, path = tool
    if name == "7z":
        return [path, "x", "-y", "-o" + dest, iso]
    return [path, "-xf", iso, "-C", dest]


def extract_iso(iso, dest, fat32=False, tool=None, runner=subprocess.run, progress=None):
    """Pure-Python extract; on :class:`IsoError` (other than the FAT32 refusal or
    a path-escape) fall back to 7z/bsdtar if present.  Returns ``"python"`` or the tool name."""
    try:
        with Iso9660(iso) as img:
            img.extract(dest, fat32=fat32, progress=progress)
        return "python"
    except IsoError as exc:
        if exc.key in ("err.iso.fat32_limit", "err.iso.bad_name"):
            raise
        tool = tool or find_tool()
        if not tool:
            raise
    os.makedirs(dest, exist_ok=True)
    p = runner(tool_extract_argv(tool, iso, dest), stdout=subprocess.PIPE,
               stderr=subprocess.PIPE, timeout=3600)
    if p.returncode != 0:
        raise IsoError("err.iso.tool_failed", tool=tool[0])
    return tool[0]
