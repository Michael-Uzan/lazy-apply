"""Finding a posting's link in pasted text, and telling a link from a typo."""

from __future__ import annotations

from lazyapply_core.jobs.link import find_url, is_link


def test_the_first_link_in_a_pasted_posting_is_found() -> None:
    """Catches a pattern that only matches a link on a line of its own:
    LinkedIn's "copy" puts it mid-sentence when it is there at all."""
    text = "Backend Engineer\nApply at https://acme.example/jobs/42?ref=li now, or https://other.example"

    assert find_url(text) == "https://acme.example/jobs/42?ref=li"


def test_trailing_punctuation_is_not_part_of_the_link() -> None:
    """Catches ``(https://acme.example/jobs/42).`` kept whole: the browser
    would open a page that does not exist."""
    assert find_url("See (https://acme.example/jobs/42).") == "https://acme.example/jobs/42"


def test_text_with_no_link_has_none() -> None:
    """Catches a bare domain or an email taken for a link, which would
    auto-fill the field with something that opens nothing."""
    assert find_url("Write to jobs@acme.example or visit acme.example") is None


def test_only_web_links_count() -> None:
    """Catches a field that accepts anything: ``l`` hands it to the browser,
    and a ``file:`` path or a typo should be refused at paste time."""
    assert is_link("https://www.linkedin.com/jobs/view/4012345678/")
    assert not is_link("linkedin.com/jobs/view/1")
    assert not is_link("file:///etc/passwd")
    assert not is_link("https://")
