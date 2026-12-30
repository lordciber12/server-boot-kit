import sys

from .cli import main


def run(argv=None):
    """No arguments: open the GUI (exit 2 with a message on stderr when there is no tkinter/display).
    Any arguments: the command line."""
    argv = sys.argv[1:] if argv is None else list(argv)
    if not argv:
        argv = ["gui"]
    return main(argv)


if __name__ == "__main__":
    sys.exit(run())
