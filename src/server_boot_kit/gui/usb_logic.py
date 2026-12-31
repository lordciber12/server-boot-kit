"""USB page logic (step 2B-2a).  Pure Python, NO tkinter: testable headless.

Only devices that ``devices.eligible_devices`` accepts are ever offered (system disks and fixed disks are
filtered out and cannot be selected).  Nothing is preselected.  The typed confirmation must equal the exact
device id (``wizard.confirmation_matches``); only after it matched is it written to the wizard state.
There is deliberately no "yes", "all" or "yes to all": any other text is refused.
"""
import collections
import sys

from .. import devices as dev
from ..errors import ValidationError
from .wizard import confirmation_matches

DeviceCard = collections.namedtuple("DeviceCard", "id size model bus")


def human_size(n):
    """``14.9 GB`` style size (decimal units, as printed on the sticks)."""
    n = float(n or 0)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1000 or unit == "TB":
            return ("%d %s" % (n, unit)) if unit == "B" else "%.1f %s" % (n, unit)
        n /= 1000.0


def make_card(d):
    name = " ".join(x for x in (d.vendor, d.model) if x)
    return DeviceCard(d.id, human_size(d.size), name, (d.transport or ("removable" if d.removable else "")).upper())


def default_platform():
    return "windows" if sys.platform.startswith("win") else "linux"


def real_lister():
    """Read-only listing (lsblk / PowerShell) of the running machine."""
    return dev.list_devices(default_platform())


class UsbController(object):
    """``lister`` returns a list of ``devices.Device``; injectable so tests and screenshots use fake devices."""

    def __init__(self, ctl, lister=None):
        self.ctl = ctl
        self.lister = lister or real_lister
        self.devices = []            # everything the lister returned
        self.offered = []            # the safe, removable subset (what the cards show)
        self.error = None            # ``(i18n key, params)`` when listing failed
        self.loaded = False
        self.selected = ""

    # -- listing ----------------------------------------------------------------------------
    def refresh(self):
        """Re-list devices.  A selection that vanished (or became ineligible) is dropped, with its confirmation."""
        self.error = None
        try:
            self.devices = list(self.lister())
        except ValidationError as exc:           # OperationError is a subclass
            self.devices, self.error = [], (exc.key, dict(exc.params))
        self.loaded = True
        self.offered = dev.eligible_devices(self.devices)
        if self.selected and self.selected not in [d.id for d in self.offered]:
            self._set("")
        elif not self.selected and self.ctl.state.device:
            self._set("")                       # nothing is ever preselected, not even from an older state
        return self.offered

    @property
    def cards(self):
        return [make_card(d) for d in self.offered]

    @property
    def hidden(self):
        """How many listed disks were NOT offered (system / fixed / unavailable)."""
        return len(self.devices) - len(self.offered)

    # -- selection ---------------------------------------------------------------------------
    def _set(self, device_id):
        self.selected = device_id
        self.ctl.update(device=device_id, device_confirm_text="")

    def select(self, device_id):
        """Select an OFFERED device.  Anything else (system disk, unknown id, empty) is refused."""
        if device_id not in [d.id for d in self.offered]:
            return False
        if device_id != self.selected:
            self._set(device_id)
        return True

    def clear(self):
        self._set("")

    @property
    def can_continue(self):
        """Next may be pressed (it then opens the confirmation); the state gate still needs the match."""
        return bool(self.selected) and self.selected in [d.id for d in self.offered]

    # -- typed confirmation -----------------------------------------------------------------
    def begin_confirm(self):
        """Returns the id to be typed, or None when there is nothing valid to confirm.  Drops an old confirmation."""
        if not self.can_continue:
            return None
        self.ctl.update(device_confirm_text="")
        return self.selected

    def confirm(self, typed):
        """Store the typed text in the wizard state only if it equals the selected device's id."""
        if not self.can_continue or not confirmation_matches(self.selected, typed):
            self.ctl.update(device_confirm_text="")
            return False
        self.ctl.update(device=self.selected, device_confirm_text=(typed or "").strip())
        return True
