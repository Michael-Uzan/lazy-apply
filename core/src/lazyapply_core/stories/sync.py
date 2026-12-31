"""Keeping a job's evidence files in step with the position they hang from.

A job file belongs to a position through ``slugify(company)`` (the join
``unmatched_positions`` uses). Retitle the position in hard facts and the file still says the
old role; rename the company and the file is orphaned. The first design only warned about
that. This module makes the same save change both: ``plan_sync`` works out, from the profile
before and after, the new text of every file that must change, and ``apply_together`` writes
them and ``profile.json`` as one group, so a failure halfway leaves every file as it was.

Only the ``company``, ``role``, ``start`` and ``end`` lines of a front matter are touched,
each cut in at its own line, so comments, key order, other keys and line endings stay. A
company rename keeps the file's name: the stem is half of every evidence id, and a rename
would orphan the cached judgments and CVs that cite them (owner decision).

Planning never writes and never trusts a neighbour: a file that does not parse is skipped,
and two positions sharing one company slug make their files ambiguous, so they are left
alone rather than guessed at. The rewritten text must parse back to what was meant, or the
whole save is refused naming the file.
"""

from __future__ import annotations

import os
import re
import threading
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from lazyapply_core.domain import EvidenceKind, Position, Profile
from lazyapply_core.ingest import front_matter
from lazyapply_core.ingest.errors import ParseError
from lazyapply_core.ingest.parser import parse_evidence
from lazyapply_core.ingest.slug import slugify
from lazyapply_core.stories.file import read_story_file

SYNCED_KEYS = ("company", "role", "start", "end")
"""The front matter keys a position owns, in the order a missing one is appended."""

_FRONT = re.compile(r"\A---\r?\n(?P<meta>.*?)\r?\n---[ \t]*\r?\n", re.DOTALL)


class SyncRefusedError(Exception):
    """A rewrite the parser would not read back as meant; the save must not happen."""

    def __init__(self, name: str, message: str) -> None:
        super().__init__(f"{name}: {message}")
        self.name = name


@dataclass(frozen=True)
class SyncPlan:
    """What a profile save must also do to the evidence folder."""

    rewrites: tuple[tuple[Path, str], ...]
    """Each file whose front matter changes, with its new full text."""

    orphaned: tuple[Path, ...]
    """Files of positions the save deletes: the owner decides whether they go too."""

    expected: tuple[tuple[Path, str], ...]
    """The fingerprint of every file in ``rewrites`` and ``orphaned`` as planning read it."""


def plan_sync(
    evidence_dir: Path, old: Profile, new: Profile, origins: Sequence[int | None]
) -> SyncPlan:
    """The files to rewrite and the files left without a position.

    ``origins[j]`` is the index in ``old`` that ``new.positions[j]`` came from (``None`` for a
    card added since), which is how a rename is told from a delete plus an add.

    Raises:
        SyncRefusedError: a rewrite would not parse back to the new values.
    """
    files = _job_files(evidence_dir)
    old_slugs = [_slug(position.company) for position in old.positions]
    new_slugs = {_slug(position.company) for position in new.positions}
    rewrites: list[tuple[Path, str]] = []
    orphaned: list[Path] = []
    seen: dict[Path, str] = {}
    for index, slug in enumerate(old_slugs):
        if slug is None or old_slugs.count(slug) > 1:
            continue
        mine = files.get(slug, [])
        survivor = _survivor(index, origins, new)
        if survivor is None:
            if slug not in new_slugs:
                orphaned.extend(path for path, _, _ in mine)
                seen.update({path: fingerprint for path, _, fingerprint in mine})
            continue
        for path, front, fingerprint in mine:
            text = _rewritten(path, survivor, front)
            if text is not None:
                rewrites.append((path, text))
                seen[path] = fingerprint

    return SyncPlan(tuple(rewrites), tuple(orphaned), tuple(seen.items()))


def position_moves(company: str, old: Profile, new: Profile, origins: Sequence[int | None]) -> bool:
    """Whether ``new`` drops a position at ``company`` or changes anything a job file takes from
    it. Its place in the list is not one of those."""
    slug = _slug(company)
    for index, position in enumerate(old.positions):
        if slug is None or _slug(position.company) != slug:
            continue
        survivor = _survivor(index, origins, new)
        if survivor is None or _owned(survivor) != _owned(position):
            return True

    return False


def apply_together(writes: Sequence[tuple[Path, str | None]]) -> None:
    """Write every new text and delete every ``None`` as one group.

    Each text goes to a temp file beside its target first, so a disk that fills or a name that
    is refused is found before anything is replaced. Then the files are replaced in turn and
    the deletions come last, the one step that cannot be undone cheaply; if one fails, every
    file already done is put back from the bytes saved before, and the error is raised.
    A file keeps its old mode.
    """
    saved = {path: _saved(path) for path, _ in writes}
    scratch: dict[Path, Path] = {}
    done: list[Path] = []
    try:
        for path, text in writes:
            if text is not None:
                scratch[path] = _scratch_path(path)
                _fill(scratch[path], text, saved[path])
        for path, text in writes:
            if text is not None:
                os.replace(scratch[path], path)
                done.append(path)
        for path, text in writes:
            if text is None:
                path.unlink()
                done.append(path)
    except BaseException as exc:
        stuck = [path for path in done if not _restore(path, saved[path])]
        if stuck:
            names = ", ".join(path.name for path in stuck)
            exc.add_note(f"could not be put back: {names}")
        raise
    finally:
        for temp in scratch.values():
            temp.unlink(missing_ok=True)


def _saved(path: Path) -> tuple[bytes, int] | None:
    try:
        return path.read_bytes(), path.stat().st_mode & 0o777
    except FileNotFoundError:
        return None


def _scratch_path(path: Path) -> Path:
    return path.with_name(f"{path.name}.{os.getpid()}-{threading.get_ident()}.sync")


def _fill(temp: Path, text: str, before: tuple[bytes, int] | None) -> None:
    temp.write_text(text, encoding="utf-8", newline="")
    if before is not None:
        temp.chmod(before[1])


def _restore(path: Path, before: tuple[bytes, int] | None) -> bool:
    """Put ``path`` back; False when it could not be. One failure must not stop the others."""
    try:
        if before is None:
            path.unlink(missing_ok=True)
            return True
        temp = path.with_name(f"{path.name}.{os.getpid()}-{threading.get_ident()}.undo")
        temp.write_bytes(before[0])
        temp.chmod(before[1])
        os.replace(temp, path)
    except OSError:
        return False

    return True


def _slug(company: str) -> str | None:
    try:
        return slugify(company)
    except ValueError:
        return None


def _owned(position: Position) -> dict[str, str]:
    """What a job file's front matter takes from its position, by ``SYNCED_KEYS``."""
    return {
        "company": position.company,
        "role": position.title,
        "start": position.start,
        "end": position.end,
    }


def _survivor(index: int, origins: Sequence[int | None], new: Profile) -> Position | None:
    for position, origin in zip(new.positions, origins, strict=False):
        if origin == index:
            return position

    return None


def _job_files(evidence_dir: Path) -> dict[str, list[tuple[Path, dict[str, Any], str]]]:
    """Job files by company slug; a file the parser rejects is not here."""
    found: dict[str, list[tuple[Path, dict[str, Any], str]]] = {}
    for path in sorted(evidence_dir.glob("*.md")) if evidence_dir.is_dir() else ():
        try:
            story_file = read_story_file(path)
            kind = front_matter.read_kind(story_file.front, path.name)
        except (ParseError, OSError, UnicodeDecodeError):
            continue
        slug = _slug(str(story_file.front.get("company") or ""))
        if kind is EvidenceKind.EMPLOYMENT and slug is not None:
            found.setdefault(slug, []).append((path, story_file.front, story_file.fingerprint))

    return found


def _rewritten(path: Path, position: Position, front: dict[str, Any]) -> str | None:
    """The file's new text, or ``None`` when its front matter already agrees."""
    wanted = _owned(position)
    text = path.read_bytes().decode("utf-8")
    match = _FRONT.match(text)
    if match is None:
        return None

    meta = match.group("meta")
    eol = "\r\n" if "\r\n" in text[: match.end()] else "\n"
    changed = False
    for key in SYNCED_KEYS:
        if str(front.get(key)) == wanted[key] and key in front:
            continue
        line = yaml.safe_dump({key: wanted[key]}, allow_unicode=True, width=10_000).rstrip("\n")
        meta = _with_line(meta, key, line, eol)
        changed = True
    if not changed:
        return None

    new_text = text[: match.start("meta")] + meta + text[match.end("meta") :]
    _check(path.name, new_text, wanted)

    return new_text


def _with_line(meta: str, key: str, line: str, eol: str) -> str:
    """``meta`` with ``key``'s line replaced in place, or ``line`` appended when it has none."""
    found = re.search(rf"^{key}:[^\r\n]*", meta, re.MULTILINE)
    if found is None:
        return f"{meta}{eol}{line}"

    return meta[: found.start()] + line + meta[found.end() :]


def _check(name: str, text: str, wanted: dict[str, str]) -> None:
    try:
        parse_evidence(text, source_file=name)
        got, _, _ = front_matter.split(text, name)
    except ParseError as exc:
        raise SyncRefusedError(name, f"the new front matter would not parse ({exc})") from exc
    for key, value in wanted.items():
        if str(got.get(key)) != value:
            raise SyncRefusedError(name, f"{key} would not read back as {value!r}")
