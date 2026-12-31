"""Wizard state machine.  Pure Python: NO tkinter here, so it is testable headless.

Steps: welcome -> iso -> identity -> review -> usb -> write -> done.
``Next`` is gated by validation of the current step (using ``validate`` /
``answerfiles``); nothing here touches disks or the network.
"""
import collections
import dataclasses
from dataclasses import dataclass, field
from typing import List

from .. import validate as v
from ..answerfiles import DISTROS, NetworkConfig
from ..i18n import t
from ..runner import simulation_forced
from ..validate import ValidationError

STEPS = ("welcome", "iso", "identity", "review", "usb", "write", "done")

# A problem found while validating a step: ``field`` names the widget/state field,
# ``key``/``params`` are an i18n key (``ValidationError``-style) and its placeholders.
Issue = collections.namedtuple("Issue", "field key params")


def issue_message(issue, lang="en"):
    """Human text for an :class:`Issue` in ``lang``."""
    return t(issue.key, lang, **issue.params)


def _issue(field_name, exc_or_key, **params):
    if isinstance(exc_or_key, ValidationError):
        return Issue(field_name, exc_or_key.key, dict(exc_or_key.params))
    return Issue(field_name, exc_or_key, params)


@dataclass
class WizardState:
    lang: str = "en"
    distro: str = ""
    iso_path: str = ""
    iso_verified: bool = False       # only ever set after a real checksum check (by the page code)
    iso_check: str = ""              # last verify.* state, or "failed" (drives the chips; "" = unchecked)
    iso_unverified_ok: bool = False  # explicit opt-in to continue with an unverified ISO
    hostname: str = ""
    username: str = ""
    ssh_keys: List[str] = field(default_factory=list)
    password_hash: str = ""
    network_mode: str = "dhcp"       # "dhcp" | "static"
    address: str = ""
    gateway: str = ""
    dns: str = ""
    timezone: str = "UTC"
    keyboard: str = "us"
    fully_unattended: bool = False   # erases the TARGET machine's disk without asking
    unattended_ack: bool = False     # user acknowledged the above on the review page
    device: str = ""                 # device id such as /dev/sdb or PhysicalDrive2
    device_confirm_text: str = ""    # what the user typed in the confirmation modal
    simulation: bool = True


class WriteProgress(object):
    """Progress model for the write step (fed from ``runner.run_plan``'s ``on_step``)."""

    IDLE, RUNNING, DONE, FAILED = "idle", "running", "done", "failed"

    def __init__(self):
        self.reset()

    def reset(self):
        self.status = self.IDLE
        self.total = 0
        self.completed = 0
        self.current = ""
        self.error = ""

    def start(self, total):
        if total < 1:
            raise ValueError("a write needs at least one step")
        self.reset()
        self.status = self.RUNNING
        self.total = int(total)

    def step_started(self, description):
        self._need_running()
        self.current = description

    def step_done(self):
        self._need_running()
        self.completed = min(self.total, self.completed + 1)
        if self.completed == self.total:
            self.status = self.DONE
            self.current = ""

    def fail(self, message):
        self._need_running()
        self.status = self.FAILED
        self.error = message

    def _need_running(self):
        if self.status != self.RUNNING:
            raise RuntimeError("write is not running")

    @property
    def running(self):
        return self.status == self.RUNNING

    @property
    def succeeded(self):
        return self.status == self.DONE

    @property
    def fraction(self):
        return 0.0 if not self.total else self.completed / float(self.total)

    @property
    def percent(self):
        return int(self.fraction * 100)


# ---- validation ----------------------------------------------------------------

def confirmation_matches(expected, typed):
    """Typed confirmation: the exact text (surrounding whitespace ignored), never empty.
    Same rule as ``confirm.confirm_device``."""
    expected = (expected or "").strip()
    return bool(expected) and (typed or "").strip() == expected


def _guard(issues, field_name, fn, *args):
    try:
        return fn(*args)
    except ValidationError as exc:
        issues.append(_issue(field_name, exc))
    return None


def validate_welcome(state):
    """The welcome step is done once a known distribution is chosen."""
    if not state.distro:
        return [Issue("distro", "gui.err.distro_required", {})]
    if state.distro not in DISTROS:
        return [Issue("distro", "err.distro.unknown", {"value": state.distro})]
    return []


def validate_iso(state):
    issues = []
    if not state.distro:
        issues.append(Issue("distro", "gui.err.distro_required", {}))
    elif state.distro not in DISTROS:
        issues.append(Issue("distro", "err.distro.unknown", {"value": state.distro}))
    if not (state.iso_path or "").strip():
        issues.append(Issue("iso_path", "gui.err.iso_required", {}))
    elif not state.iso_verified and not state.iso_unverified_ok:
        issues.append(Issue("iso_verified", "gui.err.iso_unverified", {}))
    return issues


def validate_identity(state):
    issues = []
    _guard(issues, "hostname", v.validate_hostname, state.hostname)
    _guard(issues, "username", v.validate_username, state.username)
    _guard(issues, "timezone", v.validate_timezone, state.timezone)
    _guard(issues, "keyboard", v.validate_keyboard_layout, state.keyboard)
    good_keys = 0
    for i, key in enumerate(state.ssh_keys):
        if _guard(issues, "ssh_keys", v.validate_ssh_public_key, key) is not None:
            good_keys += 1
    has_hash = bool((state.password_hash or "").strip())
    if has_hash:
        _guard(issues, "password_hash", v.validate_password_hash, state.password_hash)
    if not good_keys and not has_hash and not any(i.field == "ssh_keys" for i in issues):
        issues.append(Issue("ssh_keys", "err.config.no_access", {}))
    if state.network_mode == "static":
        try:
            NetworkConfig("static", state.address.strip() or None, state.gateway.strip() or None,
                          state.dns.strip() or None)
        except ValidationError as exc:
            issues.append(_issue("address", exc))
    elif state.network_mode == "dhcp":
        if (state.dns or "").strip():
            _guard(issues, "dns", v.validate_dns_list, state.dns)
    else:
        issues.append(Issue("network_mode", "err.network.mode", {}))
    return issues


def validate_review(state):
    issues = validate_iso(state) + validate_identity(state)
    if state.fully_unattended and not state.unattended_ack:
        issues.append(Issue("unattended_ack", "gui.err.unattended_ack", {}))
    return issues


def validate_usb(state):
    issues = []
    device = (state.device or "").strip()
    if not device:
        issues.append(Issue("device", "gui.err.device_required", {}))
    elif not confirmation_matches(device, state.device_confirm_text):
        issues.append(Issue("device_confirm_text", "gui.err.device_confirm", {"device": device}))
    return issues


_VALIDATORS = {
    "welcome": validate_welcome, "iso": validate_iso, "identity": validate_identity,
    "review": validate_review, "usb": validate_usb,
}


class WizardController(object):
    """Holds the state, the current step and the gating rules."""

    def __init__(self, state=None, environ=None):
        self.state = state or WizardState()
        self._environ = environ
        self.progress = WriteProgress()
        self._index = 0
        self._listeners = []
        self.apply_simulation_lock()

    # -- simulation --------------------------------------------------------------
    @property
    def simulation_locked(self):
        """True when SERVER_BOOT_KIT_SIMULATE=1 forces simulation ON."""
        return simulation_forced(self._environ)

    def apply_simulation_lock(self):
        if self.simulation_locked:
            self.state.simulation = True

    def set_simulation(self, value):
        """Returns the effective value; the env lock wins over the request."""
        self.state.simulation = True if self.simulation_locked else bool(value)
        self._notify()
        return self.state.simulation

    # -- state -------------------------------------------------------------------
    def subscribe(self, callback):
        self._listeners.append(callback)

    def _notify(self):
        for cb in list(self._listeners):
            cb(self)

    def update(self, **fields):
        """Set state fields.  Changing the distro or ISO path clears ``iso_verified``
        (and changing the device clears its typed confirmation) unless set explicitly."""
        names = set(f.name for f in dataclasses.fields(WizardState))
        for name in fields:
            if name not in names:
                raise AttributeError("unknown wizard field %r" % name)
        st = self.state
        if ("iso_path" in fields and fields["iso_path"] != st.iso_path or
                "distro" in fields and fields["distro"] != st.distro):
            if "iso_verified" not in fields:
                st.iso_verified = False
            if "iso_check" not in fields:
                st.iso_check = ""
            if "iso_unverified_ok" not in fields:
                st.iso_unverified_ok = False
        if "device" in fields and fields["device"] != st.device and "device_confirm_text" not in fields:
            st.device_confirm_text = ""
        if "fully_unattended" in fields and not fields["fully_unattended"]:
            st.unattended_ack = False
        for name, value in fields.items():
            if name == "simulation":
                continue
            setattr(st, name, list(value) if name == "ssh_keys" else value)
        if "simulation" in fields:
            self.set_simulation(fields["simulation"])
            return
        self._notify()

    # -- navigation --------------------------------------------------------------
    @property
    def step(self):
        return STEPS[self._index]

    @property
    def index(self):
        return self._index

    def issues(self, step=None):
        step = step or self.step
        if step == "write":
            if self.progress.status == WriteProgress.FAILED:
                return [Issue("write", "gui.err.write_failed", {"reason": self.progress.error})]
            if not self.progress.succeeded:
                return [Issue("write", "gui.err.write_pending", {})]
            return []
        fn = _VALIDATORS.get(step)
        return fn(self.state) if fn else []

    def can_next(self):
        return self._index < len(STEPS) - 1 and not self.issues()

    def next(self):
        """Advance if the current step validates; returns True if it moved."""
        if not self.can_next():
            return False
        self._index += 1
        self._notify()
        return True

    def can_back(self):
        if self._index == 0 or self.step == "done":
            return False
        return not (self.step == "write" and self.progress.running)

    def back(self):
        if not self.can_back():
            return False
        self._index -= 1
        self._notify()
        return True

    def can_go_to(self, step):
        """Sidebar clicks: only to an EARLIER step, never into/out of a running or finished write."""
        if step not in STEPS:
            return False
        target = STEPS.index(step)
        if target >= self._index or self.step == "done":
            return False
        return not (self.step == "write" and self.progress.running)

    def go_to(self, step):
        if not self.can_go_to(step):
            return False
        self._index = STEPS.index(step)
        self._notify()
        return True

    def step_status(self, step):
        """'done' / 'active' / 'todo' for the sidebar (everything is done once finished)."""
        i = STEPS.index(step)
        if self.step == "done" or i < self._index:
            return "done"
        return "active" if i == self._index else "todo"

    # -- write progress ------------------------------------------------------------
    def begin_write(self, total):
        """Only from the write step, with every earlier gate still valid."""
        if self.step != "write":
            raise RuntimeError("not on the write step")
        if validate_review(self.state) or validate_usb(self.state):
            raise RuntimeError("settings are not valid")
        self.progress.start(total)
        self._notify()

    def write_step_started(self, description):
        self.progress.step_started(description)
        self._notify()

    def write_step_done(self):
        self.progress.step_done()
        self._notify()

    def write_failed(self, message):
        self.progress.fail(message)
        self._notify()
