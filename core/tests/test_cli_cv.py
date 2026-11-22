"""`lazyapply cv --preview` -- a real PDF from profile.json, no model."""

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


def test_preview_needs_no_api_key(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")
    monkeypatch.setenv("VOYAGE_API_KEY", "")
    out = tmp_path / "cv.pdf"
    result = runner.invoke(app, ["cv", "--preview", "--data-dir", str(EXAMPLE), "--out", str(out)])
    assert result.exit_code == 0, result.stdout
