"""The evidence tab's three panes, and what keeps them true to the files.

The list, the form of the picked story and the help sit in one widget so the screen decides
only which tab is showing. Everything about *when to reread* lives here, because that is where
the first version lost the owner's typing: it reread the picked story whenever the terminal
regained focus or a screen was popped, and a reread redraws the form. Now the form is redrawn
only when its own file changed and nothing is typed in it; a changed file under typing says so
and keeps the typing; an unchanged file refreshes the list and leaves the form alone, so the
cursor and the scroll stay too. ``reload`` (ctrl+r) is the one deliberate drop.

Writing is here too (save, add, delete), because the same question decides all of it: is
anything typed that this would drop? After a save the story is read back from its file, so the
form's fingerprint is the new one; keeping the old one made the owner's own save look like an
outside change at the next focus check.

A row without a title (a broken file, a position with no file) is followed by its path: when
the file is fixed or created, its first story is what the row now means.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Literal

from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.message import Message
from textual.widgets import Input, Static, TextArea

from lazyapply_core.domain import Profile
from lazyapply_core.ingest.errors import ParseError
from lazyapply_core.ingest.profile import load_profile
from lazyapply_core.profile_file import fingerprint_bytes
from lazyapply_core.stories.file import StoryFile, read_story_file
from lazyapply_core.tui.confirm import Confirm
from lazyapply_core.tui.profile.evidence_list import EvidenceList, find_row
from lazyapply_core.tui.profile.evidence_menu import (
    HELP_EVIDENCE,
    READ_ERRORS,
    Entry,
    entries,
)
from lazyapply_core.tui.profile.evidence_tab import BOXED_FIELDS, EvidenceTab
from lazyapply_core.tui.profile.evidence_writes import remove_story, write_story
from lazyapply_core.tui.profile.facts_menu import FieldError
from lazyapply_core.tui.profile.help import help_markup
from lazyapply_core.tui.profile.template_picker import Pick, TemplatePicker
from lazyapply_core.tui.theme import styled

PICK_FIRST = "pick a story on the left, or press a to add one"
"""What ctrl+s says when there is no story in the form."""

NEW_STORY = "the new story"
"""What a drop question calls a story that is not in a file yet."""


class EvidencePane(Horizontal):
    """The list, the picked story's form and the help; the screen asks it to check or reload."""

    class Written(Message):
        """A story was saved or deleted; the screen tells the app."""

        def __init__(self, kind: Literal["saved", "deleted"]) -> None:
            super().__init__()
            self.kind = kind

    DEFAULT_CSS = """
    EvidencePane { height: 1fr; }
    #ev-list { width: 30; background: $c-side-panel; }
    #ev-slot { width: 1fr; padding: 0 2; }
    EvidenceTab { height: 1fr; }
    #ev-help { width: 36; padding: 0 2; background: $c-side-panel; }
    .e-note { margin-top: 1; }
    #ev-status { height: auto; color: $c-warning; }
    """

    def __init__(
        self,
        evidence_dir: Path,
        profile: Callable[[], Profile],
        profile_path: Path,
        id: str | None = None,
    ) -> None:
        super().__init__(id=id)
        self._dir = evidence_dir
        self._profile = profile
        self._profile_path = profile_path
        self._clearable = False
        """True while the status line is about a flagged box: fixing the box clears it."""

    def compose(self) -> ComposeResult:
        yield EvidenceList(id="ev-list")
        with Vertical(id="ev-slot"):
            yield Static(id="ev-status", markup=False)
            yield EvidenceTab()
        yield Static(styled(help_markup(HELP_EVIDENCE)), id="ev-help")

    # -- what the screen asks --------------------------------------------------

    def focus_list(self) -> None:
        self.query_one(EvidenceList).focus()

    def open_target(self) -> Path | None:
        """The picked story's file when it exists; ``None`` when there is nothing to open."""
        picked = self.query_one(EvidenceTab).entry
        if picked is not None and picked.path.exists():
            return picked.path

        return None

    def dirty(self) -> bool:
        """True when the form holds typing the file does not."""
        return self.query_one(EvidenceTab).dirty()

    async def reload(self) -> None:
        """Reread the folder and the picked story, dropping anything typed in it."""
        rows = self._refresh()
        await self._reshow(rows)

    async def check_files(self) -> None:
        """Back from the editor, or a screen was popped: follow the files, keep the typing."""
        tab = self.query_one(EvidenceTab)
        rows = self._refresh()
        shown = tab.story_file
        if shown is not None and not _moved(shown):
            return
        if shown is not None and tab.dirty():
            self.notify(
                f"{shown.path.name} changed outside; ctrl+r to reload and drop your typing",
                markup=False,
            )
            return
        await self._reshow(rows)

    # -- writing ---------------------------------------------------------------

    async def save(self) -> None:
        """ctrl+s: write the form's story, or say why not; nothing is written on a refusal."""
        tab = self.query_one(EvidenceTab)
        pick, entry = tab.pending, tab.entry
        if pick is not None:
            path = pick.target
        elif entry is not None:
            path = entry.path
        else:
            self._say(PICK_FIRST)
            return
        story = tab.values()
        if isinstance(story, FieldError):
            await self._refuse(tab, story.message, story.field)
            return
        refused = write_story(story, pick=pick, entry=entry, story_file=tab.story_file)
        if refused is not None:
            await self._refuse(tab, refused.message, refused.field)
            return
        self._say("")
        await self._reopen(path, story.title)
        self.post_message(self.Written("saved"))

    async def add(self) -> None:
        """``a``: choose a template and a place, then draw an empty form for it."""
        await self._may_drop(self._open_picker)

    async def delete(self) -> None:
        """``D``: ask, then remove the picked story (and its file, when it was the last)."""
        tab = self.query_one(EvidenceTab)
        entry, story_file = tab.entry, tab.story_file
        if entry is None or entry.title is None or story_file is None:
            return
        last = len(story_file.stories) == 1
        tail = " and its file, the last story in it" if last else ""

        async def answered(yes: bool | None) -> None:
            if not yes:
                return
            refused = remove_story(entry, story_file)
            if refused is not None:
                self._say(refused.message)
                return
            self._say("")
            self.query_one(EvidenceList).fill(entries(self._dir, self._profile()))
            await tab.show(None, None)
            self.post_message(self.Written("deleted"))

        await self.app.push_screen(Confirm(f'delete "{entry.title}"{tail}?'), answered)

    async def _refuse(self, tab: EvidenceTab, message: str, field: str | None) -> None:
        boxed = field in BOXED_FIELDS
        if boxed and field is not None:
            await tab.flag(field, message)
        self._say(message)
        self._clearable = boxed

    async def _reopen(self, path: Path, title: str) -> None:
        """Show ``title`` as the file now holds it: its new fingerprint, no longer a new story."""
        rows = entries(self._dir, self._profile())
        row = find_row(rows, path, title)
        self.query_one(EvidenceList).fill(rows, keep=row)
        if row is None:
            await self.query_one(EvidenceTab).show(None, None)
        else:
            await self._show(row)

    async def _may_drop(self, then: Callable[[], Awaitable[None]]) -> None:
        """Run ``then`` now, or after the owner agrees to drop what is typed in the form."""
        tab = self.query_one(EvidenceTab)
        if not tab.dirty():
            await then()
            return
        shown = tab.entry.title if tab.entry is not None else None
        what = f'"{shown}"' if shown else NEW_STORY
        question = f"drop your changes to {what}?"

        async def answered(yes: bool | None) -> None:
            if yes:
                await then()
            else:
                self._refresh()

        await self.app.push_screen(Confirm(question), answered)

    async def _open_picker(self) -> None:
        try:
            profile = load_profile(self._profile_path)
        except (ParseError, OSError) as exc:
            self.notify(str(exc), markup=False)
            return

        async def chosen(pick: Pick | None) -> None:
            if pick is None:
                return
            tab = self.query_one(EvidenceTab)
            await tab.show_new(pick)
            self._say("")
            self._refresh()
            tab.focus_first()

        await self.app.push_screen(TemplatePicker(self._dir, profile), chosen)

    def _say(self, text: str) -> None:
        self._clearable = False
        self.query_one("#ev-status", Static).update(text)

    def on_input_changed(self, event: Input.Changed) -> None:
        if self._clearable:
            self._say("")

    def on_text_area_changed(self, event: TextArea.Changed) -> None:
        if self._clearable:
            self._say("")

    # -- reading ---------------------------------------------------------------

    def _refresh(self) -> tuple[Entry, ...]:
        rows = entries(self._dir, self._profile())
        self.query_one(EvidenceList).fill(rows, keep=self.query_one(EvidenceTab).entry)

        return rows

    async def _reshow(self, rows: tuple[Entry, ...]) -> None:
        shown = self.query_one(EvidenceTab).entry
        if shown is None:
            return
        row = find_row(rows, shown.path, shown.title)
        await self._show(row if row is not None else shown)

    async def _show(self, entry: Entry) -> None:
        self._say("")
        story_file: StoryFile | None = None
        if entry.title is not None:
            try:
                story_file = read_story_file(entry.path)
            except READ_ERRORS as exc:
                entry = Entry(entry.group, entry.heading, entry.path, None, "", str(exc))
        await self.query_one(EvidenceTab).show(entry, story_file)

    async def on_evidence_list_picked(self, event: EvidenceList.Picked) -> None:
        event.stop()
        picked = event.entry
        tab = self.query_one(EvidenceTab)
        shown = tab.entry
        if (
            tab.dirty()
            and shown is not None
            and (shown.path, shown.title) == (picked.path, picked.title)
        ):
            return

        async def show() -> None:
            await self._show(picked)

        await self._may_drop(show)


def _moved(story_file: StoryFile) -> bool:
    try:
        return fingerprint_bytes(story_file.path.read_bytes()) != story_file.fingerprint
    except OSError:
        return True
