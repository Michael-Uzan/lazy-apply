"""The app starts, in its theme, and is reachable as a command."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from typer.testing import CliRunner

from lazyapply_core.cli import app as cli
from lazyapply_core.tui.app import LazyApplyApp
from lazyapply_core.tui.dashboard import DashboardScreen
from service_fixtures import EXAMPLE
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


def test_the_renderer_is_loaded_before_the_app_takes_the_terminal(tmp_path: Path) -> None:
    """Catches WeasyPrint left to load at the first render. On Apple Silicon
    that load relaunches the whole process, so the queue's first CV restarted
    the app mid-job and threw away the bullets it had just paid for.

    Run in a subprocess because this one loaded WeasyPrint long ago.
    """
    probe = tmp_path / "probe.py"
    probe.write_text(
        """
import sys
from lazyapply_core.cli import app
from lazyapply_core.tui.app import LazyApplyApp

LazyApplyApp.run = lambda self: print("loaded:", "weasyprint" in sys.modules)
app()
"""
    )
    options = ["--fake", "--in-memory", "--no-telemetry"]
    paths = ["--data-dir", str(EXAMPLE), "--cache-dir", str(tmp_path / "cache")]
    result = subprocess.run(
        [sys.executable, str(probe), "tui", *options, *paths],
        capture_output=True,
        text=True,
        check=True,
    )

    assert result.stdout.strip() == "loaded: True", result.stderr
