"""The service layer's dependency bundle: one place reads --fake and --in-memory."""

from pathlib import Path

import pytest

from lazyapply_core.compose.base import CompositionError
from lazyapply_core.config import REPO_ROOT, load_settings
from lazyapply_core.embed.base import EmbeddingError
from lazyapply_core.evaluate import CitationError, EvaluationError
from lazyapply_core.ingest.parser import ParseError
from lazyapply_core.retrieve import ExtractionError
from lazyapply_core.service import USER_ERRORS, build_deps
from lazyapply_core.service import deps as deps_module
from lazyapply_core.store import build_store
from lazyapply_core.telemetry import Run

EXAMPLE = REPO_ROOT / "data/example"


def _settings(tmp_path: Path):
    return load_settings(EXAMPLE, tmp_path)


def test_build_deps_with_fakes_needs_no_credentials(tmp_path: Path, monkeypatch) -> None:
    """Catches a builder that reads an API key even when ``fake`` is set, which
    would make every offline test and every ``--fake`` run fail without one."""
    for name in ("ANTHROPIC_API_KEY", "VOYAGE_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    settings = _settings(tmp_path)

    deps = build_deps(settings, fake=True, in_memory=True, run=Run.off())

    assert deps.fake is True
    assert deps.composer.model_id


def test_in_memory_ingest_runs_once_per_process(tmp_path: Path, monkeypatch) -> None:
    """Catches an ingest that runs on every ``build_deps`` and so re-embeds the
    profile on each command, instead of only when the store is empty."""
    settings = _settings(tmp_path)
    build_store(settings, in_memory=True).delete_profile(profile_id="dana-levi")
    calls: list[int] = []
    real = deps_module.run_ingest

    def counting(*args, **kwargs):
        calls.append(1)
        return real(*args, **kwargs)

    monkeypatch.setattr(deps_module, "run_ingest", counting)

    build_deps(settings, fake=True, in_memory=True, run=Run.off())
    build_deps(settings, fake=True, in_memory=True, run=Run.off())

    assert len(calls) == 1


@pytest.mark.parametrize(
    "error",
    [
        ParseError,
        ExtractionError,
        EmbeddingError,
        EvaluationError,
        CitationError,
        CompositionError,
        ValueError,
    ],
)
def test_user_errors_cover_every_exception_the_cli_catches_today(error: type[Exception]) -> None:
    """Catches a tuple that drops one class, which would turn a mistake the user
    can fix into a traceback."""
    assert error in USER_ERRORS
