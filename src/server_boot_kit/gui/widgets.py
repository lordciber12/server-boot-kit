"""Custom widgets drawn on tk Canvases: modern dark look with smooth animation.

Needs tkinter (and a display to construct widgets).  Animation maths lives in
``anim`` and the state machine in ``wizard`` so those stay testable headless.
"""
import math
import time
import tkinter as tk
from tkinter import font as tkfont

from . import anim, icons
from .icons import rounded_points
from .theme import PALETTE as P, font
from .wizard import confirmation_matches

FRAME_MS = 16
KIND_COLORS = {"ok": P["ok"], "warn": P["warn"], "error": P["error"], "info": P["info"]}


def fill_gradient_rrect(canvas, x0, y0, x1, y1, r, c_left, c_right, tags=(), step=2, shade=None):
    """Rounded rectangle with a horizontal gradient, built from thin vertical lines.

    ``shade(t)`` may return 0..1 to mix white into the slice at fraction ``t`` (shimmer)."""
    w, h = x1 - x0, y1 - y0
    if w <= 0 or h <= 0:
        return
    r = max(0.0, min(r, h / 2.0, w / 2.0))
    x = x0
    while x < x1:
        xc = min(x + step / 2.0, x1)
        t = (xc - x0) / w
        d = max(x0 + r - xc, xc - (x1 - r), 0.0)
        half = h / 2.0 - r + math.sqrt(max(r * r - d * d, 0.0)) if r else h / 2.0
        col = anim.blend(c_left, c_right, t)
        if shade:
            col = anim.blend(col, "#ffffff", shade(t))
        cy = (y0 + y1) / 2.0
        canvas.create_line(x + step / 2.0, cy - half, x + step / 2.0, cy + half, fill=col,
                           width=step + 0.6, tags=tags)
        x += step


class _Animated(object):
    """Frame loop mixin: subclasses implement ``_advance(dt) -> bool`` (True = keep going) and ``_draw()``."""

    _interval = FRAME_MS

    def _init_anim(self):
        self._anim_running = False
        self._anim_last = 0.0

    def _wake(self):
        if not self._anim_running:
            self._anim_running = True
            self._anim_last = time.monotonic()
            self.after(self._interval, self._frame)

    def _frame(self):
        try:
            if not self.winfo_exists():
                self._anim_running = False
                return
            now = time.monotonic()
            dt, self._anim_last = now - self._anim_last, now
            busy = self._advance(min(dt, 0.1))
            self._draw()
            if busy:
                self.after(self._interval, self._frame)
            else:
                self._anim_running = False
        except tk.TclError:                  # widget destroyed mid-frame
            self._anim_running = False


class RoundedButton(tk.Canvas, _Animated):
    """kinds: 'primary' (teal->violet gradient), 'secondary', 'danger'."""

    PAD = 3

    def __init__(self, master, text="", command=None, icon=None, kind="primary", width=180,
                 height=44, bg=None):
        tk.Canvas.__init__(self, master, width=width, height=height, highlightthickness=0,
                           bd=0, bg=bg or P["bg"], cursor="hand2", takefocus=1)
        self._init_anim()
        self.text, self.command, self.icon, self.kind = text, command, icon, kind
        self.enabled = True
        self._hover = self._press = 0.0
        self._hover_t = self._press_t = 0.0
        self._focus = False
        self._wd, self._ht = width, height
        self.bind("<Enter>", lambda e: self._set_targets(hover=1.0))
        self.bind("<Leave>", lambda e: self._set_targets(hover=0.0, press=0.0))
        self.bind("<ButtonPress-1>", lambda e: self._set_targets(press=1.0))
        self.bind("<ButtonRelease-1>", self._release)
        self.bind("<FocusIn>", lambda e: self._focus_change(True))
        self.bind("<FocusOut>", lambda e: self._focus_change(False))
        self.bind("<Return>", lambda e: self.invoke())
        self.bind("<space>", lambda e: self.invoke())
        self._draw()

    def _set_targets(self, hover=None, press=None):
        if not self.enabled:
            return
        if hover is not None:
            self._hover_t = hover
        if press is not None:
            self._press_t = press
        self._wake()

    def _focus_change(self, on):
        self._focus = on
        self._draw()

    def _release(self, event):
        was = self._press_t
        self._set_targets(press=0.0)
        if was and 0 <= event.x <= self._wd and 0 <= event.y <= self._ht:
            self.invoke()

    def set_enabled(self, enabled):
        self.enabled = bool(enabled)
        self.configure(cursor="hand2" if self.enabled else "arrow")
        if not self.enabled:
            self._hover = self._press = self._hover_t = self._press_t = 0.0
        self._draw()

    def set_text(self, text):
        self.text = text
        self._draw()

    def invoke(self):
        if self.enabled and self.command:
            self.command()

    def _advance(self, dt):
        self._hover = anim.approach(self._hover, self._hover_t, dt, 14)
        self._press = anim.approach(self._press, self._press_t, dt, 24)
        return self._hover != self._hover_t or self._press != self._press_t

    def _draw(self):
        self.delete("all")
        pad, w, h = self.PAD, self._wd, self._ht
        hv, pr = self._hover, self._press
        x0, y0, x1, y1 = pad, pad, w - pad, h - pad
        fg = P["on_accent"] if self.kind == "primary" else P["text"]
        if not self.enabled:
            self.create_polygon(*rounded_points((x0, y0), (x1, y1), 12), smooth=True,
                                fill=P["surface"], outline=P["border"])
            fg = P["faint"]
        elif self.kind == "primary":
            if hv > 0:   # glow ring
                self.create_polygon(*rounded_points((x0 - 2, y0 - 2), (x1 + 2, y1 + 2), 14),
                                    smooth=True, fill=anim.blend(P["bg"], P["teal"], 0.35 * hv),
                                    outline="")
            inset = 1.0 * pr
            fill_gradient_rrect(self, x0 + inset, y0 + inset, x1 - inset, y1 - inset, 12,
                                anim.blend(P["teal"], "#ffffff", 0.18 * hv),
                                anim.blend(P["violet"], "#ffffff", 0.18 * hv))
        elif self.kind == "danger":
            self.create_polygon(*rounded_points((x0, y0), (x1, y1), 12), smooth=True,
                                fill=anim.blend(P["error"], "#ffffff", 0.15 * hv),
                                outline="")
            fg = "#ffffff"
        else:
            self.create_polygon(*rounded_points((x0, y0), (x1, y1), 12), smooth=True,
                                fill=anim.blend(P["card"], P["card_hover"], hv),
                                outline=anim.blend(P["border"], P["teal"], hv), width=1.5)
        if self._focus and self.enabled:
            self.create_polygon(*rounded_points((x0 - 2, y0 - 2), (x1 + 2, y1 + 2), 14),
                                smooth=True, fill="", outline=P["teal"], dash=(3, 3))
        cx, cy = w / 2.0, h / 2.0 + pr
        tid = self.create_text(cx, cy, text=self.text, fill=fg, font=font("button"))
        if self.icon:
            bb = self.bbox(tid)
            self.move(tid, 13, 0)
            icons.draw(self, self.icon, bb[0] - 1, cy, size=18, color=fg)


class Card(tk.Frame, _Animated):
    """Container with a border that glows teal on hover.  Put content in ``.body``."""

    def __init__(self, master, padding=16, on_click=None):
        tk.Frame.__init__(self, master, bg=P["card"], highlightthickness=2,
                          highlightbackground=P["border"], highlightcolor=P["border"])
        self._init_anim()
        self.body = tk.Frame(self, bg=P["card"], padx=padding, pady=padding)
        self.body.pack(fill="both", expand=True)
        self._hover = self._target = 0.0
        self.selected = False
        self.on_click = on_click
        self.bind_tree()

    def bind_tree(self, widget=None):
        """Bind hover/click on the card and all current descendants (call again after adding children)."""
        widget = widget or self
        widget.bind("<Enter>", self._enter, add="+")
        widget.bind("<Leave>", self._leave, add="+")
        if self.on_click:
            widget.bind("<ButtonRelease-1>", lambda e: self.on_click(), add="+")
        for child in widget.winfo_children():
            self.bind_tree(child)

    def _inside(self):
        try:
            px, py = self.winfo_pointerxy()
            x, y = self.winfo_rootx(), self.winfo_rooty()
            return x <= px < x + self.winfo_width() and y <= py < y + self.winfo_height()
        except tk.TclError:
            return False

    def _enter(self, _e=None):
        self._target = 1.0
        self._wake()

    def _leave(self, _e=None):
        self.after_idle(self._recheck)

    def _recheck(self):
        try:
            self._target = 1.0 if self._inside() else 0.0
            self._wake()
        except tk.TclError:
            pass

    def set_selected(self, selected):
        self.selected = bool(selected)
        self._draw()

    def _advance(self, dt):
        if self._target and not self._inside():
            self._target = 0.0
        self._hover = anim.approach(self._hover, self._target, dt, 12)
        return self._hover != self._target

    def _draw(self):
        rest = P["violet"] if self.selected else P["border"]
        col = anim.blend(rest, P["teal"], self._hover * 0.85)
        self.configure(highlightbackground=col, highlightcolor=col)


class AnimatedProgressBar(tk.Canvas, _Animated):
    """Gradient pill whose fill glides to the target with exponential easing."""

    def __init__(self, master, width=420, height=14, bg=None):
        tk.Canvas.__init__(self, master, width=width, height=height, highlightthickness=0,
                           bd=0, bg=bg or P["bg"])
        self._init_anim()
        self._wd, self._ht = width, height
        self.target = 0.0
        self.value = 0.0
        self.indeterminate = False
        self.error = False
        self._phase = 0.0
        self._draw()

    def set(self, fraction):
        self.target = anim.clamp(float(fraction))
        self.error = False
        self._wake()

    def set_indeterminate(self, on=True):
        self.indeterminate = bool(on)
        self._wake()

    def set_error(self):
        self.error = True
        self._draw()

    def _advance(self, dt):
        self._phase = (self._phase + dt * 0.8) % 1.4
        self.value = anim.approach(self.value, self.target, dt, 7)
        return self.indeterminate or self.value != self.target or 0 < self.value < 1

    def _draw(self):
        self.delete("all")
        w, h = self._wd, self._ht
        r = h / 2.0
        self.create_polygon(*rounded_points((0, 0), (w, h), r), smooth=True, fill=P["surface"],
                            outline=P["border"])
        if self.indeterminate:
            span = w * 0.3
            x0 = (self._phase / 1.4) * (w + span) - span
            a, b = max(x0, 2), min(x0 + span, w - 2)
            if b - a > 2:
                fill_gradient_rrect(self, a, 2, b, h - 2, r - 2, P["teal"], P["violet"])
            return
        fill_w = (w - 4) * self.value
        if fill_w >= 2:
            lo, hi = (P["error"], P["error"]) if self.error else (P["teal"], P["violet"])
            phase = self._phase / 1.4
            band = lambda t: max(0.0, 1 - abs(t - phase) / 0.12) * 0.28
            fill_gradient_rrect(self, 2, 2, 2 + fill_w, h - 2, r - 2, lo, hi,
                                shade=None if self.error or self.value >= 1 else band)


class StatusChip(tk.Canvas, _Animated):
    """Small pill with a coloured dot; colour change is animated."""

    def __init__(self, master, text="", kind="info", bg=None, height=26):
        tk.Canvas.__init__(self, master, height=height, highlightthickness=0, bd=0,
                           bg=bg or P["bg"])
        self._init_anim()
        self._bgc = bg or P["bg"]
        self._ht = height
        self.text, self.kind = text, kind
        self._color = self._from = self._color_t = KIND_COLORS[kind]
        self._mix = 1.0
        self._fm = tkfont.Font(font=font("chip"))
        self._relayout()

    def set(self, kind, text=None):
        if kind not in KIND_COLORS:
            raise ValueError("unknown chip kind %r" % kind)
        self._from = self._color
        self._color_t = KIND_COLORS[kind]
        self._mix = 0.0
        self.kind = kind
        if text is not None:
            self.text = text
            self._relayout()
        self._wake()

    def _relayout(self):
        self.configure(width=self._fm.measure(self.text) + 40)
        self._draw()

    def _advance(self, dt):
        self._mix = anim.approach(self._mix, 1.0, dt, 9)
        self._color = anim.blend(self._from, self._color_t, self._mix)
        return self._mix < 1.0

    def _draw(self):
        self.delete("all")
        w, h = int(self.cget("width")), self._ht
        c = self._color
        self.create_polygon(*rounded_points((1, 1), (w - 1, h - 1), h / 2.0), smooth=True,
                            fill=anim.blend(self._bgc, c, 0.14),
                            outline=anim.blend(self._bgc, c, 0.55))
        self.create_oval(11, h / 2 - 4, 19, h / 2 + 4, fill=c, outline="")
        self.create_text(26, h / 2, text=self.text, anchor="w", fill=c, font=font("chip"))


class StepSidebar(tk.Canvas, _Animated):
    """Vertical step list: done (check), active (pulsing ring), todo (dim)."""

    ROW = 58
    TOP = 96

    def __init__(self, master, steps, width=250, on_select=None, title="", pulse=True):
        """``steps``: sequence of (key, label, icon_name)."""
        self.steps = list(steps)
        tk.Canvas.__init__(self, master, width=width,
                           height=self.TOP + self.ROW * len(self.steps) + 20,
                           highlightthickness=0, bd=0, bg=P["surface"])
        self._init_anim()
        self._wd = width
        self.on_select = on_select
        self.title = title
        self.pulse = pulse
        self.logo = None
        self.status = dict((k, "todo") for k, _l, _i in self.steps)
        self.level = dict((k, 0.0) for k, _l, _i in self.steps)
        self._t = 0.0
        self.bind("<Button-1>", self._click)
        self.bind("<Motion>", self._motion)
        self._draw()

    def set_logo(self, photo):
        self.logo = photo
        self._draw()

    def set_status(self, status):
        """``status``: {key: 'done'|'active'|'todo'}."""
        self.status.update(status)
        self._wake()

    @staticmethod
    def _target(status):
        return {"todo": 0.0, "active": 1.0, "done": 2.0}[status]

    def _row_at(self, y):
        i = int((y - self.TOP + self.ROW / 2.0) // self.ROW)
        return self.steps[i][0] if 0 <= i < len(self.steps) else None

    def _click(self, e):
        key = self._row_at(e.y)
        if key and self.on_select and self.status.get(key) == "done":
            self.on_select(key)

    def _motion(self, e):
        key = self._row_at(e.y)
        clickable = bool(key and self.status.get(key) == "done" and self.on_select)
        self.configure(cursor="hand2" if clickable else "arrow")

    def _advance(self, dt):
        self._t += dt
        busy = False
        for k, st in self.status.items():
            tgt = self._target(st)
            self.level[k] = anim.approach(self.level[k], tgt, dt, 8)
            busy = busy or self.level[k] != tgt
        return busy or (self.pulse and "active" in self.status.values())

    @staticmethod
    def _lvl_color(lvl, cols):
        if lvl <= 1:
            return anim.blend(cols[0], cols[1], lvl)
        return anim.blend(cols[1], cols[2], lvl - 1)

    def _draw(self):
        self.delete("all")
        x = 40
        tx = 24
        if self.logo is not None:
            self.create_image(34, 44, image=self.logo)
            tx = 64
        self.create_text(tx, 44, text=self.title, anchor="w", fill=P["text"], font=font("heading"))
        for i, (key, label, icon) in enumerate(self.steps):
            y = self.TOP + i * self.ROW
            lvl = self.level[key]
            if i + 1 < len(self.steps):
                self.create_line(x, y + 20, x, y + self.ROW - 20, width=2,
                                 fill=anim.blend(P["border"], P["teal"], anim.clamp(lvl - 1)))
            ring = self._lvl_color(lvl, (P["border"], P["violet"], P["teal"]))
            if 0.5 < lvl <= 1.5 and self.pulse:
                glow = 0.5 + 0.5 * math.sin(self._t * 3.2)
                rr = 19 + 3 * glow
                self.create_oval(x - rr, y - rr, x + rr, y + rr, width=2,
                                 outline=anim.blend(P["surface"], P["violet"], 0.25 + 0.35 * glow))
            fillc = anim.blend(P["surface"], P["teal"], anim.clamp(lvl - 1))
            self.create_oval(x - 17, y - 17, x + 17, y + 17, fill=fillc, outline=ring, width=2)
            if lvl > 1.5:
                icons.draw(self, "check", x, y, size=16, color=P["on_accent"], width=2.6)
            else:
                icons.draw(self, icon, x, y, size=17, width=1.8,
                           color=self._lvl_color(lvl, (P["faint"], P["text"], P["teal"])))
            self.create_text(x + 34, y, text=label, anchor="w", font=font("body"),
                             fill=self._lvl_color(lvl, (P["faint"], P["text"], P["muted"])))


class DarkModal(tk.Toplevel):
    """Modal dialog with optional typed confirmation (confirm stays disabled until the text matches)."""

    def __init__(self, master, title, message, expected=None, prompt="", confirm_text="Confirm",
                 cancel_text="Cancel", danger=True, icon="warning"):
        tk.Toplevel.__init__(self, master, bg=P["bg"], highlightthickness=1,
                             highlightbackground=P["border"])
        self.title(title)
        self.resizable(False, False)
        self.result = False
        self.expected = expected
        accent = P["error"] if danger else P["teal"]
        head = tk.Frame(self, bg=P["bg"])
        head.pack(fill="x", padx=24, pady=(22, 6))
        cv = tk.Canvas(head, width=44, height=44, bg=P["bg"], highlightthickness=0)
        cv.pack(side="left")
        cv.create_oval(2, 2, 42, 42, fill=anim.blend(P["bg"], accent, 0.18), outline=accent, width=2)
        icons.draw(cv, icon, 22, 22, size=22, color=accent, width=2.2)
        tk.Label(head, text=title, bg=P["bg"], fg=P["text"], font=font("heading")).pack(
            side="left", padx=14)
        tk.Label(self, text=message, bg=P["bg"], fg=P["muted"], font=font("body"), justify="left",
                 wraplength=420).pack(fill="x", padx=24, pady=(6, 10))
        self.var = tk.StringVar()
        self.entry = None
        if expected is not None:
            tk.Label(self, text=prompt or expected, bg=P["bg"], fg=P["text"], font=font("small"),
                     anchor="w", wraplength=420, justify="left").pack(fill="x", padx=24)
            self.entry = tk.Entry(self, textvariable=self.var, bg=P["card"], fg=P["text"],
                                  insertbackground=P["teal"], relief="flat", font=font("mono"),
                                  highlightthickness=2, highlightbackground=P["border"],
                                  highlightcolor=accent)
            self.entry.pack(fill="x", padx=24, pady=(6, 4), ipady=6)
            self.var.trace_add("write", lambda *_: self._refresh())
        row = tk.Frame(self, bg=P["bg"])
        row.pack(fill="x", padx=24, pady=(14, 22))
        self.confirm_btn = RoundedButton(row, confirm_text, self.confirm,
                                         kind="danger" if danger else "primary", width=150)
        self.confirm_btn.pack(side="right")
        self.cancel_btn = RoundedButton(row, cancel_text, self.cancel, kind="secondary", width=130)
        self.cancel_btn.pack(side="right", padx=(0, 10))
        self.bind("<Escape>", lambda e: self.cancel())
        self.bind("<Return>", lambda e: self.confirm())
        self.protocol("WM_DELETE_WINDOW", self.cancel)
        self._refresh()
        self.update_idletasks()
        self._center(master)
        self._fade_in()
        if self.entry is not None:
            self.entry.focus_set()

    @property
    def can_confirm(self):
        return True if self.expected is None else confirmation_matches(self.expected, self.var.get())

    def _refresh(self):
        self.confirm_btn.set_enabled(self.can_confirm)

    def confirm(self):
        if self.can_confirm:
            self.result = True
            self.destroy()

    def cancel(self):
        self.result = False
        self.destroy()

    def _center(self, master):
        try:
            w, h = self.winfo_reqwidth(), self.winfo_reqheight()
            if master is not None:
                x = master.winfo_rootx() + (master.winfo_width() - w) // 2
                y = master.winfo_rooty() + (master.winfo_height() - h) // 3
            else:
                x, y = 200, 200
            self.geometry("+%d+%d" % (max(x, 0), max(y, 0)))
        except tk.TclError:
            pass

    def _fade_in(self, t0=None):
        t0 = t0 or time.monotonic()
        try:
            a = anim.ease_out_cubic((time.monotonic() - t0) / 0.18)
            self.attributes("-alpha", a)
            if a < 1:
                self.after(FRAME_MS, self._fade_in, t0)
        except tk.TclError:
            pass

    @classmethod
    def ask(cls, master, *args, **kw):
        """Show modally; True only if the user confirmed."""
        dlg = cls(master, *args, **kw)
        try:
            dlg.transient(master)
            dlg.wait_visibility()
            dlg.grab_set()
        except tk.TclError:
            pass
        dlg.wait_window()
        return dlg.result


class Toast(tk.Canvas, _Animated):
    """Notification that slides in from the right, waits, then slides out and destroys itself."""

    IN, OUT = 0.35, 0.3

    def __init__(self, master, text, kind="info", duration=2600, width=340, height=54):
        tk.Canvas.__init__(self, master, width=width, height=height, highlightthickness=0, bd=0,
                           bg=P["bg"])
        self._init_anim()
        self._wd, self._ht = width, height
        col = KIND_COLORS[kind]
        self.create_polygon(*rounded_points((2, 2), (width - 2, height - 2), 14), smooth=True,
                            fill=P["card"], outline=anim.blend(P["card"], col, 0.7), width=1.5)
        icons.draw(self, {"ok": "check", "warn": "warning", "error": "warning"}.get(kind, "globe"),
                   32, height / 2, size=20, color=col, width=2)
        self.create_text(56, height / 2, text=text, anchor="w", fill=P["text"], font=font("body"),
                         width=width - 72)
        self.duration = duration / 1000.0
        self._t0 = time.monotonic()
        self.place(relx=1.0, rely=1.0, x=width, y=-24, anchor="se")
        tk.Misc.lift(self)            # Canvas.lift would be tag_raise
        self._wake()

    def _advance(self, dt):
        age = time.monotonic() - self._t0
        if age < self.IN:
            p = anim.ease_out_back(age / self.IN)
        elif age < self.IN + self.duration:
            p = 1.0
        else:
            out = anim.ease_in_out_cubic((age - self.IN - self.duration) / self.OUT)
            if out >= 1:
                self.destroy()
                return False
            p = 1.0 - out
        self.place_configure(x=int((self._wd + 24) * (1 - p)) - 24)
        return True

    def _draw(self):
        pass

    @classmethod
    def show(cls, master, text, kind="info", duration=2600):
        return cls(master, text, kind, duration)
