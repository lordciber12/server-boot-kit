"""Graphical shell (step 2A: theme, widgets, wizard state machine; pages come in 2B).

Only ``widgets``, ``theme.configure_style``, ``app`` and ``demo`` need tkinter, and
they import it lazily or at module level; everything else is pure Python and
testable without a display.
"""
