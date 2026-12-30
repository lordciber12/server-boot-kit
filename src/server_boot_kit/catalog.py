"""Data-driven catalog of official server ISOs.

Only the hosts in :data:`ALLOWED_HOSTS` are ever contacted.  Mirrors are NOT
listed: a redirect to a mirror outside the list is refused by
:mod:`server_boot_kit.download` (safe, but the download then fails).

The *current* ISO name is read from the vendor's checksum file
(:func:`resolve`).  The pinned ``fallback_iso`` names are only a last resort
and **may be stale**; a fallback is still only usable when the checksum file
contains a hash for it.  URLs here were written from the vendors' documented
layouts and have NOT been checked against the live servers.
"""
import collections
import re
from urllib.parse import urlsplit

from .errors import NetworkError
from .verify import parse_checksums

ALLOWED_HOSTS = (
    "releases.ubuntu.com",
    "cdimage.debian.org",
    "download.rockylinux.org",
    "repo.almalinux.org",
)

FALLBACK_NOTE = "pinned fallback, may be stale"

Entry = collections.namedtuple(
    "Entry", "key name base_url checksum_name signature_name iso_regex fallback_iso")
Resolved = collections.namedtuple("Resolved", "entry name url sha256 from_fallback")

ENTRIES = (
    Entry("ubuntu", "Ubuntu Server LTS 24.04 (live server, amd64)",
          "https://releases.ubuntu.com/24.04/", "SHA256SUMS", "SHA256SUMS.gpg",
          r"^ubuntu-(\d+(?:\.\d+)+)-live-server-amd64\.iso$",
          "ubuntu-24.04.2-live-server-amd64.iso"),
    Entry("debian", "Debian stable (netinst, amd64)",
          "https://cdimage.debian.org/debian-cd/current/amd64/iso-cd/", "SHA256SUMS", "SHA256SUMS.sign",
          r"^debian-(\d+(?:\.\d+)+)-amd64-netinst\.iso$",
          "debian-12.10.0-amd64-netinst.iso"),
    Entry("rocky", "Rocky Linux 9 (minimal, x86_64)",
          "https://download.rockylinux.org/pub/rocky/9/isos/x86_64/", "CHECKSUM", None,
          r"^Rocky-(\d+(?:\.\d+)+)-x86_64-minimal\.iso$",
          "Rocky-9.5-x86_64-minimal.iso"),
    Entry("almalinux", "AlmaLinux 9 (minimal, x86_64)",
          "https://repo.almalinux.org/almalinux/9/isos/x86_64/", "CHECKSUM", None,
          r"^AlmaLinux-(\d+(?:\.\d+)+)-x86_64-minimal\.iso$",
          "AlmaLinux-9.5-x86_64-minimal.iso"),
)


def get_entry(key):
    for e in ENTRIES:
        if e.key == key:
            return e
    return None


def checksum_url(entry):
    return entry.base_url + entry.checksum_name


def signature_url(entry):
    return entry.base_url + entry.signature_name if entry.signature_name else None


def iso_url(entry, name):
    return entry.base_url + name


def is_allowed_url(url, allowed_hosts=ALLOWED_HOSTS):
    """True for ``https://<allow-listed host>/...`` on the default port, no credentials."""
    try:
        parts = urlsplit(url)
        host, port = parts.hostname, parts.port
    except ValueError:
        return False
    return (parts.scheme == "https" and host is not None and host.lower() in allowed_hosts
            and port in (None, 443) and parts.username is None and parts.password is None)


def _version_key(text):
    return tuple(int(p) for p in text.split("."))


def resolve(entry, checksum_text, allow_fallback=False):
    """Find the current ISO in the vendor's checksum file text.

    Picks the highest version matching the entry's pattern.  If none matches and
    ``allow_fallback`` is true, the pinned (possibly stale) name is used, provided
    the checksum file lists it.  Raises :class:`NetworkError` otherwise.
    """
    sums = parse_checksums(checksum_text)
    rx = re.compile(entry.iso_regex)
    found = []
    for name in sums:
        m = rx.match(name)
        if m:
            found.append((_version_key(m.group(1)), name))
    if found:
        name = max(found)[1]
        return Resolved(entry, name, iso_url(entry, name), sums[name], False)
    if allow_fallback and entry.fallback_iso in sums:
        name = entry.fallback_iso
        return Resolved(entry, name, iso_url(entry, name), sums[name], True)
    raise NetworkError("err.catalog.not_found", distro=entry.key)


def fallback_only(entry):
    """The pinned entry WITHOUT any hash: for display only, may be stale."""
    return Resolved(entry, entry.fallback_iso, iso_url(entry, entry.fallback_iso), None, True)
