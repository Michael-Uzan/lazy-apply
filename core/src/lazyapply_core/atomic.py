"""Write a file so a reader sees the old contents or the new, never half.

The caches under ``.cache/`` were written with a plain ``write_text``, which
truncates the file and then fills it. That was safe while one pipeline ran per
process. The TUI runs a queued job and a revision at once (spec, "A revision
while the queue runs"), and both read and write the same caches, so a reader
could catch a judgment or a bullet file half-written and fail to parse it.

The fix is the one ``compose/store.py`` already used for ``current``: write a
temp file beside the target, then ``os.replace`` it into place, which is one
step on POSIX. The temp name carries the process and thread ids, because a
fixed ``.tmp`` name shared by two writers splices their bytes together.
"""

from __future__ import annotations

import os
import threading
from pathlib import Path


def write_text_atomic(path: Path, text: str) -> None:
    """Replace ``path`` with ``text`` in one step, creating parent folders."""
    write_bytes_atomic(path, text.encode("utf-8"))


def write_bytes_atomic(path: Path, data: bytes) -> None:
    """Replace ``path`` with ``data`` in one step, creating parent folders.

    On failure the old file is untouched and no temp file is left behind.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    scratch = path.with_name(f"{path.name}.{os.getpid()}-{threading.get_ident()}.tmp")
    try:
        scratch.write_bytes(data)
        os.replace(scratch, path)
    except BaseException:
        scratch.unlink(missing_ok=True)
        raise
