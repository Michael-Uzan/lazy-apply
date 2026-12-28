"""The evidence form's boxes: which ones a story gets, what each is called and which a refusal
marks.

Split from ``evidence_tab``, which holds the form's state and reads it back. That module had
both, and the drawing half reads only a story and its template: nothing of what is picked,
typed or dirty. Ids live here because the boxes are made here, and the tab finds them by the
same names.

Text from a file reaches a widget as a value or a ``Text``, never as markup.
"""

from __future__ import annotations

from collections.abc import Iterator

from rich.text import Text
from textual.message import Message
from textual.widget import Widget
from textual.widgets import Input, Static, TextArea

from lazyapply_core.ingest.words import Words
from lazyapply_core.stories.file import Story
from lazyapply_core.stories.polished import polish_state
from lazyapply_core.stories.templates import StoryTemplate
from lazyapply_core.tui.profile.evidence_form import unwrap
from lazyapply_core.tui.theme import PALETTE

SINGLE_BOX_LINES = 14
"""The paragraph box's height when there are no questions to size it by."""

BORDER_ROWS = 2
"""Rows a box needs beyond its template's ``lines``, so the last line is not clipped."""

BOXED_FIELDS = ("title", "paragraph", "tags")
"""The refusals that are about one box. Any other (``file``) is about the file, and is said on
the status line alone: marking a box would send the owner to fix text that is fine."""

TITLE_ID = "e-title"
TAGS_ID = "e-tags"
PARAGRAPH_ID = "e-paragraph"


POLISH_OFFER = "\N{SPARKLES} Polish with AI: recommended (press p)"
"""The box under a story that has no polish of what its answers say now."""

POLISH_WHY = (
    "Turns your notes into the clear, concrete sentences matching and CVs work best with. It "
    "asks about anything vague, and code checks that it added nothing you didn't say. Raw "
    "notes still work, but they match worse and make weaker bullets."
)
"""Under the offer, muted: what the polish does, and what leaving the notes raw costs."""


POLISHED_HEADING = "\N{SPARKLES} Polished text"
"""Over the accepted draft, which is shown and not typed in: the answers below are the form."""

POLISHED_HINT = "matching and CVs read this, not the answers below"
"""Beside that heading: which of the two texts on the form counts."""


class PolishedText(Static):
    """The accepted draft and its tags, to read. ``e`` on the polish screen edits a draft."""

    DEFAULT_CSS = """
    PolishedText { margin: 1 0; padding: 0 1; border: round $c-role; background: $c-side-panel; }
    """

    def __init__(self, story: Story) -> None:
        heading = (POLISHED_HEADING, PALETTE["role"])
        hint = (f"  {POLISHED_HINT}\n", PALETTE["muted"])
        tags = (f"\ntags: {', '.join(story.tags)}" if story.tags else "", PALETTE["muted"])
        text = Text.assemble(heading, hint, unwrap(story.paragraph), tags)
        super().__init__(text, id="e-polished")


class PolishBox(Static):
    """The offer to polish; a click asks what ``p`` asks."""

    class Clicked(Message):
        """The box was clicked."""

    DEFAULT_CSS = """
    PolishBox {
        margin-top: 1; padding: 0 1; border: round $c-role;
        color: $c-role; background: $c-side-panel;
    }
    """

    def __init__(self) -> None:
        why = (f"\n{POLISH_WHY}", PALETTE["muted"])
        super().__init__(Text.assemble(POLISH_OFFER, why), id="e-polish")

    def on_click(self) -> None:
        self.post_message(self.Clicked())


def field_id(index: int) -> str:
    return f"e-field-{index}"


def template_boxes(story: Story, answers: Words, template: StoryTemplate) -> Iterator[Widget]:
    """One labelled box per question, holding the story's answer to it, under the polished text
    when there is one. An outdated polish is shown too: it is what the file still says."""
    if polish_state(story) != "own":
        yield PolishedText(story)
    for index, field in enumerate(template.fields):
        yield Static(Text(field.label), classes="label")
        placeholder = f"e.g. {field.example}"
        if field.use == "prose":
            area = TextArea(answers.fields.get(field.key, ""), id=field_id(index), compact=True)
            area.placeholder = placeholder
            area.styles.height = field.lines + BORDER_ROWS
            yield area
        else:
            value = story.title if field.use == "title" else answers.fields.get(field.key, "")
            yield Input(value, placeholder=placeholder, compact=True, id=field_id(index))
        yield Static(Text(field.hint), classes="hint")


def single_boxes(story: Story) -> Iterator[Widget]:
    """Title, tags and the paragraph as one box, for a story with no questions to show."""
    yield Static(Text("Title"), classes="label")
    yield Input(story.title, compact=True, id=TITLE_ID)
    yield Static(Text("Tags"), classes="label")
    yield Input(", ".join(story.tags), compact=True, id=TAGS_ID)
    yield Static(Text("Story"), classes="label")
    area = TextArea(unwrap(story.paragraph), id=PARAGRAPH_ID, compact=True)
    area.styles.height = SINGLE_BOX_LINES
    yield area


def box_id(field: str, template: StoryTemplate | None) -> str | None:
    """The box a refusal about ``field`` marks, on a form drawn by ``template`` (``None`` for
    the single box)."""
    if field not in BOXED_FIELDS:
        return None
    if template is None:
        return {"title": TITLE_ID, "paragraph": PARAGRAPH_ID, "tags": TAGS_ID}[field]
    use = {"title": "title", "paragraph": "prose", "tags": "tags"}[field]
    for index, each in enumerate(template.fields):
        if each.use == use:
            return field_id(index)

    return None
