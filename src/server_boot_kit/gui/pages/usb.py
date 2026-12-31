"""Step 5: choose the USB stick.  Device cards, Refresh, an empty-state drawing, a visible simulation switch and
the typed confirmation (DarkModal) that opens when Next is pressed.  Logic: ``gui/usb_logic.py``."""
import tkinter as tk

from .. import icons, usb_logic as L
from ..switch import Switch
from ..theme import PALETTE as P, font
from ..widgets import Card, DarkModal, RoundedButton
from ...i18n import t
from . import Page
from .iso import label

ART_W, ART_H = 220, 110


def draw_empty(cv):
    """Empty-state illustration: a dashed outline of a USB stick with a question mark."""
    cv.delete("all")
    w, h = int(cv["width"]), int(cv["height"])
    cx, cy = w // 2, h // 2
    cv.create_rectangle(cx - 70, cy - 24, cx + 20, cy + 24, outline=P["faint"], dash=(4, 4), width=2)
    cv.create_rectangle(cx + 20, cy - 14, cx + 52, cy + 14, outline=P["faint"], dash=(4, 4), width=2)
    for dy in (-6, 6):
        cv.create_rectangle(cx + 30, cy + dy - 2, cx + 44, cy + dy + 2, outline=P["border"])
    cv.create_text(cx - 25, cy, text="?", fill=P["teal"], font=font("title"))
    cv.create_oval(cx - 96, cy + 36, cx + 96, cy + 46, outline=P["border"])


class UsbPage(Page):
    key = "usb"
    lister = None                        # staticmethod-wrapped ``fn() -> [Device]``: tests/screenshots inject fakes
    asker = None                         # optional ``fn(device_id, detail) -> typed text or None`` (tests)

    def build_body(self, body):
        sh, lang = self.shell, self.lang
        if getattr(sh, "usb_ctl", None) is None:             # survives a language rebuild
            sh.usb_ctl = L.UsbController(self.ctl, UsbPage.lister)
        self.uc = sh.usb_ctl
        top = tk.Frame(body, bg=P["bg"])
        top.pack(fill="x")
        self.refresh_btn = RoundedButton(top, t("gui.usb.refresh", lang), self.on_refresh_click, icon="usb",
                                         kind="secondary", width=140, height=34)
        self.refresh_btn.pack(side="left")
        self.sim_label = label(top, "", wraplength=420)
        self.sim_label.pack(side="right")
        self.sim = Switch(top, self.ctl.state.simulation, self.ctl.set_simulation, self.ctl.simulation_locked)
        self.sim.pack(side="right", padx=(8, 8))
        label(top, t("gui.usb.simulation", lang), fg=P["text"]).pack(side="right")
        self.list = tk.Frame(body, bg=P["bg"])
        self.list.pack(fill="both", expand=True, pady=(12, 0))
        self.hint = label(body, "", wraplength=620)
        self.hint.pack(fill="x", side="bottom", pady=(8, 0))
        self.note = label(body, "", wraplength=620)
        self.note.pack(fill="x", side="bottom")
        self.cards = {}
        self.uc.refresh()
        self.render()

    # -- actions -----------------------------------------------------------------------------
    def on_refresh_click(self):
        self.uc.refresh()
        self.render()
        self.shell.refresh()

    def select(self, device_id):
        if self.uc.select(device_id):
            self.on_refresh()

    def next_enabled(self):
        return self.uc.can_continue

    def before_next(self):
        """Typed confirmation: the id goes to the wizard state only after it matched exactly."""
        device_id = self.uc.begin_confirm()
        if device_id is None:
            return False
        d = next(x for x in self.uc.offered if x.id == device_id)
        c = L.make_card(d)
        detail = t("gui.usb.modal.detail", self.lang, device=c.id, size=c.size,
                   model=c.model or t("gui.usb.unknown_model", self.lang))
        typed = (self.asker or self._ask)(device_id, detail)
        return bool(typed is not None and self.uc.confirm(typed))

    def _ask(self, device_id, detail):
        lang = self.lang
        dlg = DarkModal(self.shell.root, t("gui.modal.erase_title", lang),
                        t("gui.modal.erase_text", lang) + "\n" + detail, expected=device_id,
                        prompt=t("gui.modal.type_prompt", lang, text=device_id),
                        confirm_text=t("gui.modal.confirm", lang), cancel_text=t("gui.modal.cancel", lang))
        try:
            dlg.transient(self.shell.root)
            dlg.wait_visibility()
            dlg.grab_set()
        except tk.TclError:
            pass
        dlg.wait_window()
        return dlg.var.get() if dlg.result else None

    # -- drawing -----------------------------------------------------------------------------
    def render(self):
        lang = self.lang
        for w in self.list.winfo_children():
            w.destroy()
        self.cards = {}
        cards = self.uc.cards
        if self.uc.error:
            key, params = self.uc.error
            self._empty(t("gui.usb.error", lang, reason=t(key, lang, **params)))
        elif not cards:
            self._empty(t("gui.usb.empty.hint", lang))
        for c in cards:
            self._card(c)
        self.note.configure(text=t("gui.usb.hidden", lang, n=self.uc.hidden) if self.uc.hidden else "")
        self.on_refresh()

    def _empty(self, text):
        cv = tk.Canvas(self.list, width=ART_W, height=ART_H, bg=P["bg"], highlightthickness=0)
        cv.pack(pady=(6, 0))
        draw_empty(cv)
        self.empty_canvas = cv
        tk.Label(self.list, text=t("gui.usb.empty.title", self.lang), bg=P["bg"], fg=P["text"], font=font("heading")
                 ).pack()
        label(self.list, text, wraplength=480).pack(pady=(4, 0))

    def _card(self, c):
        card = Card(self.list, padding=12, on_click=lambda i=c.id: self.select(i))
        card.pack(fill="x", pady=(0, 8))
        row = tk.Frame(card.body, bg=P["card"], cursor="hand2")
        row.pack(fill="x")
        mark = tk.Canvas(row, width=44, height=44, bg=P["card"], highlightthickness=0)
        mark.pack(side="left", padx=(0, 12))
        icons.draw(mark, "usb", 22, 22, size=30, color=P["teal"], width=2)
        text = tk.Frame(row, bg=P["card"])
        text.pack(side="left", fill="x", expand=True)
        tk.Label(text, text=c.id, bg=P["card"], fg=P["text"], font=font("heading"), anchor="w").pack(fill="x")
        sub = "%s  |  %s  |  %s" % (c.size, c.model or t("gui.usb.unknown_model", self.lang), c.bus or "?")
        tk.Label(text, text=sub, bg=P["card"], fg=P["muted"], font=font("small"), anchor="w").pack(fill="x")
        card.bind_tree()
        self.cards[c.id] = card

    def on_refresh(self):
        """Selection highlight, hint and the simulation widgets follow the controller / wizard state."""
        lang, st = self.lang, self.ctl.state
        for i, card in self.cards.items():
            card.set_selected(i == self.uc.selected)
        self.hint.configure(text=t("gui.usb.selected", lang, id=self.uc.selected) if self.uc.selected
                            else t("gui.usb.none_selected", lang))
        self.sim.set(st.simulation, self.ctl.simulation_locked)
        key = "locked" if self.ctl.simulation_locked else ("on" if st.simulation else "off")
        self.sim_label.configure(text=t("gui.usb.sim." + key, lang), fg=P["warn"] if st.simulation else P["error"])

    def on_enter(self):
        self.uc.refresh()
        self.render()
