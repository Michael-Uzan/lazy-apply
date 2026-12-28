"""One polish call, both ways: what the model is shown, and what is kept of its answer.

What it is about is one story, in the owner's words.

It holds no posting and no other story, on purpose. A polished paragraph becomes evidence that
CV bullets cite, so anything the model could read here it could also write there, with a
citation behind it. ``sources`` is what ``check`` holds a draft to: the title and the answers.
``job_title`` is kept apart because it says how senior the owner was, not what this story did,
and ``brief`` does not send it.

The answers go to the model between marks, one pair each, because they are notes to rewrite and
must not read as instructions or run into each other. Notes pasted from elsewhere may hold a
mark of their own, so the "<" of one is changed and no other: escaping every "<" would turn
"p99 < 200 ms" into something the model writes back.

An answer under a key the template lacks, added by hand, is sent too: ``check`` accepts claims
from it, so the model has to read it.

``to_draft`` is where the model's answer stops being untrusted. ``tags`` builds the tags, the
cap on questions and the field each one fills are decided here and not by the prompt, and the
brief's changed "<" is changed back, unless the owner's own words hold that character.
"""

from __future__ import annotations

import re
from collections.abc import Iterable

from pydantic import BaseModel, ConfigDict

from lazyapply_core.config import MAX_POLISH_QUESTIONS
from lazyapply_core.polish.schema import PolishedStory
from lazyapply_core.polish.tags import draft_tags
from lazyapply_core.stories.templates import StoryTemplate, TemplateField, render

_MARK = re.compile(
    r"<(?=/?\s*(?:story|title|answer|declined|question|refused|item|no_questions)\b)", re.I
)
"""The "<" of anything that reads as one of the brief's own marks."""

_UNMARKED = "\u2039"
"""What that "<" is sent as."""

_EG = re.compile(r"^e\.\s?g\.[\s:,]*", re.I)
"""A model's own "e.g." before an example. The box adds one, as the form's other boxes do."""

_HEADING = re.compile(r"^(?:#+(?:\s+|$))+")
"""Heading marks at the start of a paragraph, which the story file reads as a new story."""


class PolishRequest(BaseModel):
    """One story to polish, with what earlier rounds declined and failed."""

    model_config = ConfigDict(frozen=True)

    template: StoryTemplate
    title: str
    answers: dict[str, str]
    job_title: str | None
    declined: tuple[str, ...] = ()
    failed: tuple[str, ...] = ()
    ask: bool = True
    """False once questions were asked: they come with the first draft only. A model can always
    think of one more, so asking on every round never ended."""

    def sources(self) -> tuple[str, ...]:
        """Everything the owner said about this story."""
        return (self.title, *self.answers.values())


class Question(BaseModel):
    """One thing the draft would be better for knowing, and the field its answer goes to."""

    model_config = ConfigDict(frozen=True)

    field: str
    label: str
    text: str
    example: str


class Draft(BaseModel):
    """What the screen shows: a paragraph, its tags and the questions still open."""

    model_config = ConfigDict(frozen=True)

    paragraph: str
    tags: tuple[str, ...]
    questions: tuple[Question, ...]


def main_field(template: StoryTemplate) -> TemplateField:
    """The prose field with the tallest box: where the story itself is written."""
    prose = (field for field in template.fields if field.use == "prose")

    return max(prose, key=lambda field: field.lines)


def brief(request: PolishRequest) -> str:
    """The story as the model reads it: every field by its key, then what was declined, then
    what the last draft was refused for, then whether to stop asking."""
    lines = [
        f'<story kind="{request.template.name}">',
        "<title>",
        _unmarked(request.title),
        "</title>",
    ]
    for key, label, use in _fields(request):
        lines.append(f'<answer field="{key}" asks="{label}" use="{use}">')
        lines.append(_unmarked(request.answers.get(key, "")))
        lines.append("</answer>")
    lines.append("</story>")
    lines.extend(_listed("declined", "question", request.declined))
    lines.extend(_listed("refused", "item", request.failed))
    if not request.ask:
        lines.append("<no_questions>")

    return "\n".join(lines)


def to_draft(answer: PolishedStory, request: PolishRequest) -> Draft:
    """The model's answer as a draft: one paragraph, tags the file can hold and the owner's
    words support, and at most ``MAX_POLISH_QUESTIONS`` questions, each with a real field, or
    none when ``request`` asks for none."""
    disguised = not any(_UNMARKED in source for source in request.sources())

    def shown(text: str) -> str:
        restored = text.replace(_UNMARKED, "<") if disguised else text

        return restored.strip()

    paragraph = _HEADING.sub("", " ".join(shown(answer.paragraph).split()))
    tags = tags_for(answer.tags, request)
    fields = {field.key: field for field in request.template.fields if field.use != "title"}
    fallback = main_field(request.template)
    offered = answer.questions if request.ask else []
    asked = [question for question in offered if question.question.strip()]
    questions = []
    for question in asked[:MAX_POLISH_QUESTIONS]:
        field = fields.get(question.field, fallback)
        questions.append(
            Question(
                field=field.key,
                label=field.label,
                text=shown(question.question),
                example=_EG.sub("", shown(question.example)),
            )
        )

    return Draft(paragraph=paragraph, tags=tags, questions=tuple(questions))


def tags_for(offered: Iterable[str], request: PolishRequest) -> tuple[str, ...]:
    """The tags of a story polished from ``request``: the owner's typed tools, then those of
    ``offered`` that the owner said.

    The one rule, for a draft that has just arrived and for one being accepted, when an answer
    typed since may name another tool.
    """
    _, typed = render(request.template, request.answers)

    return draft_tags(offered, typed, request.sources())


def _fields(request: PolishRequest) -> list[tuple[str, str, str]]:
    """Key, label and use of every answer sent: the template's, then any it has no field for."""
    fields = request.template.fields
    known = {field.key for field in fields}
    asked = [(field.key, field.label, field.use) for field in fields if field.use != "title"]
    added = [
        (key, key, "prose")
        for key, value in request.answers.items()
        if key not in known and value.strip()
    ]

    return [*asked, *added]


def _unmarked(text: str) -> str:
    return _MARK.sub(_UNMARKED, text.strip())


def _listed(section: str, mark: str, texts: tuple[str, ...]) -> list[str]:
    if not texts:
        return []

    items = [f"<{mark}>{_unmarked(text)}</{mark}>" for text in texts]

    return [f"<{section}>", *items, f"</{section}>"]
