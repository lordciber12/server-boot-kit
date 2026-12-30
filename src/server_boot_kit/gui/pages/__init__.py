"""Wizard pages.  ``Page`` is the base class; ``build_pages`` maps every step to a page."""
import tkinter as tk

from ..theme import PALETTE as P, font
from ..wizard import STEPS, issue_message
from ...i18n import t


class Page(object):
    """One wizard step.  Subclasses override ``build_body`` and optionally the hooks."""

    key = ""

    def __init__(self, shell, parent):
        self.shell, self.ctl, self.lang = shell, shell.ctl, shell.lang
        self.frame = tk.Frame(parent, bg=P["bg"])
        tk.Label(self.frame, text=t("gui.page.%s.title" % self.key, self.lang), bg=P["bg"], fg=P["text"],
                 font=font("title"), anchor="w", justify="left", wraplength=640).pack(fill="x")
        tk.Label(self.frame, text=t("gui.page.%s.blurb" % self.key, self.lang), bg=P["bg"], fg=P["muted"],
                 font=font("body"), anchor="w", justify="left", wraplength=640).pack(fill="x", pady=(8, 18))
        self.body = tk.Frame(self.frame, bg=P["bg"])
        self.body.pack(fill="both", expand=True)
        self.build_body(self.body)

    def build_body(self, body):
        pass

    def on_enter(self):
        """Called after the page became the current one."""

    def on_leave(self):
        """Called just before another page replaces this one."""

    def can_advance(self):
        """Extra gate on top of the controller's validation (default: the controller decides)."""
        return not self.ctl.issues()


class PlaceholderPage(Page):
    """Minimal page for steps whose real UI arrives later."""

    def build_body(self, body):
        tk.Label(body, text=t("gui.shell.pending", self.lang), bg=P["bg"], fg=P["muted"], font=font("body"),
                 anchor="w", justify="left", wraplength=600).pack(fill="x")
        self.gate = tk.Label(body, bg=P["bg"], fg=P["warn"], font=font("small"), anchor="w",
                             justify="left", wraplength=600)
        self.gate.pack(fill="x", pady=(10, 0))

    def on_enter(self):
        issues = self.ctl.issues()
        self.gate.configure(text=t("gui.shell.blocked", self.lang, reason=issue_message(issues[0], self.lang))
                            if issues else "")


def build_pages(shell, parent):
    """One page per wizard step (welcome, iso and identity are real, the rest are placeholders)."""
    from .identity import IdentityPage
    from .iso import IsoPage
    from .welcome import WelcomePage
    real = {"welcome": WelcomePage, "iso": IsoPage, "identity": IdentityPage}
    pages = {}
    for step in STEPS:
        cls = real.get(step) or type("Placeholder_" + step, (PlaceholderPage,), {"key": step})
        pages[step] = cls(shell, parent)
    return pages
