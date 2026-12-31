"""The evidence tab's three panes, and what keeps them true to the files.

The list, the form of the picked story and the help sit in one widget, so the screen holds only
keys. Everything about *when to reread* lives here, because that is where
the first version lost the owner's typing: it reread the picked story whenever the terminal
regained focus or a screen was popped, and a reread redraws the form. Now the form is redrawn
only when its own file changed and nothing is typed in it; a changed file under typing says so
and keeps the typing; an unchanged file refreshes the list and leaves the form alone, so the
cursor and the scroll stay too. ``reload`` (ctrl+r) is the one deliberate drop.

Writing is here too (save, add, delete), because the same question decides all of it: is
anything typed that this would drop? After a save the story is read back from its file, so the
form's fingerprint is the new one; keeping the old one made the owner's own save look like an
outside change at the next focus check. ``p`` and ``u`` are ``polish_flow``'s, which holds the
pane while its screen is up, so that the files are not followed from under it.

The profile is read from its file each time, not taken from the session: a job saved on Facts a
moment ago must have its row before the reload is done, and a story must not be filed under a name
the file no longer has.

A row without a title (a broken file, a position with no file) is followed by its path: when
the file is fixed or created, its first story is what the row now means.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Literal

from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.message import Message
from textual.widgets import Input, Static, TextArea

from lazyapply_core.domain import Profile
from lazyapply_core.ingest.errors import ParseError
from lazyapply_core.ingest.profile import load_profile
from lazyapply_core.service import Deps
from lazyapply_core.stories.file import Story, StoryFile, read_story_file
from lazyapply_core.tui.background import Background
from lazyapply_core.tui.profile import evidence_drops, polish_flow
from lazyapply_core.tui.profile.evidence_boxes import BOXED_FIELDS, PolishBox
from lazyapply_core.tui.profile.evidence_list import EvidenceColumn, EvidenceList, find_row
from lazyapply_core.tui.profile.evidence_menu import (
    HELP_EVIDENCE,
    PICK_FIRST,
    READ_ERRORS,
    Entry,
    entries,
)
from lazyapply_core.tui.profile.evidence_tab import EvidenceTab
from lazyapply_core.tui.profile.evidence_writes import moved, write_story
from lazyapply_core.tui.profile.facts_menu import FieldError
from lazyapply_core.tui.profile.help import help_markup
from lazyapply_core.tui.profile.open_story import OpenStory, named
from lazyapply_core.tui.profile.template_picker import Pick, TemplatePicker
from lazyapply_core.tui.session import Session
from lazyapply_core.tui.theme import styled


class EvidencePane(Horizontal):
    """The list, the picked story's form and the help; the screen asks it to check or reload."""

    class Written(Message):
        """A story was saved or deleted; the screen tells the app."""

        def __init__(self, kind: Literal["saved", "deleted"]) -> None:
            super().__init__()
            self.kind = kind

    DEFAULT_CSS = """
    EvidencePane { height: 1fr; }
    #ev-slot { width: 1fr; padding: 0 2; }
    EvidenceTab { height: 1fr; }
    #ev-help { width: 36; padding: 0 2; background: $c-side-panel; }
    .e-note { margin-top: 1; }
    #ev-status { height: auto; color: $c-warning; }
    """

    def __init__(
        self,
        evidence_dir: Path,
        profile_path: Path,
        session: Callable[[], Session],
        models: Callable[[], tuple[Deps, Background]],
        id: str | None = None,
    ) -> None:
        super().__init__(id=id)
        self.directory = evidence_dir
        self._profile_path = profile_path
        self._session = session
        """Asked each time, because the app hands the screen a new session after a reload."""
        self.models = models
        """What a polish call needs, asked for at ``p``: settings can change while this is up."""
        self.held = False
        """True while ``p`` or ``u`` is open: the files are not followed from under it."""
        self._clearable = False
        """True while the status line is about a flagged box: fixing the box clears it."""

    def compose(self) -> ComposeResult:
        yield EvidenceColumn()
        with Vertical(id="ev-slot"):
            yield Static(id="ev-status", markup=False)
            yield EvidenceTab()
        yield Static(styled(help_markup(HELP_EVIDENCE)), id="ev-help")

    @property
    def tab(self) -> EvidenceTab:
        return self.query_one(EvidenceTab)

    def profile(self) -> Profile:
        """The profile as its file holds it now; the one in use when the file cannot be read."""
        try:
            return load_profile(self._profile_path)
        except (ParseError, OSError):
            return self._session().profile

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

    def story_name(self) -> str:
        """What a question calls the story in the form."""
        entry = self.tab.entry

        return named(entry.title if entry is not None else None)

    def open_story(self) -> OpenStory | None:
        """The story being worked on; ``None`` for one only looked at. Two count with nothing
        typed: a polish holds its file as it was read, and a new story copied its job's facts
        when the job was picked, so it would be filed under the old ones."""
        tab = self.tab
        pick, entry = tab.pending, tab.entry
        if not (self.held or pick is not None or tab.dirty()):
            return None
        if pick is not None:
            company = pick.heading if pick.template.kind == "employment" else None
            return OpenStory(pick.target, None, company)

        return OpenStory(entry.path, entry.title, None) if entry is not None else None

    async def reload(self) -> None:
        """Reread the folder and the picked story, asking first when that drops typing. A new
        story has no file to go back to, so it is dropped whole: with no other story to pick
        instead, this is the only way out of one."""
        new = self.tab.pending is not None
        await evidence_drops.may_drop(self, self._drop_new if new else self._reread)

    async def _reread(self) -> None:
        rows = self.refill()
        await self._reshow(rows)

    async def _drop_new(self) -> None:
        await self.tab.show(None, None)
        self.say("")
        self.refill()

    async def check_files(self) -> None:
        """Back from the editor, or a screen was popped: follow the files, keep the typing."""
        if self.held:
            return
        tab = self.query_one(EvidenceTab)
        rows = self.refill()
        shown = tab.story_file
        if shown is not None and not moved(shown):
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
        story = await self.typed_story()
        if story is None:
            return
        tab = self.tab
        pick, entry = tab.pending, tab.entry
        path = pick.target if pick is not None else entry.path  # type: ignore[union-attr]  # a story with no pick has an entry
        refused = write_story(story, pick=pick, entry=entry, story_file=tab.story_file)
        if refused is not None:
            await self.refuse(refused.message, refused.field)
            return
        await self.settle(path, story.title)

    async def typed_story(self) -> Story | None:
        """The story the form holds now; ``None``, having said why, when there is none."""
        tab = self.tab
        if tab.pending is None and tab.entry is None:
            self.say(PICK_FIRST)
            return None
        story = tab.values()
        if isinstance(story, FieldError):
            await self.refuse(story.message, story.field)
            return None

        return story

    async def settle(self, path: Path, title: str) -> None:
        """A story was written: show it as its file now holds it, and tell the screen."""
        self.say("")
        await self._reopen(path, title)
        self.post_message(self.Written("saved"))

    async def add(self) -> None:
        """``a``: choose a template and a place, then draw an empty form for it."""
        await evidence_drops.may_drop(self, self._open_picker)

    async def delete(self) -> None:
        """``D``: ask, then remove the picked story (and its file, when it was the last)."""
        await evidence_drops.delete(self)

    async def polish(self) -> None:
        """``p``: see ``polish_flow``."""
        await polish_flow.polish(self)

    async def use_own_words(self) -> None:
        """``u``: see ``polish_flow``."""
        await polish_flow.use_own_words(self)

    async def on_polish_box_clicked(self, event: PolishBox.Clicked) -> None:
        event.stop()
        await self.polish()

    async def refuse(self, message: str, field: str | None) -> None:
        boxed = field in BOXED_FIELDS
        if boxed and field is not None:
            await self.tab.flag(field, message)
        self.say(message)
        self._clearable = boxed

    async def _reopen(self, path: Path, title: str) -> None:
        """Show ``title`` as the file now holds it: its new fingerprint, no longer a new story."""
        rows = entries(self.directory, self.profile())
        row = find_row(rows, path, title)
        self.query_one(EvidenceList).fill(rows, keep=row)
        if row is None:
            await self.query_one(EvidenceTab).show(None, None)
        else:
            await self._show(row)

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
            self.say("")
            self.refill()
            tab.focus_first()

        await self.app.push_screen(TemplatePicker(self.directory, profile), chosen)

    def say(self, text: str) -> None:
        self._clearable = False
        self.query_one("#ev-status", Static).update(text)

    def on_input_changed(self, event: Input.Changed) -> None:
        if self._clearable:
            self.say("")

    def on_text_area_changed(self, event: TextArea.Changed) -> None:
        if self._clearable:
            self.say("")

    # -- reading ---------------------------------------------------------------

    def refill(self) -> tuple[Entry, ...]:
        rows = entries(self.directory, self.profile())
        self.query_one(EvidenceList).fill(rows, keep=self.query_one(EvidenceTab).entry)

        return rows

    async def _reshow(self, rows: tuple[Entry, ...]) -> None:
        shown = self.query_one(EvidenceTab).entry
        if shown is None:
            return
        row = find_row(rows, shown.path, shown.title)
        await self._show(row if row is not None else shown)

    async def _show(self, entry: Entry) -> None:
        self.say("")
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

        await evidence_drops.may_drop(self, show)
