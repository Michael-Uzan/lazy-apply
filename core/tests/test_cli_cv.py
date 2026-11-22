"""`lazyapply cv --preview` -- a real PDF from profile.json, no model."""

import json
from pathlib import Path

from typer.testing import CliRunner

from lazyapply_core.cli import app
from lazyapply_core.config import REPO_ROOT

runner = CliRunner()
EXAMPLE = REPO_ROOT / "data/example"


def test_preview_writes_a_one_page_pdf(tmp_path: Path) -> None:
    out = tmp_path / "cv.pdf"
    result = runner.invoke(app, ["cv", "--preview", "--data-dir", str(EXAMPLE), "--out", str(out)])

    assert result.exit_code == 0, result.stdout
    assert out.read_bytes().startswith(b"%PDF-")
    assert "1 page" in result.stdout


def test_preview_runs_with_no_credentials_configured(tmp_path: Path, monkeypatch) -> None:
    """Trip-wire, not a live discriminator.

    ``--preview`` never builds an embedder, extractor or evaluator, so
    nothing on this path reads ``ANTHROPIC_API_KEY`` or ``VOYAGE_API_KEY``
    today -- this test cannot currently fail from a missing key. It exists so
    that stops being true loudly: the day the composer lands and something on
    this path wires in a real client, a missing key should fail this test,
    not slip through silently.
    """
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")
    monkeypatch.setenv("VOYAGE_API_KEY", "")
    out = tmp_path / "cv.pdf"
    result = runner.invoke(app, ["cv", "--preview", "--data-dir", str(EXAMPLE), "--out", str(out)])
    assert result.exit_code == 0, result.stdout


def test_preview_aborts_cleanly_on_a_missing_profile(tmp_path: Path) -> None:
    """A missing profile.json is a setup mistake, not a crash.

    An exit code of 1 alone doesn't prove this: a traceback also exits 1, and
    that's exactly what shipped the first time -- the suite was green because
    nothing checked for the traceback's absence.

    The ``isinstance`` check is the assertion that actually does the work
    here. Click's ``CliRunner`` catches an unhandled exception before it
    ever reaches Typer's own rich-traceback printer, so the fancy boxed
    "Traceback (most recent call last)" a real terminal shows (confirmed by
    running the broken version of this command directly) never appears in
    ``result.stdout``/``result.output`` either way -- that check alone
    would pass even on the unfixed code, and so would ``result.exit_code
    == 1`` alone. ``result.exception`` is the signal that doesn't lie:
    Click sets it to the raw ``ParseError`` when the exception escapes
    ``cv()`` uncaught, and to a plain ``SystemExit`` when ``cv()`` catches
    it and exits cleanly through ``abort()`` instead.
    """
    out = tmp_path / "cv.pdf"
    result = runner.invoke(app, ["cv", "--preview", "--data-dir", str(tmp_path), "--out", str(out)])

    assert result.exit_code == 1
    assert isinstance(result.exception, SystemExit), result.exc_info
    assert "Traceback" not in result.output
    assert str(tmp_path / "profile.json") in result.stdout


def test_preview_aborts_cleanly_on_a_malformed_profile(tmp_path: Path) -> None:
    (tmp_path / "profile.json").write_text(
        json.dumps({"name": "Dana Levi", "headline": "Engineer", "location": "Tel Aviv"})
    )
    out = tmp_path / "cv.pdf"
    result = runner.invoke(app, ["cv", "--preview", "--data-dir", str(tmp_path), "--out", str(out)])

    assert result.exit_code == 1
    assert isinstance(result.exception, SystemExit), result.exc_info
    assert "Traceback" not in result.output
    assert "email" in result.stdout
