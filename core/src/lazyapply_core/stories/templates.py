"""The built-in story templates: the questions the evidence tab asks, as data.

A template is a ``.md`` file in ``story_templates/``: YAML front matter (name, group, kind and
the fields) plus one line saying what it is for. They are files and not Python so wording can
be tuned without touching code, and so a later release can read the owner's own templates the
same way. A broken built-in raises at load: it is a bug in the package, and a test loads both.

``render`` is the one place answers become a story: prose fields joined in template order, the
tags field split on commas and line
breaks. The title field is neither; the tab reads it by its ``use``.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from importlib.resources import files
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, model_validator

from lazyapply_core.domain import EvidenceKind
from lazyapply_core.ingest import front_matter

_FOLDER = "story_templates"

_BETWEEN_TAGS = re.compile(r"[,\r\n]")


class TemplateField(BaseModel):
    """One question: its key in the ``your words`` block, what is asked, and where it goes."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    key: str
    label: str
    hint: str
    example: str
    lines: int
    """The height of the text box on screen."""
    use: Literal["title", "tags", "prose"]


class StoryTemplate(BaseModel):
    """A named set of questions for one kind of story."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    slug: str
    name: str
    group: str
    kind: EvidenceKind
    fields: tuple[TemplateField, ...]

    @model_validator(mode="after")
    def _has_somewhere_to_write(self) -> Self:
        """A polish needs a prose field: a hand-written paragraph goes there, and so does the
        answer to a question about no field in particular."""
        if not any(field.use == "prose" for field in self.fields):
            raise ValueError(f"template {self.slug!r} has no prose field")

        return self


def built_in_templates() -> tuple[StoryTemplate, ...]:
    """Every template the package carries, sorted by file name."""
    folder = files("lazyapply_core") / _FOLDER
    entries = sorted(
        (item for item in folder.iterdir() if item.name.endswith(".md")), key=lambda item: item.name
    )
    return tuple(_load(item.name, item.read_text(encoding="utf-8")) for item in entries)


def template_by_slug(slug: str) -> StoryTemplate | None:
    """The built-in template whose file stem is ``slug``, or None."""
    for template in built_in_templates():
        if template.slug == slug:
            return template
    return None


def render(template: StoryTemplate, answers: Mapping[str, str]) -> tuple[str, tuple[str, ...]]:
    """The paragraph and tags the answers make; blank answers are skipped."""
    paragraphs: list[str] = []
    tags: list[str] = []
    for field in template.fields:
        answer = answers.get(field.key, "").strip()
        if field.use == "prose" and answer:
            paragraphs.append(answer)
        elif field.use == "tags":
            tags.extend(tag.strip() for tag in _BETWEEN_TAGS.split(answer) if tag.strip())
    return "\n\n".join(paragraphs), tuple(tags)


def _load(file_name: str, text: str) -> StoryTemplate:
    meta, _, _ = front_matter.split(text, file_name)
    slug = file_name.removesuffix(".md")
    return StoryTemplate.model_validate({**meta, "slug": slug})
