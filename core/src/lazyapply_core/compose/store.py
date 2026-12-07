"""Finished CVs on disk, one directory per ``plan_key``.

Three files, each named for what it is: ``cv.pdf`` to open, ``cv.html`` to
diff, ``manifest.json`` to read. The design chose a filesystem over SQLite
precisely so that this directory is inspectable by hand, and one opaque blob
would give that back.

A directory missing any of the three is a miss. Reusing a PDF whose manifest
did not survive an interrupted run means reusing a CV nothing can explain --
which is the thing the manifest exists to prevent, so the half-written case
must not be the one that slips past it.

The three failures caught on read are named precisely: unreadable
(``OSError``), bytes that are not UTF-8 (``UnicodeDecodeError`` -- what a
write cut off mid-character leaves), and JSON that does not fit the manifest
(``ValidationError``). Catching bare ``ValueError`` instead would cover all
three, since both of the latter subclass it, and would also swallow a genuine
bug in building ``StoredCv`` as though the directory were merely stale.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from pydantic import ValidationError

from lazyapply_core.domain import CvManifest

_PDF = "cv.pdf"
_HTML = "cv.html"
_MANIFEST = "manifest.json"


@dataclass(frozen=True)
class StoredCv:
    pdf: bytes
    html: str
    manifest: CvManifest


class CvStore:
    def __init__(self, directory: Path) -> None:
        self._directory = directory

    def get(self, plan_key: str) -> StoredCv | None:
        """The stored CV for ``plan_key``, or None on a miss or a bad write."""
        folder = self._directory / plan_key
        pdf, html, manifest = folder / _PDF, folder / _HTML, folder / _MANIFEST
        if not (pdf.is_file() and html.is_file() and manifest.is_file()):
            return None
        try:
            return StoredCv(
                pdf=pdf.read_bytes(),
                html=html.read_text(),
                manifest=CvManifest.model_validate_json(manifest.read_text()),
            )
        except (OSError, ValidationError, UnicodeDecodeError):
            return None

    def put(self, plan_key: str, *, pdf: bytes, html: str, manifest: CvManifest) -> None:
        """Store a finished CV, manifest last.

        Order matters: ``get`` requires all three files, so writing the
        manifest last means an interrupted ``put`` leaves a directory that
        reads as a miss rather than as a CV with no explanation.
        """
        folder = self._directory / plan_key
        folder.mkdir(parents=True, exist_ok=True)
        (folder / _PDF).write_bytes(pdf)
        (folder / _HTML).write_text(html)
        (folder / _MANIFEST).write_text(manifest.model_dump_json(indent=2))
