"""A terminal an earlier program left broken, and the questions asked in it.

A real terminal pair stands in for the user's window: which keys work is
kernel state, so nothing less would show it.
"""

from __future__ import annotations

import os
import pty
import select
import subprocess
import sys
import termios
import time
from collections.abc import Iterator

import pytest

from lazyapply_core.cli import _terminal

IFLAG, LFLAG = 0, 3
"""Where ``tcgetattr`` keeps the input flags and the local flags."""

LOCAL = termios.ISIG | termios.ICANON | termios.ECHO | termios.IEXTEN

PROBE = """
import fcntl, signal, termios
fcntl.ioctl(0, termios.TIOCSCTTY, 0)
signal.signal(signal.SIGINT, signal.default_int_handler)

from lazyapply_core import checks
from lazyapply_core.cli import app
checks.renderer_check = lambda: checks.Check(True, "stub")
app(["init"])
"""
"""``init`` in a terminal of its own, so that Ctrl+C there reaches only it.
A suite started in the background ignores Ctrl+C and passes that on, so the
stand-in turns it back on."""


@pytest.fixture
def window() -> Iterator[tuple[int, int]]:
    """The two ends of a terminal: the user's side and the program's side."""
    user, program = pty.openpty()
    yield user, program
    os.close(user)
    os.close(program)


def leave_broken(program: int) -> None:
    """What a killed full-screen app leaves: every flag it had turned off."""
    attributes = termios.tcgetattr(program)
    attributes[IFLAG] &= ~(termios.ICRNL | termios.IXON)
    attributes[LFLAG] &= ~LOCAL
    termios.tcsetattr(program, termios.TCSANOW, attributes)


def read_until(user: int, text: bytes, seconds: float = 30.0) -> bytes:
    seen, deadline = b"", time.monotonic() + seconds
    while text not in seen and time.monotonic() < deadline:
        if select.select([user], [], [], 0.1)[0]:
            seen += os.read(user, 4096)

    return seen


def ended(process: subprocess.Popen[bytes], user: int, seconds: float = 10.0) -> int | None:
    """The exit code, or ``None`` if it is still running. Reads all the while:
    on macOS a process cannot finish until its last output has been read."""
    deadline = time.monotonic() + seconds
    while process.poll() is None and time.monotonic() < deadline:
        if select.select([user], [], [], 0.1)[0]:
            os.read(user, 4096)

    return process.returncode


def test_the_keys_a_question_needs_work_again(window: tuple[int, int]) -> None:
    """Catches repairing Ctrl+C and leaving Enter as ``^M``, or turning on
    ``IXON``, which people switch off on purpose and no question needs."""
    _, program = window
    leave_broken(program)

    _terminal.repair(program)

    attributes = termios.tcgetattr(program)
    assert attributes[LFLAG] & LOCAL == LOCAL
    assert attributes[IFLAG] & termios.ICRNL
    assert not attributes[IFLAG] & termios.IXON


def test_input_that_is_no_terminal_is_left_alone() -> None:
    """Catches ``init < answers.txt`` failing on a terminal call."""
    reading, writing = os.pipe()
    try:
        _terminal.repair(reading)
    finally:
        os.close(reading)
        os.close(writing)


def test_ctrl_c_leaves_init_in_a_broken_window(window: tuple[int, int]) -> None:
    """Catches a repair ``init`` never calls, or calls after the question: the
    user types Ctrl+C, sees ``^C``, and has no way out."""
    user, program = window
    leave_broken(program)
    process = subprocess.Popen(
        [sys.executable, "-c", PROBE],
        stdin=program,
        stdout=program,
        stderr=program,
        start_new_session=True,
    )
    try:
        assert b"[main]: " in read_until(user, b"[main]: ")
        os.write(user, b"Dana\x03")

        assert ended(process, user) == 1
    finally:
        process.kill()
        ended(process, user)
