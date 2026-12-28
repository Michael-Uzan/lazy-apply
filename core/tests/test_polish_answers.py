"""An answer to a question: whether it says anything, and where it goes."""

from __future__ import annotations

import pytest

from lazyapply_core.polish.answers import is_no_answer, merged
from lazyapply_core.stories.templates import TemplateField, template_by_slug


def _field(key: str) -> TemplateField:
    template = template_by_slug("high-impact-work")
    assert template is not None

    return next(field for field in template.fields if field.key == key)


@pytest.mark.parametrize(
    "text",
    [
        "I don't know",
        "I don\u2019t know.",
        "i dont know",
        "not sure.",
        "No number",
        "n/a",
        "N/A!",
        "Skip",
        "none",
        "  ",
        "-",
        "\u2014",
        "I don't remember",
        "can't remember.",
        "cannot remember",
        "no clue",
        "dunno",
        "No.",
        "nope",
        "Nothing",
        "n / a",
        "N.A.",
        "TBD",
        "I have no idea",
        "(skip)",
        '"not sure"',
        "- none -",
        "[n/a]",
    ],
)
def test_a_non_answer_is_recognised(text: str) -> None:
    """Catches an exact-match list: a capital or a full stop would put "not sure." into
    the searched paragraph."""
    assert is_no_answer(text)


@pytest.mark.parametrize(
    "text",
    [
        "not sure of the count, about 40",
        "none of the teams had one before",
        "no number, but support tickets stopped",
        "6",
        "no formal check, by eye",
        "nothing broke after it",
    ],
)
def test_a_real_answer_that_starts_like_one_is_kept(text: str) -> None:
    """Catches a prefix match, which would throw away the owner's words."""
    assert not is_no_answer(text)


def test_prose_is_added_on_a_new_line_and_nothing_else_changes() -> None:
    """Catches an answer that replaces what was there, or lands in another field."""
    answers = {"result": "30 variants became 6", "role": "I led it"}

    after = merged(answers, _field("result"), " used by 4 teams ")

    assert after == {"result": "30 variants became 6\nused by 4 teams", "role": "I led it"}
    assert answers["result"] == "30 variants became 6"


def test_tools_are_added_after_a_comma() -> None:
    """Catches a new line in a list, which would make one tag of two tools."""
    after = merged({"tools": "react, storybook,"}, _field("tools"), "figma")

    assert after == {"tools": "react, storybook, figma"}


def test_an_answer_to_a_blank_field_has_no_leading_mark() -> None:
    """Catches ", figma" or a paragraph opening with an empty line."""
    assert merged({}, _field("tools"), "figma") == {"tools": "figma"}
    assert merged({"result": "  "}, _field("result"), "faster") == {"result": "faster"}


def test_an_empty_answer_changes_nothing() -> None:
    """Catches a skipped question leaving a trailing line or comma behind."""
    assert merged({"result": "faster"}, _field("result"), "  ") == {"result": "faster"}
