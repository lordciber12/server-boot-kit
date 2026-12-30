"""Checksum and (optional) GPG verification.

Result states (tri-state):

* ``SIGNATURE_VERIFIED``     - SHA-256 matches AND a GPG signature over the
  checksum file was verified against a fingerprint the USER supplied.
* ``CHECKSUM_VERIFIED``      - SHA-256 matches; no signature check was requested, so the
  checksum file's authenticity was NOT checked.
* ``SIGNATURE_NOT_VERIFIED`` - SHA-256 matches but a requested signature check
  FAILED or could not run (e.g. no gpg binary).  Treat as failure.

A SHA-256 mismatch raises :class:`VerifyError`.  Fingerprints are never
built in: the user must supply the one they trust.
"""
import collections
import hashlib
import os
import re
import shutil
import subprocess
import tempfile

from .errors import VerifyError
from .validate import ValidationError

CHECKSUM_VERIFIED = "checksum-verified"
SIGNATURE_VERIFIED = "signature-verified"
SIGNATURE_NOT_VERIFIED = "signature-not-verified"

VerifyResult = collections.namedtuple("VerifyResult", "state sha256 detail")

_GNU = re.compile(r"^\\?([0-9a-fA-F]{64})\s[ *](.+)$")
_BSD = re.compile(r"^SHA256 \((.+)\) = ([0-9a-fA-F]{64})\s*$")
_HEX64 = re.compile(r"^[0-9a-f]{64}$")


def parse_checksums(text):
    """``{filename: sha256_hex}`` from GNU (``hash  name``) or BSD
    (``SHA256 (name) = hash``) text.  Other lines (comments, PGP armour, other
    algorithms) are ignored.  Later duplicates win.
    """
    out = {}
    for line in (text or "").splitlines():
        line = line.rstrip("\r\n")
        m = _BSD.match(line)
        if m:
            out[m.group(1)] = m.group(2).lower()
            continue
        m = _GNU.match(line)
        if m:
            out[os.path.basename(m.group(2))] = m.group(1).lower()
    return out


def normalize_sha256(value):
    v = (value or "").strip().lower()
    if not _HEX64.match(v):
        raise ValidationError("err.verify.bad_hash")
    return v


def sha256_file(path, progress=None, chunk=1 << 20):
    h = hashlib.sha256()
    done = 0
    with open(path, "rb") as fh:
        while True:
            b = fh.read(chunk)
            if not b:
                break
            h.update(b)
            done += len(b)
            if progress:
                progress(done)
    return h.hexdigest()


def normalize_fingerprint(value):
    """Upper-case 40-hex GPG fingerprint (spaces allowed) or ValidationError."""
    v = re.sub(r"\s+", "", value or "").upper()
    if not re.match(r"^[0-9A-F]{40}$", v):
        raise ValidationError("err.verify.bad_fingerprint")
    return v


def find_gpg():
    return shutil.which("gpg")


def verify_signature(checksum_path, fingerprint, signature_path=None, keyfile=None,
                     gpg=None, runner=subprocess.run):
    """Verify the checksum file's signature against the user-supplied fingerprint.

    Returns ``(ok, detail)``; ``ok`` is None only when no check was requested (no
    fingerprint).  A requested check that cannot run (no gpg binary) is False.  Success needs a
    ``VALIDSIG`` status line whose fingerprint (or primary-key fingerprint)
    equals the supplied one.  With ``keyfile`` the key is imported into a
    throw-away keyring; otherwise the user's own keyring is used.
    """
    if not fingerprint:
        return None, "no fingerprint supplied"
    want = normalize_fingerprint(fingerprint)
    gpg = gpg or find_gpg()
    if not gpg:
        return False, "gpg not found"
    tmp = tempfile.mkdtemp(prefix="sbk-gpg-") if keyfile else None
    try:
        base = [gpg, "--batch", "--no-tty", "--status-fd", "1"]
        if tmp:
            os.chmod(tmp, 0o700)
            base += ["--homedir", tmp]
            imp = runner(base + ["--import", keyfile], stdout=subprocess.PIPE,
                         stderr=subprocess.PIPE, universal_newlines=True, timeout=120)
            if imp.returncode != 0:
                return False, "key import failed"
        argv = base + ["--verify"] + ([signature_path] if signature_path else []) + [checksum_path]
        p = runner(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                   universal_newlines=True, timeout=120)
    finally:
        if tmp:
            shutil.rmtree(tmp, ignore_errors=True)
    if p.returncode != 0:
        return False, "gpg reported a bad or unverifiable signature"
    for line in (p.stdout or "").splitlines():
        f = line.split()
        if len(f) >= 3 and f[0] == "[GNUPG:]" and f[1] == "VALIDSIG":
            if want in (f[2].upper(), f[-1].upper()):
                return True, "valid signature by the expected fingerprint"
    return False, "signature is valid but not by the expected fingerprint"


def verify_file(path, expected_sha256, signature_check=None, progress=None):
    """Check ``path`` against ``expected_sha256``; optionally fold in a
    ``(ok, detail)`` result from :func:`verify_signature`.  Mismatch raises."""
    want = normalize_sha256(expected_sha256)
    got = sha256_file(path, progress)
    if got != want:
        raise VerifyError("err.verify.mismatch", expected=want, actual=got)
    if signature_check is None or signature_check[0] is None:
        return VerifyResult(CHECKSUM_VERIFIED, got,
                            signature_check[1] if signature_check else "signature not checked")
    if signature_check[0]:
        return VerifyResult(SIGNATURE_VERIFIED, got, signature_check[1])
    return VerifyResult(SIGNATURE_NOT_VERIFIED, got, signature_check[1])
