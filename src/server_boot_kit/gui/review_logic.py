"""Review page logic (step 2B-2a).  Pure Python, NO tkinter: testable headless.

Builds the answer file from the wizard state with ``answerfiles.generate`` and prepares it for DISPLAY
only: the password hash is masked and SSH keys are shortened, so the text on screen (and in the clipboard)
never carries a secret.  The unmasked text is never stored here.  Also: syntax tokens and summary cards.
"""
import collections
import re

from .. import verify
from ..answerfiles import InstallConfig, NetworkConfig, generate
from ..validate import ValidationError

MASK = "********"
_HASH_RE = re.compile(r"\$(?:5|6|y|2[aby]|1)\$[^\s'\"]+")       # crypt hashes, in case one was embedded differently
_KEY_RE = re.compile(r"\b((?:ssh|ecdsa|sk)-[a-z0-9@.-]+) ([A-Za-z0-9+/=]{24,})(?: ([^\r\n'\"]*))?")

Card = collections.namedtuple("Card", "key kind lines")          # lines: [(i18n key, params)]


def mask_hash(text):
    """Replace any crypt-style password hash in ``text`` with a fixed mask (keeps the ``$6$`` prefix)."""
    return _HASH_RE.sub(lambda m: m.group(0)[:3] + MASK, text)


def shorten_key(key):
    """``ssh-ed25519 AAAAC3...tail comment``: the type, the first 8 and last 6 base64 characters, the comment."""
    parts = (key or "").split(None, 2)
    if len(parts) < 2:
        return key
    blob = parts[1]
    short = blob if len(blob) <= 20 else blob[:8] + "..." + blob[-6:]
    return " ".join([parts[0], short] + parts[2:])


def mask_secrets(text, password_hash="", ssh_keys=()):
    """Mask ``text`` for display: the exact hash, every key (longest first), then anything hash/key-shaped."""
    out = text
    if password_hash:
        out = out.replace(password_hash.strip(), password_hash.strip()[:3] + MASK)
    for key in sorted((k.strip() for k in ssh_keys if k and k.strip()), key=len, reverse=True):
        out = out.replace(key, shorten_key(key))
    out = _KEY_RE.sub(lambda m: shorten_key(m.group(0)), out)
    return mask_hash(out)


def build_config(state):
    """``InstallConfig`` from the wizard state (raises ``ValidationError`` like the generators do)."""
    net = NetworkConfig(state.network_mode, state.address.strip() or None, state.gateway.strip() or None,
                        state.dns.strip() or None)
    return InstallConfig(state.hostname, state.username, state.ssh_keys, (state.password_hash or "").strip() or None,
                         state.timezone, keyboard_layout=state.keyboard, network=net,
                         fully_unattended=state.fully_unattended)


def answer_files(state):
    """``{path: real text}`` for the chosen distro.  Contains secrets: never display it, use ``masked_files``."""
    return generate(state.distro, build_config(state))


def masked_files(state):
    """``{path: masked text}`` safe to show on screen."""
    return dict((p, mask_secrets(x, state.password_hash, state.ssh_keys)) for p, x in answer_files(state).items())


def display_text(state):
    """One masked text for the viewer: each file preceded by a ``# ==== path ====`` comment line."""
    parts = []
    for path, text in sorted(masked_files(state).items()):
        parts.append("# ==== %s ====\n%s" % (path, text))
    return "\n".join(parts)


# -- syntax highlighting ---------------------------------------------------------------------------
TAGS = ("comment", "section", "key", "string", "mask", "number")
_YAML_KEY = re.compile(r"^(\s*(?:-\s+)?)([A-Za-z_][\w.-]*)(:)(?=\s|$)")
_DI_LINE = re.compile(r"^(d-i)\s+(\S+)\s+")
_KS_LINE = re.compile(r"^([a-z][\w-]*)(?=\s|$)")
_STRING = re.compile(r"\"[^\"\n]*\"|'[^'\n]*'")
_NUMBER = re.compile(r"(?<![\w.$])\d+(?:\.\d+){0,3}(?:/\d+)?(?![\w$])")
_MASKED = re.compile(r"\$\w+\$\*{8}")


def highlight(text):
    """Syntax tokens as ``[(tag, line, col_start, col_end)]`` with 1-based lines (Tk ``line.col`` indices).
    Works for YAML (autoinstall), preseed and kickstart text; unknown lines just stay plain."""
    out = []
    for n, line in enumerate(text.split("\n"), 1):
        stripped = line.lstrip()
        if stripped.startswith("#"):
            out.append(("comment", n, len(line) - len(stripped), len(line)))
            continue
        if stripped.startswith("%"):
            out.append(("section", n, len(line) - len(stripped), len(line)))
            continue
        taken = []
        m = _YAML_KEY.match(line) or _DI_LINE.match(line)
        if m and m.re is _YAML_KEY:
            taken.append(("key", m.start(2), m.end(2)))
        elif m:
            taken += [("section", m.start(1), m.end(1)), ("key", m.start(2), m.end(2))]
        else:
            k = _KS_LINE.match(line)
            if k:
                taken.append(("key", k.start(1), k.end(1)))
        start = taken[-1][2] if taken else 0
        for pat, tag in ((_MASKED, "mask"), (_STRING, "string"), (_NUMBER, "number")):
            for mm in pat.finditer(line, start):
                if not any(mm.start() < e and s < mm.end() for _, s, e in taken):
                    taken.append((tag, mm.start(), mm.end()))
        out += [(tag, n, s, e) for tag, s, e in taken]
    return out


# -- summary cards ---------------------------------------------------------------------------------
def iso_state(state):
    """``(kind, i18n key)`` for the ISO verification state shown on the summary card."""
    if state.iso_verified:
        if state.iso_check == verify.SIGNATURE_VERIFIED:
            return "ok", "gui.review.iso.signature"
        return "ok", "gui.review.iso.checksum"
    if state.iso_unverified_ok:
        return "error", "gui.review.iso.unverified_ok"
    return "error", "gui.review.iso.unverified"


def summary_cards(state):
    """Four cards: distro, ISO state, host/user/access, network.  ``lines`` are ``(i18n key, params)``."""
    kind, iso_key = iso_state(state)
    name = (state.iso_path or "").replace("\\", "/").rsplit("/", 1)[-1] or "-"
    keys = len(state.ssh_keys)
    net = [("gui.review.net.static", {"address": state.address, "gateway": state.gateway})] \
        if state.network_mode == "static" else [("gui.review.net.dhcp", {})]
    if state.dns.strip():
        net.append(("gui.review.net.dns", {"dns": state.dns.strip()}))
    return [
        Card("distro", "info", [("gui.welcome.%s.name" % state.distro, {})] if state.distro else []),
        Card("iso", kind, [(iso_key, {}), ("gui.review.iso.file", {"name": name})]),
        Card("identity", "info", [("gui.review.id.host", {"host": state.hostname}),
                                  ("gui.review.id.user", {"user": state.username}),
                                  ("gui.review.id.access", {"keys": keys,
                                                            "pw": "yes" if state.password_hash else "no"})]),
        Card("network", "info", net),
    ]


class ReviewController(object):
    """Wraps the wizard controller for the review step."""

    def __init__(self, ctl):
        self.ctl = ctl

    def set_unattended(self, value):
        """The checkbox.  Turning it off (or on) always drops the acknowledgement, which defaults to OFF."""
        self.ctl.update(fully_unattended=bool(value), unattended_ack=False)

    def set_ack(self, value):
        if self.ctl.state.fully_unattended:
            self.ctl.update(unattended_ack=bool(value))

    def render(self):
        """``(masked text, ValidationError or None)``; never raises for bad settings."""
        try:
            return display_text(self.ctl.state), None
        except ValidationError as exc:
            return "", exc
