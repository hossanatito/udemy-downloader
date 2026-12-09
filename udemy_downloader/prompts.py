import sys
from collections.abc import Callable

from udemy_downloader.errors import ConfirmationUnavailable

# asks the user a yes/no question and returns the answer. The command line asks in the terminal; the desktop app
# passes its own function that shows a dialog.
Confirm = Callable[[str], bool]


def terminal_confirm(question: str) -> bool:
    """Ask a yes/no question in the terminal"""
    if not sys.stdin.isatty():
        raise ConfirmationUnavailable("No terminal to confirm in. Re-run with --yes to continue anyway.")
    return input(f"{question} (y/n): ").strip().lower() == "y"
