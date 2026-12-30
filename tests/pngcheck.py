"""Minimal PNG decoder used to validate generated images (signature, CRCs, IHDR, pixels)."""
import struct
import zlib

SIG = b"\x89PNG\r\n\x1a\n"


def chunks(data):
    assert data[:8] == SIG, "bad PNG signature"
    pos = 8
    out = []
    while pos < len(data):
        (length,) = struct.unpack(">I", data[pos:pos + 4])
        kind = data[pos + 4:pos + 8]
        body = data[pos + 8:pos + 8 + length]
        (crc,) = struct.unpack(">I", data[pos + 8 + length:pos + 12 + length])
        assert crc == zlib.crc32(kind + body) & 0xFFFFFFFF, "bad CRC in %r" % kind
        out.append((kind, body))
        pos += 12 + length
    assert pos == len(data), "trailing bytes"
    return out


def decode(data):
    """Return (width, height, rows) for an 8-bit RGBA, filter-0 PNG; rows are bytes."""
    ch = chunks(data)
    assert ch[0][0] == b"IHDR" and ch[-1] == (b"IEND", b"")
    w, h, depth, ctype, comp, filt, inter = struct.unpack(">IIBBBBB", ch[0][1])
    assert (depth, ctype, comp, filt, inter) == (8, 6, 0, 0, 0)
    raw = zlib.decompress(b"".join(b for k, b in ch if k == b"IDAT"))
    stride = w * 4
    assert len(raw) == h * (stride + 1)
    rows = []
    for y in range(h):
        line = raw[y * (stride + 1):(y + 1) * (stride + 1)]
        assert line[0] == 0, "unexpected filter type"
        rows.append(line[1:])
    return w, h, rows
