"""Step 4: review.  Summary cards, the answer file (read-only, highlighted, secrets masked) and the
\"fully unattended\" opt-in (default OFF).  Thin tk layer: logic lives in ``gui/review_logic.py``."""
import tkinter as tk

from .. import review_logic as L
from ..theme import PALETTE as P, font
from ..widgets import Card, StatusChip
from ...i18n import t
from . import Page
from .iso import label

TAG_COLORS = {"comment": P["faint"], "section": P["violet"], "key": P["teal"], "string": P["ok"],
              "mask": P["warn"], "number": "#7fb8ff"}


def _check(parent, text, var, command, fg=None):
    return tk.Checkbutton(parent, text=text, variable=var, command=command, bg=P["bg"], fg=fg or P["text"],
                          selectcolor=P["card"], activebackground=P["bg"], activeforeground=P["teal"],
                          font=font("small"), anchor="w", justify="left", highlightthickness=0, bd=0, wraplength=560)


class ReviewPage(Page):
    key = "review"

    def build_body(self, body):
        lang = self.lang
        self.rc = L.ReviewController(self.ctl)
        self.cards_row = tk.Frame(body, bg=P["bg"])
        self.cards_row.pack(fill="x")
        self.cards = {}
        for i, name in enumerate(("distro", "iso", "identity", "network")):
            card = Card(self.cards_row, padding=10)
            card.grid(row=0, column=i, sticky="nsew", padx=(0, 8) if i < 3 else 0)
            self.cards_row.columnconfigure(i, weight=1, uniform="rc")
            tk.Label(card.body, text=t("gui.review.card." + name, lang), bg=P["card"], fg=P["muted"],
                     font=font("small"), anchor="w").pack(fill="x")
            chip = StatusChip(card.body, "", "info", bg=P["card"])
            chip.pack(anchor="w", pady=(4, 2))
            lines = tk.Label(card.body, bg=P["card"], fg=P["text"], font=font("small"), anchor="w",
                             justify="left", wraplength=140)
            lines.pack(fill="x")
            self.cards[name] = (chip, lines)
        # unattended opt-in (default OFF) + red warning
        st = self.ctl.state
        self.un_var, self.ack_var = tk.BooleanVar(value=st.fully_unattended), tk.BooleanVar(value=st.unattended_ack)
        opt = tk.Frame(body, bg=P["bg"])
        opt.pack(fill="x", pady=(10, 0))
        self.un_check = _check(opt, t("gui.review.unattended", lang), self.un_var, self.on_unattended)
        self.un_check.pack(fill="x")
        self.un_note = label(opt, t("gui.review.unattended.off", lang), wraplength=560)
        self.un_note.pack(fill="x", padx=(22, 0))
        self.warn = tk.Label(opt, text=t("gui.review.unattended.warn", lang), bg=P["error"], fg="#ffffff",
                             font=font("small"), anchor="w", justify="left", wraplength=560, padx=10, pady=6)
        self.ack_check = _check(opt, t("gui.review.unattended.ack", lang), self.ack_var, self.on_ack, fg=P["error"])
        label(body, t("gui.review.answer", lang)).pack(fill="x", pady=(10, 2))
        box = tk.Frame(body, bg=P["bg"])
        box.pack(fill="both", expand=True)
        self.text = tk.Text(box, height=8, wrap="none", bg=P["card"], fg=P["text"], relief="flat", font=font("mono"),
                            highlightthickness=1, highlightbackground=P["border"], insertbackground=P["card"],
                            state="disabled")
        bar = tk.Scrollbar(box, command=self.text.yview)
        self.text.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        self.text.pack(side="left", fill="both", expand=True)
        for tag, color in TAG_COLORS.items():
            self.text.tag_configure(tag, foreground=color)
        self.render()

    def on_unattended(self):
        self.rc.set_unattended(self.un_var.get())
        self.render()

    def on_ack(self):
        self.rc.set_ack(self.ack_var.get())

    def render(self):
        st, lang = self.ctl.state, self.lang
        self.un_var.set(st.fully_unattended)
        self.ack_var.set(st.unattended_ack)
        if st.fully_unattended:
            self.un_note.pack_forget()
            self.warn.pack(fill="x", pady=(4, 2), padx=(22, 0))
            self.ack_check.pack(fill="x", padx=(22, 0))
        else:
            self.warn.pack_forget()
            self.ack_check.pack_forget()
            self.un_note.pack(fill="x", padx=(22, 0))
        for card in L.summary_cards(st):
            chip, lines = self.cards[card.key]
            text = [t(k, lang, **p) for k, p in card.lines]
            if card.key == "iso" and text:
                chip.set(card.kind, text[0])
                text = text[1:]
            else:
                chip.pack_forget()
            lines.configure(text="\n".join(text))
        content, err = self.rc.render()
        if err is not None:
            content = "# " + t("gui.review.error", lang, reason=err.message(lang))
        self.text.configure(state="normal")
        self.text.delete("1.0", "end")
        self.text.insert("1.0", content)
        if err is None:
            for tag, line, a, b in L.highlight(content):
                self.text.tag_add(tag, "%d.%d" % (line, a), "%d.%d" % (line, b))
        self.text.configure(state="disabled")

    def on_enter(self):
        self.render()
