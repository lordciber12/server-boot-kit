"""Palette, fonts and ttk style.  Importing this module needs no tkinter."""

PALETTE = {
    "bg": "#0e1117",          # window background
    "surface": "#151a23",     # sidebar / panels
    "card": "#1a212d",        # cards
    "card_hover": "#202938",
    "border": "#273142",
    "text": "#e6edf3",
    "muted": "#8b98a9",
    "faint": "#556072",
    "teal": "#19d3c5",
    "violet": "#7c5cff",
    "ok": "#2ecc71",
    "warn": "#f5a524",
    "error": "#ff5d5d",
    "info": "#19d3c5",
    "on_accent": "#06121a",
    "overlay": "#05070b",
}

FONT_CANDIDATES = ("Segoe UI", "Inter", "Ubuntu", "Cantarell", "Noto Sans", "DejaVu Sans",
                   "Helvetica", "Arial")
MONO_CANDIDATES = ("Cascadia Mono", "Consolas", "Ubuntu Mono", "DejaVu Sans Mono", "Courier New")

# role -> (size, weight)
FONT_ROLES = {
    "title": (22, "bold"), "heading": (15, "bold"), "body": (11, "normal"),
    "small": (9, "normal"), "button": (11, "bold"), "chip": (9, "bold"),
    "mono": (10, "normal"),
}

_chosen = {"family": FONT_CANDIDATES[-1], "mono": MONO_CANDIDATES[-1]}


def pick_font(available, candidates=FONT_CANDIDATES):
    """First candidate installed (case-insensitive), else the last candidate."""
    have = set(a.lower() for a in available)
    for c in candidates:
        if c.lower() in have:
            return c
    return candidates[-1]


def font(role="body"):
    """Tk font tuple for a role."""
    size, weight = FONT_ROLES[role]
    family = _chosen["mono"] if role == "mono" else _chosen["family"]
    return (family, size, weight)


def configure_style(root):
    """Pick installed fonts and configure a dark ttk theme.  Needs a live Tk root."""
    from tkinter import font as tkfont
    from tkinter import ttk
    families = tkfont.families(root)
    _chosen["family"] = pick_font(families)
    _chosen["mono"] = pick_font(families, MONO_CANDIDATES)
    P = PALETTE
    root.configure(background=P["bg"])
    style = ttk.Style(root)
    try:
        style.theme_use("clam")        # the only built-in theme that honours colours everywhere
    except Exception:                  # pragma: no cover - theme missing
        pass
    style.configure(".", background=P["bg"], foreground=P["text"], fieldbackground=P["card"],
                    bordercolor=P["border"], lightcolor=P["border"], darkcolor=P["border"],
                    troughcolor=P["surface"], focuscolor=P["teal"], font=font("body"))
    style.configure("TFrame", background=P["bg"])
    style.configure("Card.TFrame", background=P["card"])
    style.configure("TLabel", background=P["bg"], foreground=P["text"])
    style.configure("Muted.TLabel", foreground=P["muted"])
    style.configure("Title.TLabel", font=font("title"))
    style.configure("Heading.TLabel", font=font("heading"))
    style.configure("TEntry", fieldbackground=P["card"], foreground=P["text"], insertcolor=P["teal"],
                    padding=6)
    style.map("TEntry", bordercolor=[("focus", P["teal"])], lightcolor=[("focus", P["teal"])])
    style.configure("TCombobox", fieldbackground=P["card"], foreground=P["text"],
                    arrowcolor=P["teal"], padding=6)
    style.map("TCombobox", fieldbackground=[("readonly", P["card"])])
    style.configure("TCheckbutton", background=P["bg"], foreground=P["text"])
    style.map("TCheckbutton", background=[("active", P["bg"])], foreground=[("active", P["teal"])])
    style.configure("Horizontal.TProgressbar", background=P["teal"], troughcolor=P["surface"],
                    bordercolor=P["surface"], lightcolor=P["teal"], darkcolor=P["violet"])
    style.configure("Vertical.TScrollbar", background=P["border"], troughcolor=P["surface"],
                    arrowcolor=P["muted"], bordercolor=P["surface"])
    return style
