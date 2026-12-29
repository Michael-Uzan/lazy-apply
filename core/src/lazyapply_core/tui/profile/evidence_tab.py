"""The evidence tab as widgets: the list of stories, and the form of the picked one.

Widgets only. The rows come from ``evidence_menu``, the boxes from ``evidence_boxes``, and
what a typed form means is ``values()``'s one answer, so a save has nothing to decide.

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

``fill`` puts in what was answered on the polish screen, unsaved. A story shown as one box has
nowhere to hold an answer, so it is redrawn as its template's questions with the paragraph in
the main one, and counts as typed: ctrl+s then writes every word of it. One edited in its file
keeps its one box, with the answers added to the text: as questions it would hold the edit in
place of its old answers, and a save would drop those with no polish accepted.

Text from a file reaches a widget as a value or a ``Text``, never as markup.
"""

from __future__ import annotations

from dataclasses import replace

from rich.text import Text
from textual.app import ComposeResult
from textual.containers import VerticalScroll
from textual.widgets import Input, Static, TextArea

from lazyapply_core.ingest.words import Words
from lazyapply_core.stories.file import Story, StoryFile, hand_edited, stamped
from lazyapply_core.stories.polished import polish_state
from lazyapply_core.stories.templates import StoryTemplate, render
from lazyapply_core.tui.profile.evidence_boxes import (
    PARAGRAPH_ID,
    TAGS_ID,
    TITLE_ID,
    PolishBox,
    box_id,
    field_id,
    single_boxes,
    template_boxes,
)
from lazyapply_core.tui.profile.evidence_form import (
    PICK_ONE,
    find,
    message,
    notes,
    template_for,
    template_of,
    title_error,
    unwrap,
    where_line,
)
from lazyapply_core.tui.profile.evidence_menu import NOTE_NEW, Entry
from lazyapply_core.tui.profile.facts_menu import FieldError
from lazyapply_core.tui.profile.field_flags import BAD, clear_flags, flag, unflag
from lazyapply_core.tui.profile.template_picker import Pick
from lazyapply_core.tui.tabs.bar import TypingChanged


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
        self.post_message(TypingChanged())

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
        self.post_message(TypingChanged())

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

    @property
    def edited(self) -> bool:
        """True when the story's text was changed in its file, whatever is typed here."""
        return self._story is not None and hand_edited(self._story)

    def compose(self) -> ComposeResult:
        story = self._story
        if story is None:
            yield Static(Text(self._message), id="e-message")
            return
        yield Static(Text(self._where), classes="hint", id="e-context")
        for note in self._notes:
            yield Static(Text(note), classes="flag e-note")
        if self._template is not None and story.words is not None:
            yield from template_boxes(story, story.words, self._template)
        else:
            yield from single_boxes(story)
        if polish_state(story) != "polished":
            yield PolishBox()

    # -- filling ---------------------------------------------------------------

    async def fill(self, answers: dict[str, str]) -> None:
        """Put ``answers``, given on the polish screen, into the form, unsaved. A story with
        no questions gets the form that has a box for them, holding its paragraph."""
        story = self._story
        if story is None:
            return
        if self.edited and self._entry is not None:
            paragraph, tags = render(template_for(story, self._entry.group), answers)
            self._set(PARAGRAPH_ID, paragraph)
            self._set(TAGS_ID, ", ".join(tags))
            return
        if self._template is None or story.words is None:
            await self._ask_questions(story, answers)
            return
        for index, field in enumerate(self._template.fields):
            dom_id = field_id(index)
            if field.use != "title" and self._typed(dom_id) != answers.get(field.key, ""):
                self._set(dom_id, answers.get(field.key, ""))

    async def _ask_questions(self, story: Story, answers: dict[str, str]) -> None:
        assert self._entry is not None, "a new story is drawn with its questions already"
        template = template_for(story, self._entry.group)
        paragraph, tags = render(template, answers)
        words = Words(template.slug, dict(answers), "")
        self._story = stamped(Story(self._typed(TITLE_ID), tags, paragraph, words))
        self._template = template
        self._notes = ()
        self._where = where_line(self._entry, self._story, template)
        self._baseline = None
        await self.recompose()
        self._baseline = ()  # no form reads as this, so what was just filled is unsaved
        self.post_message(TypingChanged())

    def _set(self, dom_id: str, text: str) -> None:
        for area in self.query(f"#{dom_id}").results(TextArea):
            area.text = text
            return
        self.query_one(f"#{dom_id}", Input).value = text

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
        drawn = None if self._story is None or self._story.words is None else self._template
        dom_id = box_id(field, drawn)
        found = self.query(f"#{dom_id}") if dom_id else None
        for box in found or ():
            if isinstance(box, Input | TextArea):
                return box

        return None

    def _typed_all(self) -> tuple[str, ...]:
        return tuple(self._typed(box.id or "") for box in self.query("Input, TextArea"))

    def _template_values(
        self, drawn: Story, old: Words, template: StoryTemplate
    ) -> Story | FieldError:
        title = ""
        answers: dict[str, str] = {}
        for index, field in enumerate(template.fields):
            typed = self._typed(field_id(index))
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
        title = self._typed(TITLE_ID)
        error = title_error(title)
        if error is not None:
            return error
        typed_tags = self._typed(TAGS_ID).split(",")
        tags = tuple(tag.strip() for tag in typed_tags if tag.strip())
        typed = self.query_one(f"#{PARAGRAPH_ID}", TextArea).text.strip()
        paragraph = old.paragraph if typed == unwrap(old.paragraph) else typed

        return replace(old, title=title.strip(), tags=tags, paragraph=paragraph)

    def _typed(self, dom_id: str) -> str:
        for area in self.query(f"#{dom_id}").results(TextArea):
            return area.text

        return self.query_one(f"#{dom_id}", Input).value
