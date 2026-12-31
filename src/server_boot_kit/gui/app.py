"""GUI main window (step 2B-1a): sidebar, animated page container, gated Back/Next, ES/EN and simulation switches.

``launch()`` never raises for a missing tkinter or display: it prints a clear
message and returns a non-zero exit code so the CLI remains usable.
"""
import base64
import sys

from ..errors import EXIT_OK, EXIT_USAGE
from ..i18n import LANGS, t
from .wizard import STEPS, WizardController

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
    def __init__(self, tk, root, controller=None, lang="en", pulse=True, animate=True):
        self.tk, self.root, self.lang, self.pulse, self.animate = tk, root, lang, pulse, animate
        self.ctl = controller or WizardController()
        self.ctl.state.lang = lang
        self.pages, self.current = {}, None
        self.ui = None
        self.built = False
        from . import theme
        theme.configure_style(root)
        root.geometry("1000x640")
        root.minsize(900, 600)
        set_window_icon(tk, root)
        root.bind("<Return>", lambda e: self._key(e, self.go_next), add="+")
        root.bind("<Escape>", lambda e: self._key(e, self.go_back), add="+")
        self.ctl.subscribe(self._on_change)
        self.build()

    # -- construction ------------------------------------------------------------
    def build(self):
        """(Re)build all widgets; the controller (and so every choice) survives a language switch."""
        from . import theme, widgets
        from .pages import build_pages
        from .switch import Segmented, Switch
        from .transition import PageContainer
        tk, lang, P = self.tk, self.lang, theme.PALETTE
        self.built = False
        if self.ui is not None:
            self.ui.destroy()
        self.root.title(t("gui.window.title", lang))
        self.ui = tk.Frame(self.root, bg=P["bg"])
        self.ui.pack(fill="both", expand=True)
        self.sidebar = widgets.StepSidebar(
            self.ui, [(s, t("gui.step." + s, lang), STEP_ICONS[s]) for s in STEPS],
            on_select=self.ctl.go_to, title=t("app.name", lang), pulse=self.pulse)
        self.sidebar.pack(side="left", fill="y")
        self.sidebar.set_logo(logo_photo(tk, self.root, 40))
        main = tk.Frame(self.ui, bg=P["bg"])
        main.pack(side="left", fill="both", expand=True, padx=36, pady=(18, 28))
        top = tk.Frame(main, bg=P["bg"])
        top.pack(side="top", fill="x", pady=(0, 14))
        self.sim_switch = Switch(top, self.ctl.state.simulation, self.ctl.set_simulation, self.ctl.simulation_locked)
        self.sim_switch.pack(side="left")
        tk.Label(top, text=t("gui.top.simulation", lang), bg=P["bg"], fg=P["muted"],
                 font=theme.font("small")).pack(side="left", padx=(8, 10))
        self.chip = widgets.StatusChip(top, "", "ok")
        self.chip.pack(side="left")
        self.lang_switch = Segmented(top, LANGS, lang, self.set_lang)
        self.lang_switch.pack(side="right")
        bar = tk.Frame(main, bg=P["bg"])
        bar.pack(side="bottom", fill="x", pady=(14, 0))
        self.next_btn = widgets.RoundedButton(bar, t("gui.nav.next", lang), self.go_next, icon="arrow", width=150)
        self.next_btn.pack(side="right")
        self.back_btn = widgets.RoundedButton(bar, t("gui.nav.back", lang), self.go_back, kind="secondary", width=120)
        self.back_btn.pack(side="right", padx=(0, 10))
        self.container = PageContainer(main, animate=self.animate)
        self.container.pack(side="top", fill="both", expand=True)
        self.pages = build_pages(self, self.container)
        self.current = None
        self.built = True
        self._show(self.ctl.step, 1, animate=False)
        self.refresh()

    # -- behaviour ---------------------------------------------------------------
    def _key(self, event, action):
        from .widgets import RoundedButton
        if isinstance(event.widget, (RoundedButton, self.tk.Text)):
            return                       # a focused button handles Enter itself; Text needs Enter/Esc
        action()

    def go_next(self):
        page = self.pages[self.ctl.step]
        return bool(page.next_enabled() and page.before_next() and self.ctl.next())

    def go_back(self):
        return self.ctl.back()

    def set_lang(self, lang):
        if lang != self.lang and lang in LANGS:
            self.lang = self.ctl.state.lang = lang
            self.build()

    def _on_change(self, ctl):
        if not self.built:
            return
        if ctl.step != self.current:
            self._show(ctl.step, 1 if STEPS.index(ctl.step) > STEPS.index(self.current) else -1)
        self.refresh()

    def _show(self, step, direction, animate=True):
        if self.current is not None:
            self.pages[self.current].on_leave()
        self.current = step
        page = self.pages[step]
        page.on_enter()
        self.container.animate = self.animate and animate
        self.container.show(page.frame, direction)

    def refresh(self):
        c, lang = self.ctl, self.lang
        self.sidebar.set_status(dict((s, c.step_status(s)) for s in STEPS))
        self.next_btn.set_enabled(self.pages[c.step].next_enabled())
        self.back_btn.set_enabled(c.can_back())
        self.sim_switch.set(c.state.simulation, c.simulation_locked)
        if c.simulation_locked:
            self.chip.set("warn", t("gui.chip.simulation_locked", lang))
        elif c.state.simulation:
            self.chip.set("warn", t("gui.chip.simulation", lang))
        else:
            self.chip.set("error", t("gui.chip.live", lang))
        self.pages[c.step].on_refresh()


def launch(lang="en", environ=None, exit_after=None, animate=True):
    """Open the GUI shell.  Returns 0, or 2 (with a message on stderr) without tkinter/display."""
    try:
        tk, root = load_tk()
    except RuntimeError as exc:
        print(fallback_message(str(exc), lang), file=sys.stderr)
        return EXIT_USAGE
    try:
        Shell(tk, root, WizardController(environ=environ), lang, animate=animate)
        if exit_after:
            root.after(int(exit_after * 1000), root.destroy)
        root.mainloop()
    finally:
        try:
            root.destroy()
        except Exception:
            pass
    return EXIT_OK


def main(argv=None, lang="en"):
    return launch(lang)
