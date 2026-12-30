"""Widget gallery: ``python -m server_boot_kit.gui.demo [--lang es] [--exit-after SECONDS]``."""
import argparse
import sys

from ..errors import EXIT_FAIL, EXIT_OK
from ..i18n import LANGS, t
from .app import STEP_ICONS, fallback_message, load_tk, logo_photo, set_window_icon
from .icons import NAMES
from .wizard import STEPS


def build_gallery(tk, root, lang="en", pulse=True):
    """Fill ``root`` with the sidebar + widget gallery; returns a dict of the widgets."""
    from . import icons, theme, widgets
    theme.configure_style(root)
    P = theme.PALETTE
    root.title(t("gui.demo.title", lang))
    root.geometry("1020x700")
    set_window_icon(tk, root)
    w = {}
    state = {"i": 2}

    def statuses():
        return dict((s, "done" if i < state["i"] else "active" if i == state["i"] else "todo")
                    for i, s in enumerate(STEPS))

    w["sidebar"] = widgets.StepSidebar(
        root, [(s, t("gui.step." + s, lang), STEP_ICONS[s]) for s in STEPS],
        title=t("app.name", lang), pulse=pulse)
    w["sidebar"].pack(side="left", fill="y")
    w["sidebar"].set_logo(logo_photo(tk, root, 40))
    w["sidebar"].set_status(statuses())
    main = tk.Frame(root, bg=P["bg"])
    main.pack(side="left", fill="both", expand=True, padx=32, pady=24)

    def heading(text):
        tk.Label(main, text=text, bg=P["bg"], fg=P["muted"], font=theme.font("small"),
                 anchor="w").pack(fill="x", pady=(14, 6))

    tk.Label(main, text=t("gui.demo.title", lang), bg=P["bg"], fg=P["text"],
             font=theme.font("title"), anchor="w").pack(fill="x")

    heading(t("gui.demo.buttons", lang).upper())
    row = tk.Frame(main, bg=P["bg"])
    row.pack(fill="x")

    def advance():
        state["i"] = (state["i"] + 1) % len(STEPS)
        w["sidebar"].set_status(statuses())

    w["primary"] = widgets.RoundedButton(row, t("gui.demo.advance", lang), advance, icon="arrow", width=190)
    w["secondary"] = widgets.RoundedButton(row, t("gui.demo.toast", lang), None, kind="secondary", width=170)
    w["danger"] = widgets.RoundedButton(row, t("gui.demo.modal", lang), None, kind="danger", icon="warning", width=210)
    w["disabled"] = widgets.RoundedButton(row, t("gui.demo.disabled", lang), None, kind="secondary", width=130)
    w["disabled"].set_enabled(False)
    for b in ("primary", "secondary", "danger", "disabled"):
        w[b].pack(side="left", padx=(0, 10))
    w["secondary"].command = lambda: widgets.Toast.show(root, t("gui.demo.toast_text", lang), "ok")
    w["danger"].command = lambda: widgets.DarkModal.ask(
        root, t("gui.modal.erase_title", lang), t("gui.modal.erase_text", lang),
        expected="/dev/sdb", prompt=t("gui.modal.type_prompt", lang, text="/dev/sdb"),
        confirm_text=t("gui.modal.confirm", lang), cancel_text=t("gui.modal.cancel", lang))

    heading(t("gui.demo.progress", lang).upper())
    w["bar"] = widgets.AnimatedProgressBar(main, width=560)
    w["bar"].pack(anchor="w")
    w["bar"].set(0.65)
    w["bar2"] = widgets.AnimatedProgressBar(main, width=560, height=8)
    w["bar2"].pack(anchor="w", pady=(8, 0))
    w["bar2"].set_indeterminate(True)

    heading(t("gui.demo.chips", lang).upper())
    crow = tk.Frame(main, bg=P["bg"])
    crow.pack(fill="x")
    w["chips"] = [widgets.StatusChip(crow, t("gui.demo.chip_ok", lang), "ok"),
                  widgets.StatusChip(crow, t("gui.demo.chip_warn", lang), "warn"),
                  widgets.StatusChip(crow, t("gui.demo.chip_error", lang), "error"),
                  widgets.StatusChip(crow, t("gui.chip.simulation", lang), "info")]
    for c in w["chips"]:
        c.pack(side="left", padx=(0, 8))

    heading(t("gui.demo.icons", lang).upper())
    cv = tk.Canvas(main, width=560, height=44, bg=P["bg"], highlightthickness=0)
    cv.pack(anchor="w")
    for i, name in enumerate(NAMES):
        icons.draw(cv, name, 22 + i * 54, 22, size=28,
                   color=P["teal"] if i % 2 == 0 else P["violet"], width=2.2)
    w["icons"] = cv

    heading(t("gui.demo.cards", lang).upper())
    cards = tk.Frame(main, bg=P["bg"])
    cards.pack(fill="x")
    w["cards"] = []
    for i, (ic, name) in enumerate((("usb", "usb"), ("server", "server"), ("key", "key"))):
        card = widgets.Card(cards, padding=14)
        card.pack(side="left", padx=(0, 12))
        c2 = tk.Canvas(card.body, width=40, height=40, bg=P["card"], highlightthickness=0)
        c2.pack()
        icons.draw(c2, ic, 20, 20, size=26, color=P["teal"])
        tk.Label(card.body, text=t("gui.step." + ("usb" if i == 0 else "welcome" if i == 1 else "identity"), lang),
                 bg=P["card"], fg=P["text"], font=theme.font("body")).pack(pady=(6, 0))
        card.bind_tree()
        w["cards"].append(card)
    w["state"] = state
    return w


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m server_boot_kit.gui.demo")
    ap.add_argument("--lang", choices=LANGS, default="en")
    ap.add_argument("--exit-after", type=float, default=None, help="close after N seconds")
    a = ap.parse_args(argv)
    try:
        tk, root = load_tk()
    except RuntimeError as exc:
        print(fallback_message(str(exc), a.lang), file=sys.stderr)
        return EXIT_FAIL
    try:
        build_gallery(tk, root, a.lang)
        if a.exit_after:
            root.after(int(a.exit_after * 1000), root.destroy)
        root.mainloop()
    finally:
        try:
            root.destroy()
        except Exception:
            pass
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
