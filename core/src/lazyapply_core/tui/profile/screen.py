"""The profile screen: two tabs, the hard facts and the evidence stories.

Layout: the tabs on top, the showing tab's pane, the keys at the bottom. Each tab is one
widget (``facts_pane``, ``evidence_pane``) that owns its form, its files and its save. What is
left here is what neither can decide alone: which tab a key goes to, when to look at the files
again, and whether leaving would drop typing in either.

A save applies from the next posting: the screen posts ``ProfileSaved`` and the app
reloads (``tui/reload.py``); a posting already running keeps what it started with.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, ClassVar, Literal, cast

from rich.text import Text
from textual.app import ComposeResult
from textual.binding import Binding, BindingType
from textual.message import Message
from textual.screen import Screen
from textual.widgets import Static

from lazyapply_core.service import Deps
from lazyapply_core.tui.background import Background
from lazyapply_core.tui.confirm import Confirm
from lazyapply_core.tui.profile.evidence_list import EvidenceList
from lazyapply_core.tui.profile.evidence_pane import EvidencePane
from lazyapply_core.tui.profile.facts_pane import FactsPane
from lazyapply_core.tui.profile.field_flags import ERROR_CLASS
from lazyapply_core.tui.reload import FilesChecked
from lazyapply_core.tui.session import Session
from lazyapply_core.tui.theme import PALETTE, styled

if TYPE_CHECKING:
    from lazyapply_core.tui.app import LazyApplyApp

KEYS_FACTS = "1 facts   2 evidence   ctrl+s save   o open file   ctrl+r reload   esc back"
"""The key line on the facts tab; every binding the tab has, in one place."""

KEYS_EVIDENCE = (
    "1 facts   2 evidence   \N{LEFTWARDS ARROW} u my words  p polish \N{RIGHTWARDS ARROW}   "
    "a add   D delete   ctrl+s save   o open file   ctrl+r reload   esc back"
)
"""The key line on the evidence tab; every binding the tab has, in one place. ``u`` and ``p`` are
a pair, back and forward, as undo and redo are; the arrows are signs, not keys."""

SAVED = "saved, used from the next posting"
"""Said after a save on either tab: a posting already running keeps what it started with."""

LEAVE_QUESTION = "leave without saving?"
"""Asked on esc when a form differs from what its file says."""

DELETED = "story deleted"
"""Said after a story is deleted from the evidence tab."""

Tab = Literal["facts", "evidence"]


class ProfileSaved(Message):
    """Something in the profile or the evidence was written; the app may reload what it holds."""


class ProfileScreen(Screen[None]):
    AUTO_FOCUS = ""
    DEFAULT_CSS = (
        """
    ProfileScreen { background: $c-background; padding: 1 2; }
    #tabs { height: auto; background: $c-bars; padding: 0 2; }
    #evidence { height: 1fr; margin-top: 1; }
    .section { margin-top: 2; }
    ProfileScreen Input, ProfileScreen TextArea { background: $c-bars; }
    ProfileScreen Input > .input--placeholder,
    ProfileScreen TextArea > .text-area--placeholder {
        color: $c-placeholder; text-style: italic;
    }
    TextArea { height: 5; }
    .label { color: $c-muted; margin-top: 1; }
    .hint { color: $c-muted; }
    .card { height: auto; border: round $c-bars; padding: 0 1; margin-top: 1; }
    .card-head { height: 1; }
    .grow { width: 1fr; color: $c-company; }
    .flag { color: $c-warning; }
    .bad { border: tall $c-move-drop; }
    #chips { height: auto; }
    #keys { height: auto; background: $c-bars; color: $c-muted; padding: 0 2; margin-top: 1; }
    """
        + f".{ERROR_CLASS} {{ color: $c-move-drop; }}"
    )
    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("1", "tab('facts')", show=False),
        Binding("2", "tab('evidence')", show=False),
        Binding("ctrl+s", "save", show=False, priority=True),
        Binding("a", "add", show=False),
        Binding("D", "delete", show=False),
        Binding("p", "polish", show=False),
        Binding("u", "own_words", show=False),
        Binding("o,ctrl+o", "open", show=False),
        Binding("ctrl+r", "reload", show=False),
        Binding("escape", "back", show=False),
    ]

    def __init__(self, session: Session, tab: Tab = "facts") -> None:
        super().__init__()
        self._session = session
        self._tab: Tab = tab

    def compose(self) -> ComposeResult:
        yield Static(id="tabs")
        facts = FactsPane(lambda: self._session, id="facts")
        yield facts
        yield EvidencePane(
            self._session.settings.evidence_dir,
            lambda: facts.profile or self._session.profile,
            self._session.settings.profile_path,
            self._models,
            id="evidence",
        )
        yield Static(KEYS_FACTS, id="keys", markup=False)

    async def on_mount(self) -> None:
        await self._facts.reload()
        self._draw_tab()
        await self._evidence.reload()
        # ``o`` launches an editor and pushes nothing, so no screen ever resumes; the
        # terminal regaining focus is the only sign the owner is back.
        self.watch(self.app, "app_focus", self._focus_changed)

    @property
    def _facts(self) -> FactsPane:
        return self.query_one(FactsPane)

    @property
    def _evidence(self) -> EvidencePane:
        return self.query_one(EvidencePane)

    def use(self, session: Session) -> None:
        self._session = session

    def _models(self) -> tuple[Deps, Background]:
        app = cast("LazyApplyApp", self.app)

        return self._session.deps, app.background

    # -- back from somewhere else ----------------------------------------------

    async def _focus_changed(self, focused: bool) -> None:
        if focused:
            await self._check_files()

    async def on_screen_resume(self) -> None:
        """A screen pushed over this one was popped."""
        if self.is_mounted:
            await self._check_files()

    async def _check_files(self) -> None:
        """Back from the editor: look at the files both tabs show."""
        self.post_message(FilesChecked())
        await self._facts.check_file()
        await self._evidence.check_files()

    # -- keys ------------------------------------------------------------------

    def action_tab(self, tab: Tab) -> None:
        self._tab = tab
        self._draw_tab()

    def action_open(self) -> None:
        opener = self._session.opener
        if self._tab == "facts":
            opener.open(self._session.settings.profile_path)
            return
        target = self._evidence.open_target()
        if target is not None:
            opener.open(target)
        else:
            opener.reveal(self._session.settings.evidence_dir)

    async def action_reload(self) -> None:
        await (self._facts if self._tab == "facts" else self._evidence).reload()

    async def action_save(self) -> None:
        await (self._facts if self._tab == "facts" else self._evidence).save()

    async def action_add(self) -> None:
        if self._tab == "evidence":
            await self._evidence.add()

    async def action_delete(self) -> None:
        if self._tab == "evidence":
            await self._evidence.delete()

    async def action_polish(self) -> None:
        if self._tab == "evidence":
            await self._evidence.polish()

    async def action_own_words(self) -> None:
        if self._tab == "evidence":
            await self._evidence.use_own_words()

    def action_back(self) -> None:
        if self.focused is not None and not isinstance(self.focused, EvidenceList):
            self.set_focus(None)
            return
        if not self._facts.dirty() and not self._evidence.dirty():
            self.app.pop_screen()
            return

        def answered(leave: bool | None) -> None:
            if leave:
                self.app.pop_screen()

        self.app.push_screen(Confirm(LEAVE_QUESTION), answered)

    # -- something was written -------------------------------------------------

    async def on_facts_pane_written(self, event: FactsPane.Written) -> None:
        """The facts were saved, maybe with evidence files: follow those, then tell the app."""
        event.stop()
        await self._evidence.check_files()
        self._announce(SAVED)

    def on_evidence_pane_written(self, event: EvidencePane.Written) -> None:
        """A story was saved or deleted: say so, and tell the app."""
        event.stop()
        self._announce(SAVED if event.kind == "saved" else DELETED)

    def _announce(self, text: str) -> None:
        self.notify(text, markup=False)
        self.post_message(ProfileSaved())

    # -- drawing ---------------------------------------------------------------

    def _draw_tab(self) -> None:
        facts = self._tab == "facts"
        self._facts.display = facts
        self._evidence.display = not facts
        self.query_one("#keys", Static).update(Text(KEYS_FACTS if facts else KEYS_EVIDENCE))
        on, off = f"[b {PALETTE['accent']}]", f"[{PALETTE['muted']}]"
        marks = (
            (f"{on}1 Hard facts[/]", f"{off}2 Evidence[/]")
            if facts
            else (f"{off}1 Hard facts[/]", f"{on}2 Evidence[/]")
        )
        self.query_one("#tabs", Static).update(styled("   ".join(marks)))
        if not facts:
            self._evidence.focus_list()
