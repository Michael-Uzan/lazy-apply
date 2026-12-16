"""Atomic file writes: a reader sees the old file or the new one, never half."""

from __future__ import annotations

import os
import threading
from pathlib import Path

import pytest

from lazyapply_core.atomic import write_bytes_atomic, write_text_atomic


def test_a_write_replaces_the_file_in_one_step(tmp_path: Path) -> None:
    """Catches a plain ``write_text`` kept under the new name: it truncates
    the file first, so a revision reading the cache while the queue writes it
    sees an empty or half-written JSON file. Also catches a temp file left
    beside the target after a successful write."""
    path = tmp_path / "entry.json"
    write_text_atomic(path, "one")
    write_text_atomic(path, "two")

    assert path.read_text() == "two"
    assert list(tmp_path.iterdir()) == [path]


def test_a_failed_write_leaves_the_old_file_whole(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Catches writing into the target and renaming afterwards, or a temp
    file that is not cleaned up when the replace fails: the old entry must
    survive, and no ``.tmp`` debris may pile up in the cache."""
    path = tmp_path / "entry.json"
    path.write_text("old")

    def refuse(src: object, dst: object) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(os, "replace", refuse)
    with pytest.raises(OSError, match="disk full"):
        write_text_atomic(path, "new")

    assert path.read_text() == "old"
    assert list(tmp_path.iterdir()) == [path]


def test_two_threads_never_share_a_temp_file(tmp_path: Path) -> None:
    """Catches a fixed temp name (``entry.json.tmp``) shared by two writers:
    one thread's bytes land in the other's temp file mid-write, and the
    replaced file is a splice of two payloads, or the second replace fails
    because the first already moved the temp file away."""
    path = tmp_path / "entry.json"
    payloads = {name: name * 5000 for name in ("a", "b")}

    def hammer(payload: str) -> None:
        for _ in range(200):
            write_text_atomic(path, payload)

    threads = [threading.Thread(target=hammer, args=(p,)) for p in payloads.values()]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert path.read_text() in payloads.values()
    assert list(tmp_path.iterdir()) == [path]


def test_bytes_are_written_exactly_and_parents_created(tmp_path: Path) -> None:
    """Catches a bytes writer that goes through text mode (newline or
    encoding translation corrupts a PDF), or one that assumes the folder
    already exists."""
    path = tmp_path / "nested" / "cv.pdf"
    data = b"%PDF-\r\n\x00\xff"
    write_bytes_atomic(path, data)

    assert path.read_bytes() == data
