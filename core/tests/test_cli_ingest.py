"""`lazyapply ingest` and `lazyapply search`.

Run with --fake (no key) and no QDRANT_URL, so the whole command path is
covered offline.
"""

import shutil
from pathlib import Path

import pytest
import typer
from typer.testing import CliRunner

from lazyapply_core.cli import app
from lazyapply_core.config import REPO_ROOT
from lazyapply_core.embed.cache import CachedEmbedder
from lazyapply_core.embed.fake import FakeEmbedder
from lazyapply_core.store.memory import InMemoryStore

runner = CliRunner()
EXAMPLE = str(REPO_ROOT / "data/example")


def run(*args: str, cache: str) -> object:
    return runner.invoke(app, [*args, "--data-dir", EXAMPLE, "--cache-dir", cache, "--fake"])


class TestIngest:
    def test_succeeds(self, tmp_path) -> None:
        result = run("ingest", cache=str(tmp_path))
        assert result.exit_code == 0

    def test_reports_counts(self, tmp_path) -> None:
        result = run("ingest", cache=str(tmp_path))
        assert "8 blocks" in result.output
        assert "8 embedded" in result.output

    def test_second_run_embeds_nothing(self, tmp_path) -> None:
        run("ingest", cache=str(tmp_path))
        result = run("ingest", cache=str(tmp_path))
        assert "0 embedded" in result.output
        assert "8 cached" in result.output

    def test_ingest_without_a_server_says_search_is_in_memory(self, tmp_path: Path) -> None:
        """Catches ``stored 8 points``, which was true of a store that died
        with the process and sends a user looking for where it went."""
        result = run("ingest", cache=str(tmp_path))

        assert result.output == (
            "parsed    8 blocks\n"
            "embedded  8 embedded\n"
            "cached    0 cached\n"
            "search    in memory, nothing to upload\n"
        )

    def test_ingest_with_a_server_says_what_it_stored(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Catches printing the in-memory line whatever the settings say."""
        monkeypatch.setenv("QDRANT_URL", "http://localhost:6333")
        server = InMemoryStore(collection="evidence_v2", alias="evidence")
        embedder = CachedEmbedder(FakeEmbedder(dimensions=512), cache_dir=tmp_path)
        monkeypatch.setattr("lazyapply_core.cli.ingest.build_store", lambda *_, **__: server)
        monkeypatch.setattr("lazyapply_core.cli.ingest.build_embedder", lambda *_, **__: embedder)

        result = runner.invoke(app, ["ingest", "--data-dir", EXAMPLE, "--cache-dir", str(tmp_path)])

        assert result.output.endswith("stored    8 points in 'evidence'\n")
        assert server.count() == 8


class TestSearch:
    def test_evidence_edited_between_two_runs_is_found(self, tmp_path: Path) -> None:
        """Catches a store kept for the life of the process, and one kept on
        disk: either would go on searching the evidence as it was."""
        data = tmp_path / "data"
        shutil.copytree(EXAMPLE, data)
        options = ["-n", "50", "--fake", "--data-dir", str(data)]
        options += ["--cache-dir", str(tmp_path / "cache")]
        before = runner.invoke(app, ["search", "kubernetes", *options])
        assert before.exit_code == 0, before.output
        assert "ev_northwind__cluster-migration" not in before.output

        with (data / "evidence/northwind.md").open("a") as file:
            file.write("\n## Cluster migration\ntags: [kubernetes]\n\nMoved nine services.\n")
        after = runner.invoke(app, ["search", "kubernetes", *options])

        assert "ev_northwind__cluster-migration" in after.output

    def test_returns_scored_hits(self, tmp_path) -> None:
        """Catches a search that waits for an ``ingest`` nobody ran."""
        result = run("search", "trading dashboard", cache=str(tmp_path))
        assert result.exit_code == 0
        assert "ev_" in result.output

    def test_respects_limit(self, tmp_path) -> None:
        result = run("search", "anything", "--limit", "2", cache=str(tmp_path))
        assert result.output.count("ev_") == 2

    def test_reports_scores(self, tmp_path) -> None:
        result = run("search", "anything", "--limit", "1", cache=str(tmp_path))
        assert "." in result.output


def test_in_memory_is_no_longer_an_option() -> None:
    """Catches a command that still offers it: a flag that asks for the default
    reads as if the default were something else."""
    commands = [typer.main.get_command(app)]
    seen = 0
    while commands:
        command = commands.pop()
        commands.extend(getattr(command, "commands", {}).values())
        seen += 1
        assert not any("--in-memory" in param.opts for param in command.params), command.name
    assert seen > 10


class TestProviderFailureHandling:
    """A rate limit is a message, not a stack trace."""

    def test_embedding_errors_print_one_line(self, tmp_path, monkeypatch) -> None:
        from lazyapply_core.embed.base import EmbeddingError

        def explode(*args: object, **kwargs: object) -> None:
            raise EmbeddingError("voyage-3-lite: rate limit of 3 RPM exceeded")

        monkeypatch.setattr("lazyapply_core.cli.ingest.build_embedder", explode)
        result = runner.invoke(
            app, ["search", "anything", "--data-dir", EXAMPLE, "--cache-dir", str(tmp_path)]
        )
        assert result.exit_code != 0
        assert "rate limit" in result.output
        assert "Traceback" not in result.output
