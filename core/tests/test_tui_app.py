"""The app starts, in its theme, and is reachable as a command."""

from __future__ import annotations

from pathlib import Path

from typer.testing import CliRunner

from lazyapply_core.cli import app as cli
from lazyapply_core.tui.app import LazyApplyApp
from lazyapply_core.tui.dashboard import DashboardScreen
from tui_fixtures import RecordingOpener, drive, make_session


def test_the_app_starts_on_the_dashboard_in_aurora(seeded_cache: Path) -> None:
    """Catches the theme registered but never selected (Textual falls back to
    its default and every ``$c-`` variable is undefined), or a first screen
    other than the dashboard."""
    app = LazyApplyApp(make_session(seeded_cache, opener=RecordingOpener()))

    async def scenario() -> None:
        async with app.run_test():
            assert app.theme == "aurora"
            assert isinstance(app.screen, DashboardScreen)

    drive(scenario)


def test_tui_is_a_command() -> None:
    """Catches the command written but never registered on the typer app."""
    result = CliRunner().invoke(cli, ["tui", "--help"])

    assert result.exit_code == 0
    assert "--fake" in result.output
