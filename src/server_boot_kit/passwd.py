"""Pure-Python SHA-512 crypt ($6$), compatible with glibc/OpenSSL ``passwd -6``.

The stdlib ``crypt`` module was removed in Python 3.13, so we implement the
algorithm (Ulrich Drepper's specification) ourselves.  Only hashes are ever
produced or stored; plaintext passwords are never written anywhere.
"""
import hashlib
import secrets

_ALPHABET = "./0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"
DEFAULT_ROUNDS = 5000
MIN_ROUNDS = 1000
MAX_ROUNDS = 999999999
MAX_SALT = 16

# (byte indexes) groups of the final base64 encoding, per the specification.
_ORDER = [
    (0, 21, 42), (22, 43, 1), (44, 2, 23), (3, 24, 45), (25, 46, 4),
    (47, 5, 26), (6, 27, 48), (28, 49, 7), (50, 8, 29), (9, 30, 51),
    (31, 52, 10), (53, 11, 32), (12, 33, 54), (34, 55, 13), (56, 14, 35),
    (15, 36, 57), (37, 58, 16), (59, 17, 38), (18, 39, 60), (40, 61, 19),
    (62, 20, 41),
]


def _b64(b2, b1, b0, n):
    w = (b2 << 16) | (b1 << 8) | b0
    out = []
    for _ in range(n):
        out.append(_ALPHABET[w & 0x3F])
        w >>= 6
    return "".join(out)


def random_salt(length=MAX_SALT):
    return "".join(secrets.choice(_ALPHABET) for _ in range(length))


def _digest(password, salt, rounds):
    h = hashlib.sha512
    pl = len(password)
    b = h(password + salt + password).digest()
    a = password + salt
    a += (b * (pl // 64 + 1))[:pl]
    i = pl
    while i:
        a += b if i & 1 else password
        i >>= 1
    a = h(a).digest()
    dp = h(password * pl).digest()
    p = (dp * (pl // 64 + 1))[:pl]
    ds = h(salt * (16 + a[0])).digest()
    s = (ds * (len(salt) // 64 + 1))[:len(salt)]
    c = a
    for i in range(rounds):
        buf = p if i & 1 else c
        if i % 3:
            buf += s
        if i % 7:
            buf += p
        buf += c if i & 1 else p
        c = h(buf).digest()
    return c


def sha512_crypt(password, salt=None, rounds=None):
    """Return a ``$6$`` crypt string.

    ``rounds=None`` uses the default (5000) and, like glibc, omits the
    ``rounds=`` field; an explicit value (even 5000) is written to the output.
    Rounds are clamped to 1000..999999999.  Salt is truncated to 16 chars.
    """
    if isinstance(password, str):
        password = password.encode("utf-8")
    if b"\x00" in password:
        raise ValueError("password must not contain NUL")
    if salt is None:
        salt = random_salt()
    salt = salt[:MAX_SALT]
    if any(ch not in _ALPHABET for ch in salt):
        raise ValueError("salt may only contain [./0-9A-Za-z]")
    explicit = rounds is not None
    r = DEFAULT_ROUNDS if rounds is None else max(MIN_ROUNDS, min(MAX_ROUNDS, int(rounds)))
    d = _digest(password, salt.encode("ascii"), r)
    enc = "".join(_b64(d[x], d[y], d[z], 4) for x, y, z in _ORDER) + _b64(0, 0, d[63], 2)
    prefix = "$6$" + ("rounds=%d$" % r if explicit else "")
    return prefix + salt + "$" + enc


def verify(password, hashed):
    """Check a password against a ``$6$`` hash (constant-time compare)."""
    if not hashed.startswith("$6$"):
        raise ValueError("only $6$ hashes are supported")
    rest = hashed[3:]
    rounds = None
    if rest.startswith("rounds="):
        head, _, rest = rest.partition("$")
        rounds = int(head[len("rounds="):])
    salt = rest.split("$", 1)[0]
    return secrets.compare_digest(sha512_crypt(password, salt, rounds), hashed)
