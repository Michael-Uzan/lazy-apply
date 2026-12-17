"""The folder operations behind ``cv`` and ``revise``, on a temporary disk."""

import json
from pathlib import Path

import pytest

from lazyapply_core.applications import (
    POSTING_FILE,
    RECORD_FILE,
    claim_folder,
    export_cv,
    find_application,
    save_application,
    write_application,
)
from lazyapply_core.compose.store import StoredCv
from lazyapply_core.domain import Move
from lazyapply_core.service import ApplicationRecord, folder_name
from service_fixtures import Started


def record(role_id: str = "a", plan_key: str = "key-a") -> ApplicationRecord:
    return ApplicationRecord(
        title="Senior Engineer",
        company="Meridian Systems",
        verdict="generate",
        plan_key=plan_key,
        role_id=role_id,
        posting_file="strong-match.txt",
        created="2026-12-15",
    )


def save(folder: Path, rec: ApplicationRecord) -> Path:
    return write_application(
        folder, pdf=b"%PDF-1", pdf_name="Dana Levi.pdf", posting="the posting", record=rec
    )


def test_a_free_name_is_claimed_as_is(tmp_path: Path) -> None:
    """Catches a claim that suffixes from the start (``name-1``) or insists
    the folder already exist."""
    assert claim_folder(tmp_path / "out", "acme", "a") == tmp_path / "out" / "acme"


def test_the_same_posting_reclaims_its_folder_and_a_different_one_gets_a_suffix(
    tmp_path: Path,
) -> None:
    """Catches both wrong ends: a claim that overwrites a different posting
    which slugs to the same name, and one that suffixes a re-run of the same
    posting and so piles up ``-2``, ``-3`` copies of one application."""
    out = tmp_path / "out"
    save(claim_folder(out, "acme", "a"), record("a"))

    assert claim_folder(out, "acme", "a") == out / "acme"
    assert claim_folder(out, "acme", "b") == out / "acme-2"

    save(claim_folder(out, "acme", "b"), record("b"))

    assert claim_folder(out, "acme", "c") == out / "acme-3"
    assert claim_folder(out, "acme", "b") == out / "acme-2"


def test_a_folder_with_a_corrupt_record_counts_as_a_different_posting(tmp_path: Path) -> None:
    """Catches a claim that raises on unreadable ``role.json``, or one that
    treats it as a match and overwrites a folder it cannot identify."""
    out = tmp_path / "out"
    (out / "acme").mkdir(parents=True)
    (out / "acme" / "role.json").write_text("{not json")

    assert claim_folder(out, "acme", "a") == out / "acme-2"


def test_a_folder_with_no_record_counts_as_a_different_posting(tmp_path: Path) -> None:
    """Catches overwriting a folder the user made by hand."""
    out = tmp_path / "out"
    (out / "acme").mkdir(parents=True)

    assert claim_folder(out, "acme", "a") == out / "acme-2"


def test_write_creates_the_folder_and_all_three_files(tmp_path: Path) -> None:
    """Catches a write that needs the folder to exist, or that drops the
    posting or the record -- the two files that say what the CV was for."""
    folder = tmp_path / "out" / "acme"

    pdf = save(folder, record(plan_key="abc123"))

    assert pdf == folder / "Dana Levi.pdf"
    assert pdf.read_bytes() == b"%PDF-1"
    assert (folder / "posting.txt").read_text() == "the posting"
    assert json.loads((folder / "role.json").read_text())["plan_key"] == "abc123"


def test_find_returns_the_folder_whose_plan_key_matches(tmp_path: Path) -> None:
    """Catches a lookup that returns the first folder it meets, so a revision
    of one CV would rewrite another application's PDF."""
    out = tmp_path / "out"
    save(out / "one", record("a", "key-a"))
    save(out / "two", record("b", "key-b"))

    assert find_application(out, "key-b") == out / "two"
    assert find_application(out, "key-missing") is None


def test_find_skips_an_unreadable_record(tmp_path: Path) -> None:
    """Catches a scan that dies on the first malformed ``role.json``: one
    damaged folder must not stop every other CV being revised."""
    out = tmp_path / "out"
    (out / "aaa-broken").mkdir(parents=True)
    (out / "aaa-broken" / "role.json").write_text("{not json")
    save(out / "zzz-fine", record("b", "key-b"))

    assert find_application(out, "key-b") == out / "zzz-fine"


def test_find_in_a_missing_out_dir_is_none(tmp_path: Path) -> None:
    """Catches a scan that raises before the first CV has ever been made."""
    assert find_application(tmp_path / "never-made", "key") is None


@pytest.fixture
def started(seeded_cache: Path) -> Started:
    return Started(seeded_cache)


def _live(started: Started) -> StoredCv:
    stored = started.deps.cvs.get(started.key)
    assert stored is not None

    return stored


def test_export_writes_the_stored_pdf_into_the_postings_folder(
    tmp_path: Path, started: Started
) -> None:
    """Catches an export that needs a fit check in memory to build its
    record: a deep-mode export can happen in a later session, where only the
    stored CV and its manifest exist."""
    stored = _live(started)

    path = export_cv(stored, profile_name="Dana Levi", out_dir=tmp_path / "out")

    assert path.read_bytes() == stored.pdf
    assert path.parent.name == folder_name(stored.manifest.role, "posting")
    written = json.loads((path.parent / RECORD_FILE).read_text())
    assert written["plan_key"] == stored.manifest.plan_key
    assert (path.parent / POSTING_FILE).read_text() == stored.manifest.role.raw_text


def test_a_second_export_lands_in_the_same_folder(tmp_path: Path, started: Started) -> None:
    """Catches a new folder per export: re-exporting after a revision must
    replace the PDF in place, not leave ``-2`` copies of one application."""
    out = tmp_path / "out"
    first = export_cv(_live(started), profile_name="Dana Levi", out_dir=out)
    started.revise(started.bullet(Move.SHORTER))

    second = export_cv(_live(started), profile_name="Dana Levi", out_dir=out)

    assert second == first
    assert second.read_bytes() == _live(started).pdf
    assert len(list(out.iterdir())) == 1


def test_export_after_cv_uses_the_folder_cv_made(tmp_path: Path, started: Started) -> None:
    """Catches an export whose record differs from ``cv``'s in the field the
    folder is found by (``role_id``), which would suffix past the folder
    ``lazyapply cv`` already wrote."""
    out = tmp_path / "out"
    stored = _live(started)
    made = save_application(
        started.fit,
        pdf=stored.pdf,
        plan_key=started.key,
        posting_file="strong-match.txt",
        out_dir=out,
    )

    exported = export_cv(stored, profile_name="Dana Levi", out_dir=out)

    assert exported == made
    assert len(list(out.iterdir())) == 1


def test_export_records_the_postings_link_and_keeps_it(tmp_path: Path, started: Started) -> None:
    """Catches the link missing from ``role.json`` (the folder is where the
    owner looks back at what they applied to, outside the TUI), or lost by a
    later export that was not given it again."""
    out = tmp_path / "out"
    stored = _live(started)
    link = "https://www.linkedin.com/jobs/view/4012345678/"

    path = export_cv(stored, profile_name="Dana Levi", out_dir=out, url=link)
    export_cv(stored, profile_name="Dana Levi", out_dir=out)

    written = json.loads((path.parent / RECORD_FILE).read_text())
    assert written["url"] == link
