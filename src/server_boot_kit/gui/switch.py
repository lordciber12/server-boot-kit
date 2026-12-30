"""Small header controls: an on/off ``Switch`` (can be locked) and a two-option ``Segmented`` (EN | ES)."""
import tkinter as tk

from . import anim
from .theme import PALETTE as P, font


class Switch(tk.Canvas):
    W, H = 46, 24

    def __init__(self, master, value=True, command=None, locked=False, bg=None):
        tk.Canvas.__init__(self, master, width=self.W, height=self.H, bg=bg or P["bg"], highlightthickness=0,
                           bd=0, takefocus=1)
        self.value, self.locked, self.command = bool(value), bool(locked), command
        self.bind("<ButtonRelease-1>", lambda e: self.toggle())
        self.bind("<space>", lambda e: self.toggle())
        self._draw()

    def set(self, value, locked=None):
        self.value = bool(value)
        if locked is not None:
            self.locked = bool(locked)
        self._draw()

    def toggle(self):
        """Flip unless locked; returns True if the value changed."""
        if self.locked:
            return False
        self.value = not self.value
        self._draw()
        if self.command:
            self.command(self.value)
        return True

    def _draw(self):
        self.delete("all")
        track = P["teal"] if self.value else P["border"]
        if self.locked:
            track = anim.blend(track, P["bg"], 0.45)
        r = self.H / 2.0
        self.create_oval(0, 0, self.H, self.H, fill=track, outline=track)
        self.create_oval(self.W - self.H, 0, self.W, self.H, fill=track, outline=track)
        self.create_rectangle(r, 0, self.W - r, self.H, fill=track, outline=track)
        x = self.W - r - 1 if self.value else r + 1
        self.create_oval(x - r + 4, 4, x + r - 4, self.H - 4, fill="#ffffff" if not self.locked else "#c9d1d9",
                         outline="")
        self.configure(cursor="arrow" if self.locked else "hand2")


class Segmented(tk.Frame):
    """Pick one of several short labels, e.g. ``Segmented(root, ["en", "es"], "en", on_change)``."""

    def __init__(self, master, options, value, command=None, bg=None):
        tk.Frame.__init__(self, master, bg=bg or P["bg"])
        self.value, self.command, self.labels = value, command, {}
        for opt in options:
            lab = tk.Label(self, text=opt.upper(), font=font("chip"), padx=9, pady=3, cursor="hand2")
            lab.pack(side="left", padx=1)
            lab.bind("<ButtonRelease-1>", lambda e, o=opt: self.select(o))
            self.labels[opt] = lab
        self._paint()

    def select(self, value):
        if value == self.value:
            return False
        self.value = value
        self._paint()
        if self.command:
            self.command(value)
        return True

    def _paint(self):
        for opt, lab in self.labels.items():
            on = opt == self.value
            lab.configure(bg=P["teal"] if on else P["card"], fg=P["on_accent"] if on else P["muted"])
