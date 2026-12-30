import base64
import os
import struct
import sys

SRC = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src")
if SRC not in sys.path:
    sys.path.insert(0, SRC)

GOLDEN_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "golden")


def _s(b):
    return struct.pack(">I", len(b)) + b


def make_key(ktype="ssh-ed25519", comment="tony@laptop", seed=0):
    """Synthetic (non-secret, not a real key) public key blob with valid framing."""
    blob = _s(ktype.encode())
    if ktype == "ssh-rsa":
        blob += _s(b"\x01\x00\x01") + _s(bytes([(seed + i) % 256 for i in range(64)]))
    elif ktype.startswith("ecdsa") or ktype.startswith("sk-ecdsa"):
        blob += _s(b"nistp256") + _s(bytes([4] + [(seed + i) % 256 for i in range(64)]))
    else:
        blob += _s(bytes([(seed + i) % 256 for i in range(32)]))
    out = "%s %s" % (ktype, base64.b64encode(blob).decode())
    return out + (" " + comment if comment else "")


def read_golden(name):
    with open(os.path.join(GOLDEN_DIR, name), encoding="utf-8", newline="") as fh:
        return fh.read()
