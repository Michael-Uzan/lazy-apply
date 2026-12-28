"""The two built-in story templates and how answers become a story."""

from __future__ import annotations

import pytest

from lazyapply_core.domain import EvidenceKind
from lazyapply_core.ingest.words import Words, encode
from lazyapply_core.stories.templates import (
    StoryTemplate,
    built_in_templates,
    render,
    template_by_slug,
)


def test_both_built_ins_load_in_file_order() -> None:
    """Catches a loader that skips a file, or one whose order depends on the
    filesystem: the picker would list the templates differently on each machine."""
    slugs = [template.slug for template in built_in_templates()]
    assert slugs == ["high-impact-work", "side-project"]


def test_high_impact_work_asks_in_the_agreed_order() -> None:
    """Catches reordered or renamed questions: the order is the interview, and
    the one title and one tags field are what the tab reads to build the story."""
    template = template_by_slug("high-impact-work")
    assert template is not None
    assert [field.label for field in template.fields] == [
        "Title",
        "The problem",
        "What you did",
        "Stack & tools",
        "Your role",
        "Result",
        "Tested / proved how (optional)",
    ]
    uses = [field.use for field in template.fields]
    assert uses.count("title") == 1 and uses.count("tags") == 1
    assert template.kind is EvidenceKind.EMPLOYMENT


def test_side_project_is_a_project_with_one_title_and_one_tags_field() -> None:
    """Catches a side-project template filed as employment: its stories would
    then need a company that a project does not have."""
    template = template_by_slug("side-project")
    assert template is not None
    assert template.kind is EvidenceKind.PROJECT
    uses = [field.use for field in template.fields]
    assert uses.count("title") == 1 and uses.count("tags") == 1


def test_an_unknown_slug_is_none() -> None:
    """Catches a lookup that raises: the tab asks for the template a story was
    written with, which a newer or older release may not have."""
    assert template_by_slug("nope") is None


def test_render_skips_a_blank_result_and_keeps_template_order() -> None:
    """Catches a render that leaves an empty paragraph for a blank answer, or
    joins answers in dict order instead of the template's."""
    template = template_by_slug("high-impact-work")
    assert template is not None
    answers = {
        "result": "   ",
        "role": "Led it.",
        "problem": "Slow.",
        "what you did": "Built it.",
        "tools": "react, , css ,",
        "title": "Ignored",
    }
    paragraph, tags = render(template, answers)
    assert paragraph == "Slow.\n\nBuilt it.\n\nLed it."
    assert tags == ("react", "css")


def test_every_field_key_is_one_the_words_block_can_write() -> None:
    """Catches a template key the 'your words' writer rejects or could not read
    back: the first save from that template would raise."""
    for template in built_in_templates():
        fields = {field.key: "x" for field in template.fields}
        assert encode(Words(template.slug, fields, "h"))


def test_a_template_with_no_prose_field_is_refused() -> None:
    """Catches a template that loads and then fails after a paid polish call, when
    there is no field to put a question's answer or a hand-written paragraph in."""
    title = {"key": "title", "label": "T", "hint": "h", "example": "e", "lines": 1, "use": "title"}

    with pytest.raises(ValueError, match="no prose field"):
        StoryTemplate.model_validate(
            {"slug": "bare", "name": "Bare", "group": "g", "kind": "project", "fields": [title]}
        )
