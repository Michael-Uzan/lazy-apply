"""The evidence tab as widgets: the list of stories, and the form of the picked one.

Widgets only. The rows come from ``evidence_menu``, the questions from the story's template,
and what a typed form means is ``values()``'s one answer, so the save in the next task has
nothing to decide.

Two shapes of form, chosen by what the file says. A story with a ``your words`` block, a
template this release knows and a paragraph still matching its answers shows one box per
question. Anything else shows the paragraph as one box: a story written by hand has no
questions, and one whose paragraph was edited outside would lose that edit if the answers
were turned back into prose. The second case says so, and keeps the answers.

A polished paragraph does not follow from the answers either, yet its story keeps the question
boxes: saving them writes the title and the answers and leaves paragraph and tags as they are
(``stories.polished``). Only a story still in the owner's words is rendered again on save.

A story that is not in a file yet (``a``) is drawn the same way, from its template alone, and
``dirty`` compares what each box holds, not what ``values()`` makes of it: a new story with no
title yet has the same ``values()`` whatever is typed in its paragraph.

Text from a file reaches a widget as a value or a ``Text``, never as markup.
"""

from __future__ import annotations

from dataclasses import replace

from rich.text import Text
from textual.app import ComposeResult
from textual.containers import VerticalScroll
from textual.widgets import Input, Static, TextArea

from lazyapply_core.ingest.words import Words
from lazyapply_core.stories.file import Story, StoryFile, stamped
from lazyapply_core.stories.polished import polish_state
from lazyapply_core.stories.templates import StoryTemplate, render
from lazyapply_core.tui.profile.evidence_form import (
    PICK_ONE,
    find,
    message,
    notes,
    template_of,
    title_error,
    unwrap,
    where_line,
)
from lazyapply_core.tui.profile.evidence_menu import (
    NOTE_NEW,
    Entry,
)
from lazyapply_core.tui.profile.facts_menu import FieldError
from lazyapply_core.tui.profile.field_flags import BAD, clear_flags, flag, unflag
from lazyapply_core.tui.profile.template_picker import Pick

SINGLE_BOX_LINES = 14
"""The paragraph box's height when there are no questions to size it by."""

BORDER_ROWS = 2
"""Rows a box needs beyond its template's ``lines``, so the last line is not clipped."""

BOXED_FIELDS = ("title", "paragraph", "tags")
"""The refusals that are about one box. Any other (``file``) is about the file, and is said on
the status line alone: marking a box would send the owner to fix text that is fine."""

_TITLE_ID = "e-title"
_TAGS_ID = "e-tags"
_PARAGRAPH_ID = "e-paragraph"


class EvidenceTab(VerticalScroll):
    """The picked story's form. ``show`` fills it, ``values`` reads it, ``dirty`` compares."""

    def __init__(self, id: str | None = None) -> None:
        super().__init__(id=id)
        self._entry: Entry | None = None
        self._story: Story | None = None
        self._file: StoryFile | None = None
        self._notes: tuple[str, ...] = ()
        self._template: StoryTemplate | None = None
        self._pick: Pick | None = None
        self._baseline: tuple[str, ...] | None = None
        """What every box held right after the form was drawn: what untouched means."""
        self._message = PICK_ONE
        self._where = ""

    # -- showing ---------------------------------------------------------------

    async def show(self, entry: Entry | None, story_file: StoryFile | None) -> None:
        """Draw the form for ``entry``'s story in ``story_file``, or say why there is none."""
        self._entry = entry
        self._file = story_file
        self._pick = None
        self._story = find(entry, story_file)
        self._template = template_of(self._story)
        self._notes = notes(entry, self._story, self._template)
        self._message = message(entry, self._story)
        self._where = where_line(entry, self._story, self._template)
        self._baseline = None
        await self.recompose()
        self.scroll_home(animate=False)
        self._baseline = self._typed_all() if self._story is not None else None

    async def show_new(self, pick: Pick) -> None:
        """Draw an empty form for a story that is not in a file yet."""
        self._entry = None
        self._file = None
        self._pick = pick
        self._template = pick.template
        self._story = stamped(Story("", (), "", Words(pick.template.slug, {}, "")))
        self._notes = (NOTE_NEW,)
        self._message = ""
        kind = "job" if pick.template.kind == "employment" else "project"
        self._where = f"template: {pick.template.name} \N{MIDDLE DOT} {kind}: {pick.heading}"
        self._baseline = None
        await self.recompose()
        self.scroll_home(animate=False)
        self._baseline = self._typed_all()

    @property
    def pending(self) -> Pick | None:
        """Where the story being drawn will be written, when it is a new one."""
        return self._pick

    def focus_first(self) -> None:
        for box in self.query("Input, TextArea"):
            box.focus(scroll_visible=False)
            return

    @property
    def story_file(self) -> StoryFile | None:
        """The file the form was read from: its fingerprint is what a save must find."""
        return self._file

    @property
    def entry(self) -> Entry | None:
        return self._entry

    def compose(self) -> ComposeResult:
        story = self._story
        if story is None:
            yield Static(Text(self._message), id="e-message")
            return
        yield Static(Text(self._where), classes="hint", id="e-context")
        for note in self._notes:
            yield Static(Text(note), classes="flag e-note")
        if self._template is not None and story.words is not None:
            yield from self._template_form(story, story.words, self._template)
        else:
            yield from self._single_box(story)

    def _template_form(
        self, story: Story, answers: Words, template: StoryTemplate
    ) -> ComposeResult:
        for index, field in enumerate(template.fields):
            yield Static(Text(field.label), classes="label")
            placeholder = f"e.g. {field.example}"
            if field.use == "prose":
                area = TextArea(
                    answers.fields.get(field.key, ""), id=_field_id(index), compact=True
                )
                area.placeholder = placeholder
                area.styles.height = field.lines + BORDER_ROWS
                yield area
            else:
                value = story.title if field.use == "title" else answers.fields.get(field.key, "")
                yield Input(value, placeholder=placeholder, compact=True, id=_field_id(index))
            yield Static(Text(field.hint), classes="hint")

    def _single_box(self, story: Story) -> ComposeResult:
        yield Static(Text("Title"), classes="label")
        yield Input(story.title, compact=True, id=_TITLE_ID)
        yield Static(Text("Tags"), classes="label")
        yield Input(", ".join(story.tags), compact=True, id=_TAGS_ID)
        yield Static(Text("Story"), classes="label")
        area = TextArea(unwrap(story.paragraph), id=_PARAGRAPH_ID, compact=True)
        area.styles.height = SINGLE_BOX_LINES
        yield area

    # -- reading ---------------------------------------------------------------

    def values(self) -> Story | FieldError:
        """The form as typed, as the story a save would write; or what is wrong with it."""
        if self._story is None:
            return FieldError("title", PICK_ONE)
        if self._template is not None and self._story.words is not None:
            return self._template_values(self._story, self._story.words, self._template)

        return self._single_values(self._story)

    def dirty(self) -> bool:
        """True when the form differs from what was drawn."""
        if self._story is None or self._baseline is None:
            return False

        return self._typed_all() != self._baseline

    async def flag(self, field: str, message: str) -> None:
        """Mark the box ``field`` names (title, paragraph, tags); no box for other fields."""
        await clear_flags(self)
        box = self._box_for(field)
        if box is not None:
            flag(box, message)

    async def on_input_changed(self, event: Input.Changed) -> None:
        if event.input.has_class(BAD):
            await unflag(event.input)

    async def on_text_area_changed(self, event: TextArea.Changed) -> None:
        if event.text_area.has_class(BAD):
            await unflag(event.text_area)

    def _box_for(self, field: str) -> Input | TextArea | None:
        dom_id = self._box_id(field)
        found = self.query(f"#{dom_id}") if dom_id else None
        for box in found or ():
            if isinstance(box, Input | TextArea):
                return box

        return None

    def _box_id(self, field: str) -> str | None:
        if field not in BOXED_FIELDS:
            return None
        if self._template is None or self._story is None or self._story.words is None:
            return {"title": _TITLE_ID, "paragraph": _PARAGRAPH_ID, "tags": _TAGS_ID}[field]
        use = {"title": "title", "paragraph": "prose", "tags": "tags"}[field]
        for index, each in enumerate(self._template.fields):
            if each.use == use:
                return _field_id(index)

        return None

    def _typed_all(self) -> tuple[str, ...]:
        return tuple(self._typed(box.id or "") for box in self.query("Input, TextArea"))

    def _template_values(
        self, drawn: Story, old: Words, template: StoryTemplate
    ) -> Story | FieldError:
        title = ""
        answers: dict[str, str] = {}
        for index, field in enumerate(template.fields):
            typed = self._typed(_field_id(index))
            if field.use == "title":
                title = typed
            else:
                answers[field.key] = typed
        error = title_error(title)
        if error is not None:
            return error
        known = {field.key for field in template.fields}
        extras = {key: value for key, value in old.fields.items() if key not in known}
        if polish_state(drawn) == "own":
            paragraph, tags = render(template, answers)
        else:
            paragraph, tags = drawn.paragraph, drawn.tags
        words = Words(template.slug, {**answers, **extras}, "", old.polished)

        return stamped(Story(title.strip(), tags, paragraph, words))

    def _single_values(self, old: Story) -> Story | FieldError:
        title = self._typed(_TITLE_ID)
        error = title_error(title)
        if error is not None:
            return error
        typed_tags = self._typed(_TAGS_ID).split(",")
        tags = tuple(tag.strip() for tag in typed_tags if tag.strip())
        typed = self.query_one(f"#{_PARAGRAPH_ID}", TextArea).text.strip()
        paragraph = old.paragraph if typed == unwrap(old.paragraph) else typed

        return replace(old, title=title.strip(), tags=tags, paragraph=paragraph)

    def _typed(self, dom_id: str) -> str:
        for area in self.query(f"#{dom_id}").results(TextArea):
            return area.text

        return self.query_one(f"#{dom_id}", Input).value


def _field_id(index: int) -> str:
    return f"e-field-{index}"
