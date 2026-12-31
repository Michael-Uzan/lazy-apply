"""The Facts tab's panes, and what keeps them true to ``profile.json``.

The twin of ``evidence_pane``: the banner, the status line, the sections, the form and the
help sit in one widget, so the screen holds only keys. The screen used to hold all of this
itself, and every slice added to it until it wired two tabs, a save flow and a reread rule in one
class. The two tabs never read each other's state, so that is the cut.

This pane decides nothing about what a form means (``facts_menu``) or whether a save may
happen (``profile_file``); it reads the file, shows it, and says what came back.

The file is the truth, not the session's loaded profile: ``o`` opens ``profile.json`` in the
owner's editor, and ``check_files`` rereads it when the owner is back, so an edit made there is
what the form shows and what the next save builds on. Between reading and saving the file may
still change, which is what the fingerprint is for; the answer to a refused save is
``ctrl+r``, never an overwrite.
"""

from __future__ import annotations

from collections.abc import Callable

from rich.markup import escape
from rich.text import Text
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.message import Message
from textual.widgets import OptionList, Static

from lazyapply_core.domain import Profile
from lazyapply_core.ingest.parser import ParseError
from lazyapply_core.ingest.profile import load_profile
from lazyapply_core.profile_file import fingerprint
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
from lazyapply_core.tui.profile.help import help_markup
from lazyapply_core.tui.profile.open_story import REFUSED, OpenStory, named
from lazyapply_core.tui.session import Session
from lazyapply_core.tui.theme import styled

RELOADED = "profile.json changed on disk; the form shows it now"
"""Said when a clean form was reread because the file moved under it."""

CHANGED_WHILE_TYPING = (
    "profile.json changed outside; ctrl+r to reload and drop your typing, or ctrl+s to be refused"
)
"""Said instead of a reread when the file moved but the form holds typing a reread would drop."""


class FactsPane(Vertical):
    """The hard-facts form and all that surrounds it; the screen asks it to check, reload or
    save."""

    class Written(Message):
        """The facts were saved; the screen follows the evidence files and tells the app."""

    DEFAULT_CSS = """
    FactsPane { height: 1fr; }
    #banner {
        height: auto; background: $c-side-panel; color: $c-warning; padding: 0 2; margin-top: 1;
    }
    #status { height: auto; padding: 0 2; color: $c-warning; }
    #body { height: 1fr; margin-top: 1; }
    #nav { width: 18; background: $c-side-panel; }
    #form-slot { width: 1fr; padding: 0 2; }
    FactsTab { height: 1fr; }
    #help { width: 36; padding: 0 2; background: $c-side-panel; }
    """

    def __init__(
        self,
        session: Callable[[], Session],
        open_story: Callable[[], OpenStory | None],
        id: str | None = None,
    ) -> None:
        super().__init__(id=id)
        self._session = session
        """Asked each time, because the app hands the screen a new session after a reload."""
        self._open_story = open_story
        """The story being worked on in Evidence, whose file a save must leave alone."""
        self._profile: Profile | None = None
        self._print = ""
        """The fingerprint of the file as last read or saved: what a save must find on disk."""
        self._saying_field = ""
        """The field the status line's save error is about; fixing it clears the line."""
        self._blocked_by: OpenStory | None = None
        """The story the status line says to finish first; finishing it clears the line."""

    def compose(self) -> ComposeResult:
        banner = f"[b]{escape(BANNER[0])}[/] {escape(BANNER[1])}"
        yield Static(styled(banner), id="banner")
        yield Static(id="status", markup=False)
        with Horizontal(id="body"):
            yield OptionList(*(each.title for each in SECTIONS), id="nav")
            yield Vertical(id="form-slot")
            yield Static(styled(help_markup(HELP["facts"])), id="help")

    # -- what the screen asks --------------------------------------------------

    @property
    def profile(self) -> Profile | None:
        """The profile as last read or saved; ``None`` when the file cannot be one."""
        return self._profile

    def dirty(self) -> bool:
        """True when the form holds typing the file does not."""
        tab = self._form()
        if tab is None or self._profile is None:
            return False

        return tab.values() != form_from(self._profile)

    async def reload(self) -> None:
        """Show what ``profile.json`` holds now: the form, or why it cannot be one."""
        self._say("")
        slot = self.query_one("#form-slot")
        await slot.remove_children()
        path = self._session().settings.profile_path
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

    async def check_files(self) -> None:
        """Follow what changed elsewhere: a story finished or written on Evidence, and
        ``profile.json`` itself, reread if it moved unless that would drop typing."""
        if self._blocked_by is not None and self._open_story() != self._blocked_by:
            self._say("")
        await self._follow_stories()
        try:
            same = fingerprint(self._session().settings.profile_path) == self._print
        except OSError:
            same = False
        if same:
            return
        if self.dirty():
            self._say(CHANGED_WHILE_TYPING)
            return
        await self.reload()
        if self._profile is not None:
            self.notify(RELOADED, markup=False)

    async def save(self) -> None:
        """ctrl+s: write the form and the files it names, or say why not."""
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
                self._session().settings, self._profile, result, tab.position_origins(), self._print
            ),
            open_story=self._open_story,
            say=self._say,
            blocked=self._say_blocked,
            done=lambda print_: self._saved(tab, result, print_),
        )

    # -- the form --------------------------------------------------------------

    async def _saved(self, tab: FactsTab, result: Profile, print_: str) -> None:
        """The group landed: show the new facts, then let the screen know."""
        self._print = print_
        self._profile = result
        await tab.load(form_from(result), self._unmatched(result))
        self.post_message(self.Written())

    async def _follow_stories(self) -> None:
        """Flag the jobs with no evidence file by the folder as it is now. profile.json does
        not change when a story is written, so a reread alone never saw it."""
        tab = self._form()
        if tab is not None and self._profile is not None:
            await tab.flag_unmatched(self._unmatched(self._profile))

    def _unmatched(self, profile: Profile) -> list[str]:
        session = self._session()

        return unmatched_companies(profile, session.settings.evidence_dir, session.evidence)

    def _form(self) -> FactsTab | None:
        found = self.query(FactsTab)

        return found.first() if found else None

    def _say(self, text: str) -> None:
        self._saying_field = ""
        self._blocked_by = None
        self.query_one("#status", Static).update(text)

    def _say_blocked(self, story: OpenStory) -> None:
        self._say(REFUSED.format(what=named(story.title)))
        self._blocked_by = story

    def on_option_list_option_selected(self, event: OptionList.OptionSelected) -> None:
        """A section in the list scrolls the form to it."""
        event.stop()
        self.query_one(f"#sec-{SECTIONS[event.option_index].key}").scroll_visible(top=True)

    def on_facts_tab_field_fixed(self, event: FactsTab.FieldFixed) -> None:
        if event.field == self._saying_field:
            self._say("")

    def on_facts_tab_rebuilt(self, event: FactsTab.Rebuilt) -> None:
        self._say("")
