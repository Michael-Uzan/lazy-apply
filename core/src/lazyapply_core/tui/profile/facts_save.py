"""Saving the hard facts together with the evidence files they name.

The facts tab used to write ``profile.json`` alone, and a retitled position left its evidence
file saying the old role. Now one ctrl+s is one group (``stories.sync.apply_together``):
profile.json, every job file whose front matter must follow, and, if the owner says so, the
files of positions they deleted. This module holds that flow and no widget but the question.

Two fingerprint checks, both just before the write. ``profile_file`` already refused a save
over a profile.json an editor changed; the files planning read are checked the same way, and
any mismatch refuses the whole save naming the file. The window between the check and the
replace is tiny and accepted: a lock would have to be honoured by the owner's editor too.

The question has three answers because two are not enough: ``n`` keeps the files (they show
as having no position on the evidence tab), and ``esc`` cancels the save entirely, which the
shared ``Confirm`` cannot say (its ``esc`` means no).
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import ClassVar

from rich.text import Text
from textual.app import App, ComposeResult
from textual.binding import Binding, BindingType
from textual.screen import ModalScreen
from textual.widgets import Static

from lazyapply_core.config import Settings
from lazyapply_core.domain import Evidence, Profile
from lazyapply_core.ingest.loader import load_evidence_if_any
from lazyapply_core.ingest.parser import ParseError
from lazyapply_core.ingest.profile import unmatched_positions
from lazyapply_core.profile_file import (
    ProfileChangedError,
    fingerprint_bytes,
    profile_text,
)
from lazyapply_core.stories.sync import SyncPlan, SyncRefusedError, apply_together, plan_sync
from lazyapply_core.tui.profile.open_story import OpenStory, touches

DELETE_QUESTION = "delete its stories too?"
"""Asked once when a deleted position still has evidence files."""

ANSWERS = "y delete them   n keep them   esc cancel the save"
"""The keys of the question, in the order of the three answers."""


class FactsSaveRefusedError(Exception):
    """The save did not happen and nothing was written; the message is for the status line."""


def commit(profile_path: Path, new: Profile, plan: SyncPlan, *, drop: bool, expected: str) -> str:
    """Write ``new`` and the planned files as one group; return profile.json's new fingerprint.

    ``drop`` says whether the orphaned files are deleted too.

    Raises:
        FactsSaveRefusedError: profile.json or a planned file changed since it was read,
            or the write failed (every file is as it was).
    """
    try:
        current = profile_path.read_bytes()
    except FileNotFoundError:
        raise FactsSaveRefusedError(f"{ProfileChangedError()}. Press ctrl+r to reload.") from None
    if fingerprint_bytes(current) != expected:
        raise FactsSaveRefusedError(f"{ProfileChangedError()}. Press ctrl+r to reload.")

    removed = plan.orphaned if drop else ()
    touched = {path for path, _ in plan.rewrites} | set(removed)
    for path, fingerprint in plan.expected:
        if path in touched:
            _same(path, fingerprint)
    text = profile_text(current, new)
    writes: list[tuple[Path, str | None]] = [(profile_path, text), *plan.rewrites]
    writes.extend((path, None) for path in removed)
    try:
        apply_together(writes)
    except (OSError, ValueError) as exc:  # ValueError: UnicodeEncodeError on a lone surrogate
        notes = "".join(f" ({note})" for note in getattr(exc, "__notes__", ()))
        raise FactsSaveRefusedError(f"not saved: {exc}{notes}") from exc

    return fingerprint_bytes(text.encode("utf-8"))


@dataclass(frozen=True)
class Saving:
    """Everything one facts save needs: where the files are, what was read, what was typed."""

    profile_path: Path
    evidence_dir: Path
    old: Profile
    new: Profile
    origins: Sequence[int | None]
    expected: str
    """profile.json's fingerprint as the screen last read or saved it."""

    @classmethod
    def of(
        cls,
        settings: Settings,
        old: Profile,
        new: Profile,
        origins: Sequence[int | None],
        expected: str,
    ) -> Saving:
        return cls(settings.profile_path, settings.evidence_dir, old, new, origins, expected)


async def save_facts(
    app: App[None],
    saving: Saving,
    *,
    open_story: Callable[[], OpenStory | None],
    say: Callable[[str], None],
    blocked: Callable[[OpenStory], None],
    done: Callable[[str], Awaitable[None]],
) -> None:
    """Plan, ask if a deleted position has files, write the group; ``done`` gets the new
    fingerprint on success, ``say`` the reason on a refusal, and neither on a cancel.
    ``blocked`` gets the story instead when that is the reason, because it can end by itself.

    ``open_story`` is asked before the question: whatever the answer would be, the files of a
    story being worked on are not this save's to touch."""
    try:
        plan = plan_sync(saving.evidence_dir, saving.old, saving.new, saving.origins)
    except SyncRefusedError as exc:
        say(f"not saved: {exc}")
        return
    story = open_story()
    if story is not None and touches(story, plan, saving.old, saving.new, saving.origins):
        blocked(story)
        return

    async def write(drop: bool) -> None:
        try:
            fingerprint = commit(
                saving.profile_path, saving.new, plan, drop=drop, expected=saving.expected
            )
        except FactsSaveRefusedError as exc:
            say(str(exc))
            return
        say("")
        await done(fingerprint)

    async def answered(choice: bool | None) -> None:
        if choice is not None:
            await write(choice)

    if plan.orphaned:
        say("")
        app.push_screen(DropStories(plan.orphaned), answered)
    else:
        await write(False)


def unmatched_companies(
    profile: Profile, evidence_dir: Path, fallback: Mapping[str, Evidence]
) -> list[str]:
    """Companies of ``profile`` with no evidence filed under them, by the folder as it is now,
    so a rename that moved a file is not flagged; one broken file must not hide every flag,
    so the caller's copy stands in for it."""
    try:
        evidence = load_evidence_if_any(evidence_dir)
    except ParseError:
        evidence = dict(fallback)
    missing = unmatched_positions(profile, evidence.values())

    return [position.company for position in missing]


def _same(path: Path, fingerprint: str) -> None:
    try:
        now = fingerprint_bytes(path.read_bytes())
    except OSError:
        now = ""
    if now != fingerprint:
        raise FactsSaveRefusedError(
            f"{path.name} changed since it was opened. Press ctrl+r to reload."
        )


class DropStories(ModalScreen[bool | None]):
    """Delete the files of a deleted position? ``True`` yes, ``False`` keep, ``None`` cancel."""

    DEFAULT_CSS = """
    DropStories { align: center middle; }
    DropStories > Static {
        width: auto; max-width: 70; padding: 1 3;
        border: round $c-warning; background: $c-side-panel;
    }
    """
    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("y", "answer(True)", show=False),
        Binding("n", "answer(False)", show=False),
        Binding("escape", "answer(None)", show=False),
    ]

    def __init__(self, files: Sequence[Path]) -> None:
        super().__init__()
        self._names = [path.name for path in files]

    def compose(self) -> ComposeResult:
        listing = "\n".join(self._names)
        yield Static(Text(f"{DELETE_QUESTION}\n\n{listing}\n\n{ANSWERS}"), markup=False)

    def action_answer(self, choice: bool | None) -> None:
        self.dismiss(choice)
