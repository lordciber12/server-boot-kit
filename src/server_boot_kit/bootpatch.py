"""Pure functions patching boot-config text for an extract-to-FAT32 USB layout.

Works on grub.cfg (``linux``/``linuxefi`` lines) and isolinux/syslinux
``txt.cfg``/``isolinux.cfg`` (``append`` lines).  All patchers are idempotent:
running one on its own output changes nothing.  Each returns a
:class:`PatchResult` so callers can detect "no kernel line found".
"""
import collections
import re

from .validate import validate_fat_label

PatchResult = collections.namedtuple("PatchResult", "text matched changed")

UBUNTU_PARAMS = ("autoinstall", "ds=nocloud\\;s=/cdrom/nocloud/")
DEBIAN_PARAMS = ("auto=true", "priority=critical", "file=/cdrom/preseed.cfg")

_KERNEL_WORDS = ("linux", "linuxefi", "linux16", "append")
_DASHES = re.compile(r"\s---(?=\s|$)")


def _split_eol(line):
    body = line.rstrip("\r\n")
    return body, line[len(body):]


def _first_word(body):
    s = body.split(None, 1)
    return s[0] if s else ""


def _add_tokens(body, tokens):
    """Add missing tokens before a ``---`` separator, else at end of line."""
    have = body.split()
    missing = [t for t in tokens if t not in have]
    if not missing:
        return body
    extra = " ".join(missing)
    m = _DASHES.search(body)
    if m:
        return body[:m.start()] + " " + extra + body[m.start():]
    return body.rstrip() + " " + extra


def _patch(text, is_target, edit):
    out, matched, changed = [], 0, 0
    for line in text.splitlines(True):
        body, eol = _split_eol(line)
        if _first_word(body) in _KERNEL_WORDS and not body.lstrip().startswith("#") and is_target(body):
            matched += 1
            new = edit(body)
            if new != body:
                changed += 1
            body = new
        out.append(body + eol)
    return PatchResult("".join(out), matched, changed)


def patch_ubuntu(text):
    """Add ``autoinstall ds=nocloud\\;s=/cdrom/nocloud/`` to Ubuntu kernel lines."""
    return _patch(text, lambda b: "casper" in b or "vmlinuz" in b,
                  lambda b: _add_tokens(b, UBUNTU_PARAMS))


def patch_debian(text):
    """Add ``auto=true priority=critical file=/cdrom/preseed.cfg`` (rescue entries skipped)."""
    def target(b):
        return ("vmlinuz" in b or "initrd=" in b) and "rescue/enable" not in b
    return _patch(text, target, lambda b: _add_tokens(b, DEBIAN_PARAMS))


_STAGE2 = re.compile(r"(inst\.(?:stage2|repo)=hd:LABEL=)[^\s:]+")
_KS = re.compile(r"\sinst\.ks=\S*")


def patch_rhel(text, fat_label):
    """Rocky/AlmaLinux: set ``inst.ks=hd:LABEL=<fat_label>:/ks.cfg`` and rewrite
    the hard-coded ISO label in ``inst.stage2=hd:LABEL=``/``inst.repo=hd:LABEL=``
    to ``fat_label`` (the label of the FAT32 USB partition).  Rescue entries
    are skipped.
    """
    label = validate_fat_label(fat_label)
    ks = "inst.ks=hd:LABEL=%s:/ks.cfg" % label

    def edit(b):
        b = _STAGE2.sub(lambda m: m.group(1) + label, b)
        b = _KS.sub("", b)
        return b.rstrip() + " " + ks

    return _patch(text, lambda b: "inst.stage2" in b and "inst.rescue" not in b, edit)


def patch_boot_config(distro, text, fat_label=None):
    """Dispatch by distro name (ubuntu, debian, rocky, almalinux)."""
    d = (distro or "").lower()
    if d == "ubuntu":
        return patch_ubuntu(text)
    if d == "debian":
        return patch_debian(text)
    if d in ("rocky", "almalinux"):
        return patch_rhel(text, fat_label)
    from .validate import ValidationError
    raise ValidationError("err.distro.unknown", value=distro)
