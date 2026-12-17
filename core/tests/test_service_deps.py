"""The service layer's dependency bundle: one place reads --fake."""

from collections.abc import Sequence
from pathlib import Path

import pytest

from lazyapply_core.compose.base import CompositionError
from lazyapply_core.config import REPO_ROOT, load_settings
from lazyapply_core.embed.base import EmbeddingError, Vector
from lazyapply_core.embed.fake import FakeEmbedder
from lazyapply_core.evaluate import CitationError, EvaluationError
from lazyapply_core.ingest.parser import ParseError
from lazyapply_core.retrieve import ExtractionError
from lazyapply_core.service import USER_ERRORS, build_deps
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

    deps = build_deps(settings, fake=True, run=Run.off())

    assert deps.fake is True
    assert deps.composer.model_id


def test_a_second_start_embeds_nothing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Catches filling the store past the embedding cache: every command fills
    a new store, so each one would pay to embed the whole profile again."""
    settings = _settings(tmp_path)
    sent: list[int] = []
    real = FakeEmbedder.embed_documents

    def counting(self: FakeEmbedder, texts: Sequence[str]) -> tuple[Vector, ...]:
        sent.append(len(texts))
        return real(self, texts)

    monkeypatch.setattr(FakeEmbedder, "embed_documents", counting)

    build_deps(settings, fake=True, run=Run.off())
    assert sent == [8]

    deps = build_deps(settings, fake=True, run=Run.off())
    assert sent == [8]
    assert deps.store.count(profile_id="dana-levi") == 8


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
