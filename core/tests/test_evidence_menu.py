"""The evidence list: what the folder holds, in the order the owner reads it."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from lazyapply_core.domain import Profile
from lazyapply_core.ingest.profile import load_profile
from lazyapply_core.ingest.words import Words, answers_hash
from lazyapply_core.stories.file import Story, stamped
from lazyapply_core.tui.profile.evidence_menu import NO_EVIDENCE, NO_POSITION, entries, mark_of
from service_fixtures import EXAMPLE


def _folder(tmp_path: Path) -> Path:
    folder = tmp_path / "evidence"
    shutil.copytree(EXAMPLE / "evidence", folder)

    return folder


def _profile() -> Profile:
    return load_profile(EXAMPLE / "profile.json")


def _renamed(tmp_path: Path, old: str, new: str) -> Profile:
    data = json.loads((EXAMPLE / "profile.json").read_text())
    for position in data["positions"]:
        if position["company"] == old:
            position["company"] = new
    path = tmp_path / "profile.json"
    path.write_text(json.dumps(data))

    return load_profile(path)


def test_the_example_lists_its_jobs_in_profile_order_then_its_projects(tmp_path: Path) -> None:
    """Catches a list ordered by file name (Lazy Apply first) or by date: the
    jobs must follow the hard-facts tab, and projects come last."""
    rows = entries(_folder(tmp_path), _profile())
    headings = list(dict.fromkeys(row.heading for row in rows))

    assert headings == ["Northwind Trading", "Orchid Labs", "Lazy Apply"]
    assert [row.group for row in rows if row.heading == "Lazy Apply"] == ["project", "project"]
    assert rows[0].title == "Real-time trading dashboard"
    assert all(row.mark and row.problem is None for row in rows)


def test_a_broken_file_is_one_entry_with_its_error(tmp_path: Path) -> None:
    """Catches a list that raises on one hand-broken file, so the owner cannot
    open the tab to fix it; and one that drops the file silently."""
    folder = _folder(tmp_path)
    (folder / "orchid.md").write_text("---\ncompany: Orchid Labs\n---\n\n## Empty\n")
    rows = [row for row in entries(folder, _profile()) if row.heading == "Orchid Labs"]

    assert len(rows) == 1
    assert rows[0].title is None and rows[0].path == folder / "orchid.md"
    assert rows[0].problem and "empty body" in rows[0].problem


def test_a_renamed_position_shows_both_warnings(tmp_path: Path) -> None:
    """Catches a list that warns about only one side of a rename: the stories
    left under the old company, or the position left with no file."""
    folder = _folder(tmp_path)
    rows = entries(folder, _renamed(tmp_path, "Northwind Trading", "Northwind Traders"))
    gap = next(row for row in rows if row.heading == "Northwind Traders")
    stray = [row for row in rows if row.heading == "Northwind Trading"]

    assert gap.title is None and gap.problem == NO_EVIDENCE
    assert gap.path == folder / "northwind-traders.md"
    assert stray and all(row.problem == NO_POSITION for row in stray)
    assert rows.index(gap) < rows.index(stray[0])


def test_a_job_file_whose_company_makes_no_slug_is_a_stray_job(tmp_path: Path) -> None:
    """Catches classifying by 'has no company slug' as a project, and a list that
    raises (the parser's slug error is a ValueError, not a ParseError): a job
    file with a company of punctuation only must be listed, as a job."""
    folder = _folder(tmp_path)
    (folder / "odd.md").write_text("---\ncompany: '!!!'\n---\n\n## Story\n\nSome prose here.\n")
    row = next(row for row in entries(folder, _profile()) if row.path.name == "odd.md")

    assert row.group == "job" and row.heading == "!!!" and row.title is None
    assert row.problem and "usable characters" in row.problem


def test_only_a_polish_that_still_holds_is_marked_as_one() -> None:
    """Catches a mark that looks only for the `polished` line: stale prose would go on
    wearing the sparkle."""
    fields = {"result": "done"}
    words = Words("t", fields, "", answers_hash(fields))
    polished = stamped(Story("T", (), "Prose.", words))
    stale = stamped(Story("T", (), "Prose.", Words("t", {"result": "more"}, "", words.polished)))

    assert mark_of(polished) == "\N{SPARKLES}"
    assert mark_of(stale) == mark_of(Story("T", (), "Prose.", None)) == "\N{LOWER RIGHT PENCIL}"
