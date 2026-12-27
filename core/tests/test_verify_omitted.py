"""The check that an OMIT rewrite actually removed the phrase."""

from lazyapply_core.compose.verify.omitted import names_phrase, verify_omitted
from lazyapply_core.domain import ViolationKind


def test_a_rewrite_that_kept_the_phrase_is_flagged() -> None:
    """Catches trusting the model: a rewrite that returns the old summary has
    done nothing, and the user would be told it worked."""
    found = verify_omitted("Built on Google Cloud Platform and Python.", "Google Cloud Platform")

    assert [violation.kind for violation in found] == [ViolationKind.CLAIM]
    assert "Google Cloud Platform" in found[0].detail


def test_a_rewrite_without_the_phrase_passes() -> None:
    """Catches a check that fires on correct content, which would refuse every
    good rewrite and get switched off."""
    assert verify_omitted("Built on Python.", "Google Cloud Platform") == ()


def test_case_and_accents_do_not_hide_the_phrase() -> None:
    """Catches a case-sensitive match: 'google cloud platform' is the phrase."""
    assert names_phrase("Shipped google cloud platform services.", "Google Cloud Platform")
    assert names_phrase("Built a Pokedex.", "Pokédex")


def test_a_longer_word_is_not_the_phrase() -> None:
    """Catches a substring match: removing 'Go' must not be refused because
    the summary still says 'Django'."""
    assert not names_phrase("Wrote Django services.", "Go")
