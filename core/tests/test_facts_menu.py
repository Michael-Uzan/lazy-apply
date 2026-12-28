"""The hard-facts form's words and how it is read back into a Profile. No widgets."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

from lazyapply_core.domain import MAX_LINKS, Profile
from lazyapply_core.ingest.profile import load_profile
from lazyapply_core.tui.profile.facts_menu import (
    FieldError,
    errors_by_path,
    form_from,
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


def test_errors_by_path_lists_every_bad_field_once() -> None:
    """Catches a check that stops at the first error (the save's old shape), so
    leaving a field would say nothing about a second bad one, and one that lists a
    field twice because a date has two union branches."""
    form = form_from(example())
    form["positions"][1]["start"] = "march"
    form["education"][0]["graduated"] = "soon"
    form["looking_for"][0]["years"] = "one"

    errors = errors_by_path(form, profile_id="dana-levi")

    assert set(errors) == {"positions.1.start", "education.0.graduated", "looking_for.0.years"}
    assert not any(path.endswith("constrained-str") for path in errors)


def test_a_valid_form_has_no_errors_by_path() -> None:
    """Catches a check that cries wolf on the committed example."""
    assert errors_by_path(form_from(example()), profile_id="dana-levi") == {}


def test_to_profile_reports_the_first_of_those_errors() -> None:
    """Catches two error paths (one for save, one for leaving a field) that drift:
    the save's error must be the first entry of the same list."""
    form = form_from(example())
    form["positions"][1]["start"] = "march"
    form["positions"][0]["title"] = ""

    errors = errors_by_path(form, profile_id="dana-levi")
    error = to_profile(form, profile_id="dana-levi")

    assert isinstance(error, FieldError)
    first_path = next(iter(errors))
    assert error.field == first_path
    assert error.message.endswith(errors[first_path])


def test_a_bare_address_is_saved_with_https() -> None:
    """Catches refusing what the box invites: the example shows no scheme, so the
    owner types exactly that and must not be told it is wrong."""
    form = form_from(example())
    form["links"][0]["url"] = "linkedin.com/in/example-dana"
    form["positions"][0]["url"] = "example.com"
    form["education"][0]["url"] = "example.org/school"

    profile = to_profile(form, profile_id="dana-levi")

    assert isinstance(profile, Profile)
    assert str(profile.links[0].url) == "https://linkedin.com/in/example-dana"
    assert str(profile.positions[0].url) == "https://example.com/"
    assert str(profile.education[0].url) == "https://example.org/school"


def test_ordinary_bare_addresses_get_https() -> None:
    """Catches a host test so strict it refuses a subdomain, a path, a port or a
    multi-part suffix."""
    for typed in (
        "example.com",
        "example.com/me",
        "www.example.com",
        "sub.example.co.uk/path",
        "example.com:8080/x",
    ):
        form = form_from(example())
        form["links"][0]["url"] = typed

        profile = to_profile(form, profile_id="dana-levi")

        assert isinstance(profile, Profile), typed
        assert str(profile.links[0].url).startswith(f"https://{typed.split('/')[0]}"), typed


def test_an_address_with_a_scheme_is_kept_as_typed() -> None:
    """Catches prepending https:// to everything (https://https://x) or upgrading a
    typed http:// the owner meant."""
    form = form_from(example())
    form["links"][0]["url"] = "http://old.example/me"
    form["links"][1]["url"] = "https://new.example/me"

    profile = to_profile(form, profile_id="dana-levi")

    assert isinstance(profile, Profile)
    assert str(profile.links[0].url) == "http://old.example/me"
    assert str(profile.links[1].url) == "https://new.example/me"


def test_a_blank_optional_url_is_still_left_out() -> None:
    """Catches the convenience turning a blank website into "https://"."""
    form = form_from(example())
    form["positions"][0]["url"] = "   "

    profile = to_profile(form, profile_id="dana-levi")

    assert isinstance(profile, Profile)
    assert profile.positions[0].url is None


def test_junk_for_an_address_is_still_refused_without_a_scheme_in_the_words() -> None:
    """Catches the prepend swallowing junk ("frfrfrfrf" would become the valid host
    https://frfrfrfrf unless a dot is required), and an error that names https://."""
    for junk in (
        "frfrfrfrf",
        "[b]x[/b]",
        "two words.com",
        "ftp://example.com",
        ".",
        "..",
        "-.-",
        "x..com",
        "1.2",
        "user@x.com",
        "mailto:x@y.com",
    ):
        form = form_from(example())
        form["links"][0]["url"] = junk

        message = errors_by_path(form, profile_id="dana-levi")["links.0.url"]

        assert message == "use an address such as linkedin.com/in/example-dana", junk


def test_non_number_years_say_use_a_whole_number() -> None:
    """Catches pydantic's "unable to parse string as an integer" text."""
    form = form_from(example())
    form["looking_for"][0]["years"] = "frfrfrfrf"

    assert errors_by_path(form, profile_id="dana-levi")["looking_for.0.years"] == (
        "use a whole number, such as 8"
    )


def test_negative_years_say_use_a_whole_number() -> None:
    """Catches pydantic's "greater than or equal to 0" reaching the owner: -1 is a
    number, so only the error type tells it from a typo."""
    form = form_from(example())
    form["looking_for"][0]["years"] = "-1"

    assert errors_by_path(form, profile_id="dana-levi")["looking_for.0.years"] == (
        "use a whole number, such as 8"
    )
