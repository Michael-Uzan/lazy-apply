"""What the settings screen says about each setting, and how it reads what is typed.

No widgets and no disk, so every sentence and every rule for reading a value is
tested without a terminal. The range a row shows and the default it names are
read from the fields in ``config.py``, never typed here a second time: help text
that disagrees with the check is worse than none, because the user believes it.

Coverage is a fraction in the file and in ``Thresholds``, and a percentage
here, because "80%" is what a person means. That opens one trap, ``0.8``
typed for 80%: read as written it is 0.8%, and every posting would get a CV.
So a number between 0 and 1 is refused with the number it probably meant.

A folder dragged from Finder arrives as the shell would quote it, with
backslashes before spaces or in quotes. Saved as is, it names a new folder
with a backslash in its name; so it is unquoted, but only when it looks
quoted, which leaves an apostrophe typed into a plain name alone.

A model is stepped through, never typed: three words are quicker to step through than to
spell, and an exact name belongs in ``.env``. Each row says which version its word means
today, because the word alone does not.
"""

from __future__ import annotations

import re
import shlex
from dataclasses import dataclass
from typing import Any

from pydantic.fields import FieldInfo

from lazyapply_core.config import COVERAGE_ORDER, Settings, Thresholds, absolute_folder
from lazyapply_core.domain import Mode
from lazyapply_core.evaluate.verdict import MUST_HAVE_WEIGHT
from lazyapply_core.home import home_dir, shown
from lazyapply_core.models import LABELS as JOB_LABELS
from lazyapply_core.models import VERSIONS, ModelJob

_MUST = round(100 * MUST_HAVE_WEIGHT)
"""Points of the score that must-haves give, as the help says it."""


@dataclass(frozen=True)
class Item:
    name: str
    label: str
    help: str
    common: str
    rewrites: bool = False
    """A change here can alter a CV's plan, so its next CV may be written again."""


def _model(job: ModelJob, help_text: str, *, rewrites: bool = True) -> Item:
    common = "haiku light on usage · sonnet in between · opus the strongest, heaviest on usage"

    return Item(job.value, JOB_LABELS[job], help_text, common, rewrites)


ITEMS: tuple[Item, ...] = (
    Item(
        "out_dir",
        "Output folder",
        "Where finished CVs go. Earlier ones stay where they are.",
        "~/LazyApply/out, ~/Documents/CVs",
    ),
    Item(
        "default_mode",
        "New postings open as",
        "Deep waits for your review. Quick writes the PDF at once.",
        "deep for jobs you care about · quick for many at once",
    ),
    Item(
        "max_years_back",
        "Years back",
        "Jobs that ended longer ago are left off.",
        "10 focused · 15 normal · 20+ long career",
        rewrites=True,
    ),
    Item(
        "max_positions",
        "Max jobs",
        "Only the newest are kept. Seven is the most that fits one page.",
        "4–5 more lines per job · 7 full history",
        rewrites=True,
    ),
    Item(
        "min_projects",
        "Minimum projects",
        "Tried for even if the posting asks for none. A full page may show fewer.",
        "0–1 experience first · 2 normal · 3 few jobs, strong projects",
        rewrites=True,
    ),
    Item(
        "max_revisions",
        "Revisions per CV",
        "After this many, generate the CV again.",
        "10–20 is plenty",
    ),
    _model(
        ModelJob.READ,
        "Lists what a posting asks for. A posting read again may get other requirements, and "
        "so another verdict.",
    ),
    _model(
        ModelJob.JUDGE,
        "Compares each requirement with your stories. Another model may change verdicts.",
    ),
    _model(
        ModelJob.WRITE,
        "Writes the bullets and summary, and makes the changes you ask for on Review.",
    ),
    _model(ModelJob.POLISH, "Turns your notes into the story's paragraph.", rewrites=False),
    Item(
        "thresholds.generate_at",
        "Must-haves for a CV",
        "How many of the posting's must-haves your evidence must meet. A partial "
        "match counts half, so 4 full and 1 partial of 5 is 90%. The score below "
        "must pass too.",
        "70% more CVs · 80% normal · 90% strong fits only",
    ),
    Item(
        "thresholds.min_score",
        "and score for a CV",
        f"A 0–100 total: must-haves count {_MUST}, nice-to-haves {100 - _MUST}. "
        f"Example: 80% of must-haves gives {round(0.8 * _MUST)}, so 70 needs 30% of the "
        "nice-to-haves.",
        "60 nice-to-haves barely count · 70 normal · 80 picky",
    ),
    Item(
        "thresholds.skip_below",
        "Must-haves for borderline",
        'Short of a CV but at least this: "borderline". Below it: "doesn\'t fit". '
        "Neither gets a CV.",
        '50–60%, never above "Must-haves for a CV"',
    ),
)
"""One per offered setting, in the order ``settings_file.OFFERED`` gives."""

PERCENTAGES = frozenset({"thresholds.generate_at", "thresholds.skip_below"})
"""Kept as a fraction, shown and typed as a percentage."""

MODELS = frozenset(job.value for job in ModelJob)
"""The rows that pick a model."""

LABELS = {item.name: item.label for item in ITEMS}


def shown_value(name: str, value: object) -> str:
    """``value`` as the row shows it: ``80%``, ``~/CVs``, ``deep``."""
    if name in PERCENTAGES and isinstance(value, (int, float)):
        return f"{round(value * 100, 6):g}%"
    if name == "out_dir":
        return shown(absolute_folder(str(value)))
    if isinstance(value, Mode):
        return value.value

    return str(value)


def default_text(name: str) -> str:
    """The shipped value, as the row would show it."""
    default = _field(name).get_default(call_default_factory=True)
    if name == "out_dir":
        default = home_dir() / "out"

    return shown_value(name, default)


def accepts(name: str) -> str:
    """What may be typed, from the field's own bounds: ``1 to 50``."""
    if name == "out_dir":
        return "a full path, or one that starts with ~/"
    if name == "default_mode":
        return "deep or quick"
    if name in MODELS:
        *lighter, strongest = VERSIONS
        return f"{', '.join(lighter)} or {strongest}"
    low, high = _bounds(name)
    if name in PERCENTAGES:
        return f"{shown_value(name, low)} to {shown_value(name, high)}"

    return f"{low:g} to {high:g}"


def next_model(value: object) -> str:
    """The word after ``value``, lightest first and round again. An exact name goes to the first."""
    words = list(VERSIONS)
    following = words.index(str(value)) + 1 if value in words else 0

    return words[following % len(words)]


def parse(name: str, text: str) -> object:
    """The value ``text`` means for ``name``.

    Raises:
        ValueError: with the one sentence to show beside the field.
    """
    if name == "out_dir":
        return _folder(text)
    if name == "default_mode":
        try:
            return Mode(text.strip().lower())
        except ValueError:
            raise ValueError("use deep or quick") from None
    if name in PERCENTAGES:
        return _percentage(name, text)

    return _whole(name, text)


def explained(problem: str) -> str:
    """A refusal from loading the settings, in the screen's words where they differ."""
    if COVERAGE_ORDER not in problem:
        return problem
    generate, skip = LABELS["thresholds.generate_at"], LABELS["thresholds.skip_below"]

    return f'"{generate}" must not be below "{skip}"'


def _folder(text: str) -> str:
    cleaned = text.strip()
    if "\\" in cleaned or cleaned[:1] in ("'", '"'):
        try:
            parts = shlex.split(cleaned)
        except ValueError:  # an unclosed quote: not shell quoting after all
            parts = []
        if len(parts) == 1:
            cleaned = parts[0]
    absolute_folder(cleaned)  # raises with the sentence the field shows

    return cleaned


def _whole(name: str, text: str) -> int:
    low, high = _bounds(name)
    cleaned = text.strip()
    if not re.fullmatch(r"-?\d+", cleaned) or not low <= int(cleaned) <= high:
        raise ValueError(f"use a whole number, {accepts(name)}")

    return int(cleaned)


def _percentage(name: str, text: str) -> float:
    cleaned = text.strip().removesuffix("%").strip()
    try:
        number = float(cleaned)
    except ValueError:
        number = float("nan")
    if 0 < number < 1:
        meant = f"{number * 100:g}"
        raise ValueError(f"a percentage: write {meant} for {meant}%")
    low, high = _bounds(name)
    fraction = round(number / 100, 8)
    if not low <= fraction <= high:  # also refuses nan, which compares false
        raise ValueError(f"use a percentage, {accepts(name)}")

    return fraction


def _bounds(name: str) -> tuple[float, float]:
    metadata = _field(name).metadata
    low = next(each.ge for each in metadata if hasattr(each, "ge"))
    high = next(each.le for each in metadata if hasattr(each, "le"))

    return low, high


def _field(name: str) -> FieldInfo:
    group, _, inner = name.partition(".")
    fields: dict[str, Any] = Thresholds.model_fields if inner else Settings.model_fields

    return fields[inner or group]  # type: ignore[no-any-return]  # pydantic types the mapping loosely
