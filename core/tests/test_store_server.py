"""A Qdrant server that cannot be used, and runs that must never reach one."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
import pytest
from click.testing import Result
from qdrant_client.http.exceptions import ResponseHandlingException, UnexpectedResponse
from typer.testing import CliRunner

from lazyapply_core.cli import app
from lazyapply_core.config import REPO_ROOT, load_settings
from lazyapply_core.domain import Evidence
from lazyapply_core.embed.cache import CachedEmbedder
from lazyapply_core.embed.fake import FakeEmbedder
from lazyapply_core.ingest.loader import load_evidence_dir
from lazyapply_core.service import build_deps
from lazyapply_core.store.base import StoreError, VectorStore
from lazyapply_core.store.memory import InMemoryStore
from lazyapply_core.store.qdrant import QdrantStore
from lazyapply_core.telemetry import Run

EXAMPLE = REPO_ROOT / "data/example"
STRONG = str(EXAMPLE / "roles/strong-match.txt")
DOWN = ResponseHandlingException(ConnectionRefusedError("[Errno 61] Connection refused"))


class FailingClient:
    """Stands in for ``QdrantClient``: every request raises ``error``."""

    def __init__(self, error: Exception) -> None:
        self._error = error

    def __getattr__(self, name: str) -> Callable[..., Any]:
        def request(*args: object, **kwargs: object) -> None:
            raise self._error

        return request


def answered(status: int) -> UnexpectedResponse:
    return UnexpectedResponse(status, "reason", b"{}", httpx.Headers())


def failing_store(error: Exception) -> QdrantStore:
    client: Any = FailingClient(error)

    return QdrantStore(client=client, collection="t", alias="t")


def _evidence() -> Evidence:
    return load_evidence_dir(EXAMPLE / "evidence")[0]


REQUESTS: dict[str, Callable[[VectorStore], object]] = {
    "ensure_collection": lambda store: store.ensure_collection(dimensions=2),
    "upsert": lambda store: store.upsert((_evidence(),), ((1.0, 0.0),), profile_id="one"),
    "search": lambda store: store.search((1.0, 0.0), limit=1, profile_id="one"),
    "delete_profile": lambda store: store.delete_profile(profile_id="one"),
    "count": lambda store: store.count(),
    "drop": lambda store: store.drop(),
}


@pytest.mark.parametrize("name", REQUESTS)
def test_a_server_that_is_down_is_a_store_error(name: str) -> None:
    """Catches one method left unguarded: whichever a command reaches first
    would show the user a traceback through httpx."""
    with pytest.raises(StoreError, match="cannot reach the Qdrant server"):
        REQUESTS[name](failing_store(DOWN))


def test_a_server_with_no_evidence_says_to_run_ingest() -> None:
    """Catches calling a fresh server unreachable: it answers, and what it
    lacks is the collection ``ingest`` creates."""
    with pytest.raises(StoreError, match="run `lazyapply ingest`"):
        failing_store(answered(404)).search((1.0, 0.0), limit=1, profile_id="one")


def test_a_server_that_refuses_gives_its_status() -> None:
    """Catches telling someone with a wrong key to start a running server."""
    with pytest.raises(StoreError, match="HTTP 401"):
        failing_store(answered(401)).count()


def invoke(tmp_path: Path, *args: str) -> Result:
    return CliRunner().invoke(
        app, [*args, "--data-dir", str(EXAMPLE), "--cache-dir", str(tmp_path / "cache")]
    )


@pytest.mark.parametrize("args", [("ingest",), ("search", "react")], ids=["ingest", "search"])
def test_a_server_that_is_down_is_one_sentence(
    args: tuple[str, ...], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Catches the traceback, and the client's own version check, which warns
    about a server it cannot reach in two lines of its own."""
    options: dict[str, object] = {}

    def client(**kwargs: object) -> FailingClient:
        options.update(kwargs)
        return FailingClient(DOWN)

    def embedder(*_: object, **__: object) -> CachedEmbedder:
        return CachedEmbedder(FakeEmbedder(dimensions=512), cache_dir=tmp_path / "vectors")

    monkeypatch.setenv("QDRANT_URL", "http://localhost:6333")
    monkeypatch.setattr("qdrant_client.QdrantClient", client)
    monkeypatch.setattr("lazyapply_core.cli.ingest.build_embedder", embedder)

    result = invoke(tmp_path, *args)

    assert result.exit_code == 1
    assert isinstance(result.exception, SystemExit)
    assert result.output == (
        "error: cannot reach the Qdrant server at QDRANT_URL; "
        "start it, or remove QDRANT_URL to search in memory\n"
    )
    assert options["check_compatibility"] is False


@pytest.fixture
def no_server(monkeypatch: pytest.MonkeyPatch) -> None:
    """``QDRANT_URL`` is set, and connecting to it fails the test."""

    def client(**_: object) -> None:
        raise AssertionError("a fake run connected to the server")

    monkeypatch.setenv("QDRANT_URL", "http://localhost:6333")
    monkeypatch.setattr("qdrant_client.QdrantClient", client)


@pytest.mark.usefixtures("no_server")
@pytest.mark.parametrize(
    "args",
    [("ingest",), ("search", "react"), ("pack", STRONG), ("fit", STRONG)],
    ids=lambda args: args[0],
)
def test_a_fake_run_never_reaches_the_server(args: tuple[str, ...], tmp_path: Path) -> None:
    """Catches ``ingest --fake`` replacing the profile's real vectors with
    hashes, after which every real search returns noise and nothing says so."""
    result = invoke(tmp_path, *args, "--fake")

    assert result.exit_code == 0, result.output


@pytest.mark.usefixtures("no_server")
def test_a_fake_eval_never_reaches_the_server(seeded_cache: Path) -> None:
    """Catches the eval's own store, which is opened apart from ``build_deps``."""
    options = ["--data-dir", str(EXAMPLE), "--cache-dir", str(seeded_cache)]

    result = CliRunner().invoke(app, ["eval", "--retrieval-only", "--fake", *options])

    assert result.exit_code == 0, result.output


@pytest.mark.usefixtures("no_server")
def test_a_fake_ingest_says_search_is_in_memory(tmp_path: Path) -> None:
    """Catches a report that reads the URL alone and claims points were stored."""
    assert "in memory, nothing to upload" in invoke(tmp_path, "ingest", "--fake").output


@pytest.mark.usefixtures("no_server")
def test_fake_deps_search_in_memory(tmp_path: Path) -> None:
    """Catches an in-memory store handed over empty because a URL is set."""
    deps = build_deps(load_settings(EXAMPLE, tmp_path), fake=True, run=Run.off())

    assert isinstance(deps.store, InMemoryStore)
    assert deps.store.count(profile_id="dana-levi") == 8
