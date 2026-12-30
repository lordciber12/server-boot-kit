"""GUI shell (step 2A): sidebar + step header + gated Back/Next.  The real pages come in 2B.

``launch()`` never raises for a missing tkinter or display: it prints a clear
message and returns a non-zero exit code so the CLI remains usable.
"""
import base64
import sys

from ..errors import EXIT_FAIL, EXIT_OK
from ..i18n import t
from .wizard import STEPS, WizardController, issue_message

STEP_ICONS = {"welcome": "globe", "iso": "download", "identity": "key", "review": "server",
              "usb": "usb", "write": "disk", "done": "check"}


def fallback_message(reason, lang="en"):
    return t("gui.fallback.no_gui", lang, reason=reason)


def load_tk():
    """Import tkinter and open a root window; returns (tk module, root) or raises RuntimeError
    with a short human reason (no tkinter / no display)."""
    try:
        import tkinter as tk
    except ImportError as exc:
        raise RuntimeError("tkinter is not installed: %s" % exc)
    try:
        root = tk.Tk()
    except tk.TclError as exc:
        raise RuntimeError("cannot open a display: %s" % exc)
    return tk, root


def logo_photo(tk, root, size):
    from .icon import logo_png
    return tk.PhotoImage(master=root, data=base64.b64encode(logo_png(size)).decode("ascii"))


def set_window_icon(tk, root):
    try:
        from .icon import window_icon_png
        photo = tk.PhotoImage(master=root, data=base64.b64encode(window_icon_png(64)).decode("ascii"))
        root.iconphoto(True, photo)
        root._icon_ref = photo
    except Exception:                 # icon is cosmetic; never block startup
        pass


class Shell(object):
    def __init__(self, tk, root, controller=None, lang="en", pulse=True):
        from . import theme, widgets
        self.tk, self.root, self.lang = tk, root, lang
        self.ctl = controller or WizardController()
        theme.configure_style(root)
        P = theme.PALETTE
        root.title(t("gui.window.title", lang))
        root.geometry("1000x640")
        root.minsize(900, 600)
        set_window_icon(tk, root)
        self.sidebar = widgets.StepSidebar(
            root, [(s, t("gui.step." + s, lang), STEP_ICONS[s]) for s in STEPS],
            on_select=self.ctl.go_to, title=t("app.name", lang), pulse=pulse)
        self.sidebar.pack(side="left", fill="y")
        self.sidebar.set_logo(logo_photo(tk, root, 40))
        main = tk.Frame(root, bg=P["bg"])
        main.pack(side="left", fill="both", expand=True, padx=36, pady=28)
        self.title = tk.Label(main, bg=P["bg"], fg=P["text"], font=theme.font("title"),
                              anchor="w", justify="left", wraplength=640)
        self.title.pack(fill="x")
        self.blurb = tk.Label(main, bg=P["bg"], fg=P["muted"], font=theme.font("body"),
                              anchor="w", justify="left", wraplength=640)
        self.blurb.pack(fill="x", pady=(8, 18))
        self.card = widgets.Card(main)
        self.card.pack(fill="x")
        self.note = tk.Label(self.card.body, bg=P["card"], fg=P["muted"], font=theme.font("body"),
                             anchor="w", justify="left", wraplength=600,
                             text=t("gui.shell.pending", lang))
        self.note.pack(fill="x")
        self.gate = tk.Label(self.card.body, bg=P["card"], fg=P["warn"], font=theme.font("small"),
                             anchor="w", justify="left", wraplength=600)
        self.gate.pack(fill="x", pady=(10, 0))
        self.card.bind_tree()
        self.progress = widgets.AnimatedProgressBar(main, width=480)
        self.progress.pack(anchor="w", pady=(22, 0))
        bar = tk.Frame(main, bg=P["bg"])
        bar.pack(side="bottom", fill="x")
        self.chip = widgets.StatusChip(bar, "", "ok")
        self.chip.pack(side="left")
        self.next_btn = widgets.RoundedButton(bar, t("gui.nav.next", lang), self.ctl.next,
                                              icon="arrow", width=150)
        self.next_btn.pack(side="right")
        self.back_btn = widgets.RoundedButton(bar, t("gui.nav.back", lang), self.ctl.back,
                                              kind="secondary", width=120)
        self.back_btn.pack(side="right", padx=(0, 10))
        self.ctl.subscribe(lambda _c: self.refresh())
        self.refresh()

    def refresh(self):
        c, lang = self.ctl, self.lang
        step = c.step
        self.title.configure(text=t("gui.page.%s.title" % step, lang))
        self.blurb.configure(text=t("gui.page.%s.blurb" % step, lang))
        self.sidebar.set_status(dict((s, c.step_status(s)) for s in STEPS))
        issues = c.issues()
        if issues:
            self.gate.configure(fg="#f5a524",
                                text=t("gui.shell.blocked", lang, reason=issue_message(issues[0], lang)))
        else:
            self.gate.configure(fg="#2ecc71", text=t("gui.shell.ready", lang))
        self.next_btn.set_enabled(c.can_next())
        self.back_btn.set_enabled(c.can_back())
        self.progress.set(c.progress.fraction)
        if c.simulation_locked:
            self.chip.set("warn", t("gui.chip.simulation_locked", lang))
        elif c.state.simulation:
            self.chip.set("warn", t("gui.chip.simulation", lang))
        else:
            self.chip.set("error", t("gui.chip.live", lang))


def launch(lang="en", environ=None, exit_after=None):
    """Open the GUI shell.  Returns an exit code; never raises for a missing tkinter/display."""
    try:
        tk, root = load_tk()
    except RuntimeError as exc:
        print(fallback_message(str(exc), lang), file=sys.stderr)
        return EXIT_FAIL
    try:
        Shell(tk, root, WizardController(environ=environ), lang)
        if exit_after:
            root.after(int(exit_after * 1000), root.destroy)
        root.mainloop()
    finally:
        try:
            root.destroy()
        except Exception:
            pass
    return EXIT_OK


def main(argv=None):
    return launch()
