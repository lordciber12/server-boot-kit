"""Step 1: choose the distribution (4 cards with drawn marks, hover glow, selection kept in the controller)."""
import tkinter as tk

from .. import distro_icons, icons
from ..theme import PALETTE as P, font
from ..widgets import Card
from ...answerfiles import DISTROS
from ...i18n import t
from . import Page

ICON = 56


class WelcomePage(Page):
    key = "welcome"

    def build_body(self, body):
        tk.Label(body, text=t("gui.welcome.hint", self.lang), bg=P["bg"], fg=P["text"], font=font("heading"),
                 anchor="w").pack(fill="x", pady=(0, 12))
        grid = tk.Frame(body, bg=P["bg"])
        grid.pack(fill="x")
        self.cards, self.marks = {}, {}
        for i, key in enumerate(DISTROS):
            card = Card(grid, padding=14, on_click=lambda k=key: self.select(k))
            card.grid(row=i // 2, column=i % 2, sticky="nsew", padx=(0, 14) if i % 2 == 0 else 0, pady=(0, 14))
            row = tk.Frame(card.body, bg=P["card"], cursor="hand2")
            row.pack(fill="x")
            mark = tk.Canvas(row, width=ICON + 8, height=ICON + 8, bg=P["card"], highlightthickness=0)
            mark.pack(side="left", padx=(0, 14))
            text = tk.Frame(row, bg=P["card"])
            text.pack(side="left", fill="x", expand=True)
            tk.Label(text, text=t("gui.welcome.%s.name" % key, self.lang), bg=P["card"], fg=P["text"],
                     font=font("heading"), anchor="w").pack(fill="x")
            tk.Label(text, text=t("gui.welcome.%s.desc" % key, self.lang), bg=P["card"], fg=P["muted"],
                     font=font("small"), anchor="w", justify="left", wraplength=210).pack(fill="x", pady=(4, 0))
            card.configure(cursor="hand2")
            card.bind_tree()
            self.cards[key], self.marks[key] = card, mark
        grid.columnconfigure(0, weight=1, uniform="c")
        grid.columnconfigure(1, weight=1, uniform="c")
        self.chosen = tk.Label(body, bg=P["bg"], fg=P["teal"], font=font("body"), anchor="w")
        self.chosen.pack(fill="x")
        self.redraw()

    def select(self, key):
        self.ctl.update(distro=key)       # notifies the shell, which refreshes Next
        self.redraw()

    def redraw(self):
        """Repaint marks and selection state from the controller (the single source of truth)."""
        chosen = self.ctl.state.distro
        for key, card in self.cards.items():
            mark = self.marks[key]
            mark.delete("all")
            distro_icons.draw(mark, key, (ICON + 8) / 2, (ICON + 8) / 2, ICON, bg=P["card"])
            if key == chosen:
                mark.create_oval(ICON - 12, 0, ICON + 6, 18, fill=P["violet"], outline=P["card"], width=2)
                icons.draw(mark, "check", ICON - 3, 9, size=10, color="#ffffff", width=2)
            card.set_selected(key == chosen)
        self.chosen.configure(text=t("gui.welcome.selected", self.lang,
                                     name=t("gui.welcome.%s.name" % chosen, self.lang)) if chosen in self.cards else "")

    def on_enter(self):
        self.redraw()
