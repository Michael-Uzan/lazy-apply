"""The hard-facts form's words: names, help, hints and placeholders. No widgets."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

from lazyapply_core.compose.render.assemble import TEMPLATE_DIR
from lazyapply_core.domain import Profile
from lazyapply_core.ingest.profile import load_profile
from lazyapply_core.tui.profile.facts_menu import (
    BANNER,
    FIELDS,
    HELP,
    SECTIONS,
    STACK_WARNING,
    FieldError,
    _message,
    blank_record,
    form_from,
    readable,
    to_profile,
)

EXAMPLE = Path(__file__).parents[2] / "data" / "example" / "profile.json"


def example() -> Profile:
    return load_profile(EXAMPLE)


def flatten_keys(form: Any) -> Iterator[str]:
    """The last named part of every leaf's path, skipping list indexes."""
    if isinstance(form, dict):
        for key, value in form.items():
            if isinstance(value, (dict, list)):
                yield from flatten_keys(value)
            else:
                yield key
    elif isinstance(form, list):
        for item in form:
            if isinstance(item, (dict, list)):
                yield from flatten_keys(item)
            else:
                yield ""  # a bare string in a list: named by the list, handled below


def _named(form: dict[str, Any]) -> set[str]:
    keys = set(flatten_keys(form))
    keys.discard("")
    if form["stack"]:
        keys.add("stack")

    return keys


def test_readable_names() -> None:
    """Catches a path-to-words table that handles only the field case and
    mangles a scalar list item or a whole list."""
    assert readable("email") == "Contact · Email"
    assert readable("positions.1.start") == "Positions 2 · From"
    assert readable("looking_for.0.title") == "Looking for 1 · Role"
    assert readable("links") == "Links"
    assert readable("stack.2") == "Stack 3"
    assert readable("hobbies") == "Hobbies"


def test_every_field_the_form_shows_has_words() -> None:
    """Catches a field added to the form with no label, placeholder or hint."""
    for key in _named(form_from(example())):
        assert key in FIELDS, key


def test_every_section_has_help_and_the_copy_is_the_specs() -> None:
    """Catches a section the screen cannot title, and the two fixed warnings
    drifting from the approved wording."""
    assert [each.key for each in SECTIONS] == [
        "contact",
        "positions",
        "education",
        "stack",
        "looking_for",
        "links",
        "hobbies",
    ]
    assert all(each.title and each.help for each in SECTIONS)
    assert BANNER[0] == "🔒 NO AI ON THIS TAB."
    assert BANNER[1].startswith("This is your CV's skeleton.")
    assert "Headline and Location are never printed" in BANNER[1]
    assert STACK_WARNING[0].startswith("⚠ Only tools you really know.")
    assert STACK_WARNING[1].startswith("Not a keyword list.")
    assert HELP["facts"]


def test_the_hints_say_what_the_spec_requires() -> None:
    """Catches a location hint that implies the CV prints it, or a links hint
    that does not say where they print."""
    location = FIELDS["location"].hint.lower()
    assert "not printed" in location and "relocat" in location and "permit" in location
    assert "diploma" in FIELDS["honours"].hint
    assert "header" in SECTIONS[5].help


def test_a_blank_record_has_every_field_of_its_model_empty() -> None:
    """Catches a "+ add" that starts a position without its end date (or any
    field), so the form shows a card with an input missing and the user cannot
    type what the model requires."""
    assert blank_record("positions") == {
        "company": "",
        "title": "",
        "start": "",
        "end": "",
        "url": "",
    }


def test_every_placeholder_reads_as_an_example() -> None:
    """Catches a placeholder that is a bare value ("Northwind Trading"), which
    looks like text the user already typed."""
    for key, words in FIELDS.items():
        assert words.placeholder == "" or words.placeholder.startswith("e.g. "), key
    assert FIELDS["company"].placeholder == "e.g. Northwind Trading"


def test_an_error_names_the_example_without_the_placeholder_prefix() -> None:
    """Catches deriving the error text from the placeholder: it would read
    "such as e.g. 2022-03"."""
    form = form_from(example())
    form["positions"][1]["start"] = "march"
    error = to_profile(form, profile_id="dana-levi")

    assert isinstance(error, FieldError)
    assert "such as 2022-03" in error.message
    assert "e.g." not in error.message


def test_no_app_text_contains_http() -> None:
    """Catches any sentence the app writes carrying "http": the owner's terminal turns
    it into a clickable link, which belongs to what the user typed, never to our words."""
    texts = [HELP["facts"], *BANNER, *STACK_WARNING]
    for words in FIELDS.values():
        texts += [words.example, words.placeholder, words.hint, words.label]
    for section in SECTIONS:
        texts += [section.title, section.help]
    for kind in ("url_parsing", "url_scheme", "int_parsing", "greater_than_equal"):
        for path in ("links.0.url", "positions.0.url", "education.0.url", "looking_for.0.years"):
            texts.append(_message(kind, path, ""))
    for text in texts:
        assert "http" not in text.lower(), text


def test_the_url_boxes_show_bare_examples_and_plain_hints() -> None:
    """Catches the owner being told to type a scheme the save no longer needs."""
    assert FIELDS["links.url"].placeholder == "e.g. linkedin.com/in/example-dana"
    assert FIELDS["url"].placeholder == "e.g. example.com"
    assert FIELDS["links.url"].hint == "the click target"
    assert FIELDS["url"].hint == "optional"


def test_the_help_says_fields_are_checked_on_leaving() -> None:
    """Catches help that still says only saving checks."""
    assert "leave a field" in HELP["facts"]


def test_the_headline_hint_does_not_promise_a_line_on_the_cv() -> None:
    """Catches the hint that said "one line under your name": the page prints no such line, so an
    owner would polish it for a reader who never sees it."""
    template = (TEMPLATE_DIR / "cv.html.j2").read_text()

    assert "headline" not in template
    assert FIELDS["headline"].hint.startswith("not printed on the CV")
