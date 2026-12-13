"""Composed bullets and title picks on disk, one JSON file per key.

Filesystem, not SQLite, for the reason the design gives: Phase 1's character
is artefacts you can ``cat``. A hash-keyed directory of JSON is inspectable,
git-diffable, testable with ``tmp_path`` and needs no migrations, and Phase 3
can put a Protocol seam in front of it the way ``VectorStore`` already has
one.

Everything here treats a bad file as a miss rather than as an error.
Composed bullets are derived data: recomputing them is always correct, and
the alternative -- a half-written file from an interrupted run being fatal --
trades a free recomputation for a crash.

Three failures, which is exactly three: the file cannot be read (``OSError``),
its bytes are not UTF-8 (``UnicodeDecodeError``, the one an interrupted write
actually produces), or its JSON does not fit the schema
(``ValidationError``). Not ``json.JSONDecodeError``: ``model_validate_json``
raises ``ValidationError`` for malformed JSON too, so naming it would be an
except clause that never fires, hiding the gap that ``UnicodeDecodeError``
was missing from the list.
"""

from __future__ import annotations

from pathlib import Path

from pydantic import ValidationError

from lazyapply_core.compose.schema import PickedTitle, PositionBullets, RankedProjects


class BulletCache:
    """One JSON file per ``position_key``."""

    def __init__(self, directory: Path) -> None:
        self._directory = directory

    def get(self, key: str) -> PositionBullets | None:
        """The stored bullets for ``key``, or None on a miss or a bad file."""
        path = self._path(key)
        if not path.is_file():
            return None
        try:
            return PositionBullets.model_validate_json(path.read_text())
        except (OSError, ValidationError, UnicodeDecodeError):
            return None

    def put(self, key: str, bullets: PositionBullets) -> None:
        """Store ``bullets`` under ``key``, creating the directory if needed."""
        self._directory.mkdir(parents=True, exist_ok=True)
        self._path(key).write_text(bullets.model_dump_json(indent=2))

    def _path(self, key: str) -> Path:
        return self._directory / f"{key}.json"


class TitleCache:
    """One JSON file per ``pick_key``. A bad file is a miss, as above."""

    def __init__(self, directory: Path) -> None:
        self._directory = directory

    def get(self, key: str) -> PickedTitle | None:
        path = self._directory / f"{key}.json"
        if not path.is_file():
            return None
        try:
            return PickedTitle.model_validate_json(path.read_text())
        except (OSError, ValidationError, UnicodeDecodeError):
            return None

    def put(self, key: str, picked: PickedTitle) -> None:
        self._directory.mkdir(parents=True, exist_ok=True)
        (self._directory / f"{key}.json").write_text(picked.model_dump_json(indent=2))


class ProjectRankCache:
    """One JSON file per ``ranking_key``. A bad file is a miss, as above."""

    def __init__(self, directory: Path) -> None:
        self._directory = directory

    def get(self, key: str) -> RankedProjects | None:
        path = self._directory / f"{key}.json"
        if not path.is_file():
            return None
        try:
            return RankedProjects.model_validate_json(path.read_text())
        except (OSError, ValidationError, UnicodeDecodeError):
            return None

    def put(self, key: str, ranked: RankedProjects) -> None:
        self._directory.mkdir(parents=True, exist_ok=True)
        (self._directory / f"{key}.json").write_text(ranked.model_dump_json(indent=2))
