"""Step 3: hostname, admin user, SSH public keys, optional password, network, timezone, keyboard.

Thin tk layer: validation, hashing and the state commit live in ``gui/identity_logic.py``.
"""
import tkinter as tk
from tkinter import ttk

from .. import identity_logic as L
from ..theme import PALETTE as P, font
from ..widgets import RoundedButton
from ...i18n import t
from . import Page
from .iso import entry, label


class IdentityPage(Page):
    key = "identity"

    def build_body(self, body):
        lang = self.lang
        self.form = L.IdentityForm(self.ctl)
        self.vars, self.widgets = {}, {}
        left, right = tk.Frame(body, bg=P["bg"]), tk.Frame(body, bg=P["bg"])
        left.pack(side="left", fill="both", expand=True, padx=(0, 16), anchor="n")
        right.pack(side="left", fill="both", expand=True, anchor="n")
        self._field(left, "hostname", "gui.identity.hostname")
        self._field(left, "username", "gui.identity.username")
        row = tk.Frame(left, bg=P["bg"])
        row.pack(fill="x", pady=(0, 6))
        self._combo(row, "timezone", "gui.identity.timezone", L.TIMEZONES, 0)
        self._combo(row, "keyboard", "gui.identity.keyboard", L.KEYBOARDS, 1)
        row = tk.Frame(left, bg=P["bg"])
        row.pack(fill="x")
        self._field(self._cell(row, 0), "password", "gui.identity.password", show="\u2022", width=10)
        self._field(self._cell(row, 1), "password2", "gui.identity.password2", show="\u2022", width=10)
        note = tk.Frame(left, bg=P["bg"])
        note.pack(fill="x")
        self.pw_note = label(note, "", wraplength=170)
        self.pw_note.pack(side="left", fill="x", expand=True)
        self.remove_btn = RoundedButton(note, t("gui.identity.password.remove", lang), self.on_remove_password,
                                        kind="secondary", width=120, height=28)
        self._build_keys(right)
        self._build_network(right)
        self.status = label(self.frame, "", wraplength=640)
        self.status.pack(fill="x", side="bottom", before=self.body)
        self.refresh()

    # -- widgets ------------------------------------------------------------------------
    @staticmethod
    def _cell(row, col):
        cell = tk.Frame(row, bg=P["bg"])
        cell.grid(row=0, column=col, sticky="ew", padx=(0, 6) if col == 0 else 0)
        row.columnconfigure(col, weight=1, uniform="pw")
        return cell

    def _field(self, parent, name, key, show=None, width=22):
        label(parent, t(key, self.lang)).pack(fill="x", pady=(0, 1))
        var = tk.StringVar(value=getattr(self.form, name))
        e = entry(parent, var, width, show)
        e.pack(fill="x", pady=(0, 6), ipady=2)
        var.trace_add("write", lambda *a, n=name, v=var: self.changed(n, v.get()))
        self.vars[name], self.widgets[name] = var, e
        return e

    def _combo(self, parent, name, key, values, col):
        cell = tk.Frame(parent, bg=P["bg"])
        cell.grid(row=0, column=col, sticky="ew", padx=(0, 6) if col == 0 else 0)
        parent.columnconfigure(col, weight=1, uniform="tk")
        label(cell, t(key, self.lang)).pack(fill="x")
        var = tk.StringVar(value=getattr(self.form, name))
        cb = ttk.Combobox(cell, textvariable=var, values=values, width=8)
        cb.pack(fill="x")
        var.trace_add("write", lambda *a, n=name, v=var: self.changed(n, v.get()))
        self.vars[name], self.widgets[name] = var, cb

    def _build_keys(self, parent):
        label(parent, t("gui.identity.keys", self.lang)).pack(fill="x", pady=(0, 1))
        self.keys = tk.Text(parent, height=3, width=30, wrap="none", bg=P["card"], fg=P["text"],
                            insertbackground=P["teal"], relief="flat", highlightthickness=1,
                            highlightbackground=P["border"], highlightcolor=P["teal"], font=font("mono"))
        self.keys.pack(fill="x")
        self.keys.insert("1.0", self.form.keys)
        self.keys.bind("<<Modified>>", self._keys_modified)
        self.keys.edit_modified(False)
        self.widgets["keys"] = self.keys
        self.keys_status = label(parent, "", wraplength=320)
        self.keys_status.pack(fill="x", pady=(2, 6))

    def _build_network(self, parent):
        self.mode_var = tk.StringVar(value=self.form.mode)
        row = tk.Frame(parent, bg=P["bg"])
        row.pack(fill="x")
        label(row, t("gui.identity.network", self.lang) + ":").pack(side="left", padx=(0, 10))
        for m in ("dhcp", "static"):
            tk.Radiobutton(row, text=t("gui.identity." + m, self.lang), variable=self.mode_var, value=m,
                           command=lambda: self.changed("mode", self.mode_var.get()), bg=P["bg"], fg=P["text"],
                           selectcolor=P["card"], activebackground=P["bg"], activeforeground=P["teal"],
                           font=font("small"), highlightthickness=0, bd=0).pack(side="left", padx=(0, 12))
        row = tk.Frame(parent, bg=P["bg"])
        row.pack(fill="x")
        self._field(self._cell(row, 0), "address", "gui.identity.address", width=8)
        self._field(self._cell(row, 1), "gateway", "gui.identity.gateway", width=8)
        self._field(parent, "dns", "gui.identity.dns", width=20)

    # -- events -------------------------------------------------------------------------
    def _keys_modified(self, _event=None):
        if self.keys.edit_modified():
            self.keys.edit_modified(False)
            self.changed("keys", self.keys.get("1.0", "end-1c"))

    def changed(self, name, value):
        setattr(self.form, name, value)
        self.refresh(commit=True)

    def on_remove_password(self):
        self.form.clear_password()
        for n in ("password", "password2"):
            self.vars[n].set("")
        self.refresh(commit=True)

    def refresh(self, commit=False):
        """Validate live; with ``commit`` also write the good parts to the wizard state."""
        f, lang = self.form, self.lang
        errs = f.apply() if commit else f.errors()
        for name, w in self.widgets.items():
            bad = name in errs or (name == "password2" and "password" in errs)
            if w.winfo_class() in ("Entry", "Text"):
                w.configure(highlightbackground=P["error"] if bad else P["border"])
        static = f.mode == "static"
        for n in ("address", "gateway"):
            self.widgets[n].configure(state="normal" if static else "disabled")
        self._keys_text(errs)
        self.pw_note.configure(text=t("gui.identity.password.saved", lang) if f.has_hash
                               else t("gui.identity.password.hint", lang))
        if f.has_hash:
            self.remove_btn.pack(side="right")
        else:
            self.remove_btn.pack_forget()
        first = next((errs[n] for n in ("hostname", "username", "keys", "password", "password2", "mode", "address",
                                        "gateway", "dns", "timezone", "keyboard") if n in errs), None)
        text = t("gui.identity.ready", lang) if not first else (
            t("gui.identity.err.see_keys", lang) if first is errs.get("keys") else first.message(lang))
        self.status.configure(text=text, fg=P["warn"] if first else P["ok"])
        if commit:
            self.shell.refresh()

    def _keys_text(self, errs):
        lang = self.lang
        lines = L.check_keys(self.form.keys)
        bad = [k for k in lines if not k.ok]
        good = len(lines) - len(bad)
        if bad:
            k = bad[0]
            msg = k.error.message(lang)
            self.keys_status.configure(text=msg if k.error.key == "err.ssh.private_key" else
                                       t("gui.identity.keys.line", lang, n=k.number, reason=msg), fg=P["error"])
        else:
            self.keys_status.configure(text=t("gui.identity.keys.count", lang, n=good) if good
                                       else t("gui.identity.keys.none", lang), fg=P["ok"] if good else P["muted"])

    def can_advance(self):
        return self.form.can_advance()

    def on_enter(self):
        self.refresh()
