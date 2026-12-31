"""The hard-facts form, as widgets.

Widgets only. Every sentence comes from ``facts_menu`` and every rule about what
was typed is ``facts_menu.to_profile``'s; this module lays the form out and
reads it back as the same dict of strings ``form_from`` produced.

The form is rebuilt (``recompose``) when a card or a chip is added or removed,
and always from ``values()``, never from the file: rebuilding from the file
threw away every unsaved edit in the other fields.

Text from the profile reaches a widget only as an ``Input`` value, a ``Text``
or a ``Content``, never as markup: a link labelled ``[b]x[/b]`` is printed so.
"""

from __future__ import annotations

from collections.abc import Collection
from typing import Any

from rich.markup import escape
from rich.text import Text
from textual import events
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.content import Content
from textual.css.query import NoMatches
from textual.message import Message
from textual.widgets import Button, Input, Static, TextArea

from lazyapply_core.domain import MAX_LINKS
from lazyapply_core.tui.profile.facts_menu import (
    CONTACT_FIELDS,
    FIELDS,
    SECTIONS,
    STACK_WARNING,
    FieldError,
    blank_record,
    errors_by_path,
    readable,
    words_for,
)
from lazyapply_core.tui.profile.field_flags import BAD, clear_flags, flag, unflag
from lazyapply_core.tui.tabs.bar import TypingChanged
from lazyapply_core.tui.theme import PALETTE, styled

LISTS = ("positions", "education", "looking_for", "links")
"""The sections made of cards, in the order the form shows them."""

NOUNS = {
    "positions": "position",
    "education": "education",
    "looking_for": "role",
    "links": "link",
}
"""What a card is called, for ``+ add <noun>`` and the card's heading."""

NO_STORY_FLAG = "no evidence file for this job yet"
"""The flag on a position card that no evidence file is filed under; not the empty-folder
refusal in ``tui.session``."""


NO_STORY = "no-story"
"""The class that finds that flag again."""


def _no_story_flag() -> Static:
    return Static(Text(NO_STORY_FLAG), classes=f"flag {NO_STORY}")


def field_id(*parts: object) -> str:
    """The DOM id of a field: ``("positions", 1, "start")`` is ``f-positions-1-start``."""
    return "-".join(("f", *map(str, parts)))


def field_path(dom_id: str) -> str | None:
    """The dotted path ``field_id`` was made from (``positions.1.start``), or ``None`` for a
    widget that is not a checked field: the stack's new-tool box, the hobbies area, a button."""
    parts = dom_id.split("-")
    if parts[0] != "f" or len(parts) < 2 or parts[1] in ("stack", "hobbies"):
        return None

    return ".".join(parts[1:])


def _preview(form: dict[str, Any]) -> str:
    """The CV header's contact line as typed: email, phone, then each link's label.

    The same order as ``contact_items``, which needs a valid Profile; a test compares them."""
    labels = [link["label"] for link in form["links"]]
    items = [each for each in (form["email"], form["phone"], *labels) if each]

    return "Header preview: " + " | ".join(items)


class FactsTab(VerticalScroll):
    class Rebuilt(Message):
        """The form was rebuilt after an add or delete: every flag is gone, and a path
        no longer means the box it named."""

    class FieldFixed(Message):
        """A flagged field now holds a valid value; ``field`` is its dotted path."""

        def __init__(self, field: str) -> None:
            super().__init__()
            self.field = field

    def __init__(
        self,
        form: dict[str, Any],
        unmatched: Collection[str] = (),
        *,
        profile_id: str,
        id: str | None = None,
    ) -> None:
        super().__init__(id=id)
        self._profile_id = profile_id
        self._form = form
        self._unmatched = frozenset(unmatched)
        """Companies in the saved profile that no evidence file is filed under."""
        self._origins: list[int | None] = list(range(len(form["positions"])))
        """Per position card, its index in the profile as last read; ``None`` once added since."""

    def on_mount(self) -> None:
        self.post_message(TypingChanged())

    # -- layout --------------------------------------------------------------

    def compose(self) -> ComposeResult:
        for section in SECTIONS:
            title = f"[b {PALETTE['accent']}]{escape(section.title)}[/]  [{PALETTE['muted']}]"
            yield Static(
                styled(f"{title}{escape(section.help)}[/]"),
                id=f"sec-{section.key}",
                classes="section",
            )
            if section.key == "contact":
                for name in CONTACT_FIELDS:
                    yield from self._input(None, name, self._form[name], field_id(name))
            elif section.key in LISTS:
                yield from self._cards(section.key)
            elif section.key == "stack":
                yield from self._stack()
            else:
                area = TextArea(self._form["hobbies"], id=field_id("hobbies"), compact=True)
                area.placeholder = FIELDS["hobbies"].placeholder
                yield area

    def _input(self, section: str | None, name: str, value: str, dom_id: str) -> ComposeResult:
        words = words_for(section, name)
        yield Static(Text(words.label), classes="label")
        yield Input(value, placeholder=words.placeholder, compact=True, id=dom_id)
        if words.hint:
            yield Static(Text(words.hint), classes="hint")

    def _cards(self, key: str) -> ComposeResult:
        records = self._form[key]
        if key == "links":
            yield Static(Text(f"{len(records)} of {MAX_LINKS}"), id="links-count")
            yield Static(Text(_preview(self._form)), id="preview")
        for index, record in enumerate(records):
            with Vertical(classes="card", id=f"card-{key}-{index}"):
                with Horizontal(classes="card-head"):
                    yield Static(Text(f"{NOUNS[key].capitalize()} {index + 1}"), classes="grow")
                    yield Button("delete", id=f"del-{key}-{index}", compact=True)
                if key == "positions" and record["company"] in self._unmatched:
                    yield _no_story_flag()
                for name, value in record.items():
                    yield from self._input(key, name, value, field_id(key, index, name))
        if key != "links" or len(records) < MAX_LINKS:
            yield Button(f"+ add {NOUNS[key]}", id=f"add-{key}", compact=True)

    def _stack(self) -> ComposeResult:
        with Horizontal(id="chips"):
            for index, tool in enumerate(self._form["stack"]):
                yield Button(
                    Content(f"{tool} \N{MULTIPLICATION SIGN}"), id=f"rm-stack-{index}", compact=True
                )
        yield Input(
            placeholder=FIELDS["stack"].placeholder, compact=True, id=field_id("stack", "new")
        )
        warning, way_out = STACK_WARNING
        yield Static(Text(f"{warning}\n{way_out}"), classes="flag")

    # -- reading and changing ---------------------------------------------------

    def values(self) -> dict[str, Any]:
        """The form as typed, in the shape ``form_from`` returns."""
        out: dict[str, Any] = {name: self._typed(field_id(name)) for name in CONTACT_FIELDS}
        for key in LISTS:
            out[key] = [
                {name: self._typed(field_id(key, i, name)) for name in record}
                for i, record in enumerate(self._form[key])
            ]
        pending = self._typed(field_id("stack", "new")).strip()
        out["stack"] = [*self._form["stack"], *([pending] if pending else [])]
        out["hobbies"] = self.query_one(f"#{field_id('hobbies')}", TextArea).text

        return out

    def position_origins(self) -> list[int | None]:
        """For each position card now, where it was in the profile as last read, so a save can
        tell a renamed company from a deleted one and a new one."""
        return list(self._origins)

    def _typed(self, dom_id: str) -> str:
        return self.query_one(f"#{dom_id}", Input).value

    async def show_error(self, error: FieldError) -> None:
        """Mark the field the error is about, scroll to it and focus it."""
        await clear_flags(self)
        target = self.query(f"#{field_id(*error.field.split('.'))}")
        if target:
            box = target.first(Input)
            flag(box, error.message.removeprefix(f"{readable(error.field)}: "))
            box.focus()
            box.scroll_visible(animate=False)

    async def load(self, form: dict[str, Any], unmatched: Collection[str]) -> None:
        """Show ``form`` (what a save wrote) and which companies have no evidence file."""
        self._form = form
        self._unmatched = frozenset(unmatched)
        self._origins = list(range(len(form["positions"])))
        await self.recompose()
        self.post_message(TypingChanged())

    async def flag_unmatched(self, unmatched: Collection[str]) -> None:
        """Show which companies have no evidence file now. Only the flags change: a rebuild
        would take the focus and the red boxes with it."""
        now = frozenset(unmatched)
        if now == self._unmatched:
            return
        self._unmatched = now
        for index, record in enumerate(self._form["positions"]):
            for card in self.query(f"#card-positions-{index}"):  # none while a rebuild is under way
                await card.query(f".{NO_STORY}").remove()
                if record["company"] in now:
                    await card.mount(_no_story_flag(), after=0)

    async def _rebuild(self, change: Any) -> None:
        self._form = self.values()
        change(self._form)
        await self.recompose()
        self.post_message(self.Rebuilt())
        self.post_message(TypingChanged())

    # -- events ---------------------------------------------------------------

    async def on_button_pressed(self, event: Button.Pressed) -> None:
        event.stop()
        kind, _, rest = (event.button.id or "").partition("-")
        if kind == "add":
            if rest == "positions":
                self._origins.append(None)
            await self._rebuild(lambda form: form[rest].append(blank_record(rest)))
        elif kind == "del":
            key, _, index = rest.rpartition("-")
            if key == "positions":
                self._origins.pop(int(index))
            await self._rebuild(lambda form: form[key].pop(int(index)))
        elif kind == "rm":
            position = int(rest.rpartition("-")[2])
            await self._rebuild(lambda form: form["stack"].pop(position))

    async def on_input_submitted(self, event: Input.Submitted) -> None:
        event.stop()
        if event.input.id != field_id("stack", "new") or not event.value.strip():
            return
        text = event.value.strip()
        event.input.value = ""
        await self._rebuild(lambda form: form["stack"].append(text))
        self.query_one(f"#{field_id('stack', 'new')}", Input).focus()

    async def _check(self, box: Input) -> None:
        """Flag ``box`` if its value is wrong, unflag it if not. The rules are the model's."""
        path = field_path(box.id or "")
        if path is None:
            return
        try:
            errors = errors_by_path(self.values(), profile_id=self._profile_id)
        except NoMatches:  # a rebuild is under way and the form is half there
            return
        if path in errors:
            flag(box, errors[path])
        elif box.has_class(BAD):
            await unflag(box)
            self.post_message(self.FieldFixed(path))

    async def on_descendant_blur(self, event: events.DescendantBlur) -> None:
        """Check a field when the user leaves it, never while they are typing in it.

        A terminal that lost focus blurs the box too; that is not leaving it."""
        if self.app.app_focus and isinstance(event.widget, Input):
            await self._check(event.widget)

    async def on_input_changed(self, event: Input.Changed) -> None:
        """Re-check a flagged field as it is fixed; keep the header preview current."""
        if event.input.has_class(BAD):
            await self._check(event.input)
        dom_id = event.input.id or ""
        if dom_id in (field_id("email"), field_id("phone")) or "links" in dom_id:
            try:
                form = self.values()
                preview = self.query_one("#preview", Static)
            except NoMatches:  # a rebuild is under way and the form is half there
                return
            preview.update(Text(_preview(form)))
