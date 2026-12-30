import sys

from .cli import main

if __name__ == "__main__":
    if len(sys.argv) == 1:
        # No arguments: open the GUI shell (prints a clear message and exits 1 if it cannot).
        from .gui.app import main as gui_main
        sys.exit(gui_main())
    sys.exit(main())
