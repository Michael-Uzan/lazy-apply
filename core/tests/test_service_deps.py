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
from lazyapply_core.models import ModelJob
from lazyapply_core.retrieve import ExtractionError
from lazyapply_core.service import USER_ERRORS, build_deps, with_models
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


@pytest.mark.parametrize("backend", ["claude-code", "api"])
def test_a_missing_key_stops_every_command(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, backend: str
) -> None:
    """Catches ``absent_ok`` on by default: a command would start, and fail halfway."""
    monkeypatch.setenv("MODEL_BACKEND", backend)
    monkeypatch.setenv("VOYAGE_API_KEY", "" if backend == "claude-code" else "pa-made-up")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")
    missing = "VOYAGE_API_KEY" if backend == "claude-code" else "ANTHROPIC_API_KEY"

    with pytest.raises(ValueError, match=f"^{missing} is not set; add it to "):
        build_deps(_settings(tmp_path), fake=False, run=Run.off(), search=False)


def test_absent_keys_are_refused_when_used(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Catches a client that is ``None``, whose first use is an ``AttributeError`` and a
    traceback, and one factory left out of the four that call Claude."""
    monkeypatch.setenv("MODEL_BACKEND", "api")
    monkeypatch.setenv("VOYAGE_API_KEY", "")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")

    deps = build_deps(_settings(tmp_path), fake=False, run=Run.off(), search=False, absent_ok=True)

    for embed in (deps.embedder.embed_documents, deps.embedder.embed_queries):
        with pytest.raises(EmbeddingError, match=r"^VOYAGE_API_KEY is not set; add it to "):
            embed(["a story"])
    with pytest.raises(EmbeddingError, match=r"^VOYAGE_API_KEY is not set; add it to "):
        deps.embedder.embed_query("a requirement")
    with pytest.raises(ExtractionError, match=r"ANTHROPIC_API_KEY is not set; add it to "):
        deps.extractor.extract("a posting")
    # The judge sits behind its cache.
    judge = deps.evaluator._inner  # type: ignore[attr-defined]  # a test looks under the cache
    for stage in (deps.extractor, judge, deps.composer, deps.polisher):
        with pytest.raises(ValueError, match=r"^ANTHROPIC_API_KEY is not set; add it to "):
            stage._client.messages.parse()


def test_every_stage_is_answered_by_the_one_client(tmp_path: Path) -> None:
    """Catches a builder left to make a client of its own, which a later change of model could
    not hand on, and ``with_models`` forgetting one of the four."""
    settings = _settings(tmp_path)
    settings = settings.model_copy(
        update={"voyage_api_key": "pa-made-up", "model_backend": "claude-code"}
    )

    deps = build_deps(settings, fake=False, run=Run.off(), search=False)
    new = settings.model_copy(update=dict.fromkeys(ModelJob, "claude-opus-9"))
    changed = with_models(deps, new)

    for each, model in ((deps, None), (changed, "claude-opus-9")):
        judge = each.evaluator._inner  # type: ignore[attr-defined]  # under the cache
        for stage in (each.extractor, judge, each.composer, each.polisher):
            assert stage._client is deps.client
            assert model is None or stage._model == model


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
