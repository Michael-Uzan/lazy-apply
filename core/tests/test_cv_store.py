"""Finished CVs on disk, versioned, one directory per plan_key."""

from pathlib import Path
from typing import Any

import pytest

from lazyapply_core.compose.store import CvStore
from lazyapply_core.domain import CvContent
from test_domain_manifest import manifest

PDF = b"%PDF-1.7\nfake\n"
HTML = "<html><body>fake</body></html>"


@pytest.fixture
def content(content_fixtures: dict[str, Any]) -> CvContent:
    built: CvContent = content_fixtures["content"]
    return built


def _put(store: CvStore, content: CvContent, *, html: str = HTML) -> int:
    return store.put("key123", pdf=PDF, html=html, content=content, manifest=manifest())


class TestRoundTrip:
    def test_what_goes_in_comes_back_out(self, tmp_path: Path, content: CvContent) -> None:
        store = CvStore(tmp_path)

        assert _put(store, content) == 1
        stored = store.get("key123")

        assert stored is not None
        assert (stored.pdf, stored.html, stored.version) == (PDF, HTML, 1)
        assert stored.content == content
        assert stored.manifest.role_title == "Senior Full-Stack Engineer"

    def test_a_miss_is_none(self, tmp_path: Path) -> None:
        assert CvStore(tmp_path).get("nothing") is None

    def test_each_version_is_four_named_files(self, tmp_path: Path, content: CvContent) -> None:
        """Inspectable by hand -- open the PDF, diff the HTML, read the
        manifest and the content. Catches one opaque blob, which is what the
        design chose a filesystem over SQLite to avoid, and a store that
        forgets the content, which is the point of this layout."""
        _put(CvStore(tmp_path), content)

        folder = tmp_path / "key123"
        assert sorted(p.name for p in (folder / "v1").iterdir()) == [
            "content.json",
            "cv.html",
            "cv.pdf",
            "manifest.json",
        ]
        assert (folder / "current").read_text().strip() == "1"


class TestVersions:
    def test_a_second_put_is_a_new_version_and_becomes_current(
        self, tmp_path: Path, content: CvContent
    ) -> None:
        """Catches a put that overwrites in place, which would make undo
        impossible."""
        store = CvStore(tmp_path)
        _put(store, content)

        assert _put(store, content, html="<html>second</html>") == 2

        current, first = store.get("key123"), store.get("key123", 1)
        assert current is not None and first is not None
        assert (current.version, current.html) == (2, "<html>second</html>")
        assert (first.version, first.html) == (1, HTML)
        assert store.versions("key123") == (1, 2)

    def test_checkout_moves_current_back_and_costs_nothing(
        self, tmp_path: Path, content: CvContent
    ) -> None:
        """Catches an undo that deletes the newer version."""
        store = CvStore(tmp_path)
        _put(store, content)
        _put(store, content, html="<html>second</html>")

        undone = store.checkout("key123", 1)

        assert undone is not None and undone.version == 1
        current = store.get("key123")
        assert current is not None and current.version == 1
        assert store.versions("key123") == (1, 2)

    def test_checkout_of_a_missing_version_changes_nothing(
        self, tmp_path: Path, content: CvContent
    ) -> None:
        store = CvStore(tmp_path)
        _put(store, content)

        assert store.checkout("key123", 9) is None

        current = store.get("key123")
        assert current is not None and current.version == 1

    def test_an_interrupted_put_leaves_current_on_the_old_version(
        self, tmp_path: Path, content: CvContent
    ) -> None:
        """The crash point: v2 written without its manifest, pointer not yet
        moved. Catches a pointer moved before the files, which would make a
        half-written CV the live one."""
        store = CvStore(tmp_path)
        _put(store, content)
        _put(store, content, html="<html>second</html>")
        (tmp_path / "key123" / "v2" / "manifest.json").unlink()
        (tmp_path / "key123" / "current").write_text("1")

        stored = store.get("key123")

        assert stored is not None and stored.version == 1
        assert store.versions("key123") == (1,)

    def test_a_put_after_a_partial_version_does_not_reuse_its_number(
        self, tmp_path: Path, content: CvContent
    ) -> None:
        """Catches numbering by count of complete versions, which would
        collide with the debris of the interrupted write."""
        store = CvStore(tmp_path)
        _put(store, content)
        (tmp_path / "key123" / "v2").mkdir()
        (tmp_path / "key123" / "v2" / "cv.pdf").write_bytes(PDF)

        assert _put(store, content) == 3

    def test_current_pointing_at_a_missing_version_is_a_miss(
        self, tmp_path: Path, content: CvContent
    ) -> None:
        """Catches a store that raises on a stale pointer."""
        _put(CvStore(tmp_path), content)
        (tmp_path / "key123" / "current").write_text("7")

        assert CvStore(tmp_path).get("key123") is None

    def test_a_pointer_that_is_not_a_number_is_a_miss(
        self, tmp_path: Path, content: CvContent
    ) -> None:
        _put(CvStore(tmp_path), content)
        (tmp_path / "key123" / "current").write_text("latest")

        assert CvStore(tmp_path).get("key123") is None

    def test_an_old_flat_directory_is_a_miss(self, tmp_path: Path) -> None:
        """Written before versions existed. Catches an accidental fallback to
        the old layout, which would return a CV with no content."""
        folder = tmp_path / "key123"
        folder.mkdir()
        (folder / "cv.pdf").write_bytes(PDF)
        (folder / "cv.html").write_text(HTML)
        (folder / "manifest.json").write_text(manifest().model_dump_json())

        assert CvStore(tmp_path).get("key123") is None


class TestPartialWrites:
    @pytest.mark.parametrize("name", ["cv.pdf", "cv.html", "content.json", "manifest.json"])
    def test_a_version_missing_any_file_is_a_miss(
        self, tmp_path: Path, content: CvContent, name: str
    ) -> None:
        """An interrupted run. Reusing a PDF with no manifest is reusing a CV
        nothing can explain; one with no content is a CV nothing can revise.
        Catches a store that checks only for the PDF."""
        _put(CvStore(tmp_path), content)
        (tmp_path / "key123" / "v1" / name).unlink()

        assert CvStore(tmp_path).get("key123") is None

    def test_an_unreadable_manifest_is_a_miss_not_a_crash(
        self, tmp_path: Path, content: CvContent
    ) -> None:
        """Derived data: recomputing is always correct. Catches a bare
        model_validate_json, which makes one stale byte fatal."""
        _put(CvStore(tmp_path), content)
        (tmp_path / "key123" / "v1" / "manifest.json").write_text("{not json")

        assert CvStore(tmp_path).get("key123") is None

    @pytest.mark.parametrize("text", ["{not json", '{"summary": 3}'])
    def test_unreadable_content_is_a_miss_not_a_crash(
        self, tmp_path: Path, content: CvContent, text: str
    ) -> None:
        """Both broken JSON and valid JSON of the wrong shape -- what a later
        change to CvContent leaves behind. Catches a content read outside the
        except clause."""
        _put(CvStore(tmp_path), content)
        (tmp_path / "key123" / "v1" / "content.json").write_text(text)

        assert CvStore(tmp_path).get("key123") is None

    def test_bytes_that_are_not_utf8_are_a_miss_not_a_crash(
        self, tmp_path: Path, content: CvContent
    ) -> None:
        """A write cut off mid-character -- the corruption an interrupted run
        actually produces, as opposed to the tidy "{not json" a test reaches
        for first. Catches an except clause naming only ValidationError, which
        would let read_text's UnicodeDecodeError escape and make one stale
        byte fatal."""
        _put(CvStore(tmp_path), content)
        (tmp_path / "key123" / "v1" / "cv.html").write_bytes(b"<html>\xff\xfe")

        assert CvStore(tmp_path).get("key123") is None


class TestProvenanceIsRequired:
    def test_content_stored_without_provenance_is_a_miss(
        self, tmp_path: Path, content: CvContent
    ) -> None:
        """Catches a default that lets a CV stored before this slice load with
        empty ids, then fail later at revise time with a message about
        evidence instead of a plain recompute."""
        store = CvStore(tmp_path)
        _put(store, content)
        path = tmp_path / "key123" / "v1" / "content.json"
        stripped = path.read_text().replace('"evidence_ids"', '"unrelated"')
        path.write_text(stripped)

        assert store.get("key123") is None
