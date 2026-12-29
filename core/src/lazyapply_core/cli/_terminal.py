"""Give a terminal back the keys a question needs.

A full-screen app turns off what Enter and Ctrl+C mean and puts it back when it
closes. Killed, it cannot, and the shell hands the broken window to the next
program. ``init`` was that program once: Enter printed ``^M``, Ctrl+C printed
``^C``, and there was no way to answer the question or to leave it.

The app cleans up after a plain ``kill`` (``tui/app.py``), but nothing can after
``kill -9``, and the app before us may be anybody's. So the command that asks
also repairs. It sets only what a question needs and leaves every other
setting, such as a deliberate ``stty -ixon``, as it found it.
"""

from __future__ import annotations

import os
import sys

STDIN = 0
"""The process's own input. ``sys.stdin`` may have been replaced by a stream
with no descriptor, as the tests do."""


def repair(descriptor: int) -> None:
    """Enter, Ctrl+C and typing work in this terminal. Input that is not a
    terminal, such as a file, is left alone."""
    if sys.platform == "win32" or not os.isatty(descriptor):
        return

    import termios  # not on Windows

    attributes = termios.tcgetattr(descriptor)
    attributes[0] |= termios.ICRNL
    attributes[3] |= termios.ISIG | termios.ICANON | termios.ECHO | termios.IEXTEN
    termios.tcsetattr(descriptor, termios.TCSANOW, attributes)
