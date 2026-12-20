"""Finder's "Choose folder" window, with ``osascript`` replaced: nothing opens."""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

import pytest

from lazyapply_core.tui import folder_picker
from lazyapply_core.tui.folder_picker import available, choose_folder


class Osascript:
    def __init__(self, stdout: str = "", returncode: int = 0) -> None:
        self.command: list[str] = []
        self._answer = (returncode, stdout)

    def __call__(self, command: list[str], **options: Any) -> subprocess.CompletedProcess[str]:
        self.command = command
        returncode, stdout = self._answer

        return subprocess.CompletedProcess(command, returncode, stdout, "")


def test_the_chosen_folder_comes_back_as_a_path(tmp_path: Path) -> None:
    """Catches the trailing slash and newline ``osascript`` prints being saved."""
    osascript = Osascript("/Users/dana/My CVs/\n")

    assert choose_folder(tmp_path, run=osascript) == "/Users/dana/My CVs"


def test_cancel_chooses_nothing(tmp_path: Path) -> None:
    """Catches a cancelled window, which exits 1, read as an empty folder."""
    assert choose_folder(tmp_path, run=Osascript(returncode=1)) is None


def test_no_osascript_chooses_nothing(tmp_path: Path) -> None:
    """Catches a program that cannot be started closing the app."""

    def missing(command: list[str], **options: Any) -> None:
        raise OSError("no such file")

    assert choose_folder(tmp_path, run=missing) is None


def test_the_start_folder_is_an_argument_not_part_of_the_script(tmp_path: Path) -> None:
    """Catches a folder name pasted into AppleScript, where a quote in it is code."""
    start = tmp_path / 'a"b'
    start.mkdir()
    osascript = Osascript()

    choose_folder(start, run=osascript)

    assert osascript.command[-1] == str(start)
    assert not any('a"b' in part for part in osascript.command[:-1])


def test_a_start_folder_that_is_not_there_opens_its_parent(tmp_path: Path) -> None:
    """Catches the window failing to open before the first CV made the folder."""
    osascript = Osascript()

    choose_folder(tmp_path / "not" / "yet", run=osascript)

    assert osascript.command[-1] == str(tmp_path)


@pytest.mark.parametrize(
    ("platform", "found", "expected"),
    [("darwin", "/usr/bin/osascript", True), ("darwin", None, False), ("linux", "/x", False)],
)
def test_the_window_is_offered_on_a_mac_only(
    platform: str, found: str | None, expected: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Catches ``enter`` waiting on a window that cannot exist."""
    monkeypatch.setattr(folder_picker.sys, "platform", platform)
    monkeypatch.setattr(folder_picker.shutil, "which", lambda name: found)

    assert available() is expected
