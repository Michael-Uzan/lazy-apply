"""The settings screen: thirteen values shared by every profile, changed on the spot.

The screen decides nothing about a value. ``settings_menu`` reads what was
typed and ``preferences`` saves it, checked as a whole; the screen shows what
came back, or the refusal in one sentence beside the field.

Each row edits in place: the value gives way to a field, and ``enter`` saves.
While a field is open, every printable key is text, so a folder called
``jdks`` is typed and does not move the cursor or reset the row; up and down
do nothing, so an open field is never left behind.

On a Mac the output folder is chosen in Finder's window, and cancelling it
opens the field, for a typed or dragged path. The window is waited for on its
own thread, and keys that would change a row wait with it. Another tab may be
opened meanwhile; the answer is taken all the same.

A row whose value comes from the environment is locked. Saving it would work
and change nothing, because the environment is read first, which is the one
kind of setting the spec forbids: one that looks changed and is not.

The screen shows what the file says now, not the values the app started
with, and reads it each time the tab is opened, unless a field is open: the
typing in it stays. Another window, or a hand edit, may have changed it since, and the app
is told when they differ, so what is shown is what the next posting uses. ``claude`` is looked
for again at the same moment, and the app told when it was installed since.

What is missing before anything can run stands above the values (``key_panel.py``).
"""

from __future__ import annotations

import os
import threading
from collections.abc import Callable
from pathlib import Path
from typing import ClassVar

from rich.markup import escape
from textual.app import ComposeResult
from textual.binding import Binding, BindingType
from textual.containers import Horizontal, VerticalScroll
from textual.events import Click
from textual.message import Message
from textual.screen import Screen
from textual.widgets import Input, Static

from lazyapply_core.config import Settings, Source, absolute_folder, load_settings
from lazyapply_core.domain import Mode
from lazyapply_core.home import home_dir, shown
from lazyapply_core.models import resolve
from lazyapply_core.preferences import change, reset, sources, value_of
from lazyapply_core.tui import folder_picker
from lazyapply_core.tui.key_panel import GUIDE_URL, VOYAGE_URL, KeyPanel
from lazyapply_core.tui.session import Session, needs_now
from lazyapply_core.tui.settings_menu import (
    ITEMS,
    MODELS,
    Item,
    accepts,
    default_text,
    explained,
    next_model,
    parse,
    shown_value,
)
from lazyapply_core.tui.tabs.bar import TabBar
from lazyapply_core.tui.tabs.names import Tab
from lazyapply_core.tui.tabs.needs import needs_of
from lazyapply_core.tui.tabs.unready import HEIGHTS
from lazyapply_core.tui.theme import PALETTE, styled

KEYS = "0-5 tabs   enter change   d back to default   esc leave a field   q quit"
REWRITES = "The next CV for a posting may be written again, which {payer}."
PAYERS = {
    "claude-code": "uses your Claude subscription",
    "api": "is billed to your API key",
}
"""Who pays for a model call, by ``model_backend``."""
OUTSIDE = "This folder is outside {home}, so it may be synced or readable by other accounts."
FINDER = "enter opens Finder. Cancel there to type a path or drag a folder in."
DRAG = "You can drag a folder into the field."
LOW_HEIGHTS = [(0, "-low"), (30, "-short"), *HEIGHTS[1:]]
"""Under 30 lines the spacing goes even with nothing missing: a model's help wraps to seven lines
at 80 columns, and with full spacing it left the list no line of its own."""
WAITING = "Choose the folder in the Finder window…"


class SettingsChanged(Message):
    """Settings were saved or reset; these are the ones now in force."""

    def __init__(self, settings: Settings) -> None:
        super().__init__()
        self.settings = settings


class FolderChosen(Message):
    """Finder's window closed; ``folder`` is None if nothing was chosen."""

    def __init__(self, folder: str | None) -> None:
        super().__init__()
        self.folder = folder


class SettingRow(Horizontal):
    """One setting: label, value, a field that replaces the value, and a note."""

    def __init__(self, item: Item) -> None:
        super().__init__(id=f"row-{item.name.replace('.', '-')}")
        self.item = item

    def compose(self) -> ComposeResult:
        yield Static(classes="label")
        yield Static(classes="value")
        yield Input(compact=True, classes="field")
        yield Static(classes="note")

    def show(self, *, selected: bool, value: str, note: str) -> None:
        # "and from score" continues the row above it, so it is indented under it.
        indent = "  " if self.item.label[:1].islower() else ""
        marker = "▸ " if selected else "  "
        self.query_one(".label", Static).update(f"{marker}{indent}{self.item.label}")
        self.query_one(".value", Static).update(styled(escape(value)))
        self.query_one(".note", Static).update(note)
        self.set_class(selected, "selected")

    def edit(self, text: str) -> Input:
        field = self.query_one(Input)
        field.value = text
        self.set_class(True, "editing")
        field.focus()

        return field

    def close(self) -> None:
        self.set_class(False, "editing")
        self.screen.set_focus(None)

    def plain(self) -> str:
        parts = (self.query_one(f".{part}", Static).render() for part in ("label", "value", "note"))

        return "  ".join(str(part) for part in parts).rstrip()

    def on_click(self, event: Click) -> None:
        screen = self.screen
        if isinstance(screen, SettingsScreen):
            screen.select(self.item.name)


class SettingsScreen(Screen[None]):
    AUTO_FOCUS = ""
    """Nothing is focused until a field opens: Textual's default focused a
    hidden field, and every key went into it."""
    DEFAULT_CSS = """
    SettingsScreen { background: $c-background; padding: 1 2; }
    #bar { height: auto; background: $c-bars; padding: 1 2; margin-bottom: 1; }
    #rows {
        height: 1fr; padding: 1 2; border: round $c-bars; background: $c-background;
    }
    SettingRow { height: auto; }
    SettingRow.selected { background: $c-selection; }
    SettingRow > .label { width: 30; }
    SettingRow > .value { width: 1fr; }
    SettingRow > .note { width: 24; color: $c-muted; }
    SettingRow > .field { width: 1fr; display: none; background: $c-side-panel; }
    SettingRow.editing > .value, SettingRow.editing > .note { display: none; }
    SettingRow.editing > .field { display: block; }
    #row-extraction_model, #row-thresholds-generate_at { margin-top: 1; }
    #help { height: auto; padding: 1 2; margin-top: 1; background: $c-side-panel; }
    #keys { height: auto; background: $c-bars; color: $c-muted; padding: 1 2; margin-top: 1; }
    SettingsScreen.-low #bar, SettingsScreen.-short.waits #bar { display: none; }
    SettingsScreen.-low KeyPanel, SettingsScreen.-short.waits KeyPanel { padding: 0 2; }
    SettingsScreen.-low #rows, SettingsScreen.-short.waits #rows { padding: 0 2; min-height: 4; }
    SettingsScreen.-low #help, SettingsScreen.-short.waits #help { padding: 0 2; margin-top: 0; }
    SettingsScreen.-low #keys, SettingsScreen.-short.waits #keys { padding: 0 2; margin-top: 0; }
    """
    VERTICAL_BREAKPOINTS = LOW_HEIGHTS
    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("j,down", "cursor(1)", show=False),
        Binding("k,up", "cursor(-1)", show=False),
        Binding("enter", "change", show=False),
        Binding("d", "reset", show=False),
        Binding("escape", "leave_field", show=False),
        Binding("w", "page(True)", show=False),
        Binding("g", "page(False)", show=False),
    ]

    def __init__(self, session: Session) -> None:
        super().__init__()
        self._session = session
        self._settings = session.settings
        self._sources: dict[str, Source] = {item.name: Source.DEFAULT for item in ITEMS}
        self._index = 0
        self._editing: str | None = None
        self._shown_before = ""
        """What the open field started with: ``enter`` on it unchanged saves nothing."""
        self.picking = False
        """True while Finder's window is open."""
        self._problem: str | None = None
        """The last refusal, shown under the help until the cursor moves or a save works."""

    def compose(self) -> ComposeResult:
        title = f"[b {PALETTE['accent']}]settings[/] · shared by all profiles"
        yield TabBar(Tab.SETTINGS)
        yield KeyPanel()
        yield Static(styled(title), id="bar")
        with VerticalScroll(id="rows", can_focus=False):
            for item in ITEMS:
                yield SettingRow(item)
        yield Static(id="help")
        yield Static(KEYS, id="keys")

    def on_mount(self) -> None:
        self._reread()

    def use(self, session: Session) -> None:
        """The app's session changed. The values shown stay the file's."""
        self._session = session
        if self.is_mounted:
            self._show_missing()

    def on_screen_resume(self) -> None:
        if self.is_mounted:
            self._reread()

    def _reread(self) -> None:
        """Show the file's values. Not over a field that is open, or a window that may open one."""
        if self._editing is not None or self.picking:
            return
        self._problem = None
        try:
            fresh = load_settings(self._settings.data_dir, self._settings.cache_dir)
        except ValueError as exc:
            self._problem = str(exc)
        else:
            differs = any(
                value_of(fresh, item.name) != value_of(self._settings, item.name) for item in ITEMS
            )
            self._settings = fresh
            if differs or needs_now(self._session) != self._session.needs:
                self.app.post_message(SettingsChanged(fresh))
        self._read_sources()
        self._show_missing()
        self._draw()

    def _show_missing(self) -> None:
        fake = self._session.deps.fake
        now = needs_of(self._settings, fake=fake)
        panel = self.query_one(KeyPanel)
        panel.show(self._session.needs, now=now)
        self.set_class(panel.says_something, "waits")

    # -- reading -----------------------------------------------------------

    def row(self, name: str) -> SettingRow:
        return self.query_one(f"#row-{name.replace('.', '-')}", SettingRow)

    def row_text(self, name: str) -> str:
        """A row as plain text, marker included. What the tests read."""
        return self.row(name).plain()

    def help_text(self) -> str:
        return str(self.query_one("#help", Static).render())

    def select(self, name: str) -> None:
        if self._editing is not None or self.picking:
            return
        self._index = next(i for i, item in enumerate(ITEMS) if item.name == name)
        self._problem = None
        self._draw()

    def _item(self) -> Item:
        return ITEMS[self._index]

    def _read_sources(self) -> None:
        try:
            self._sources = sources()
        except ValueError as exc:
            self._problem = str(exc)

    def _note(self, name: str) -> str:
        source = self._sources[name]
        if source is Source.ENVIRONMENT:
            return f"set by {_variable(name)}"
        if source is Source.SAVED:
            return "changed"
        if source is Source.ENV_FILE:
            return ".env"

        return ""

    def _draw(self) -> None:
        for index, item in enumerate(ITEMS):
            value = shown_value(item.name, value_of(self._settings, item.name))
            self.row(item.name).show(
                selected=index == self._index, value=value, note=self._note(item.name)
            )
        self.query_one("#help", Static).update(styled(self._help_markup()))
        # After the layout: a longer help leaves the list shorter, and the row may fall below it.
        self.call_after_refresh(self.row(self._item().name).scroll_visible, animate=False)

    def _help_markup(self) -> str:
        item = self._item()
        what = accepts(item.name)
        about = f"{item.help} {what[:1].upper()}{what[1:]}, default {default_text(item.name)}."
        if item.name in MODELS:
            about += f" Now: {resolve(str(value_of(self._settings, item.name)))}."
        lines = [
            escape(about),
            escape(f"Common: {item.common}"),
        ]
        if item.rewrites:
            payer = PAYERS[self._settings.model_backend]
            lines.append(escape(REWRITES.format(payer=payer)))
        if item.name == "out_dir":
            if self.picking:
                lines.append(escape(WAITING))
            else:
                lines.append(escape(FINDER if folder_picker.available() else DRAG))
        if item.name == "out_dir" and not _inside_home(self._settings):
            lines.append(escape(OUTSIDE.format(home=shown(home_dir()))))
        if self._problem is not None:
            lines.append(f"[b {PALETTE['warning']}]{escape(explained(self._problem))}[/]")

        return "\n".join(lines)

    # -- keys --------------------------------------------------------------

    def action_cursor(self, step: int) -> None:
        if self._editing is not None or self.picking:
            return
        self._index = min(max(self._index + step, 0), len(ITEMS) - 1)
        self._problem = None
        self._draw()

    def action_change(self) -> None:
        if self._editing is not None:
            self._submit(self.row(self._editing).query_one(Input).value)
            return
        item = self._item()
        if self.picking or self._locked(item):
            return
        current = value_of(self._settings, item.name)
        if item.name == "default_mode":
            self._save(item.name, Mode.QUICK if current is Mode.DEEP else Mode.DEEP)
            return
        if item.name in MODELS:
            self._save(item.name, next_model(current))
            return
        if item.name == "out_dir" and folder_picker.available():
            self._pick(absolute_folder(str(current)))
            return
        self._open_field(item.name)

    def _open_field(self, name: str) -> None:
        self._editing = name
        self._shown_before = shown_value(name, value_of(self._settings, name))
        self.row(name).edit(self._shown_before)

    def _pick(self, start: Path) -> None:
        self.picking = True
        self._problem = None
        self._draw()

        def wait() -> None:
            self.post_message(FolderChosen(folder_picker.choose_folder(start)))

        # A daemon, so a window left open does not keep the app from closing.
        threading.Thread(target=wait, daemon=True).start()

    def on_folder_chosen(self, event: FolderChosen) -> None:
        event.stop()
        self.picking = False
        if event.folder is None:
            self._open_field("out_dir")
            self._draw()
        elif Path(event.folder) == absolute_folder(str(value_of(self._settings, "out_dir"))):
            self._draw()  # a look in Finder is not a choice
        else:
            self._save("out_dir", event.folder)

    def on_input_submitted(self, event: Input.Submitted) -> None:
        event.stop()
        self._submit(event.value)

    def _submit(self, text: str) -> None:
        name = self._editing
        if name is None:
            return
        if text == self._shown_before:  # a look at a value is not a choice of it
            self._close_field()
            return
        try:
            value = parse(name, text)
        except ValueError as exc:
            self._refuse(str(exc))
            return
        self._save(name, value)

    def action_reset(self) -> None:
        item = self._item()
        if self._editing is not None or self.picking or self._locked(item):
            return
        if self._sources[item.name] is not Source.SAVED:
            self.notify("nothing was changed here, so there is nothing to undo")
            return
        self._apply(lambda: reset(item.name, current=self._settings))

    def action_page(self, voyage: bool) -> None:
        """``w`` and ``g``, the two pages the panel offers while the Voyage key is missing."""
        if self.query_one(KeyPanel).offers_pages:
            self._session.opener.url(VOYAGE_URL if voyage else GUIDE_URL)

    def action_leave_field(self) -> None:
        if self._editing is not None:
            self._problem = None
            self._close_field()

    def _locked(self, item: Item) -> bool:
        if self._sources[item.name] is not Source.ENVIRONMENT:
            return False
        variable = _variable(item.name)
        self.notify(
            f"set by {variable} in the environment, so a change here would do nothing",
            severity="warning",
            markup=False,
        )

        return True

    def _save(self, name: str, value: object) -> None:
        self._apply(lambda: change(name, value, current=self._settings))

    def _apply(self, call: Callable[[], Settings]) -> None:
        try:
            settings: Settings = call()
        except ValueError as exc:  # a refused value, a broken file, a folder
            self._refuse(str(exc))
            return
        except OSError as exc:  # a full disk, a read-only home
            self.notify(f"not saved: {exc}", severity="error", markup=False)
            self._close_field()
            return
        self._settings = settings
        self._problem = None
        self._read_sources()
        self._close_field()
        self.app.post_message(SettingsChanged(settings))

    def _refuse(self, problem: str) -> None:
        self._problem = problem
        self._draw()

    def _close_field(self) -> None:
        if self._editing is not None:
            self.row(self._editing).close()
            self._editing = None
        self._draw()


def _variable(name: str) -> str:
    """The environment variable that sets ``name``: one for all three thresholds."""
    return name.partition(".")[0].upper()


def _inside_home(settings: Settings) -> bool:
    return os.path.abspath(settings.out_dir).startswith(f"{home_dir()}{os.sep}")
