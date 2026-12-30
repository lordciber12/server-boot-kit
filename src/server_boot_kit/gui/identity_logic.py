"""Identity page logic (step 2B-1b).  Pure Python, NO tkinter: testable headless.

``IdentityForm`` holds the raw text of every field, validates it with ``validate.py`` and writes
the result to the wizard state.  A password is turned into a ``$6$`` hash immediately and only the
hash is stored; the plaintext lives in this object only until the page is destroyed and is never
logged or put in the state.
"""
import collections

from .. import passwd, validate as v
from ..answerfiles import NetworkConfig
from ..validate import ValidationError

TIMEZONES = ("UTC", "America/New_York", "America/Chicago", "America/Denver", "America/Los_Angeles",
             "America/Mexico_City", "America/Bogota", "America/Argentina/Buenos_Aires", "America/Sao_Paulo",
             "Europe/London", "Europe/Madrid", "Europe/Paris", "Europe/Berlin", "Europe/Rome",
             "Africa/Johannesburg", "Asia/Dubai", "Asia/Kolkata", "Asia/Singapore", "Asia/Tokyo",
             "Australia/Sydney")
KEYBOARDS = ("us", "gb", "es", "latam", "fr", "de", "it", "pt", "br", "ch", "se", "no", "dk", "fi", "pl", "ru")
MIN_PASSWORD = 8

KeyLine = collections.namedtuple("KeyLine", "number text ok normalized error")


def check_keys(text):
    """Validate pasted SSH public keys, one per line (blank lines and ``#`` comments skipped).
    Returns a list of :class:`KeyLine`; ``error`` is a ``ValidationError`` for rejected lines.
    A pasted private key (several lines) is rejected as a whole with one clear message."""
    text = text or ""
    if any(m in text for m in v._PRIVATE_MARKERS):
        try:
            v.validate_ssh_public_key(text)
        except ValidationError as exc:
            return [KeyLine(1, "", False, "", exc)]
    out = []
    for n, line in enumerate(text.splitlines(), 1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        try:
            out.append(KeyLine(n, line, True, v.validate_ssh_public_key(line), None))
        except ValidationError as exc:
            out.append(KeyLine(n, line, False, "", exc))
    return out


class IdentityForm(object):
    FIELDS = ("hostname", "username", "keys", "password", "password2", "mode", "address", "gateway",
              "dns", "timezone", "keyboard")

    def __init__(self, ctl):
        st = ctl.state
        self.ctl = ctl
        self.hostname, self.username = st.hostname, st.username
        self.keys = "\n".join(st.ssh_keys)
        self.password = self.password2 = ""
        self.mode, self.address, self.gateway, self.dns = st.network_mode, st.address, st.gateway, st.dns
        self.timezone, self.keyboard = st.timezone, st.keyboard
        self._hashed_for = None               # plaintext the stored hash belongs to (cleared with the form)
        self.has_hash = bool(st.password_hash)

    # -- per-field errors ------------------------------------------------------------------
    def _try(self, fn, *args):
        try:
            fn(*args)
        except ValidationError as exc:
            return exc

    def errors(self):
        """``{field: ValidationError}`` for everything currently wrong (empty = valid)."""
        e = {}
        for name, err in (("hostname", self._try(v.validate_hostname, self.hostname)),
                          ("username", self._try(v.validate_username, self.username)),
                          ("timezone", self._try(v.validate_timezone, self.timezone)),
                          ("keyboard", self._try(v.validate_keyboard_layout, self.keyboard))):
            if err:
                e[name] = err
        lines = check_keys(self.keys)
        bad = [k for k in lines if not k.ok]
        if bad:
            e["keys"] = bad[0].error
        if self.password or self.password2:
            if len(self.password) < MIN_PASSWORD:
                e["password"] = ValidationError("gui.identity.err.password_short", n=MIN_PASSWORD)
            elif self.password != self.password2:
                e["password2"] = ValidationError("gui.identity.err.password_mismatch")
        elif not self.has_hash and not lines:
            e["keys"] = ValidationError("err.config.no_access")
        if self.mode == "static":
            e.update(self._network_errors())
        elif self.mode != "dhcp":
            e["mode"] = ValidationError("err.network.mode")
        elif self.dns.strip():
            err = self._try(v.validate_dns_list, self.dns)
            if err:
                e["dns"] = err
        return e

    def _network_errors(self):
        e = {}
        for name, fn, val in (("address", v.validate_cidr, self.address), ("gateway", v.validate_ip, self.gateway)):
            err = self._try(fn, val)
            if err:
                e[name] = err
        if self.dns.strip():
            err = self._try(v.validate_dns_list, self.dns)
            if err:
                e["dns"] = err
        if not e:                                   # gateway inside the subnet, same IP family
            err = self._try(NetworkConfig, "static", self.address.strip(), self.gateway.strip())
            if err:
                e["gateway"] = err
        return e

    def valid(self):
        return not self.errors()

    def can_advance(self):
        """Next gate: this form is fully valid AND the wizard state agrees (state only holds good keys)."""
        return self.valid() and not self.ctl.issues("identity")

    # -- commit to the wizard state ------------------------------------------------------------
    def clear_password(self):
        """Forget the plaintext AND the stored hash (the account then relies on SSH keys only)."""
        self.password = self.password2 = ""
        self._hashed_for = None
        self.ctl.update(password_hash="")
        self.has_hash = False

    def apply(self):
        """Write valid parts to the state (the controller then gates Next); returns the error dict."""
        errs = self.errors()
        fields = dict(
            hostname=self.hostname.strip().lower(), username=self.username.strip(),
            ssh_keys=[k.normalized for k in check_keys(self.keys) if k.ok],
            network_mode=self.mode, address=self.address.strip(), gateway=self.gateway.strip(),
            dns=self.dns.strip(), timezone=self.timezone.strip(), keyboard=self.keyboard.strip())
        if self.password or self.password2:
            if "password" not in errs and "password2" not in errs:
                if self._hashed_for != self.password:
                    fields["password_hash"] = passwd.sha512_crypt(self.password)
                    self._hashed_for = self.password
            else:
                fields["password_hash"] = ""        # never keep a hash of a half-typed/mismatched password
                self._hashed_for = None
        elif self._hashed_for is not None:          # user emptied the fields: drop the old hash
            fields["password_hash"] = ""
            self._hashed_for = None
        self.ctl.update(**fields)
        self.has_hash = bool(self.ctl.state.password_hash)
        return errs
