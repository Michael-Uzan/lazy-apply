"""Finished CVs on disk, one directory per plan_key."""

from pathlib import Path

from lazyapply_core.compose.store import CvStore
from test_domain_manifest import manifest

PDF = b"%PDF-1.7\nfake\n"
HTML = "<html><body>fake</body></html>"


class TestRoundTrip:
    def test_what_goes_in_comes_back_out(self, tmp_path: Path) -> None:
        store = CvStore(tmp_path)
        store.put("key123", pdf=PDF, html=HTML, manifest=manifest())

        stored = store.get("key123")

        assert stored is not None
        assert (stored.pdf, stored.html) == (PDF, HTML)
        assert stored.manifest.role_title == "Senior Full-Stack Engineer"

    def test_a_miss_is_none(self, tmp_path: Path) -> None:
        assert CvStore(tmp_path).get("nothing") is None

    def test_the_three_files_are_named_for_what_they_are(self, tmp_path: Path) -> None:
        """Inspectable by hand -- open the PDF, diff the HTML, read the
        manifest. Catches one opaque blob, which is the thing the design
        chose a filesystem over SQLite to avoid."""
        CvStore(tmp_path).put("key123", pdf=PDF, html=HTML, manifest=manifest())

        names = sorted(p.name for p in (tmp_path / "key123").iterdir())
        assert names == ["cv.html", "cv.pdf", "manifest.json"]


class TestPartialWrites:
    def test_a_directory_missing_its_manifest_is_a_miss(self, tmp_path: Path) -> None:
        """An interrupted run. Reusing a PDF with no manifest is reusing a CV
        nothing can explain -- exactly what the manifest exists to prevent.
        Catches a store that checks only for the PDF."""
        (tmp_path / "key123").mkdir(parents=True)
        (tmp_path / "key123" / "cv.pdf").write_bytes(PDF)

        assert CvStore(tmp_path).get("key123") is None

    def test_a_directory_missing_its_pdf_is_a_miss(self, tmp_path: Path) -> None:
        (tmp_path / "key123").mkdir(parents=True)
        (tmp_path / "key123" / "manifest.json").write_text(manifest().model_dump_json())

        assert CvStore(tmp_path).get("key123") is None

    def test_an_unreadable_manifest_is_a_miss_not_a_crash(self, tmp_path: Path) -> None:
        """Derived data: recomputing is always correct. Catches a bare
        model_validate_json, which makes one stale byte fatal."""
        CvStore(tmp_path).put("key123", pdf=PDF, html=HTML, manifest=manifest())
        (tmp_path / "key123" / "manifest.json").write_text("{not json")

        assert CvStore(tmp_path).get("key123") is None

    def test_bytes_that_are_not_utf8_are_a_miss_not_a_crash(self, tmp_path: Path) -> None:
        """A write cut off mid-character -- the corruption an interrupted run
        actually produces, as opposed to the tidy "{not json" a test reaches
        for first. Catches an except clause naming only ValidationError, which
        would let read_text's UnicodeDecodeError escape and make one stale
        byte fatal."""
        CvStore(tmp_path).put("key123", pdf=PDF, html=HTML, manifest=manifest())
        (tmp_path / "key123" / "cv.html").write_bytes(b"<html>\xff\xfe")

        assert CvStore(tmp_path).get("key123") is None
