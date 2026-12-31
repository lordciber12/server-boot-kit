"""Step 2: choose the ISO (download or local file), with progress, chips and the unverified opt-in.

Thin tk layer: all decisions live in ``gui/iso_logic.py`` (``IsoController``).
"""
import tkinter as tk
from tkinter import filedialog

from .. import iso_logic as L
from ..theme import PALETTE as P, font
from ..widgets import AnimatedProgressBar, RoundedButton, StatusChip
from ...i18n import t
from . import Page

POLL_MS = 100


def entry(parent, var, width=48, show=None):
    e = tk.Entry(parent, textvariable=var, width=width, show=show or "", bg=P["card"], fg=P["text"],
                 insertbackground=P["teal"], relief="flat", highlightthickness=1, highlightbackground=P["border"],
                 highlightcolor=P["teal"], font=font("body"), disabledbackground=P["surface"],
                 disabledforeground=P["faint"])
    return e


def label(parent, text, role="small", fg=None, **kw):
    return tk.Label(parent, text=text, bg=P["bg"], fg=fg or P["muted"], font=font(role), anchor="w",
                    justify="left", **kw)


class IsoPage(Page):
    key = "iso"

    def build_body(self, body):
        sh, lang = self.shell, self.lang
        if getattr(sh, "iso_ctl", None) is None:        # survives a language rebuild (a download may be running)
            sh.iso_ctl = L.IsoController(self.ctl)
        self.ic = sh.iso_ctl
        self._after = None
        self.mode_var = tk.StringVar(value=self.ic.mode)
        modes = tk.Frame(body, bg=P["bg"])
        modes.pack(fill="x")
        self.mode_buttons = {}
        for m in ("download", "local"):
            rb = tk.Radiobutton(modes, text=t("gui.iso.mode." + m, lang), variable=self.mode_var, value=m,
                                command=self.on_mode, bg=P["bg"], fg=P["text"], selectcolor=P["card"],
                                activebackground=P["bg"], activeforeground=P["teal"], font=font("body"),
                                highlightthickness=0, bd=0)
            rb.pack(side="left", padx=(0, 22))
            self.mode_buttons[m] = rb
        self.panel = tk.Frame(body, bg=P["bg"])
        self.panel.pack(fill="x", pady=(8, 0))
        self._build_download(tk.Frame(self.panel, bg=P["bg"]))
        self._build_local(tk.Frame(self.panel, bg=P["bg"]))
        self._build_progress(body)
        self.frame.bind("<Destroy>", self._destroyed, add="+")
        self.on_mode()
        self.render()
        if self.ic.running:
            self._schedule()

    # -- panels ---------------------------------------------------------------------------
    def _build_download(self, f):
        self.dl_frame = f
        self.dl_hint = label(f, "", wraplength=620)
        self.dl_hint.pack(fill="x")
        label(f, t("gui.iso.fingerprint", self.lang)).pack(fill="x", pady=(6, 2))
        self.fp_var = tk.StringVar()
        self.fp_entry = entry(f, self.fp_var, 60)
        self.fp_entry.pack(fill="x")
        row = tk.Frame(f, bg=P["bg"])
        row.pack(fill="x", pady=(8, 0))
        self.dl_btn = RoundedButton(row, t("gui.iso.btn.download", self.lang), self.on_download, icon="download",
                                    width=210, height=38)
        self.dl_btn.pack(side="left")
        self.cancel_btn = RoundedButton(row, t("gui.iso.btn.cancel", self.lang), self.on_cancel, kind="secondary",
                                        width=120, height=38)
        self.cancel_btn.pack(side="left", padx=(10, 0))

    def _build_local(self, f):
        self.local_frame = f
        label(f, t("gui.iso.local.path", self.lang)).pack(fill="x", pady=(0, 2))
        row = tk.Frame(f, bg=P["bg"])
        row.pack(fill="x")
        self.path_var = tk.StringVar(value=self.ctl.state.iso_path)
        self.path_entry = entry(row, self.path_var, 50)
        self.path_entry.pack(side="left", fill="x", expand=True, ipady=3)
        self.browse_btn = RoundedButton(row, t("gui.iso.btn.browse", self.lang), self.on_browse, kind="secondary",
                                        width=140, height=34)
        self.browse_btn.pack(side="left", padx=(8, 0))
        label(f, t("gui.iso.local.hash", self.lang)).pack(fill="x", pady=(6, 2))
        row = tk.Frame(f, bg=P["bg"])
        row.pack(fill="x")
        self.hash_var = tk.StringVar()
        self.hash_entry = entry(row, self.hash_var, 50)
        self.hash_entry.pack(side="left", fill="x", expand=True, ipady=3)
        self.use_btn = RoundedButton(row, t("gui.iso.btn.verify", self.lang), self.on_use_local, width=140, height=34)
        self.use_btn.pack(side="left", padx=(8, 0))

    def _build_progress(self, body):
        lang = self.lang
        self.phase = label(body, "", "body", fg=P["text"])
        self.phase.pack(fill="x", pady=(6, 2))
        self.bar = AnimatedProgressBar(body, width=620, height=14)
        self.bar.pack(anchor="w")
        self.detail = label(body, "")                      # shown only while a job runs (see render)
        self.chips_row = tk.Frame(body, bg=P["bg"])
        self.chips_row.pack(fill="x", pady=(5, 0))
        self.chips = []
        self.error = label(body, "", fg=P["error"], wraplength=620)
        self.error.pack(fill="x", pady=(2, 0))
        self.opt_var = tk.BooleanVar(value=self.ctl.state.iso_unverified_ok)
        self.opt = tk.Checkbutton(body, text=t("gui.iso.optin", lang), variable=self.opt_var, command=self.on_optin,
                                  bg=P["bg"], fg=P["text"], selectcolor=P["card"], activebackground=P["bg"],
                                  activeforeground=P["teal"], font=font("small"), anchor="w", highlightthickness=0,
                                  bd=0)
        self.opt.pack(fill="x", pady=(4, 0))
        self.banner = tk.Label(body, text=t("gui.iso.banner", lang), bg=P["error"], fg="#ffffff", font=font("small"),
                               anchor="w", justify="left", wraplength=600, padx=10, pady=6)

    # -- actions --------------------------------------------------------------------------
    def on_mode(self):
        self.ic.set_mode(self.mode_var.get())
        self.mode_var.set(self.ic.mode)
        for f in (self.dl_frame, self.local_frame):
            f.pack_forget()
        (self.dl_frame if self.ic.mode == "download" else self.local_frame).pack(fill="x")
        self.render()

    def on_download(self):
        if self.ic.start_download(self.fp_var.get()):
            self._schedule()
        self.render()

    def on_cancel(self):
        self.ic.cancel()

    def on_browse(self):
        path = filedialog.askopenfilename(title=t("gui.iso.local.dialog", self.lang),
                                          filetypes=[("ISO", "*.iso"), ("*", "*")])
        if path:
            self.path_var.set(path)

    def on_use_local(self):
        if self.ic.start_local(self.path_var.get(), self.hash_var.get()):
            self._schedule()
        self.render()

    def on_optin(self):
        self.opt_var.set(self.ic.set_unverified_ok(self.opt_var.get()))
        self.render()

    # -- polling + drawing ------------------------------------------------------------------
    def _schedule(self):
        if self._after is None:
            self._after = self.frame.after(POLL_MS, self._tick)

    def _tick(self):
        self._after = None
        try:
            self.ic.poll()
            self.render()
        except tk.TclError:                     # widgets destroyed by a rebuild: the new page takes over
            return
        if self.ic.running:
            self._schedule()

    def _destroyed(self, event):
        if event.widget is self.frame and self._after is not None:
            try:
                self.frame.after_cancel(self._after)
            except tk.TclError:
                pass
            self._after = None

    def on_enter(self):
        self.render()

    def render(self):
        ic, st, lang = self.ic, self.ctl.state, self.lang
        self.dl_hint.configure(text=t("gui.iso.download.hint", lang,
                                      name=t("gui.welcome.%s.name" % st.distro, lang) if st.distro else "?"))
        busy = ic.running
        if busy:
            self.detail.pack(fill="x", pady=(3, 0), after=self.bar)
        else:
            self.detail.pack_forget()
        self.dl_btn.set_enabled(not busy and bool(st.distro))
        self.cancel_btn.set_enabled(busy)
        self.use_btn.set_enabled(not busy)
        self.browse_btn.set_enabled(not busy)
        self._render_progress()
        for c in self.chips:
            c.destroy()
        self.chips = []
        for kind, key in ([] if busy else ic.chips()):
            chip = StatusChip(self.chips_row, t(key, lang), kind)
            chip.pack(side="left", padx=(0, 8))
            self.chips.append(chip)
        err = ic.error
        self.error.configure(text=L.shorten_hashes(err.message(lang)) if err and not busy else "")
        if ic.status == ic.CANCELLED:
            self.error.configure(text=t("gui.iso.status.cancelled", lang), fg=P["warn"])
        else:
            self.error.configure(fg=P["error"])
        self.opt_var.set(st.iso_unverified_ok)
        can = ic.can_opt_unverified()
        self.opt.configure(state="normal" if can else "disabled")
        if ic.banner_visible():
            self.banner.pack(fill="x", pady=(4, 0))
        else:
            self.banner.pack_forget()

    def _render_progress(self):
        ic, lang = self.ic, self.lang
        snap = ic.snapshot
        if not ic.running:
            self.bar.set_indeterminate(False)
            self.phase.configure(text=t("gui.iso.file", lang, path=self.ctl.state.iso_path)
                                 if self.ctl.state.iso_path else "")
            self.detail.configure(text="")
            chips = ic.chips()
            if ic.status == ic.FAILED and chips and chips[0][0] == "error":
                self.bar.set(1.0)
                self.bar.set_error()                     # full red bar: the check itself failed
            elif ic.status == ic.DONE or self.ctl.state.iso_verified:
                self.bar.set(1.0)
            elif ic.status in (ic.FAILED, ic.CANCELLED):
                self.bar.set(0.0)
            return
        phase = snap.phase if snap else "resolve"
        self.phase.configure(text=t("gui.iso.phase." + phase, lang))
        if snap is None or snap.total is None:
            self.bar.set_indeterminate(True)
            self.detail.configure(text=t("gui.iso.progress.unknown", lang, done=L.format_size(snap.done if snap else 0),
                                         speed=L.format_speed(snap.speed if snap else 0)) if snap else "")
            return
        self.bar.set_indeterminate(False)
        self.bar.set(snap.fraction)
        self.detail.configure(text=t("gui.iso.progress", lang, done=L.format_size(snap.done),
                                     total=L.format_size(snap.total), speed=L.format_speed(snap.speed),
                                     eta=L.format_eta(snap.eta)))
