"""The evidence tab's list and words, with no widgets.

The list is built from the folder, not from the session's loaded evidence: the session reads
evidence once at start-up, and this tab edits files, so it must show what the files say now. A
file that does not parse is one entry carrying the parser's message, never an exception: the
owner's hand edit must not stop the screen from opening, and the message says what to fix.

Jobs come first, in the order of ``profile.json``'s positions, because that is the order the
hard-facts tab and the CV use; a job file no position claims follows them with a warning on
each story. Projects come last, by name. A position with no file is listed too, so the gap is
visible where the stories would be.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from lazyapply_core.domain import Profile
from lazyapply_core.ingest import front_matter
from lazyapply_core.ingest.errors import ParseError
from lazyapply_core.ingest.slug import slugify
from lazyapply_core.stories.file import Story, StoryFile, read_story_file
from lazyapply_core.stories.polished import polish_state

OWN_MARK = "\N{LOWER RIGHT PENCIL}"
"""The mark of a story in the owner's words, and of a polish an answer has outdated: in both
there is no polish of what the answers say now."""

POLISHED_MARK = "\N{SPARKLES}"
"""The mark of a story whose accepted polish still matches its answers."""

NO_POSITION = "no matching position in hard facts"
"""Said of a job file whose company is none of the profile's positions."""

NO_EVIDENCE = "no evidence yet: press a"
"""Said of a position with no file; ``a`` (new story) arrives in the next task."""

BROKEN_FILE_FIX = "Fix the file, then press ctrl+r (o opens it)."
"""What to do about a file that does not parse."""

NOTE_HAND_EDITED = (
    "edited outside lazyapply. Your old answers are kept until you polish; then this text "
    "replaces them"
)
"""Above the single box of a story whose paragraph or tags no longer match its answers."""

NOTE_CHANGED = (
    "\N{LOWER RIGHT PENCIL} changed since polish: p to polish again, u to use your own words"
)
"""Above the form of a story whose answers changed after its polish was accepted."""

NOTE_NEW = "new story \N{EM DASH} not saved yet"
"""Above the form of a story that is not in a file yet."""

READ_ERRORS = (ParseError, OSError, UnicodeDecodeError)
"""What reading an evidence file may raise: the parser's complaint, the disk, bad bytes. One
tuple, so the list and the form catch the same things."""

PICK_FIRST = "pick a story on the left, or press a to add one"
"""What a key that acts on the form says when there is no story in it."""

HELP_EVIDENCE = (
    "What is evidence?\n"
    "Short, true stories of your work. When you check a posting, each requirement is matched "
    "against these and the verdict quotes them.\n\n"
    "Used for\n"
    "\N{BULLET} deciding whether you fit\n"
    "\N{BULLET} the citations under the verdict\n"
    "\N{BULLET} every CV bullet. A bullet can only say what a story says\n\n"
    "How to fill in\n"
    "One story = one piece of work. Problem \N{RIGHTWARDS ARROW} what you did \N{RIGHTWARDS ARROW}"
    " result. Write everything in your own words, then p.\n\n"
    "Important\n"
    "\N{BULLET} Missing here = missing from your CV.\n"
    "\N{BULLET} Ten small true stories beat three big vague ones.\n"
    "\N{BULLET} Numbers win interviews, but only real ones."
)
"""The right-hand panel, as the facts tab's help is: blocks split on a blank line, the first
line of each block its heading."""


@dataclass(frozen=True)
class Entry:
    """One row of the list: a story, or a file (or gap) that has none to show."""

    group: Literal["job", "project"]
    heading: str
    """The company or project name the row is listed under."""
    path: Path
    """The file the row is in; for a position with no file, the file it would be."""
    title: str | None
    """The story's heading; ``None`` for a file that did not parse and for a missing file."""
    mark: str
    problem: str | None


def entries(evidence_dir: Path, profile: Profile) -> tuple[Entry, ...]:
    """Every story in the folder, jobs then projects, plus a row for each gap or broken file."""
    order = {slugify(position.company): index for index, position in enumerate(profile.positions)}
    names = {slugify(position.company): position.company for position in profile.positions}
    jobs: dict[int, list[Entry]] = {}
    strays: list[Entry] = []
    projects: list[tuple[str, list[Entry]]] = []
    filed: set[str] = set()
    for path in sorted(evidence_dir.glob("*.md")):
        parsed, error = _read(path)
        front = _front(path, parsed)
        if front.get("kind") == "project" or front.get("name"):
            projects.append(_project(path, front, parsed, error))
            continue
        company = _company(front, path, order)
        if company is not None and company in order:
            filed.add(company)
            jobs.setdefault(order[company], []).extend(
                _rows("job", names[company], path, parsed, error, problem=None)
            )
        else:
            heading = str(front.get("company") or path.stem)
            strays.extend(_rows("job", heading, path, parsed, error, problem=NO_POSITION))
    rows: list[Entry] = []
    for company, index in order.items():
        if company in filed:
            rows.extend(jobs[index])
        else:
            rows.append(_missing(evidence_dir, names[company], company))
    rows.extend(strays)
    for _, group in sorted(projects, key=lambda item: item[0].lower()):
        rows.extend(group)

    return tuple(rows)


def _read(path: Path) -> tuple[StoryFile | None, str | None]:
    try:
        return read_story_file(path), None
    except READ_ERRORS as exc:
        return None, str(exc)


def _front(path: Path, parsed: StoryFile | None) -> dict[str, Any]:
    """The file's front matter, read even when a story below it is broken.

    Only a file whose front matter itself is unreadable has none; its name then stands in."""
    if parsed is not None:
        return parsed.front
    try:
        meta, _, _ = front_matter.split(path.read_text(encoding="utf-8"), path.name)
    except READ_ERRORS:
        return {}

    return meta


def _company(front: dict[str, Any], path: Path, order: dict[str, int]) -> str | None:
    """The slug a job file is filed under: its company, or its own name when it has none.

    ``None`` when neither gives a slug; the file is then a stray."""
    company = front.get("company")
    if not company:
        return path.stem if path.stem in order else None

    return _slug_or_none(str(company))


def _slug_or_none(text: str) -> str | None:
    try:
        return slugify(text)
    except ValueError:
        return None


def _project(
    path: Path, front: dict[str, Any], parsed: StoryFile | None, error: str | None
) -> tuple[str, list[Entry]]:
    name = str(front.get("name") or path.stem)

    return name, _rows("project", name, path, parsed, error, problem=None)


def mark_of(story: Story) -> str:
    """The list's mark for ``story``."""
    return POLISHED_MARK if polish_state(story) == "polished" else OWN_MARK


def _rows(
    group: Literal["job", "project"],
    heading: str,
    path: Path,
    parsed: StoryFile | None,
    error: str | None,
    *,
    problem: str | None,
) -> list[Entry]:
    if parsed is None:
        return [Entry(group, heading, path, None, "", error)]

    return [
        Entry(group, heading, path, story.title, mark_of(story), problem)
        for story in parsed.stories
    ]


def _missing(evidence_dir: Path, company: str, slug: str) -> Entry:
    return Entry("job", company, evidence_dir / f"{slug}.md", None, "", NO_EVIDENCE)
