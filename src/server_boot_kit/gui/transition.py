"""Page container with a simple slide transition (both pages move; no alpha needed)."""
import time
import tkinter as tk

from . import anim
from .theme import PALETTE as P


def slide_positions(progress, direction=1):
    """(new_relx, old_relx) for an eased ``progress`` in 0..1; direction 1 = forward (slide left)."""
    p = anim.ease_in_out_cubic(anim.clamp(progress))
    return direction * (1.0 - p), -direction * p


class PageContainer(tk.Frame):
    DURATION = 0.24

    def __init__(self, master, animate=True):
        tk.Frame.__init__(self, master, bg=P["bg"])
        self.animate = animate
        self.current = self._old = self._job = None
        self.transitioning = False

    def show(self, frame, direction=1):
        """Make ``frame`` (a child of this container) the visible page."""
        self._finish()
        old, self.current = self.current, frame
        if old is frame:
            return
        if old is None or not self.animate:
            if old is not None:
                old.place_forget()
            frame.place(relx=0, rely=0, relwidth=1, relheight=1)
            return
        self._old, self._dir, self._t0 = old, direction, time.monotonic()
        self.transitioning = True
        self._step()

    def _step(self):
        self._job = None
        try:
            p = (time.monotonic() - self._t0) / self.DURATION
            if p >= 1.0:
                return self._finish()
            new_x, old_x = slide_positions(p, self._dir)
            self.current.place(relx=new_x, rely=0, relwidth=1, relheight=1)
            self._old.place(relx=old_x, rely=0, relwidth=1, relheight=1)
            self._job = self.after(16, self._step)
        except tk.TclError:
            self.transitioning = False

    def _finish(self):
        if self._job is not None:
            self.after_cancel(self._job)
            self._job = None
        if self._old is not None:
            self._old.place_forget()
            self._old = None
        if self.current is not None:
            self.current.place(relx=0, rely=0, relwidth=1, relheight=1)
        self.transitioning = False
