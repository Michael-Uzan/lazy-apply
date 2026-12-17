"""Finished CVs on disk, versioned, one directory per ``plan_key``.

::

    <plan_key>/current      the live version number
    <plan_key>/v1/          cv.pdf, cv.html, content.json, manifest.json
    <plan_key>/v2/ ...

Each version is four files, each named for what it is: ``cv.pdf`` to open,
``cv.html`` to diff, ``content.json`` to revise or re-render, ``manifest.json``
to read. The design chose a filesystem over SQLite precisely so that this
directory is inspectable by hand, and one opaque blob would give that back.

``content.json`` is here because a CV stored without the ``CvContent`` it was
rendered from cannot be revised: the page would have to be parsed back out of
the PDF. A revision writes a new version rather than editing one, so undo is
moving ``current`` and costs nothing.

A version missing any of the four files is a miss. Reusing a PDF whose
manifest did not survive an interrupted run means reusing a CV nothing can
explain -- which is the thing the manifest exists to prevent, so the
half-written case must not be the one that slips past it. ``put`` writes the
manifest last and moves ``current`` after that, so an interrupted write leaves
``current`` on the previous complete version.

A directory from before versions existed (flat files, no ``current``) is a
miss and is not migrated: it is derived data, and the cost of reading it is
one recompute.

The failures caught on read are named precisely: unreadable (``OSError``),
bytes that are not UTF-8 (``UnicodeDecodeError`` -- what a write cut off
mid-character leaves), JSON that does not fit its model (``ValidationError``),
and a pointer that is not a number (``ValueError``). Catching bare
``ValueError`` for all of them would also swallow a genuine bug in building
``StoredCv`` as though the directory were merely stale.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from pydantic import ValidationError

from lazyapply_core.atomic import write_text_atomic
from lazyapply_core.domain import CvContent, CvManifest

_PDF = "cv.pdf"
_HTML = "cv.html"
_CONTENT = "content.json"
_MANIFEST = "manifest.json"
_CURRENT = "current"
_FILES = (_PDF, _HTML, _CONTENT, _MANIFEST)


@dataclass(frozen=True)
class StoredCv:
    pdf: bytes
    html: str
    content: CvContent
    manifest: CvManifest
    version: int


class CvStore:
    def __init__(self, directory: Path) -> None:
        self._directory = directory

    def get(self, plan_key: str, version: int | None = None) -> StoredCv | None:
        """A stored CV for ``plan_key``, or None on a miss or a bad write.

        ``version=None`` reads ``current``.
        """
        folder = self._directory / plan_key
        number = version if version is not None else self._current(folder)
        if number is None:
            return None

        return _read(folder / f"v{number}", number)

    def put(
        self, plan_key: str, *, pdf: bytes, html: str, content: CvContent, manifest: CvManifest
    ) -> int:
        """Store a finished CV as the next version and make it current.

        Returns the version number. The number is one past the highest
        ``vN`` directory on disk, complete or not, so the debris of an
        interrupted write is never overwritten under a different CV.
        """
        folder = self._directory / plan_key
        number = max(_numbers(folder), default=0) + 1
        target = folder / f"v{number}"
        target.mkdir(parents=True)
        (target / _PDF).write_bytes(pdf)
        (target / _HTML).write_text(html)
        (target / _CONTENT).write_text(content.model_dump_json(indent=2))
        (target / _MANIFEST).write_text(manifest.model_dump_json(indent=2))
        self._point(folder, number)

        return number

    def pdf_path(self, plan_key: str, version: int) -> Path:
        """Where version ``version``'s PDF lives, for a viewer to open in place."""
        return self._directory / plan_key / f"v{version}" / _PDF

    def versions(self, plan_key: str) -> tuple[int, ...]:
        """The complete versions of ``plan_key``, oldest first."""
        folder = self._directory / plan_key
        complete = (n for n in _numbers(folder) if _read(folder / f"v{n}", n) is not None)

        return tuple(sorted(complete))

    def checkout(self, plan_key: str, version: int) -> StoredCv | None:
        """Make ``version`` current, or return None and change nothing.

        Undo is this call: nothing is deleted, so a later checkout can go
        forward again.
        """
        folder = self._directory / plan_key
        stored = _read(folder / f"v{version}", version)
        if stored is None:
            return None
        self._point(folder, version)

        return stored

    def _current(self, folder: Path) -> int | None:
        try:
            return int((folder / _CURRENT).read_text())
        except (OSError, ValueError):
            return None

    def _point(self, folder: Path, number: int) -> None:
        """Move ``current`` in one step, so a reader never sees half a number."""
        write_text_atomic(folder / _CURRENT, str(number))


def _numbers(folder: Path) -> list[int]:
    if not folder.is_dir():
        return []

    return [
        int(child.name[1:])
        for child in folder.iterdir()
        if child.is_dir() and child.name[1:].isdigit() and child.name[0] == "v"
    ]


def _read(version_dir: Path, number: int) -> StoredCv | None:
    if not all((version_dir / name).is_file() for name in _FILES):
        return None
    try:
        stored = StoredCv(
            pdf=(version_dir / _PDF).read_bytes(),
            html=(version_dir / _HTML).read_text(),
            content=CvContent.model_validate_json((version_dir / _CONTENT).read_text()),
            manifest=CvManifest.model_validate_json((version_dir / _MANIFEST).read_text()),
            version=number,
        )
    except (OSError, ValidationError, UnicodeDecodeError):
        return None

    unsourced = any(not bullet.evidence_ids for bullet in stored.content.all_bullets)

    return None if unsourced else stored
