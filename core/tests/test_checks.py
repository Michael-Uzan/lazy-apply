"""What ``init`` reports about the machine: found or missing, in one line."""

from __future__ import annotations

import sys

import pytest

from lazyapply_core.checks import Check, claude_check, key_check, renderer_check
from lazyapply_core.compose.render import _dyld_bootstrap, weasy
from lazyapply_core.config import load_settings
from lazyapply_core.home import env_file, shown

WEASY = "lazyapply_core.compose.render.weasy"


def test_a_working_renderer_is_ok() -> None:
    """Catches a check that only looks for the package: pip installs it
    without the libraries it draws with."""
    assert renderer_check() == Check(True, "PDF renderer and Arial")


def test_missing_libraries_say_what_to_install(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Catches a traceback, and WeasyPrint's own banner landing in the middle
    of the first thing a newcomer sees."""

    def unloadable() -> None:
        print("WeasyPrint could not import some external libraries.")
        raise RuntimeError("WeasyPrint could not load its native libraries")

    monkeypatch.delitem(sys.modules, WEASY)
    monkeypatch.setattr(_dyld_bootstrap, "import_weasyprint", unloadable)

    check = renderer_check()

    assert not check.ok
    assert "brew install pango gdk-pixbuf libffi" in check.text
    assert "\n" not in check.text
    assert capsys.readouterr().out == ""


def test_a_missing_font_is_named(monkeypatch: pytest.MonkeyPatch) -> None:
    """Catches sending someone who lacks a font to install libraries they have."""

    def no_font() -> None:
        raise weasy.FontUnavailableError("font 'Arial' is not installed; and so on")

    monkeypatch.setattr(weasy, "assert_fonts_available", no_font)

    check = renderer_check()

    assert not check.ok
    assert "Arial" in check.text
    assert "brew" not in check.text


@pytest.mark.parametrize("found", ["/usr/local/bin/claude", None])
def test_claude_is_looked_for_and_never_run(
    found: str | None, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Catches a check that starts Claude Code, which would cost a call."""
    monkeypatch.setattr("lazyapply_core.checks.shutil.which", lambda name: found)

    assert claude_check().ok is (found is not None)


def test_a_missing_key_names_the_file(monkeypatch: pytest.MonkeyPatch) -> None:
    """Catches "key missing" with no word on where it goes."""
    monkeypatch.delenv("VOYAGE_API_KEY", raising=False)

    assert key_check(load_settings()) == Check(
        False, f"VOYAGE_API_KEY: add it to {shown(env_file())}"
    )
