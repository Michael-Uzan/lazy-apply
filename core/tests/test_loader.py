"""Loading a directory of evidence files."""

from pathlib import Path
from textwrap import dedent

import pytest

from lazyapply_core.config import REPO_ROOT
from lazyapply_core.ingest.loader import has_evidence, load_evidence_dir, load_evidence_if_any
from lazyapply_core.ingest.parser import ParseError

EXAMPLE_DIR = REPO_ROOT / "data/example/evidence"


def write(directory: Path, name: str, title: str, body: str = "Some prose.") -> None:
    directory.joinpath(name).write_text(
        dedent(f"""\
            ---
            company: Example Co
            ---

            ## {title}
            {body}
            """)
    )


class TestLoading:
    def test_loads_every_markdown_file(self, tmp_path: Path) -> None:
        write(tmp_path, "alpha.md", "First story")
        write(tmp_path, "beta.md", "Second story")
        assert len(load_evidence_dir(tmp_path)) == 2

    def test_is_ordered_deterministically(self, tmp_path: Path) -> None:
        """Ingest order must not depend on filesystem iteration order."""
        write(tmp_path, "zulu.md", "Z story")
        write(tmp_path, "alpha.md", "A story")
        ids = [ev.evidence_id for ev in load_evidence_dir(tmp_path)]
        assert ids == ["ev_alpha__a-story", "ev_zulu__z-story"]

    def test_ignores_non_markdown_files(self, tmp_path: Path) -> None:
        write(tmp_path, "alpha.md", "First story")
        tmp_path.joinpath("notes.txt").write_text("not evidence")
        tmp_path.joinpath("README").write_text("not evidence")
        assert len(load_evidence_dir(tmp_path)) == 1


class TestFailsLoudly:
    def test_rejects_missing_directory(self, tmp_path: Path) -> None:
        with pytest.raises(ParseError, match="does not exist"):
            load_evidence_dir(tmp_path / "nope")

    def test_rejects_empty_directory(self, tmp_path: Path) -> None:
        with pytest.raises(ParseError, match=r"no \.md files"):
            load_evidence_dir(tmp_path)

    def test_rejects_same_title_in_two_files_with_same_stem_slug(self, tmp_path: Path) -> None:
        """'my-co.md' and 'my_co.md' both slug to 'my-co', so their blocks
        would collide into one id. A citation must map to exactly one block."""
        write(tmp_path, "my-co.md", "Shared title")
        write(tmp_path, "my_co.md", "Shared title")
        with pytest.raises(ParseError, match="duplicate evidence id"):
            load_evidence_dir(tmp_path)

    def test_names_the_offending_file(self, tmp_path: Path) -> None:
        write(tmp_path, "good.md", "Fine story")
        tmp_path.joinpath("broken.md").write_text("## No front matter\nProse.\n")
        with pytest.raises(ParseError, match=r"broken\.md"):
            load_evidence_dir(tmp_path)


class TestAgainstCommittedSample:
    def test_example_evidence_loads(self) -> None:
        """The sample data is the quickstart; it must stay parseable."""
        evidence = load_evidence_dir(EXAMPLE_DIR)
        assert len(evidence) == 8

    def test_example_ids_are_readable(self) -> None:
        ids = {ev.evidence_id for ev in load_evidence_dir(EXAMPLE_DIR)}
        assert "ev_northwind__real-time-trading-dashboard" in ids
        assert "ev_orchid__internal-search-over-research-documents" in ids

    def test_source_file_is_relative_to_the_directory(self) -> None:
        sources = {ev.source_file for ev in load_evidence_dir(EXAMPLE_DIR)}
        assert sources == {"northwind.md", "orchid.md", "lazy-apply.md"}


def test_has_evidence_is_false_for_an_empty_or_missing_folder(tmp_path: Path) -> None:
    """Catches a check on the folder alone (``is_dir``), which calls an empty
    one ready, and then the first ``load_evidence_dir`` raises at start-up. Also
    catches counting a stray non-markdown file as evidence."""
    assert not has_evidence(tmp_path / "nope")
    empty = tmp_path / "evidence"
    empty.mkdir()
    assert not has_evidence(empty)
    (empty / "notes.txt").write_text("not evidence")
    assert not has_evidence(empty)
    (empty / "a.md").write_text("# x")
    assert has_evidence(empty)


def test_load_evidence_if_any_is_empty_for_a_new_folder_and_full_otherwise(
    tmp_path: Path,
) -> None:
    """Catches a helper that raises on an empty folder (the new user's start),
    or one that returns nothing when evidence is there."""
    assert load_evidence_if_any(tmp_path / "nope") == {}
    folder = tmp_path / "evidence"
    folder.mkdir()
    assert load_evidence_if_any(folder) == {}
    write(folder, "a.md", "Alpha")
    loaded = load_evidence_if_any(folder)
    assert set(loaded) == {ev.evidence_id for ev in load_evidence_dir(folder)}
