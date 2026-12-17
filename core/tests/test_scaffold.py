"""The files ``init`` creates: each one once, whole, and never again."""

from __future__ import annotations

import json
import os
import re
import stat
from pathlib import Path
from typing import Any

import pytest

from lazyapply_core import scaffold
from lazyapply_core.domain import EvidenceKind, Profile
from lazyapply_core.home import HomeError, default_profile, profile_names, set_default_profile
from lazyapply_core.ingest.loader import load_evidence_dir
from lazyapply_core.ingest.parser import parse_evidence
from lazyapply_core.ingest.profile import load_profile
from lazyapply_core.scaffold import create_missing, own_profiles, sample_dir


def typed(name: str = "software") -> Profile:
    return Profile(
        profile_id=name,
        name="Dana Levi",
        headline="Senior Full-Stack Engineer",
        location="Tel Aviv",
        email="dana@example.com",
    )


def contents(folder: Path) -> dict[str, bytes]:
    return {
        str(path.relative_to(folder)): path.read_bytes()
        for path in folder.rglob("*")
        if path.is_file()
    }


def mode(path: Path) -> int:
    return stat.S_IMODE(path.stat().st_mode)


def test_a_first_run_creates_everything(_own_home: Path) -> None:
    """Catches a home left readable by others, a key file that is, and a first
    profile that is not the default although the sample now sits beside it."""
    created = create_missing(typed())

    assert created == (
        _own_home / "profiles/software/profile.json",
        _own_home / "profiles/dana-levi",
        _own_home / "EVIDENCE.md",
        _own_home / ".env",
    )
    assert all(path.exists() for path in created)
    evidence = _own_home / "profiles/software/evidence"
    assert evidence.is_dir()
    assert not list(evidence.iterdir())
    assert mode(_own_home) == 0o700
    assert mode(_own_home / ".env") == 0o600
    assert default_profile() == "software"


def test_the_new_profile_holds_only_what_was_typed(_own_home: Path) -> None:
    """Catches a placeholder position or an example link written as a fact: it
    would be printed on a real CV."""
    path = create_missing(typed())[0]

    assert set(json.loads(path.read_text())) == {
        "profile_id",
        "name",
        "headline",
        "location",
        "email",
    }
    assert load_profile(path) == typed()


def test_a_second_run_touches_nothing(_own_home: Path) -> None:
    """Catches any overwrite: a key, a corrected fact or an edited sample gone."""
    create_missing(typed())
    edited = (
        "profiles/software/profile.json",
        "profiles/dana-levi/evidence/orchid.md",
        "EVIDENCE.md",
        ".env",
    )
    for name in edited:
        with (_own_home / name).open("a") as file:
            file.write("\n")
    before = contents(_own_home)

    assert create_missing(typed()) == ()
    assert contents(_own_home) == before


def test_a_deleted_file_comes_back_alone(_own_home: Path) -> None:
    """Catches a check for the home as a whole, which would never repair one."""
    create_missing(typed())
    (_own_home / "EVIDENCE.md").unlink()

    assert create_missing(None) == (_own_home / "EVIDENCE.md",)


def test_a_cut_off_copy_is_not_taken_for_a_profile(
    _own_home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Catches building a folder in place: interrupted, it would exist, be
    skipped by the next run as complete, and hold half of the evidence."""

    def cut_off(*_: object) -> None:
        raise OSError("disk full")

    with monkeypatch.context() as patched:
        patched.setattr(scaffold.os, "replace", cut_off)
        with pytest.raises(HomeError, match="cannot create"):
            create_missing(typed())
    assert profile_names() == ()

    create_missing(typed())
    assert profile_names() == ("dana-levi", "software")
    assert not [path for path in (_own_home / "profiles").iterdir() if path.name[0] == "."]


def test_the_sample_has_no_cache_folder(_own_home: Path) -> None:
    """Catches copying the repository's eval fixtures into someone's home."""
    create_missing(None)
    folder = _own_home / "profiles/dana-levi"

    assert {path.name for path in folder.iterdir()} == {"profile.json", "evidence", "roles"}
    assert load_profile(folder / "profile.json").profile_id == "dana-levi"
    assert load_evidence_dir(folder / "evidence")


def test_an_installed_sample_is_read_beside_the_module(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Catches looking only in the clone, which an installed tool has not got."""
    (tmp_path / "example").mkdir()
    monkeypatch.setattr(scaffold, "_PACKAGE", tmp_path)

    assert sample_dir() == tmp_path / "example"


def test_the_guides_examples_are_valid_evidence() -> None:
    """Catches a guide that drifts from the parser: the first thing a newcomer
    copies would be refused."""
    fences = re.findall(r"```markdown\n(.*?)```", scaffold.guide_text(), re.DOTALL)
    blocks = [block for text in fences for block in parse_evidence(text, source_file="a.md")]

    assert {block.kind for block in blocks} == {EvidenceKind.EMPLOYMENT, EvidenceKind.PROJECT}


def test_the_guides_profile_example_is_valid() -> None:
    """Catches a positions example that ``profile.json`` would refuse."""
    (example,) = re.findall(r"```json\n(.*?)```", scaffold.guide_text(), re.DOTALL)

    facts = {**typed().model_dump(mode="json"), **json.loads(f"{{{example}}}")}

    assert Profile.model_validate(facts).positions


def test_the_first_own_profile_becomes_the_default_only_once(_own_home: Path) -> None:
    """Catches every new profile taking over: the next CV would go out as the
    wrong one."""
    create_missing(typed("software"))
    create_missing(typed("mechanical"))
    assert default_profile() == "software"

    set_default_profile("dana-levi")
    create_missing(None)
    assert default_profile() == "dana-levi"


def test_the_sample_is_not_an_own_profile(_own_home: Path) -> None:
    """Catches counting it: ``init`` would think the user had a profile and
    never ask for one."""
    create_missing(None)
    assert own_profiles() == ()

    create_missing(typed())
    assert own_profiles() == ("software",)


def test_an_env_file_that_points_nowhere_is_left_alone(_own_home: Path) -> None:
    """Catches an ``exists`` check: it says no for a broken link, and writing
    through the link would create a key file somewhere else."""
    _own_home.mkdir()
    (_own_home / ".env").symlink_to(_own_home / "gone")

    assert _own_home / ".env" not in create_missing(None)
    assert not (_own_home / "gone").exists()


@pytest.mark.parametrize("name", ["EVIDENCE.md", ".env"])
def test_a_cut_off_file_is_not_taken_for_a_whole_one(
    name: str, _own_home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Catches leaving the first part of a file behind when the disk fills up:
    the next run would see that it exists and never write the rest."""
    real = open

    def cut_off(file: int, *args: Any, **kwargs: Any) -> Any:
        handle = real(file, *args, **kwargs)
        path = _own_home / name
        if path.exists() and os.fstat(file).st_ino == path.stat().st_ino:
            handle.write("half")
            handle.close()
            raise OSError("disk full")
        return handle

    _own_home.mkdir()
    with monkeypatch.context() as patched:
        patched.setattr(scaffold, "open", cut_off, raising=False)
        with pytest.raises(HomeError, match="cannot create"):
            create_missing(None)
    assert not (_own_home / name).exists()

    assert _own_home / name in create_missing(None)
