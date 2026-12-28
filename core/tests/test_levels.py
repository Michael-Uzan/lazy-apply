"""Level claims: who the owner says they were in the work."""

from __future__ import annotations

import pytest

from lazyapply_core.compose.verify.levels import unsupported_levels


@pytest.mark.parametrize(
    ("text", "claim"),
    [
        ("A senior engineer.", "senior"),
        ("Leading the effort.", "led"),
        ("Managing two people.", "managed"),
        ("Became Head of Design.", "head of"),
        ("Architected the service.", "architected"),
        ("Took ownership of it.", "owned"),
        ("Mentoring juniors.", "mentored"),
        ("As principal engineer.", "principal"),
        ("Supervised the rollout.", "supervised"),
    ],
)
def test_an_unsaid_level_is_reported(text: str, claim: str) -> None:
    """Catches a claim left out of the list, or one spelling of it: a CV would cite it."""
    assert unsupported_levels(text, ["built the thing"]) == (claim,)


@pytest.mark.parametrize(
    "text",
    [
        "The audit led to one set.",
        "It led directly to fewer bugs.",
        "Leading to fewer bugs.",
        "It leads to drift.",
        "Cut the lead time.",
        "Every team built its own buttons.",
        "Documented the architecture.",
    ],
)
def test_ordinary_english_is_not_a_level_claim(text: str) -> None:
    """Catches patterns reading "led to", "lead time", "its own" or "architecture" as rank:
    correct drafts would fail and the check would be switched off."""
    assert unsupported_levels(text, []) == ()


def test_another_form_in_a_source_supports_the_claim() -> None:
    """Catches matching the exact word: "team lead" says what "Led" says."""
    assert unsupported_levels("Led the rebuild.", ["I was team lead"]) == ()


def test_led_to_in_a_source_supports_no_leading() -> None:
    """Catches the exception applying to drafts only, so a cause in the notes becomes rank."""
    assert unsupported_levels("I led it.", ["the audit led to a fix"]) == ("led",)


@pytest.mark.parametrize(
    "text",
    [
        "The leader of it.",
        "Two leaders agreed.",
        "Showed leadership.",
        "Headed the work.",
        "Heading up the work.",
    ],
)
def test_leading_said_another_way_is_reported(text: str) -> None:
    """Catches rank slipping in as a noun or another verb."""
    assert unsupported_levels(text, ["built the thing"]) == ("led",)


@pytest.mark.parametrize("text", ["Wrote a package manager.", "Moved it to a state manager."])
def test_a_manager_in_code_is_not_a_level_claim(text: str) -> None:
    """Catches "manager" joining the list: it names software as often as a person."""
    assert unsupported_levels(text, []) == ()
