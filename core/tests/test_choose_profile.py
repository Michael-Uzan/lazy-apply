"""Which profile a command works on: the one named, the default, or the only one."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from home_fixtures import add_profile
from lazyapply_core.home import (
    HomeError,
    choose_profile,
    default_profile,
    profile_names,
    set_default_profile,
)


def refusal(name: str | None) -> str:
    """The message ``choose_profile`` stops with."""
    with pytest.raises(HomeError) as caught:
        choose_profile(name)

    return str(caught.value)


def test_a_named_profile_beats_the_default(_own_home: Path) -> None:
    """Catches reading ``default-profile`` first, which would make
    ``--profile`` do nothing once a default is set."""
    add_profile(_own_home, "software")
    mechanical = add_profile(_own_home, "mechanical")
    set_default_profile("software")

    assert choose_profile("mechanical") == mechanical


def test_the_default_beats_nothing_named(_own_home: Path) -> None:
    """Catches taking the first folder by name: ``mechanical`` sorts first."""
    software = add_profile(_own_home, "software")
    add_profile(_own_home, "mechanical")
    set_default_profile("software")

    assert choose_profile(None) == software


@pytest.mark.parametrize("content", [None, "", " \n"])
def test_the_only_profile_needs_no_default(content: str | None, _own_home: Path) -> None:
    """Catches demanding a default when there is nothing to choose between,
    and reading a blank file as a profile with an empty name."""
    software = add_profile(_own_home, "software")
    if content is not None:
        (_own_home / "default-profile").write_text(content)

    assert choose_profile(None) == software


def test_several_profiles_and_no_default_stops_with_the_names(_own_home: Path) -> None:
    """Catches picking one silently: a CV would go out from the wrong one."""
    add_profile(_own_home, "software")
    add_profile(_own_home, "mechanical")

    assert refusal(None) == (
        "several profiles and no default: mechanical, software. "
        "Pass --profile, or run `lazyapply profile use <name>`"
    )


def test_a_stale_default_stops_with_the_names(_own_home: Path) -> None:
    """Catches falling back to whatever is left when the default was renamed
    or deleted, including when only one profile is left to fall back to."""
    add_profile(_own_home, "software")
    (_own_home / "default-profile").write_text("gone\n")

    expected = "default-profile names 'gone', which does not exist; there are: "
    assert refusal(None) == f"{expected}software"

    add_profile(_own_home, "mechanical")
    assert refusal(None) == f"{expected}mechanical, software"


@pytest.mark.parametrize("name", ["nope", "../profiles/software", ".", ""])
def test_an_unknown_name_stops_with_the_names(name: str, _own_home: Path) -> None:
    """Catches joining the name into a path and checking that it exists: every
    one of these but the first is a real folder by that test."""
    add_profile(_own_home, "software")

    assert refusal(name) == f"no profile named {name!r}; there are: software"


@pytest.mark.parametrize("name", [None, "software"])
def test_no_home_says_to_run_init(name: str | None, _own_home: Path) -> None:
    """Catches a message about an unknown profile when nothing is set up yet,
    and taking a home that a ``--data-dir`` run created for a finished one."""
    expected = f"no home folder at {_own_home}; run `lazyapply init` first"
    assert refusal(name) == expected

    (_own_home / ".cache").mkdir(parents=True)
    assert refusal(name) == expected


def test_an_empty_profiles_folder_says_so(_own_home: Path) -> None:
    """Catches ``there are: `` followed by nothing."""
    profiles = _own_home / "profiles"
    profiles.mkdir(parents=True)

    assert refusal(None) == f"no profiles in {profiles}; run `lazyapply init` first"


def test_hidden_folders_and_files_are_not_profiles(_own_home: Path) -> None:
    """Catches listing everything in the folder: Finder leaves a file there,
    and a copy that was cut off leaves a hidden folder."""
    add_profile(_own_home, "software")
    (_own_home / "profiles/.dana-levi.tmp").mkdir()
    (_own_home / "profiles/.DS_Store").write_text("")

    assert profile_names() == ("software",)


def test_an_unknown_name_cannot_become_the_default(_own_home: Path) -> None:
    """Catches writing the file before checking: every later command would
    then stop on a stale default."""
    add_profile(_own_home, "software")
    set_default_profile("software")

    with pytest.raises(HomeError, match=re.escape("no profile named 'nope'")):
        set_default_profile("nope")
    assert default_profile() == "software"
