"""Build tiny ISO 9660 images in memory for tests (no external tools)."""
import struct

SECTOR = 2048


def both32(n):
    return struct.pack("<I", n) + struct.pack(">I", n)


def both16(n):
    return struct.pack("<H", n) + struct.pack(">H", n)


def nm(name, split=None):
    b = name.encode()
    parts = [b] if split is None else [b[:split], b[split:]]
    out = b""
    for i, p in enumerate(parts):
        out += b"NM" + bytes([5 + len(p), 1, 1 if i < len(parts) - 1 else 0]) + p
    return out


def sl(target):
    comp = bytes([0, len(target)]) + target.encode()
    return b"SL" + bytes([5 + len(comp), 1, 0]) + comp


def record(lba, size, flags, name, su=b""):
    n = len(name)
    pad = b"\x00" if n % 2 == 0 else b""
    su = su + (b"\x00" if (33 + n + len(pad) + len(su)) % 2 else b"")
    ln = 33 + n + len(pad) + len(su)
    return (bytes([ln, 0]) + both32(lba) + both32(size) + b"\x00" * 7 + bytes([flags, 0, 0])
            + both16(1) + bytes([n]) + name + pad + su)


def iso_name(name, is_dir):
    n = name.upper().replace("-", "_")[:8 if is_dir else 12]
    return (n if is_dir else n + ";1").encode()


def build_iso(files, rock_ridge=False, joliet=False, symlinks=None, label="TESTISO",
              nm_split=None, big_sizes=None):
    """``files``: ``{"dir/name.ext": bytes}``.  ``big_sizes``: ``{path: fake_size}``
    advertises a larger size (sparse/never read) to test the 4 GiB rule."""
    symlinks = symlinks or {}
    big_sizes = big_sizes or {}
    tree = {}
    for path, data in list(files.items()) + [(p, None) for p in symlinks]:
        node = tree
        parts = path.split("/")
        for d in parts[:-1]:
            node = node.setdefault(d, {})
        node[parts[-1]] = data if path not in symlinks else ("link", symlinks[path])
    # layout: 16 PVD, 17 SVD (joliet), next terminator, then dirs, then data
    nvd = 3 if joliet else 2
    next_sector = [16 + nvd]
    dirs = []      # (tree node, kind) in allocation order

    def alloc(node):
        lba = next_sector[0]
        next_sector[0] += 1
        return lba

    def collect(node, kind):
        info = {"lba": alloc(node), "node": node, "sub": {}}
        for name, v in sorted(node.items()):
            if isinstance(v, dict):
                info["sub"][name] = collect(v, kind)
        return info

    pri = collect(tree, "p")
    jol = collect(tree, "j") if joliet else None
    data_at = {}

    def place(node, prefix=""):
        for name, v in sorted(node.items()):
            if isinstance(v, dict):
                place(v, prefix + name + "/")
            elif isinstance(v, tuple):
                data_at[prefix + name] = (0, 0)
            else:
                size = len(v)
                data_at[prefix + name] = (next_sector[0], size)
                next_sector[0] += max(1, (size + SECTOR - 1) // SECTOR)
    place(tree)
    image = bytearray(next_sector[0] * SECTOR)

    def dir_bytes(info, parent_lba, kind, prefix=""):
        su_dot = b"SP\x07\x01\xbe\xef\x00" if (rock_ridge and kind == "p" and not prefix) else b""
        recs = [record(info["lba"], SECTOR, 2, b"\x00", su_dot), record(parent_lba, SECTOR, 2, b"\x01")]
        for name, v in sorted(info["node"].items()):
            full = prefix + name
            if isinstance(v, dict):
                sub = info["sub"][name]
                nme = name.encode("utf-16-be") if kind == "j" else iso_name(name, True)
                su = nm(name) if (rock_ridge and kind == "p") else b""
                recs.append(record(sub["lba"], SECTOR, 2, nme, su))
                image[sub["lba"] * SECTOR:(sub["lba"] + 1) * SECTOR] = dir_bytes(sub, info["lba"], kind, full + "/").ljust(SECTOR, b"\x00")
            else:
                lba, size = data_at[full]
                nme = (name + ";1").encode("utf-16-be") if kind == "j" else iso_name(name, False)
                su = b""
                if rock_ridge and kind == "p":
                    su = nm(name, nm_split)
                    if isinstance(v, tuple):
                        su += sl(v[1])
                if full in big_sizes:            # multi-extent file larger than 32-bit sizes allow
                    rem, chunk = big_sizes[full], 2 ** 31
                    while rem > chunk:
                        recs.append(record(lba, chunk, 0x80, nme, su))
                        rem -= chunk
                    size = rem
                recs.append(record(lba, size, 0, nme, su))
        out = b"".join(recs)
        assert len(out) <= SECTOR
        return out

    for tr, kind in ((pri, "p"), (jol, "j")):
        if tr is None:
            continue
        image[tr["lba"] * SECTOR:(tr["lba"] + 1) * SECTOR] = dir_bytes(tr, tr["lba"], kind).ljust(SECTOR, b"\x00")
    for path, (lba, size) in data_at.items():
        v = files.get(path)
        if v:
            image[lba * SECTOR:lba * SECTOR + len(v)] = v

    def vd(kind, tr):
        d = bytearray(SECTOR)
        d[0] = kind
        d[1:6] = b"CD001"
        d[6] = 1
        d[40:72] = label.encode().ljust(32)
        if kind == 2:
            d[88:91] = b"%/E"
        d[156:190] = record(tr["lba"], SECTOR, 2, b"\x00")
        return bytes(d)
    image[16 * SECTOR:17 * SECTOR] = vd(1, pri)
    n = 17
    if joliet:
        image[n * SECTOR:(n + 1) * SECTOR] = vd(2, jol)
        n += 1
    term = bytearray(SECTOR)
    term[0] = 255
    term[1:6] = b"CD001"
    image[n * SECTOR:(n + 1) * SECTOR] = term
    return bytes(image)
