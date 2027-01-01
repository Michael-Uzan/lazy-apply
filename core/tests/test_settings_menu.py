"""What the settings screen says and how it reads what is typed. No widgets."""

from __future__ import annotations

from pathlib import Path

import pytest

from lazyapply_core.config import BadSettings, load_settings
from lazyapply_core.domain import (
    MatchStatus,
    Mode,
    Requirement,
    RequirementCategory,
    RequirementKind,
    RequirementMatch,
    Role,
)
from lazyapply_core.evaluate.verdict import fit_score
from lazyapply_core.models import LABELS, VERSIONS, ModelJob
from lazyapply_core.settings_file import OFFERED
from lazyapply_core.tui.settings_menu import (
    ITEMS,
    accepts,
    default_text,
    explained,
    next_model,
    parse,
    shown_value,
)


def refusal(name: str, text: str) -> str:
    with pytest.raises(ValueError) as caught:
        parse(name, text)

    return str(caught.value)


def test_every_offered_setting_has_a_row() -> None:
    """Catches a setting that the file accepts and the screen never shows."""
    assert tuple(item.name for item in ITEMS) == OFFERED
    assert all(item.label and item.help and item.common for item in ITEMS)


@pytest.mark.parametrize("text", ["75", "75%", " 75 % "])
def test_percentages(text: str) -> None:
    """Catches 75 stored as 75, which no posting could ever reach."""
    assert parse("thresholds.generate_at", text) == 0.75
    assert shown_value("thresholds.generate_at", 0.75) == "75%"


@pytest.mark.parametrize(("value", "text"), [(0.755, "75.5%"), (0.07, "7%"), (0.29, "29%")])
def test_a_percentage_is_shown_without_rounding_noise(value: float, text: str) -> None:
    """Catches ``int(value * 100)``, which shows 0.29 as 28%, and the plain
    product, which shows 0.07 as 7.000000000000001%."""
    assert shown_value("thresholds.generate_at", value) == text
    assert parse("thresholds.generate_at", text) == value


def test_a_fraction_is_refused_for_a_percentage() -> None:
    """Review Focus 1. Catches 0.8 saved as 0.8%: every posting would then get
    a CV. 0 and 1 are whole percentages and stay accepted."""
    assert "write 80 for 80%" in refusal("thresholds.generate_at", "0.8")
    assert parse("thresholds.generate_at", "0") == 0
    assert parse("thresholds.generate_at", "1") == 0.01


@pytest.mark.parametrize("text", ["8", "0", "-1", "x", "", "2.5"])
def test_a_number_out_of_range_says_the_range(text: str) -> None:
    """Catches a refusal that says only "invalid", and pydantic's wording."""
    assert "1 to 7" in refusal("max_positions", text)


@pytest.mark.parametrize("text", ["101", "-1", "nan", "inf", "x", "", "%"])
def test_a_percentage_out_of_range_says_the_range(text: str) -> None:
    """Catches ``float`` reading "nan", which passes a check written as "not
    below, and not above"."""
    assert "0% to 100%" in refusal("thresholds.skip_below", text)


def test_a_score_is_not_a_percentage() -> None:
    """Catches every threshold treated alike: the score is kept as 70."""
    assert parse("thresholds.min_score", "70") == 70
    assert shown_value("thresholds.min_score", 70) == "70"
    assert "0 to 100" in refusal("thresholds.min_score", "101")


@pytest.mark.parametrize(
    ("text", "folder"),
    [
        (r"/Users/dana/My\ CVs", "/Users/dana/My CVs"),
        ("'/Users/dana/My CVs'", "/Users/dana/My CVs"),
        ('"/Users/dana/My CVs"', "/Users/dana/My CVs"),
        (r"/Users/dana/My\ CVs ", "/Users/dana/My CVs"),
        ("/Users/dana/Dana's CVs", "/Users/dana/Dana's CVs"),
        ("/Users/dana/My CVs", "/Users/dana/My CVs"),
        ("~/CVs", "~/CVs"),
    ],
)
def test_a_dragged_path_is_cleaned(text: str, folder: str) -> None:
    """Review Focus 5. Catches a new folder with a backslash in its name, and
    cleaning that breaks a path with an apostrophe typed as it is."""
    assert parse("out_dir", text) == folder


@pytest.mark.parametrize("text", ["CVs", "", "./CVs"])
def test_a_relative_folder_is_refused_before_saving(text: str) -> None:
    """Catches leaving it to the file's own error, which tells the user to
    check a file that does not hold the value."""
    assert refusal("out_dir", text) == "must be a full path, or start with ~/"


def test_a_mode_is_read_by_its_word() -> None:
    """Catches a word that is no mode let through to the file."""
    assert parse("default_mode", "Quick") is Mode.QUICK
    assert shown_value("default_mode", Mode.QUICK) == "quick"
    assert "deep or quick" in refusal("default_mode", "slow")


def test_a_folder_is_shown_with_a_tilde() -> None:
    """Catches the full path, which is long and names the account."""
    assert shown_value("out_dir", Path.home() / "CVs") == "~/CVs"


def test_what_is_accepted_and_the_default_come_from_the_fields(_own_home: Path) -> None:
    """Catches a range or a default typed into the help text a second time."""
    assert accepts("max_years_back") == "1 to 50"
    assert accepts("min_projects") == "0 to 3"
    assert accepts("thresholds.generate_at") == "0% to 100%"
    assert default_text("max_years_back") == "15"
    assert default_text("thresholds.generate_at") == "80%"
    assert default_text("default_mode") == "deep"
    assert default_text("out_dir") == f"{_own_home}/out"


def test_the_models_are_stepped_through_lightest_first() -> None:
    """Catches a step that stops at the end, and one that looks an exact name
    up in the words and fails: it is in none of them."""
    assert [next_model(word) for word in ("haiku", "sonnet", "opus")] == ["sonnet", "opus", "haiku"]
    assert next_model("claude-opus-9") == "haiku"


@pytest.mark.parametrize("job", list(ModelJob))
def test_a_model_row_is_named_as_the_errors_name_it(job: ModelJob) -> None:
    """Catches a row renamed here alone: "choose another model for ..." would
    send the user to a row they cannot find. And the words typed twice."""
    (item,) = [item for item in ITEMS if item.name == job.value]

    assert item.label == LABELS[job]
    assert accepts(job.value) == "haiku, sonnet or opus"
    assert all(word in item.common for word in VERSIONS)
    assert default_text(job.value) in VERSIONS


def test_a_bad_pair_is_explained_with_the_labels() -> None:
    """Catches names from the code on the screen, where nothing is called
    ``generate_at``. Any other problem is passed on as it is."""
    with pytest.raises(BadSettings) as caught:
        load_settings(saved={"thresholds": {"generate_at": 0.5}})

    message = explained(str(caught.value))

    assert "Must-haves for a CV" in message
    assert "Must-haves for borderline" in message
    assert "generate_at" not in message
    assert explained("cannot write to ~/CVs") == "cannot write to ~/CVs"


def test_the_score_example_is_what_the_verdict_computes() -> None:
    """Catches help that promises a score the code does not give: the user
    would set the line by it."""
    help_text = next(item.help for item in ITEMS if item.name == "thresholds.min_score")
    musts = [(RequirementKind.MUST_HAVE, i < 4) for i in range(5)]
    nices = [(RequirementKind.NICE_TO_HAVE, i < 3) for i in range(10)]
    requirements = tuple(
        Requirement(id=f"r{i}", text="x", kind=kind, category=RequirementCategory.SKILL)
        for i, (kind, _) in enumerate(musts + nices)
    )
    matches = tuple(
        RequirementMatch(
            requirement_id=f"r{i}",
            status=MatchStatus.STRONG if met else MatchStatus.NONE,
            rationale="x",
        )
        for i, (_, met) in enumerate(musts + nices)
    )
    role = Role(role_id="r", title="t", company="c", raw_text="x", requirements=requirements)

    assert fit_score(matches, role) == 70
    assert "must-haves count 80, nice-to-haves 20" in help_text
    assert "80% of must-haves gives 64, so 70 needs 30% of the nice-to-haves" in help_text
