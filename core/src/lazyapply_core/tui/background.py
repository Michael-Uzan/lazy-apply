"""Work that must not keep the app open: threads that end with the process.

Textual's own thread workers run on a pool Python waits for at exit. Pressing
``q`` with a job running closed the screen and then held the terminal, and the
worker went on to the next posting, until the queue was empty. A daemon thread
is not waited for.

Being cut off is safe because it is the crash the disk layout was built for:
files are written atomically, and a job left ``running`` goes back in the
queue at the next start. So once the app is stopping, nothing here may save a
result either -- the ``claude`` call killed on the way out comes back as an
error, and recording that would mark the posting failed.
"""

from __future__ import annotations

import contextlib
import threading
from collections.abc import Callable
from typing import TYPE_CHECKING

from textual.message import Message

if TYPE_CHECKING:
    from textual.app import App


class Background:
    """Owned by the app; ``stop`` is called once, as it closes."""

    def __init__(self, app: App[None]) -> None:
        self._app = app
        self.stopping = False

    def run(self, work: Callable[[], None]) -> None:
        threading.Thread(target=work, daemon=True).start()

    def post(self, message: Message) -> None:
        """Tell the screens something, from any thread. Silent once closing."""
        if self.stopping:
            return
        with contextlib.suppress(RuntimeError):  # the event loop closed in between
            self._app.post_message(message)

    def stop(self) -> None:
        self.stopping = True
