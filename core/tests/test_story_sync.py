"""Keeping evidence files in step with positions: planning, and writing as one group."""

from __future__ import annotations

import os
import shutil
from pathlib import Path
from typing import Any

import pytest

from lazyapply_core.config import REPO_ROOT
from lazyapply_core.domain import Profile
from lazyapply_core.ingest.loader import load_evidence_dir
from lazyapply_core.ingest.profile import load_profile, unmatched_positions
from lazyapply_core.stories.file import read_story_file
from lazyapply_core.stories.sync import (
    SyncRefusedError,
    apply_together,
    plan_sync,
    position_moves,
)

DATA = REPO_ROOT / "data/example"


@pytest.fixture
def home(tmp_path: Path) -> Path:
    shutil.copytree(DATA, tmp_path / "data")

    return tmp_path / "data"


def _changed(profile: Profile, index: int, **update: Any) -> Profile:
    positions = list(profile.positions)
    positions[index] = positions[index].model_copy(update=update)

    return profile.model_copy(update={"positions": tuple(positions)})


def _same_origins(profile: Profile) -> list[int | None]:
    return list(range(len(profile.positions)))


def test_a_new_title_changes_only_the_role_line(home: Path) -> None:
    """Catches a rewrite that re-serialises the front matter: comments, key order and
    the stories below it would move although only the title was retyped."""
    old = load_profile(home / "profile.json")
    new = _changed(old, 0, title="Staff Engineer")
    path = home / "evidence/northwind.md"
    before = path.read_text()

    plan = plan_sync(home / "evidence", old, new, _same_origins(old))

    assert [each for each, _ in plan.rewrites] == [path]
    assert plan.rewrites[0][1] == before.replace(
        "role: Senior Full-Stack Engineer", "role: Staff Engineer"
    )


def test_a_renamed_company_is_rewritten_and_keeps_its_stories(home: Path) -> None:
    """Catches a rename that rewrites the profile only (the file is orphaned) or one that
    also renames the file, whose stem is half of every evidence id."""
    old = load_profile(home / "profile.json")
    new = _changed(old, 0, company="Northwind Group")
    plan = plan_sync(home / "evidence", old, new, _same_origins(old))

    apply_together([(path, text) for path, text in plan.rewrites])

    assert (home / "evidence/northwind.md").exists()
    evidence = load_evidence_dir(home / "evidence")
    assert "company: Northwind Group" in (home / "evidence/northwind.md").read_text()
    assert unmatched_positions(new, evidence) == ()


def test_a_value_that_needs_quotes_round_trips(home: Path) -> None:
    """Catches a writer that pastes the value in raw: ``Acme: Labs`` would open a nested
    mapping and the file would no longer parse."""
    old = load_profile(home / "profile.json")
    new = _changed(old, 1, company="Acme: Labs")
    plan = plan_sync(home / "evidence", old, new, _same_origins(old))

    apply_together(list(plan.rewrites))

    assert read_story_file(home / "evidence/orchid.md").front["company"] == "Acme: Labs"


def test_an_unchanged_position_plans_nothing(home: Path) -> None:
    """Catches a plan that rewrites every file on every save, which would touch the
    owner's files (and their fingerprints) for nothing."""
    old = load_profile(home / "profile.json")
    plan = plan_sync(home / "evidence", old, old, _same_origins(old))

    assert plan.rewrites == ()
    assert plan.orphaned == ()


def test_a_missing_key_is_appended_inside_the_front_matter(home: Path) -> None:
    """Catches a rewrite that only edits lines that exist: a file without ``end:`` would
    keep a stale value forever, or get the line outside the closing ``---``."""
    path = home / "evidence/orchid.md"
    path.write_text(path.read_text().replace("end: 2022-02\n", ""))
    old = load_profile(home / "profile.json")
    new = _changed(old, 1, end="2022-05")

    plan = plan_sync(home / "evidence", old, new, _same_origins(old))
    apply_together(list(plan.rewrites))

    assert read_story_file(path).front["end"] == "2022-05"
    assert read_story_file(path).stories


def test_a_deleted_position_orphans_its_files_and_a_rename_does_not(home: Path) -> None:
    """Catches telling a deleted position from a renamed one by company name: a rename
    would offer to delete the very stories it moves."""
    old = load_profile(home / "profile.json")
    renamed = _changed(old, 0, company="Northwind Group")
    deleted = old.model_copy(update={"positions": old.positions[1:]})

    assert plan_sync(home / "evidence", old, renamed, _same_origins(old)).orphaned == ()
    plan = plan_sync(home / "evidence", old, deleted, [1])
    assert plan.orphaned == (home / "evidence/northwind.md",)


def test_two_positions_with_one_company_leave_its_files_alone(home: Path) -> None:
    """Catches a join that picks the first of two positions sharing a company slug and
    rewrites the file to say the wrong job."""
    old = load_profile(home / "profile.json")
    twin = old.positions[0].model_copy(update={"title": "Intern", "start": "2020-01"})
    both = old.model_copy(update={"positions": (twin, *old.positions)})
    new = _changed(both, 1, title="Staff Engineer")

    plan = plan_sync(home / "evidence", both, new, _same_origins(both))

    assert plan.rewrites == ()
    assert plan.orphaned == ()


def test_a_file_that_does_not_parse_is_skipped(home: Path) -> None:
    """Catches a plan that raises on a hand-broken neighbour: one bad file would block
    every save of the hard facts."""
    (home / "evidence/broken.md").write_text("no front matter here\n")
    old = load_profile(home / "profile.json")
    new = _changed(old, 0, title="Staff Engineer")

    plan = plan_sync(home / "evidence", old, new, _same_origins(old))

    assert [path.name for path, _ in plan.rewrites] == ["northwind.md"]


def test_a_rewrite_that_cannot_read_back_is_refused(home: Path) -> None:
    """Catches a writer that never re-parses its own output: a start the parser rejects
    would be written into the file and found only at the next ingest."""
    old = load_profile(home / "profile.json")
    new = _changed(old, 0, start="march")

    with pytest.raises(SyncRefusedError, match=r"northwind\.md"):
        plan_sync(home / "evidence", old, new, _same_origins(old))


def test_the_plan_carries_the_fingerprint_each_file_was_read_at(home: Path) -> None:
    """Catches a plan with no fingerprints: the screen could not tell, at save time, that
    an editor changed a file since it was planned."""
    old = load_profile(home / "profile.json")
    new = _changed(old, 0, title="Staff Engineer")
    path = home / "evidence/northwind.md"

    plan = plan_sync(home / "evidence", old, new, _same_origins(old))

    assert dict(plan.expected)[path] == read_story_file(path).fingerprint


def test_a_failure_halfway_puts_every_file_back(
    home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Catches a group that replaces in turn and stops at the error: profile.json would
    say the new title while a file still says the old one."""
    first, second = home / "evidence/northwind.md", home / "evidence/orchid.md"
    before = {path: path.read_bytes() for path in (first, second)}
    real_replace = os.replace
    calls: list[int] = []

    def flaky(source: Any, target: Any) -> None:
        calls.append(1)
        if len(calls) == 2:
            raise OSError("disk went away")
        real_replace(source, target)

    monkeypatch.setattr(os, "replace", flaky)

    with pytest.raises(OSError, match="disk went away"):
        apply_together([(first, "changed one\n"), (second, "changed two\n")])

    assert {path: path.read_bytes() for path in before} == before
    assert not list((home / "evidence").glob("*.sync"))


def test_a_failed_replace_leaves_the_file_to_be_deleted_in_place(
    home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Catches a group that deletes first: a later failed replace would leave the story
    file gone, and the owner's only copy with it."""
    gone, kept = home / "evidence/northwind.md", home / "evidence/orchid.md"
    before = gone.read_bytes()
    monkeypatch.setattr(os, "replace", lambda *_: (_ for _ in ()).throw(OSError("no")))

    with pytest.raises(OSError):
        apply_together([(gone, None), (kept, "x\n")])

    assert gone.read_bytes() == before


def test_a_replaced_file_keeps_its_mode(home: Path) -> None:
    """Catches a replace that leaves the new file with the default umask: a private
    evidence file would become readable by others."""
    path = home / "evidence/northwind.md"
    path.chmod(0o600)

    apply_together([(path, "new text\n")])

    assert path.stat().st_mode & 0o777 == 0o600


def test_deleting_one_of_two_twin_positions_orphans_nothing(home: Path) -> None:
    """Catches a delete that reads the shared company slug as the deleted position's own:
    the surviving twin would lose the file it still owns."""
    old = load_profile(home / "profile.json")
    twin = old.positions[0].model_copy(update={"title": "Intern", "start": "2020-01"})
    both = old.model_copy(update={"positions": (twin, *old.positions)})
    new = both.model_copy(update={"positions": both.positions[1:]})

    plan = plan_sync(home / "evidence", both, new, [1, 2])

    assert plan.orphaned == ()
    assert plan.rewrites == ()


def test_a_file_that_cannot_be_put_back_is_named_in_the_error(
    home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Catches a rollback that swallows its own failure: the owner would be told the save
    failed cleanly while a file still holds the half-written group."""
    first, second = home / "evidence/northwind.md", home / "evidence/orchid.md"
    real_replace = os.replace
    calls: list[int] = []

    def breaking(source: Any, target: Any) -> None:
        calls.append(1)
        if len(calls) >= 2:
            raise OSError("disk went away")
        real_replace(source, target)

    monkeypatch.setattr(os, "replace", breaking)

    with pytest.raises(OSError) as caught:
        apply_together([(first, "one\n"), (second, "two\n")])

    assert "northwind.md" in " ".join(caught.value.__notes__)


@pytest.mark.parametrize(
    "update",
    [
        {"company": "Northwind Group"},
        {"title": "Staff Engineer"},
        {"start": "2021-01"},
        {"end": "2025-01"},
    ],
)
def test_a_changed_position_moves(home: Path, update: dict[str, str]) -> None:
    """Catches a check of the company alone: a new story is filed with the title and dates
    its position had when it was started, whichever of them changes."""
    old = load_profile(home / "profile.json")
    new = _changed(old, 0, **update)

    assert position_moves("Northwind Trading", old, new, _same_origins(old))
    assert not position_moves("Orchid Labs", old, new, _same_origins(old))


def test_a_deleted_position_moves_and_a_reordered_one_does_not(home: Path) -> None:
    """Catches positions compared by place: dragging one above the other would refuse a save
    that changes nothing about either job."""
    old = load_profile(home / "profile.json")
    first, second = old.positions
    swapped = old.model_copy(update={"positions": (second, first)})
    without = old.model_copy(update={"positions": (second,)})

    assert not position_moves("Northwind Trading", old, swapped, [1, 0])
    assert position_moves("Northwind Trading", old, without, [1])
    assert not position_moves("Orchid Labs", old, without, [1])
