"""Open files, folders and links with what the operating system provides.

macOS first (``open``, ``open -R`` to reveal), Linux where it costs nothing
(``xdg-open`` on the file, or on its folder, since there is no portable
"reveal"). Links go through ``webbrowser``, which knows both. Fire and forget:
the TUI does not wait for Preview to close.
"""

from __future__ import annotations

import subprocess
import sys
import webbrowser
from pathlib import Path


class SystemOpener:
    def open(self, path: Path) -> None:
        self._launch(["open", str(path)] if _mac() else ["xdg-open", str(path)])

    def reveal(self, path: Path) -> None:
        self._launch(["open", "-R", str(path)] if _mac() else ["xdg-open", str(path.parent)])

    def url(self, url: str) -> None:
        webbrowser.open(url)

    def _launch(self, argv: list[str]) -> None:
        subprocess.Popen(argv, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def _mac() -> bool:
    return sys.platform == "darwin"
