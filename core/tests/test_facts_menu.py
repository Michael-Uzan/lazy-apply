"""The hard-facts form's words and how it is read back into a Profile. No widgets."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

from lazyapply_core.domain import MAX_LINKS, Profile
from lazyapply_core.ingest.profile import load_profile
from lazyapply_core.tui.profile.facts_menu import (
    BANNER,
    FIELDS,
    HELP,
    SECTIONS,
    STACK_WARNING,
    FieldError,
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


def test_the_example_round_trips_through_the_form() -> None:
    """Catches a form_from/to_profile pair that loses or alters a field (a url
    with a trailing slash added, a years int left as text)."""
    profile = example()

    assert to_profile(form_from(profile), profile_id=profile.profile_id) == profile


def test_the_form_shows_urls_as_typed_not_normalised() -> None:
    """Catches a form that shows 'https://dana-levi.example/' for a url the
    user wrote without the slash, which looks like the screen edited it."""
    form = form_from(example())

    assert form["links"][2]["url"] == "https://dana-levi.example"


def test_an_empty_website_is_no_website() -> None:
    """Catches passing "" to HttpUrl, which would refuse a field the user left
    blank on purpose."""
    form = form_from(example())
    form["positions"][0]["url"] = ""

    profile = to_profile(form, profile_id="dana-levi")

    assert isinstance(profile, Profile)
    assert profile.positions[0].url is None


def test_empty_honours_phone_and_location_are_omitted() -> None:
    """Catches treating every empty string as an error: optional fields with a
    default must take it instead."""
    form = form_from(example())
    form["phone"] = form["location"] = form["education"][0]["honours"] = ""

    profile = to_profile(form, profile_id="dana-levi")

    assert isinstance(profile, Profile)
    assert (profile.phone, profile.location, profile.education[0].honours) == ("", "", "")


def test_whitespace_is_stripped_before_validating() -> None:
    """Catches a trailing space reaching an email or a date and failing it, or
    being printed on every CV."""
    form = form_from(example())
    form["email"] = "  dana.levi@example.com "
    form["positions"][0]["start"] = " 2022-03 "

    profile = to_profile(form, profile_id="dana-levi")

    assert isinstance(profile, Profile)
    assert profile.positions[0].start == "2022-03"


def test_a_bad_date_names_the_position_and_the_field() -> None:
    """Catches an error that says only 'string does not match pattern', leaving
    the user to guess which of the positions it is."""
    form = form_from(example())
    form["positions"][1]["start"] = "march 2019"

    error = to_profile(form, profile_id="dana-levi")

    assert isinstance(error, FieldError)
    assert error.field == "positions.1.start"
    assert error.message.startswith("Positions 2 · From")


def test_a_bad_end_date_is_named_without_the_union_branch() -> None:
    """Catches a field path that keeps pydantic's union branch names
    ('positions.0.end.constrained-str'), which no one can read."""
    form = form_from(example())
    form["positions"][0]["end"] = "soon"

    error = to_profile(form, profile_id="dana-levi")

    assert isinstance(error, FieldError)
    assert error.field == "positions.0.end"
    assert error.message.startswith("Positions 1 · To")


def test_a_bad_email_names_email() -> None:
    """Catches a top-level field reported without the Contact heading."""
    form = form_from(example())
    form["email"] = "dana at example"

    error = to_profile(form, profile_id="dana-levi")

    assert isinstance(error, FieldError)
    assert error.field == "email"
    assert error.message.startswith("Contact · Email: ")
    assert "Value error" not in error.message


def test_an_empty_required_field_is_reported_not_dropped() -> None:
    """Catches dropping every empty string, which would let a position with no
    company through to print on a CV, or report it with no field to find."""
    form = form_from(example())
    form["positions"][0]["company"] = ""

    error = to_profile(form, profile_id="dana-levi")

    assert isinstance(error, FieldError)
    assert error.field == "positions.0.company"
    assert error.message == "Positions 1 · Company: cannot be empty"


def test_no_message_shows_a_regex() -> None:
    """Catches pydantic's pattern text ("String should match pattern '^\\d{4}...'")
    reaching the user, for a bad start, a bad end and a blank end."""
    for field, value in (("start", "march 2019"), ("end", "soon"), ("end", "")):
        form = form_from(example())
        form["positions"][1][field] = value

        error = to_profile(form, profile_id="dana-levi")

        assert isinstance(error, FieldError)
        assert "pattern '" not in error.message, error.message
    form = form_from(example())
    form["positions"][1]["start"] = "march 2019"
    error = to_profile(form, profile_id="dana-levi")
    assert isinstance(error, FieldError)
    assert error.message == "Positions 2 · From: use YYYY-MM, such as 2022-03"


def test_a_blank_stack_item_is_dropped() -> None:
    """Catches a blank skill saved as "" and printed as an empty entry on every CV."""
    form = form_from(example())
    form["stack"] += ["  ", ""]

    profile = to_profile(form, profile_id="dana-levi")

    assert isinstance(profile, Profile)
    assert profile.stack == example().stack


def test_a_blank_name_is_reported_before_a_later_bad_date() -> None:
    """Catches a blank-field check that runs after validation, so a bad date
    lower down is shown first and the topmost problem is hidden."""
    form = form_from(example())
    form["name"] = " "
    form["positions"][1]["start"] = "bad"

    error = to_profile(form, profile_id="dana-levi")

    assert isinstance(error, FieldError)
    assert error.field == "name"
    assert error.message == "Contact · Name: cannot be empty"


def test_an_empty_position_end_is_an_error_because_the_model_requires_it() -> None:
    """Catches inventing 'present' for a blank end: a job's end is a hard fact
    and the model has no default for it."""
    form = form_from(example())
    form["positions"][0]["end"] = ""

    error = to_profile(form, profile_id="dana-levi")

    assert isinstance(error, FieldError)
    assert error.field == "positions.0.end"


def test_a_non_number_of_years_names_the_role() -> None:
    """Catches the years text reaching the model unnamed, as a bare int-parsing
    message."""
    form = form_from(example())
    form["looking_for"][1]["years"] = "one"

    error = to_profile(form, profile_id="dana-levi")

    assert isinstance(error, FieldError)
    assert error.field == "looking_for.1.years"
    assert error.message.startswith("Looking for 2 · Years")


def test_a_sixth_link_names_links() -> None:
    """Catches a whole-list error attributed to nothing: it must say Links."""
    form = form_from(example())
    form["links"] += [{"label": f"Site {i}", "url": "https://x.example"} for i in range(MAX_LINKS)]

    error = to_profile(form, profile_id="dana-levi")

    assert isinstance(error, FieldError)
    assert error.field == "links"
    assert error.message.startswith("Links: ")


def test_the_first_error_is_the_one_returned() -> None:
    """Catches returning the last, or a random, error when several are wrong:
    the form must show the topmost one first."""
    form = form_from(example())
    form["email"] = "nope"
    form["hobbies"] = "fine"
    form["positions"][1]["start"] = "bad"

    error = to_profile(form, profile_id="dana-levi")

    assert isinstance(error, FieldError)
    assert error.field == "email"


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
