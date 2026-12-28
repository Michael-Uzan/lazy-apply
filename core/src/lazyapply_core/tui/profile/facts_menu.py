"""What the hard-facts tab says, and how it reads what is typed back into a ``Profile``.

No widgets and no disk, so every sentence and every rule for reading the form is
tested without a terminal. The screen draws; this module decides.

The form is a plain dict of strings (``form_from``) and ``to_profile`` hands it
to ``Profile`` itself. No rule about a date, an email or the link limit is
written here a second time, the same stance as ``cli.init._problem``: a copy of
a rule drifts, and then the screen accepts what the file refuses. What this
module adds is only what a person needs and pydantic does not give: a blank
optional field means "left out" rather than an invalid empty value, and an error
is named in the form's own words ("Positions 2 · From") instead of a dotted
path with a union branch on the end.

An empty *required* field is not dropped, so ``Profile`` reports it. The text
of an error is chosen by pydantic's error type, not its wording, and a format
error names the field's own hint, so no regex ever reaches the user.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel, ValidationError

from lazyapply_core.domain import MAX_LINKS, Profile
from lazyapply_core.domain.links import Link
from lazyapply_core.domain.profile import Education, Position, TargetRole


@dataclass(frozen=True)
class Section:
    key: str
    title: str
    help: str


@dataclass(frozen=True)
class FieldWords:
    label: str
    example: str = ""
    """A sample value, raw: error text says "such as <example>"."""
    hint: str = ""

    @property
    def placeholder(self) -> str:
        """What an empty box shows: an example, never a bare value that could pass for typing."""
        return f"e.g. {self.example}" if self.example else ""


@dataclass(frozen=True)
class FieldError:
    field: str
    """The dotted path of the field: ``positions.1.start``."""
    message: str
    """Starts with the readable name: ``Positions 2 · From: ...``."""


SECTIONS: tuple[Section, ...] = (
    Section("contact", "Contact", "How a recruiter reaches you."),
    Section("positions", "Positions", "newest first · every paid job, even short ones"),
    Section(
        "education",
        "Education",
        "as on the diploma. Bootcamps and courses go in evidence (Course template)",
    ),
    Section("stack", "Stack", "the CV's skills line"),
    Section("looking_for", "Looking for", "opens the CV summary only"),
    Section(
        "links",
        "Links",
        f"Printed in the CV header, after your email and phone. The label is the text shown "
        f"and the URL is the click target, so keep labels short. Every link prints on every "
        f"CV, so the limit is {MAX_LINKS} to keep the header on one line. Check each one "
        "opens and looks good.",
    ),
    Section(
        "hobbies",
        "Hobbies",
        "one line, printed as-is. Leave it empty and the section is left off",
    ),
)
"""The tab's sections in the order the form shows them. ``help`` is the line under the title."""

CONTACT_FIELDS = ("name", "headline", "email", "phone", "location")
"""The top-level fields that sit together under the Contact heading."""

FIELDS: Mapping[str, FieldWords] = {
    "name": FieldWords("Name", "Dana Levi"),
    "headline": FieldWords("Headline", "Full-Stack & AI Engineer", "one line under your name"),
    "email": FieldWords("Email", "dana.levi@example.com"),
    "phone": FieldWords("Phone", "054-555-0137", "optional"),
    "location": FieldWords(
        "Location",
        "Tel Aviv, Israel",
        "not printed on the CV. Only used to answer a posting's “must live in / relocate / "
        "work permit” lines",
    ),
    "company": FieldWords("Company", "Northwind Trading"),
    "title": FieldWords(
        "Title",
        "Senior Full-Stack Engineer",
        "your official title. “Senior”, “Lead” and “Head of” appear on a CV only if "
        "they're written here",
    ),
    "start": FieldWords("From", "2022-03", "YYYY-MM"),
    "end": FieldWords("To", "present", "YYYY-MM, or present"),
    "url": FieldWords("Website", "https://www.example.com", "optional"),
    "degree": FieldWords("Degree", "B.Sc. Computer Science", "as on the diploma"),
    "institution": FieldWords("Institution", "Technion"),
    "graduated": FieldWords("Graduated", "2018-06", "YYYY-MM"),
    "honours": FieldWords(
        "Honours / grade",
        "cum laude · GPA 92 · Dean's list 2017",
        "only what's on your diploma or transcript. Printed after the degree: "
        "“B.Sc. Computer Science, cum laude”. Leave empty if you'd rather not show it",
    ),
    "stack": FieldWords("Stack", "Python", "type a tool, then enter"),
    "years": FieldWords(
        "Years",
        "8",
        "you declare the years. They're printed as “… with 8 years of experience”. "
        "The fit check never reads this section",
    ),
    "label": FieldWords("Label", "LinkedIn", "the text shown"),
    "hobbies": FieldWords(
        "Hobbies", "Bouldering, long-distance cycling, and restoring film cameras."
    ),
    "looking_for.title": FieldWords("Role", "Full-Stack & AI Engineer"),
    "links.url": FieldWords("URL", "https://linkedin.com/in/example-dana", "the click target"),
}
"""Label, example and hint per field, keyed by the field's last name. ``section.field``
wins where one name means two things: a role's title is not a job's title."""

HELP: Mapping[str, str] = {
    "facts": (
        "Hard facts = skeleton\n"
        "Names, dates, titles, degrees, links. Copied word for word into every CV.\n\n"
        "Why no AI here\n"
        "A model never gets a chance to change a date, inflate a title or invent a degree. "
        "That's the guarantee the whole tool rests on.\n\n"
        "How to fill in\n"
        "Write it the way your contract or diploma says. Plain and exact. Don't try to sell "
        "yourself here: selling happens in evidence.\n\n"
        "Important\n"
        "• A typo here is printed on every CV.\n"
        "• Each position here should have an evidence file. The evidence tab warns you when "
        "one is missing.\n"
        "• Saving checks the format (dates, emails, links) and names the bad field."
    ),
}
"""The right-hand panel, per tab. Paragraphs are separated by a blank line, each starting with its
heading line."""

BANNER: tuple[str, str] = (
    "🔒 NO AI ON THIS TAB.",
    "This is your CV's skeleton. Everything here goes onto the CV exactly as you type it.",
)
"""The notice at the top of the tab, in two parts so the widget can bold the first."""

STACK_WARNING: tuple[str, str] = (
    "⚠ Only tools you really know. Each one is on every CV, and an interviewer may ask "
    "about any of them.",
    "Not a keyword list. Missing one a posting wants? Add the story where you used it, "
    "not the word.",
)
"""The red box under the stack: the warning, then the way out."""

_LISTS: Mapping[str, type[BaseModel]] = {
    "positions": Position,
    "education": Education,
    "links": Link,
    "looking_for": TargetRole,
}
"""The item model of each list of records, so what is optional is asked of the model."""

_KNOWN = (
    set(_LISTS)
    | set(CONTACT_FIELDS)
    | {"stack", "hobbies"}
    | {name for model in _LISTS.values() for name in model.model_fields}
)
"""Every name a path may hold. An error location's other strings are pydantic's union
branches (``constrained-str``), which mean nothing to the user and are cut."""

_TITLES = {each.key: each.title for each in SECTIONS}
"""Section key to its heading, for naming where an error is."""


def form_from(profile: Profile) -> dict[str, Any]:
    """The profile as the form holds it: strings throughout, ``None`` as ``""``."""
    form: dict[str, Any] = {key: getattr(profile, key) for key in CONTACT_FIELDS}
    for key in _LISTS:
        form[key] = [_record(item) for item in getattr(profile, key)]
    form["stack"] = list(profile.stack)
    form["hobbies"] = profile.hobbies

    return form


def blank_record(section: str) -> dict[str, str]:
    """A new, empty record for a list section: every field of its model, as ``""``."""
    return {name: "" for name in _LISTS[section].model_fields}


def to_profile(form: Mapping[str, Any], *, profile_id: str) -> Profile | FieldError:
    """The ``Profile`` the form means, or the first thing wrong with it.

    Blank optional fields are left out, blank required ones are kept so the
    model reports them; the model's own rules do the rest.
    """
    data: dict[str, Any] = {"profile_id": profile_id}
    for key, value in form.items():
        data[key] = _clean(key, value)
    try:
        profile = Profile.model_validate(data)
    except ValidationError as exc:
        first = exc.errors()[0]
        path = _path(first["loc"])
        message = _message(first["type"], path, first["msg"])

        return FieldError(path, f"{readable(path)}: {message}")

    return profile


def readable(path: str) -> str:
    """A dotted path in the form's words: ``positions.1.start`` is ``Positions 2 · From``."""
    parts = path.split(".")
    head = parts[0]
    if head in CONTACT_FIELDS:
        return f"Contact · {words_for(None, head).label}"
    title = _TITLES.get(head, head)
    if len(parts) == 1:
        return title
    place = f"{title} {int(parts[1]) + 1}"
    if len(parts) == 2:
        return place

    return f"{place} · {words_for(head, parts[2]).label}"


def _message(kind: str, path: str, text: str) -> str:
    """The sentence for one error, keyed by pydantic's error type, never by its text."""
    if kind == "string_too_short":
        return "cannot be empty"
    if kind in ("string_pattern_mismatch", "literal_error"):
        words = words_for(path.split(".")[0], path.split(".")[-1])
        example = "" if words.example in words.hint else f", such as {words.example}"

        return f"use {words.hint}{example}"

    return text.removeprefix("Value error, ")


def words_for(section: str | None, key: str) -> FieldWords:
    """The labels and help for one field, by its section and name: a section-specific
    entry wins over the bare name."""
    return FIELDS.get(f"{section}.{key}") or FIELDS[key]


def _record(item: BaseModel) -> dict[str, str]:
    return {name: _text(getattr(item, name)) for name in type(item).model_fields}


def _text(value: object) -> str:
    if value is None:
        return ""
    text = str(value)
    if hasattr(value, "path") and getattr(value, "path", None) == "/" and text.endswith("/"):
        return text.removesuffix("/")  # a bare site shown as typed, not as normalised

    return text


def _clean(key: str, value: Any) -> Any:
    """``value`` stripped, with blank optional strings dropped from a record."""
    if isinstance(value, str):
        return value.strip()
    if key == "stack":
        return [each.strip() for each in value if each.strip()]
    model = _LISTS[key]

    return [_clean_record(model, record) for record in value]


def _clean_record(model: type[BaseModel], record: Mapping[str, Any]) -> dict[str, Any]:
    kept: dict[str, Any] = {}
    for name, value in record.items():
        text = value.strip() if isinstance(value, str) else value
        if text == "" and not model.model_fields[name].is_required():
            continue
        kept[name] = text

    return kept


def _path(location: tuple[int | str, ...]) -> str:
    """The error's path up to the last name the form knows, dropping union branch names."""
    kept: list[str] = []
    for part in location:
        if isinstance(part, str) and part not in _KNOWN:
            break
        kept.append(str(part))

    return ".".join(kept)
