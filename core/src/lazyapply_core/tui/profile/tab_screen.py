"""What the Facts and the Evidence screen share: their look, their save and when to look at the
files again.

They were one screen with two tabs. That held while nothing else had a tab; under one bar over
the whole app each is a tab of its own, and the only thing the old screen decided for both was
which of the two a key goes to. What is left in common is here, and each screen adds its pane and
its own keys.

Neither screen reads the other. A job saved on Facts reaches Evidence through ``profile.json``,
and a story file a facts save moved is found when Evidence is opened: coming back to a screen
checks its files, whoever changed them.

A save applies from the next posting: the screen posts ``ProfileSaved`` and the app reloads
(``tui/reload.py``); a posting already running keeps what it started with.
"""

from __future__ import annotations

import contextlib
from typing import ClassVar, Protocol

from textual.app import ComposeResult
from textual.binding import Binding, BindingType
from textual.css.query import NoMatches
from textual.message import Message
from textual.screen import Screen
from textual.widget import Widget
from textual.widgets import Input, Static, TextArea

from lazyapply_core.tui.profile.field_flags import ERROR_CLASS
from lazyapply_core.tui.reload import FilesChecked
from lazyapply_core.tui.session import Session
from lazyapply_core.tui.tabs.bar import TabBar, TypingChanged
from lazyapply_core.tui.tabs.names import Tab

SAVED = "saved, used from the next posting"
"""Said after a save on either screen: a posting already running keeps what it started with."""

DELETED = "story deleted"
"""Said after a story is deleted."""


class ProfileSaved(Message):
    """Something in the profile or the evidence was written; the app may reload what it holds."""


class Pane(Protocol):
    """What a screen asks of the widget that owns its form and its files."""

    def dirty(self) -> bool:
        """True when the form holds typing the file does not."""

    async def reload(self) -> None:
        """Show what the files hold now, dropping anything typed."""

    async def check_files(self) -> None:
        """Follow the files if they changed, unless that would drop typing."""

    async def save(self) -> None:
        """Write the form, or say why not."""


class ProfileTab(Screen[None]):
    """One pane over the keys. A subclass gives the pane and says what ``o`` opens."""

    AUTO_FOCUS = ""
    TAB: ClassVar[Tab]
    KEYS: ClassVar[str] = ""
    """The key line: every key the screen has, in one place."""

    DEFAULT_CSS = (
        """
    ProfileTab { background: $c-background; padding: 1 2; }
    .section { margin-top: 2; }
    ProfileTab Input, ProfileTab TextArea { background: $c-bars; }
    ProfileTab Input > .input--placeholder,
    ProfileTab TextArea > .text-area--placeholder {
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
        Binding("ctrl+s", "save", show=False, priority=True),
        Binding("o,ctrl+o", "open", show=False),
        Binding("ctrl+r", "reload", show=False),
        Binding("escape", "leave_field", show=False),
    ]

    def __init__(self, session: Session) -> None:
        super().__init__()
        self._session = session
        self._was_dirty = False

    def make_pane(self) -> Widget:
        """The widget over the key line, built once."""
        raise NotImplementedError

    @property
    def pane(self) -> Pane:
        raise NotImplementedError

    def action_open(self) -> None:
        """``o``: the file behind what is showing, in the owner's editor."""
        raise NotImplementedError

    def compose(self) -> ComposeResult:
        yield TabBar(self.TAB)
        yield self.make_pane()
        yield Static(self.KEYS, id="keys", markup=False)

    async def on_mount(self) -> None:
        await self.pane.reload()
        # ``o`` launches an editor and pushes nothing, so no screen ever resumes; the
        # terminal regaining focus is the only sign the owner is back.
        self.watch(self.app, "app_focus", self._focus_changed)

    def use(self, session: Session) -> None:
        """Files reloaded or settings changed. The form is left alone: it follows its files."""
        self._session = session

    def dirty(self) -> bool:
        """True when something is typed and not saved. A form half drawn cannot say, so it is
        what it was; the end of the drawing asks again."""
        if self.is_mounted:
            with contextlib.suppress(NoMatches):
                self._was_dirty = self.pane.dirty()

        return self._was_dirty

    def on_input_changed(self, event: Input.Changed) -> None:
        self.post_message(TypingChanged())

    def on_text_area_changed(self, event: TextArea.Changed) -> None:
        self.post_message(TypingChanged())

    # -- back from somewhere else ----------------------------------------------

    async def _focus_changed(self, focused: bool) -> None:
        # Not ``is_current``: that is true for the screen just below the open one as well.
        if focused and self.app.screen is self:
            await self.check_files()

    async def on_screen_resume(self) -> None:
        """This screen is the open one again."""
        if self.is_mounted:
            await self.check_files()

    async def check_files(self) -> None:
        """Tell the app to look at the files, and make the pane follow its own."""
        self.post_message(FilesChecked())
        await self.pane.check_files()

    # -- keys ------------------------------------------------------------------

    async def action_reload(self) -> None:
        await self.pane.reload()

    async def action_save(self) -> None:
        await self.pane.save()

    def action_leave_field(self) -> None:
        """``esc``: out of a field, so that digits are tabs again. It never leaves the tab."""
        self.set_focus(None)

    def announce(self, text: str) -> None:
        """Something was written: say so, and tell the app."""
        self.notify(text, markup=False)
        self.post_message(ProfileSaved())
