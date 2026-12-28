"""Figures and spans a text states that no source states."""

from __future__ import annotations

import pytest

from lazyapply_core.compose.verify.figures import unsupported_durations, unsupported_figures


def test_the_cv_reading_skips_years_and_words_and_keeps_repeats() -> None:
    """Catches the move out of ``prose.py`` changing the CV check: a year or a spelled number
    newly reported, or two uses of one invented figure folded into one violation."""
    found = unsupported_figures(
        "In 2024 cut 40% and 40% for four teams.", ["cut costs"], years=False, spelled=False
    )

    assert found == ("40", "40")


def test_a_year_is_a_figure_when_asked() -> None:
    """Catches ``years`` being ignored: a made-up year would pass polish."""
    found = unsupported_figures("Shipped in 2024.", ["shipped"], years=True, spelled=False)

    assert found == ("2024",)


@pytest.mark.parametrize(
    ("text", "source"), [("three teams", "3 teams"), ("3 teams", "Three teams")]
)
def test_a_spelled_number_and_its_digits_support_each_other(text: str, source: str) -> None:
    """Catches comparing how a number was written instead of what it says."""
    assert unsupported_figures(text, [source], years=True, spelled=True) == ()


def test_one_is_not_a_figure() -> None:
    """Catches "one" being checked: it is mostly a pronoun, so correct drafts would fail."""
    found = unsupported_figures("One of them, someone said.", [], years=True, spelled=True)

    assert found == ()


def test_a_span_is_compared_by_amount_and_unit() -> None:
    """Catches a text comparison, under which "2 years" would not support "a two-year job"."""
    assert unsupported_durations("a two-year job", ["2 years"]) == ()


def test_a_span_in_another_unit_is_unsupported() -> None:
    """Catches comparing the amount alone: two weeks would become two years."""
    assert unsupported_durations("over two years", ["2 weeks"]) == ("two years",)


@pytest.mark.parametrize(
    ("text", "figure"),
    [
        ("eleven months", "eleven"),
        ("twelve weeks", "twelve"),
        ("twenty screens", "twenty"),
        ("a dozen teams", "dozen"),
        ("dozens of hours", "dozens"),
        ("hundreds of users", "hundreds"),
        ("thousands of rows", "thousands"),
        ("Doubled velocity", "doubled"),
        ("doubling velocity", "doubling"),
        ("which doubles it", "doubles"),
        ("tripled output", "tripled"),
        ("halved the time", "halved"),
    ],
)
def test_a_quantity_in_words_is_a_figure(text: str, figure: str) -> None:
    """Catches a quantity with no numeral slipping through: it is as invented as "12"."""
    assert unsupported_figures(text, ["from 3 to 9"], years=True, spelled=True) == (figure,)


@pytest.mark.parametrize(
    ("text", "source"),
    [
        ("twelve screens", "12 screens"),
        ("12 screens", "Twelve screens"),
        ("a dozen", "dozens of them"),
        ("hundreds of users", "a hundred users"),
        ("thousands", "a thousand"),
        ("doubled it", "helped double it"),
        ("halved it", "set out to halve it"),
        ("tripled it", "tripling it"),
    ],
)
def test_the_same_word_in_a_source_supports_it(text: str, source: str) -> None:
    """Catches matching the exact form: the owner's "a hundred" says "hundreds"."""
    assert unsupported_figures(text, [source], years=True, spelled=True) == ()


def test_a_quantity_is_not_worked_out_from_figures() -> None:
    """Catches deriving "doubled" from two numbers: a judgement this code does not make."""
    found = unsupported_figures("Doubled it.", ["from 10 to 20"], years=True, spelled=True)

    assert found == ("doubled",)


def test_an_unreadable_span_does_not_raise_in_the_cv_reading() -> None:
    """Catches the assert on a long s, which case folding matches as the plural."""
    assert unsupported_durations("two year\u017f", ["two years"]) == ()


def test_the_cv_reading_sees_no_quantity_words_and_keeps_its_spans() -> None:
    """Catches the new words leaking into the CV checks, which read numerals and ``DURATION``."""
    text = "Doubled output over twelve weeks with dozens of teams."

    assert unsupported_figures(text, [], years=False, spelled=False) == ()
    assert unsupported_durations(text, []) == ()


def test_a_ten_before_a_hyphenated_word_is_not_a_compound() -> None:
    """Catches "twenty one-off scripts" reading as twenty-one."""
    text = "twenty one-off scripts"

    assert unsupported_figures(text, ["20 scripts"], years=True, spelled=True) == ()
