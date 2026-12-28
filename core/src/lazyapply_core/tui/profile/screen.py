"""The profile screen: the hard facts (and, in this slice, a list of evidence files).

Layout: a banner on top, the sections on the left, the form in the middle, help
on the right, the keys at the bottom. The screen decides nothing about what a
form means (``facts_menu``) or whether a save may happen (``profile_file``); it
reads the file, shows it, and says what came back.

The file is the truth, not the session's loaded profile: ``o`` opens
``profile.json`` in the owner's editor, and the screen rereads it when it
resumes, so an edit made there is what the form shows and what the next save
builds on. Between reading and saving the file may still change, which is what
the fingerprint is for; the answer to a refused save is ``ctrl+r``, never an
overwrite.

A save applies from the next posting: the screen posts ``ProfileSaved`` and the app
reloads (``tui/reload.py``); a posting already running keeps what it started with.
"""

from __future__ import annotations

from typing import Any, ClassVar, Literal

from rich.markup import escape
from rich.text import Text
from textual.app import ComposeResult
from textual.binding import Binding, BindingType
from textual.containers import Horizontal, Vertical
from textual.message import Message
from textual.screen import Screen
from textual.widgets import OptionList, Static

from lazyapply_core.domain import Profile
from lazyapply_core.ingest.parser import ParseError
from lazyapply_core.ingest.profile import load_profile
from lazyapply_core.profile_file import fingerprint
from lazyapply_core.tui.confirm import Confirm
from lazyapply_core.tui.profile.evidence_list import EvidenceList
from lazyapply_core.tui.profile.evidence_pane import EvidencePane
from lazyapply_core.tui.profile.facts_menu import (
    BANNER,
    HELP,
    SECTIONS,
    FieldError,
    form_from,
    to_profile,
)
from lazyapply_core.tui.profile.facts_save import Saving, save_facts, unmatched_companies
from lazyapply_core.tui.profile.facts_tab import FactsTab
from lazyapply_core.tui.profile.field_flags import ERROR_CLASS
from lazyapply_core.tui.profile.help import help_markup
from lazyapply_core.tui.reload import FilesChecked
from lazyapply_core.tui.session import Session
from lazyapply_core.tui.theme import PALETTE, styled

KEYS_FACTS = "1 facts   2 evidence   ctrl+s save   o open file   ctrl+r reload   esc back"
"""The key line on the facts tab; every binding the tab has, in one place."""

KEYS_EVIDENCE = (
    "1 facts   2 evidence   a add   D delete   ctrl+s save   o open file   ctrl+r reload   esc back"
)
"""The key line on the evidence tab; every binding the tab has, in one place."""

SAVED = "saved, used from the next posting"
"""Said after a save: the running session keeps the profile it started with."""

RELOADED = "profile.json changed on disk; the form shows it now"
"""Said when a clean form was reread because the file moved under it."""

CHANGED_WHILE_TYPING = (
    "profile.json changed outside; ctrl+r to reload and drop your typing, or ctrl+s to be refused"
)
"""Said instead of a reread when the file moved but the form holds typing a reread would drop."""

LEAVE_QUESTION = "leave without saving?"
"""Asked on esc when the form differs from what the file says."""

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
    #banner {
        height: auto; background: $c-side-panel; color: $c-warning; padding: 0 2; margin-top: 1;
    }
    #status { height: auto; padding: 0 2; color: $c-warning; }
    #body { height: 1fr; margin-top: 1; }
    #nav { width: 18; background: $c-side-panel; }
    #form-slot { width: 1fr; padding: 0 2; }
    FactsTab { height: 1fr; }
    #help { width: 36; padding: 0 2; background: $c-side-panel; }
    #evidence { height: 1fr; }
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
        Binding("o,ctrl+o", "open", show=False),
        Binding("ctrl+r", "reload", show=False),
        Binding("escape", "back", show=False),
    ]

    def __init__(self, session: Session, tab: Tab = "facts") -> None:
        super().__init__()
        self._session = session
        self._tab: Tab = tab
        self._profile: Profile | None = None
        """The profile as last read or saved: its id is the form's."""
        self._print = ""
        """The fingerprint of the file as last read or saved: what a save must find on disk."""
        self._saying_field = ""
        """The field the status line's save error is about; fixing it clears the line."""

    def compose(self) -> ComposeResult:
        yield Static(id="tabs")
        banner = f"[b]{escape(BANNER[0])}[/] {escape(BANNER[1])}"
        yield Static(styled(banner), id="banner")
        yield Static(id="status", markup=False)
        with Horizontal(id="body"):
            yield OptionList(*(each.title for each in SECTIONS), id="nav")
            yield Vertical(id="form-slot")
            yield Static(styled(help_markup(HELP["facts"])), id="help")
            yield EvidencePane(
                self._session.settings.evidence_dir,
                lambda: self._profile or self._session.profile,
                self._session.settings.profile_path,
                id="evidence",
            )
        yield Static(KEYS_FACTS, id="keys", markup=False)

    async def on_mount(self) -> None:
        await self._read()
        self._draw_tab()
        await self.query_one(EvidencePane).reload()
        # ``o`` launches an editor and pushes nothing, so no screen ever resumes; the
        # terminal regaining focus is the only sign the owner is back.
        self.watch(self.app, "app_focus", self._focus_changed)

    async def _focus_changed(self, focused: bool) -> None:
        if focused:
            await self._check_file()

    # -- reading ---------------------------------------------------------------

    async def _read(self) -> None:
        """Show what ``profile.json`` holds now: the form, or why it cannot be one."""
        self._say("")
        slot = self.query_one("#form-slot")
        await slot.remove_children()
        path = self._session.settings.profile_path
        try:
            self._print = fingerprint(path)
            self._profile = load_profile(path)
        except (ParseError, OSError) as exc:
            self._profile = None
            await slot.mount(
                Static(
                    Text(f"{exc}\n\nFix the file, then press ctrl+r (o opens it again)."),
                    id="broken",
                )
            )
            return
        await slot.mount(
            FactsTab(
                form_from(self._profile),
                self._unmatched(self._profile),
                profile_id=self._profile.profile_id,
            )
        )

    def _unmatched(self, profile: Profile) -> list[str]:
        return unmatched_companies(
            profile, self._session.settings.evidence_dir, self._session.evidence
        )

    def use(self, session: Session) -> None:
        self._session = session

    async def on_screen_resume(self) -> None:
        """A screen pushed over this one was popped."""
        if self.is_mounted:
            await self._check_file()

    async def _check_file(self) -> None:
        """Back from the editor: look at both files the screen shows."""
        self.post_message(FilesChecked())
        await self._check_profile_file()
        await self.query_one(EvidencePane).check_files()

    async def _check_profile_file(self) -> None:
        """Reread ``profile.json`` if it moved, unless that would drop typing."""
        try:
            same = fingerprint(self._session.settings.profile_path) == self._print
        except OSError:
            same = False
        if same:
            return
        tab = self._form_anywhere()
        if tab is not None and self._profile is not None and tab.values() != self._shown():
            self._say(CHANGED_WHILE_TYPING)
            return
        await self._read()
        if self._profile is not None:
            self.notify(RELOADED, markup=False)

    def _shown(self) -> dict[str, Any]:
        """The form as the file last said it: what an untouched form holds."""
        assert self._profile is not None
        return form_from(self._profile)

    def on_option_list_option_selected(self, event: OptionList.OptionSelected) -> None:
        """A section in the list scrolls the form to it."""
        event.stop()
        self.query_one(f"#sec-{SECTIONS[event.option_index].key}").scroll_visible(top=True)

    # -- keys ------------------------------------------------------------------

    def action_tab(self, tab: Tab) -> None:
        self._tab = tab
        self._draw_tab()

    def action_open(self) -> None:
        opener = self._session.opener
        if self._tab == "facts":
            opener.open(self._session.settings.profile_path)
            return
        target = self.query_one(EvidencePane).open_target()
        if target is not None:
            opener.open(target)
        else:
            opener.reveal(self._session.settings.evidence_dir)

    async def action_reload(self) -> None:
        if self._tab == "evidence":
            await self.query_one(EvidencePane).reload()
            return
        self._say("")
        await self._read()

    def action_back(self) -> None:
        if self.focused is not None and not isinstance(self.focused, EvidenceList):
            self.set_focus(None)
            return
        tab = self._form_anywhere()
        facts_clean = tab is None or self._profile is None or tab.values() == self._shown()
        if facts_clean and not self.query_one(EvidencePane).dirty():
            self.app.pop_screen()
            return

        def answered(leave: bool | None) -> None:
            if leave:
                self.app.pop_screen()

        self.app.push_screen(Confirm(LEAVE_QUESTION), answered)

    async def action_save(self) -> None:
        if self._tab != "facts":
            await self.query_one(EvidencePane).save()
            return
        tab = self._form()
        if tab is None or self._profile is None:
            return
        result = to_profile(tab.values(), profile_id=self._profile.profile_id)
        if isinstance(result, FieldError):
            await tab.show_error(result)
            self._say(result.message)
            self._saying_field = result.field
            return
        await save_facts(
            self.app,
            Saving.of(
                self._session.settings, self._profile, result, tab.position_origins(), self._print
            ),
            say=self._say,
            done=lambda print_: self._saved(tab, result, print_),
        )

    async def _saved(self, tab: FactsTab, result: Profile, print_: str) -> None:
        """The group landed: show the new facts and follow the evidence files."""
        self._print = print_
        self._profile = result
        await tab.load(form_from(result), self._unmatched(result))
        await self.query_one(EvidencePane).check_files()
        self.notify(SAVED, markup=False)
        self.post_message(ProfileSaved())

    async def action_add(self) -> None:
        if self._tab == "evidence":
            await self.query_one(EvidencePane).add()

    async def action_delete(self) -> None:
        if self._tab == "evidence":
            await self.query_one(EvidencePane).delete()

    def on_evidence_pane_written(self, event: EvidencePane.Written) -> None:
        """A story was saved or deleted: say so, and tell the app."""
        event.stop()
        self.notify(SAVED if event.kind == "saved" else DELETED, markup=False)
        self.post_message(ProfileSaved())

    # -- drawing ---------------------------------------------------------------

    def _form_anywhere(self) -> FactsTab | None:
        """The form on either tab: typing outlives a switch to evidence."""
        found = self.query(FactsTab)

        return found.first() if found else None

    def _form(self) -> FactsTab | None:
        found = self.query(FactsTab)

        return found.first() if found and self._tab == "facts" else None

    def on_facts_tab_field_fixed(self, event: FactsTab.FieldFixed) -> None:
        if event.field == self._saying_field:
            self._say("")

    def on_facts_tab_rebuilt(self, event: FactsTab.Rebuilt) -> None:
        self._say("")

    def _say(self, text: str) -> None:
        self._saying_field = ""
        self.query_one("#status", Static).update(text)

    def _draw_tab(self) -> None:
        facts = self._tab == "facts"
        for widget in ("#banner", "#nav", "#form-slot", "#help"):
            self.query_one(widget).display = facts
        self.query_one("#status").display = facts
        self.query_one("#evidence").display = not facts
        self.query_one("#keys", Static).update(Text(KEYS_FACTS if facts else KEYS_EVIDENCE))
        on, off = f"[b {PALETTE['accent']}]", f"[{PALETTE['muted']}]"
        marks = (
            (f"{on}1 Hard facts[/]", f"{off}2 Evidence[/]")
            if facts
            else (f"{off}1 Hard facts[/]", f"{on}2 Evidence[/]")
        )
        self.query_one("#tabs", Static).update(styled("   ".join(marks)))
        if not facts:
            self.query_one(EvidencePane).focus_list()
