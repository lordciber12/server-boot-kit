"""Step 6: write.  Animated progress bar, step checklist, log pane, Cancel, a clear error state (missing
root/Administrator is explained, never auto-elevated) and the final success screen with the boot steps.

Thin tk layer: the plan, the worker thread and the progress model live in ``gui/write_logic.py``.
"""
import tkinter as tk

from .. import write_logic as L
from ..theme import PALETTE as P, font
from ..widgets import AnimatedProgressBar, RoundedButton
from ...i18n import t
from . import Page
from .iso import label

POLL_MS = 60
MARK = {"done": "\u2713", "active": "\u25b6", "failed": "\u2717", "todo": "\u00b7"}      # check, play, cross, dot
MARK_COLOR = {"done": P["ok"], "active": P["teal"], "failed": P["error"], "todo": P["faint"]}


def _text(parent, height, width=None):
    box = tk.Frame(parent, bg=P["bg"])
    kw = {"width": width} if width else {}
    widget = tk.Text(box, height=height, wrap="word", bg=P["card"], fg=P["text"], relief="flat", font=font("mono"),
                     highlightthickness=1, highlightbackground=P["border"], insertbackground=P["card"],
                     state="disabled", cursor="arrow", **kw)
    bar = tk.Scrollbar(box, command=widget.yview)
    widget.configure(yscrollcommand=bar.set)
    bar.pack(side="right", fill="y")
    widget.pack(side="left", fill="both", expand=True)
    return box, widget


def _set(widget, text, tags=None):
    widget.configure(state="normal")
    widget.delete("1.0", "end")
    widget.insert("end", text, tags or ())
    widget.configure(state="disabled")


class WritePage(Page):
    key = "write"
    options = {}                          # tests/screenshots: extra WriteController kwargs (pace=0.0, run=..., ...)

    def build_body(self, body):
        sh, lang = self.shell, self.lang
        if getattr(sh, "write_ctl", None) is None:                   # survives a language rebuild
            def devices():
                sh.usb_ctl.refresh()
                return sh.usb_ctl.offered
            sh.write_ctl = L.WriteController(self.ctl, devices, **WritePage.options)
        self.wc = sh.write_ctl
        self.wc.lang = lang
        self._after = None
        self._shown = None
        self._install_close_handler()

        self.mode = tk.Label(body, text="", bg=P["bg"], font=font("small"), anchor="w", justify="left",
                             wraplength=560)
        self.mode.pack(fill="x")
        self.main = tk.Frame(body, bg=P["bg"])                       # everything except the success screen
        self.main.pack(fill="both", expand=True)
        row = tk.Frame(self.main, bg=P["bg"])
        row.pack(fill="x", pady=(8, 0))
        self.bar = AnimatedProgressBar(row, width=560, height=14)
        self.bar.pack(side="left")
        self.pct = label(row, "", "body", fg=P["text"])
        self.pct.pack(side="left", padx=(10, 0))
        self.status = label(self.main, "", "body", fg=P["text"], wraplength=560)
        self.status.pack(fill="x", pady=(6, 6))
        # the buttons are packed BEFORE the expanding area so they are never clipped away on a small window
        self.btn_row = tk.Frame(self.main, bg=P["bg"])
        self.btn_row.pack(side="bottom", fill="x", pady=(8, 0))
        self.start_btn = RoundedButton(self.btn_row, "", self.on_start, width=200, height=38)
        self.start_btn.pack(side="left")
        self.cancel_btn = RoundedButton(self.btn_row, t("gui.write.cancel", lang), self.on_cancel, kind="secondary",
                                        width=120, height=38)
        self.cancel_btn.pack(side="left", padx=(10, 0))
        self.work = tk.Frame(self.main, bg=P["bg"])
        self.work.pack(side="top", fill="both", expand=True)
        self.work.columnconfigure(1, weight=1)
        self.work.rowconfigure(1, weight=1)
        label(self.work, t("gui.write.steps", lang)).grid(row=0, column=0, sticky="w")
        label(self.work, t("gui.write.log", lang)).grid(row=0, column=1, sticky="w", padx=(10, 0))
        box, self.steps_text = _text(self.work, 8, 40)
        box.grid(row=1, column=0, sticky="nsew")
        box, self.log_text = _text(self.work, 8)
        box.grid(row=1, column=1, sticky="nsew", padx=(10, 0))
        for state, color in MARK_COLOR.items():
            self.steps_text.tag_configure(state, foreground=color)
        self.steps_text.tag_configure("active_line", foreground=P["text"])
        self.result = tk.Frame(self.main, bg=P["card"], highlightthickness=1, highlightbackground=P["border"])
        # (packed on demand with side="bottom" and before=self.work, so it also never pushes the buttons out)
        self.result_title = tk.Label(self.result, bg=P["card"], font=font("heading"), anchor="w", justify="left",
                                     wraplength=540)
        self.result_title.pack(fill="x", padx=12, pady=(8, 0))
        self.result_text = tk.Label(self.result, bg=P["card"], fg=P["text"], font=font("small"), anchor="w",
                                    justify="left", wraplength=540)
        self.result_text.pack(fill="x", padx=12, pady=(2, 8))
        self.success = tk.Frame(body, bg=P["bg"])                     # filled in by _show_success
        self.render()
        if self.wc.active:
            self._schedule()

    # -- window close: never leave a worker writing in the background ------------------------------
    def _install_close_handler(self):
        root, sh = self.shell.root, self.shell
        if getattr(root, "_sbk_write_close", False):
            return
        root._sbk_write_close = True

        def close():
            wc = getattr(sh, "write_ctl", None)
            if wc is not None and wc.active:
                wc.cancel()                      # stops before the next step; the current one finishes
            root.destroy()
        try:
            root.protocol("WM_DELETE_WINDOW", close)
        except tk.TclError:
            pass

    # -- actions --------------------------------------------------------------------------------
    def on_start(self):
        if self.wc.state == L.RUNNING or self.wc.active:
            return
        self.wc.lang = self.lang
        if self.wc.start():
            self._schedule()
        self.shell.refresh()
        self.render()

    def on_cancel(self):
        self.wc.cancel()
        self.render()

    def _schedule(self):
        if self._after is None:
            try:
                self._after = self.frame.after(POLL_MS, self._tick)
            except tk.TclError:
                self._after = None

    def _tick(self):
        self._after = None
        try:
            self.wc.drain()
            self.render()
            if self.wc.active:
                self._schedule()
            else:
                self.shell.refresh()
        except tk.TclError:                       # the page was destroyed (language switch / window closed)
            pass

    def on_enter(self):
        self.wc.lang = self.lang
        self.render()

    def on_leave(self):
        """Going back after a finished/failed write drops the old result: it must not satisfy a later visit."""
        if self.ctl.step != "done":
            self.wc.discard()

    def on_refresh(self):
        self.render()

    # -- drawing ---------------------------------------------------------------------------------
    def render(self):
        wc, lang, st, pr = self.wc, self.lang, self.ctl.state, self.ctl.progress
        state = wc.state
        self.bar.set(wc.display_fraction)
        if state == L.SUCCESS:
            self._show_success()
            return
        if self._shown == "success":
            self.success.pack_forget()
            self.mode.pack(fill="x", before=self.main)
            self.main.pack(fill="both", expand=True)
        self._shown = "main"
        sim = wc.simulated if wc.simulated is not None else wc.planned_simulation
        if sim:
            self.mode.configure(fg=P["warn"], text=t("gui.write.mode.locked" if self.ctl.simulation_locked
                                                     else "gui.write.mode.sim", lang))
        else:
            self.mode.configure(fg=P["error"], text=t("gui.write.mode.real", lang, device=st.device or "?"))
        if state == L.FAILED or state == L.CANCELLED:
            self.bar.set_error()
        self.pct.configure(text=t("gui.write.percent", lang, pct=int(wc.display_fraction * 100)))
        if state == L.RUNNING:
            if wc.cancelling:
                text = t("gui.write.cancelling", lang)
            else:
                text = t("gui.write.progress", lang, n=min(pr.completed + 1, pr.total), total=pr.total,
                         step=pr.current or "...")
        else:
            text = t("gui.write.idle", lang)
        self.status.configure(text=text, fg=P["text"])
        self._render_steps(wc.items, wc.item_states())
        self._render_log()
        self._render_result()
        if state == L.RUNNING:
            self.start_btn.set_enabled(False)
        else:
            if state in (L.FAILED, L.CANCELLED):
                caption = t("gui.write.retry", lang)
            else:
                caption = t("gui.write.start" if sim else "gui.write.start_real", lang)
            self.start_btn.set_text(caption)
            self.start_btn.set_enabled(True)
        self.cancel_btn.set_enabled(state == L.RUNNING and not wc.cancelling)

    def _render_steps(self, items, states):
        key = (tuple(items), tuple(states))
        if key == getattr(self, "_steps_key", None):
            return
        self._steps_key = key
        w = self.steps_text
        w.configure(state="normal")
        w.delete("1.0", "end")
        for i, (text, s) in enumerate(zip(items, states), 1):
            w.insert("end", MARK[s] + " ", (s,))
            w.insert("end", "%d. %s\n" % (i, text), ("active_line",) if s == "active" else ())
        w.configure(state="disabled")
        if "active" in states:
            w.see("%d.0" % (states.index("active") + 1))

    def _render_log(self):
        log = self.wc.log
        if len(log) == getattr(self, "_log_len", 0):
            return
        self._log_len = len(log)
        _set(self.log_text, "\n".join(log) + "\n")
        self.log_text.see("end")

    def _render_result(self):
        wc, lang = self.wc, self.lang
        if wc.state == L.CANCELLED:
            title, color = t("gui.write.cancelled.title", lang), P["warn"]
            text = t("gui.write.cancelled.text", lang) if not wc.simulated else t("gui.write.cancelled", lang)
        elif wc.state == L.FAILED:
            info = wc.error
            color = P["error"]
            if info.kind == "privileges":
                title = t("gui.write.err.priv.title", lang)
                text = "%s\n\n%s" % (L.error_text(info, lang),
                                     t("gui.write.err.priv.windows" if info.key == "err.priv.admin"
                                       else "gui.write.err.priv.linux", lang))
            else:
                title = t({"safety": "gui.write.err.safety.title", "invalid": "gui.write.err.invalid.title"}.get(
                    info.kind, "gui.write.err.title"), lang)
                text = L.error_text(info, lang)
                if info.kind == "step":
                    text += "\n\n" + t("gui.write.err.step_hint", lang)
        else:
            self.result.pack_forget()
            return
        self.result_title.configure(text=title, fg=color)
        self.result_text.configure(text=text)
        self.result.pack(side="bottom", fill="x", pady=(8, 0), before=self.work)

    def _show_success(self):
        """Final screen: a read-only, scrollable Text (so it fits any window size and language)."""
        wc, lang = self.wc, self.lang
        key = (wc.simulated, lang)
        if self._shown == "success" and getattr(self, "_success_key", None) == key:
            return
        self._shown, self._success_key = "success", key
        self.mode.pack_forget()
        self.main.pack_forget()
        for w in self.success.winfo_children():
            w.destroy()
        which = "sim" if wc.simulated else "real"
        color = P["warn"] if wc.simulated else P["ok"]
        box, w = _text(self.success, 10)
        box.pack(fill="both", expand=True)
        w.configure(bg=P["bg"], font=font("body"), highlightthickness=0, padx=0, pady=0, spacing1=1, spacing3=1)
        w.tag_configure("title", foreground=color, font=font("heading"), spacing3=6)
        w.tag_configure("banner", background=color, foreground=P["on_accent"], lmargin1=8, lmargin2=8, rmargin=8,
                        spacing1=4, spacing3=4)
        w.tag_configure("next", foreground=P["muted"], font=font("small"), spacing1=6)
        w.tag_configure("boot", foreground=P["text"], font=font("heading"), spacing1=8, spacing3=2)
        w.tag_configure("num", foreground=P["teal"])
        w.tag_configure("step", lmargin1=0, lmargin2=26)
        w.configure(state="normal")
        w.insert("end", t("gui.write.done.%s.title" % which, lang) + "\n", ("title",))
        w.insert("end", t("gui.write.done.%s.banner" % which, lang) + "\n", ("banner",))
        if wc.simulated:
            w.insert("end", t("gui.write.done.sim.next", lang) + "\n", ("next",))
        w.insert("end", t("gui.write.done.%s.boot" % which, lang) + "\n", ("boot",))
        for i in range(1, L.BOOT_STEPS + 1):
            w.insert("end", "%d.  " % i, ("num", "step"))
            w.insert("end", t("gui.write.boot.%d" % i, lang) + "\n", ("step",))
        w.configure(state="disabled")
        self.success_text = w
        self.success.pack(fill="both", expand=True)
