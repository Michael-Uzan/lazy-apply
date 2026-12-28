"""Where a new story goes, and what a new file starts with: pure, no screen."""

from __future__ import annotations

import shutil
from pathlib import Path

from lazyapply_core.ingest.profile import load_profile
from lazyapply_core.tui.profile.facts_menu import FieldError
from lazyapply_core.tui.profile.story_targets import (
    new_project,
    position_choices,
    project_choices,
)
from service_fixtures import EXAMPLE


def _copy(tmp_path: Path) -> Path:
    data = tmp_path / "data"
    shutil.copytree(EXAMPLE, data)

    return data


def test_a_position_with_a_file_appends_and_one_without_starts_from_hard_facts(
    tmp_path: Path,
) -> None:
    """Catches a target that always makes a new file (the stories of a job split across two
    files and the second refused as a clash), and one that starts a file without the
    company, role and dates the CV prints."""
    data = _copy(tmp_path)
    (data / "evidence" / "orchid.md").unlink()
    profile = load_profile(data / "profile.json")

    northwind, orchid = position_choices(data / "evidence", profile)

    assert (northwind.target, northwind.front) == (data / "evidence" / "northwind.md", None)
    assert orchid.target == data / "evidence" / "orchid-labs.md"
    assert orchid.front == {
        "company": "Orchid Labs",
        "role": "Software Engineer",
        "start": "2018-09",
        "end": "2022-02",
    }


def test_a_file_is_found_by_its_company_not_its_name(tmp_path: Path) -> None:
    """Catches a lookup by file name: an owner who named the file `nw.md` would get a second
    file for the same job."""
    data = _copy(tmp_path)
    (data / "evidence" / "northwind.md").rename(data / "evidence" / "nw.md")
    profile = load_profile(data / "profile.json")

    northwind = position_choices(data / "evidence", profile)[0]

    assert (northwind.target.name, northwind.front) == ("nw.md", None)


def test_projects_are_listed_by_name(tmp_path: Path) -> None:
    """Catches a list of every file (jobs among the projects) or of file names."""
    data = _copy(tmp_path)

    choices = project_choices(data / "evidence")

    assert [(c.label, c.target.name, c.front) for c in choices] == [
        ("Lazy Apply", "lazy-apply.md", None)
    ]


def test_a_new_project_gets_its_front_matter_and_a_scheme_on_a_bare_address(
    tmp_path: Path,
) -> None:
    """Catches a link written bare (the parser rejects it, so the whole file stops loading),
    a year written as text, and empty optional keys left in the file."""
    data = _copy(tmp_path)

    done = new_project(data / "evidence", "Habit Tracker", "2024", "", "github.com/dana/habits")

    assert not isinstance(done, FieldError)
    assert done.target == data / "evidence" / "habit-tracker.md"
    assert done.front == {
        "kind": "project",
        "name": "Habit Tracker",
        "year": 2024,
        "links": {"Link": "https://github.com/dana/habits"},
    }


def test_a_project_needs_a_name_a_four_digit_year_and_a_free_file_name(tmp_path: Path) -> None:
    """Catches a name check that lets a job's file be overwritten, a year like `24` that the
    parser rejects later, and a project that reuses its own file being refused."""
    data = _copy(tmp_path)
    folder = data / "evidence"

    assert new_project(folder, " ", "", "", "") == FieldError("name", "Name: give it a name")
    assert new_project(folder, "Habits", "24", "", "") == FieldError(
        "year", "Year: four digits, like 2024"
    )
    assert new_project(folder, "Northwind", "", "", "") == FieldError(
        "name", "Name: a file named northwind.md already exists"
    )
    again = new_project(folder, "Lazy Apply", "", "", "")
    assert not isinstance(again, FieldError) and again.front is None


def test_a_job_file_with_a_stray_name_is_still_a_job(tmp_path: Path) -> None:
    """Catches a picker that calls any file with a ``name:`` a project, where ingest and the
    sync read ``kind:``: the job's stories would be offered under projects."""
    data = _copy(tmp_path)
    path = data / "evidence" / "northwind.md"
    path.write_text(path.read_text().replace("company:", "name: stray\ncompany:", 1))
    profile = load_profile(data / "profile.json")

    assert [c.label for c in project_choices(data / "evidence")] == ["Lazy Apply"]
    assert position_choices(data / "evidence", profile)[0].target == path
