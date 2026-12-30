"""Input validation.  Pure functions; each returns a normalised value or
raises :class:`ValidationError` (a ``ValueError``) with a translatable message.
"""
import base64
import ipaddress
import re
import struct

from .i18n import DEFAULT_LANG, t


class ValidationError(ValueError):
    """``key`` is an i18n key; ``params`` fill its placeholders."""

    def __init__(self, key, **params):
        self.key = key
        self.params = params
        ValueError.__init__(self, t(key, DEFAULT_LANG, **params))

    def message(self, lang=DEFAULT_LANG):
        return t(self.key, lang, **self.params)


_LABEL_RE = re.compile(r"^[A-Za-z0-9]([A-Za-z0-9-]{0,61}[A-Za-z0-9])?$")


def validate_hostname(value):
    """RFC 1123 hostname (optionally dotted FQDN, no trailing dot). Lowercased."""
    value = (value or "").strip()
    if not value:
        raise ValidationError("err.hostname.empty")
    if len(value) > 253:
        raise ValidationError("err.hostname.too_long")
    for label in value.split("."):
        if not _LABEL_RE.match(label):
            raise ValidationError("err.hostname.label", label=label)
    return value.lower()


_USER_RE = re.compile(r"^[a-z_][a-z0-9_-]{0,31}$")
_RESERVED_USERS = frozenset(["root", "daemon", "bin", "sys", "nobody", "sshd"])


def validate_username(value):
    value = (value or "").strip()
    if not _USER_RE.match(value):
        raise ValidationError("err.username.invalid", value=value)
    if value in _RESERVED_USERS:
        raise ValidationError("err.username.reserved", value=value)
    return value


_SSH_TYPES = frozenset([
    "ssh-ed25519", "ssh-rsa",
    "ecdsa-sha2-nistp256", "ecdsa-sha2-nistp384", "ecdsa-sha2-nistp521",
    "sk-ssh-ed25519@openssh.com", "sk-ecdsa-sha2-nistp256@openssh.com",
])
_PRIVATE_MARKERS = (
    "-----BEGIN", "PRIVATE KEY", "PuTTY-User-Key-File", "b3BlbnNzaC1rZXktdjE",
)
_B64_RE = re.compile(r"^[A-Za-z0-9+/]+={0,2}$")
_COMMENT_BAD = re.compile(r"[^A-Za-z0-9@._:=+-]")


def validate_ssh_public_key(value):
    """Validate one SSH public key line and return it normalised.

    Private keys (OpenSSH, PEM, PuTTY) are rejected with a clear message.  The
    comment is optional and any character outside ``[A-Za-z0-9@._:=+-]`` (and
    internal whitespace) is replaced by ``_`` so the key can be embedded in
    YAML, shell and kickstart files safely.  authorized_keys options are not
    accepted.
    """
    raw = value or ""
    if any(m in raw for m in _PRIVATE_MARKERS):
        raise ValidationError("err.ssh.private_key")
    text = raw.strip()
    if not text:
        raise ValidationError("err.ssh.empty")
    if "\n" in text or "\r" in text:
        raise ValidationError("err.ssh.multiline")
    parts = text.split(None, 2)
    if len(parts) < 2:
        raise ValidationError("err.ssh.format")
    ktype, data = parts[0], parts[1]
    comment = parts[2] if len(parts) == 3 else ""
    if ktype not in _SSH_TYPES:
        if ktype.startswith(("ssh-", "ecdsa-", "sk-")):
            raise ValidationError("err.ssh.type", type=ktype)
        raise ValidationError("err.ssh.format")
    if not _B64_RE.match(data) or len(data) % 4:
        raise ValidationError("err.ssh.data")
    try:
        blob = base64.b64decode(data.encode("ascii"), validate=True)
        (n,) = struct.unpack(">I", blob[:4])
        inner = blob[4:4 + n].decode("ascii")
    except Exception:
        raise ValidationError("err.ssh.data")
    if len(blob) <= 4 + n or inner != ktype:
        raise ValidationError("err.ssh.data")
    comment = _COMMENT_BAD.sub("_", re.sub(r"\s+", "_", comment.strip()))
    return "%s %s%s" % (ktype, data, " " + comment if comment else "")


_V4_RE = re.compile(r"^(0|[1-9][0-9]{0,2})(\.(0|[1-9][0-9]{0,2})){3}$")


def validate_ip(value):
    """Return an ``ipaddress`` object for an IPv4 (no leading zeros) or IPv6 address."""
    text = (value or "").strip()
    try:
        if ":" in text:
            if "%" in text or "/" in text:
                raise ValueError(text)
            return ipaddress.IPv6Address(text)
        if not _V4_RE.match(text):
            raise ValueError(text)
        return ipaddress.IPv4Address(text)
    except ValueError:
        raise ValidationError("err.ip.invalid", value=text)


def validate_cidr(value):
    """Return an ``ipaddress`` interface (address + prefix); prefix is required."""
    text = (value or "").strip()
    if "/" not in text:
        raise ValidationError("err.cidr.invalid", value=text)
    addr, _, prefix = text.partition("/")
    ip = validate_ip(addr) if addr else None
    if not prefix.isdigit():
        raise ValidationError("err.cidr.invalid", value=text)
    try:
        return ipaddress.ip_interface("%s/%s" % (ip, int(prefix)))
    except ValueError:
        raise ValidationError("err.cidr.invalid", value=text)


def validate_dns_list(value):
    """Accept a list, or a comma/space separated string; returns list of str."""
    items = re.split(r"[,\s]+", value.strip()) if isinstance(value, str) else list(value or [])
    items = [i.strip() for i in items if i and i.strip()]
    if not items:
        raise ValidationError("err.dns.empty")
    out = []
    for item in items:
        s = str(validate_ip(item))
        if s not in out:
            out.append(s)
    return out


_TZ_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_+-]*(/[A-Za-z0-9][A-Za-z0-9_+-]*){0,2}$")


def validate_timezone(value):
    """Format check only (Area/Location or UTC); does not consult tzdata."""
    text = (value or "").strip()
    if not _TZ_RE.match(text):
        raise ValidationError("err.timezone.invalid", value=text)
    return text


_KB_RE = re.compile(r"^[a-z][a-z0-9_-]{1,31}$")
_KB_VARIANT_RE = re.compile(r"^[a-z0-9_]{1,31}$")


def validate_keyboard_layout(value):
    text = (value or "").strip()
    if not _KB_RE.match(text):
        raise ValidationError("err.keyboard.invalid", value=text)
    return text


def validate_keyboard_variant(value):
    """Optional XKB variant; empty string means none."""
    text = (value or "").strip()
    if text and not _KB_VARIANT_RE.match(text):
        raise ValidationError("err.keyboard.invalid", value=text)
    return text


_LOCALE_RE = re.compile(r"^[a-z]{2,3}_[A-Z]{2}(\.UTF-8)?$")


def validate_locale(value):
    text = (value or "").strip()
    if not _LOCALE_RE.match(text):
        raise ValidationError("err.locale.invalid", value=text)
    return text if "." in text else text + ".UTF-8"


_HASH_RE = re.compile(r"^\$(5|6|y)\$[A-Za-z0-9./$,=-]+$")


def validate_password_hash(value):
    text = (value or "").strip()
    if not _HASH_RE.match(text):
        raise ValidationError("err.hash.invalid")
    return text


_FAT_RE = re.compile(r"^[A-Z0-9_-]{1,11}$")


def validate_fat_label(value):
    text = (value or "").strip()
    if not _FAT_RE.match(text):
        raise ValidationError("err.fatlabel.invalid", value=text)
    return text
