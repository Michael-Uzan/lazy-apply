"""The disk half of the per-application folder: claim one, fill it, find it again.

``service/application.py`` decides what a folder is called. Deciding whether
that name is free means looking at ``out/``, and ``service/`` reads no paths,
so the looking lives here. It sat in ``cli/`` until the TUI's queue needed it
too: ``jobs/`` exports, and nothing outside ``cli/`` may import from it.

``export_cv`` builds its record from a stored CV alone. A deep-mode job is
exported after review, often in a later session, when no fit check is in
memory; the manifest carries the role, so nothing else is needed. Its
``posting_file`` is ``posting.txt`` because there was never a file, only a
paste.

A folder is identified by the ``role_id`` in its ``role.json``, not by its
name. Two postings can slug to the same name (the same company hiring the same
title twice), and a name-only check would have the second quietly overwrite
the first. The other way round matters as much: re-running the same posting
must land on the same folder, or ``out/`` fills with ``-2`` and ``-3`` copies
of one application. A folder whose record is missing or unreadable is treated
as someone else's -- suffixed past, never overwritten.

Each profile has its own folder under ``out/``. The posting names the folder
and the person names the PDF, so two profiles of one person exporting the same
posting wrote one path, and the second replaced the first. ``output_dir`` is
the only answer to where that folder is: ``cv`` and the TUI write there and
``revise`` looks there, and a second opinion would lose CVs between them.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

from pydantic import ValidationError

from lazyapply_core.compose.store import CvStore, StoredCv
from lazyapply_core.config import Settings
from lazyapply_core.domain import Verdict
from lazyapply_core.home import prepare_private, require_writable
from lazyapply_core.service import ApplicationRecord, FitCheck, folder_name, pdf_file_name

RECORD_FILE = "role.json"
POSTING_FILE = "posting.txt"


def profile_folder(settings: Settings, profile_id: str) -> Path:
    """One profile's folder under the output folder. The disk is not looked at.

    For the TUI, which must open and take settings while that folder's drive is
    away; whatever writes there checks it first.
    """
    return settings.out_dir / profile_id


def output_dir(settings: Settings, profile_id: str, explicit: Path | None = None) -> Path:
    """Where one profile's application folders go. Does not create it.

    ``explicit`` is used exactly as given.

    Raises:
        HomeError: the folder cannot be written to or created, for example
            because its drive is not plugged in. Ask before composing, so
            nothing is paid for first.
    """
    if explicit is not None:
        return explicit

    folder = profile_folder(settings, profile_id)
    prepare_private(folder)
    require_writable(folder)

    return folder


def _read_record(folder: Path) -> ApplicationRecord | None:
    try:
        return ApplicationRecord.model_validate_json((folder / RECORD_FILE).read_text())
    except (OSError, ValueError, ValidationError):
        return None


def claim_folder(out_dir: Path, name: str, role_id: str) -> Path:
    """The folder this posting writes to. Does not create it.

    The first of ``name``, ``name-2``, ``name-3``... that is either free or
    already holds this posting.
    """
    candidate = out_dir / name
    suffix = 2
    while candidate.exists():
        existing = _read_record(candidate)
        if existing is not None and existing.role_id == role_id:
            return candidate
        candidate = out_dir / f"{name}-{suffix}"
        suffix += 1

    return candidate


def write_application(
    folder: Path, *, pdf: bytes, pdf_name: str, posting: str, record: ApplicationRecord
) -> Path:
    """Write the PDF, the posting and the record. Returns the PDF's path."""
    folder.mkdir(parents=True, exist_ok=True)
    pdf_path = folder / pdf_name
    pdf_path.write_bytes(pdf)
    (folder / POSTING_FILE).write_text(posting)
    (folder / RECORD_FILE).write_text(record.model_dump_json(indent=2))

    return pdf_path


def find_application(out_dir: Path, plan_key: str) -> Path | None:
    """The folder whose record carries ``plan_key``, or ``None``."""
    if not out_dir.is_dir():
        return None
    for folder in sorted(out_dir.iterdir()):
        record = _read_record(folder)
        if record is not None and record.plan_key == plan_key:
            return folder

    return None


def save_application(
    check: FitCheck, *, pdf: bytes, plan_key: str, posting_file: str, out_dir: Path
) -> Path:
    """Claim this posting's folder under ``out_dir`` and fill it. Returns the PDF's path.

    Called after the CV exists, never before: a posting that is not a fit
    raises first, so no empty folder is left looking like an application.
    """
    role = check.role
    folder = claim_folder(out_dir, folder_name(role, Path(posting_file).stem), role.role_id)
    earlier = _read_record(folder)
    record = ApplicationRecord(
        title=role.title,
        company=role.company,
        verdict=check.report.verdict.value,
        plan_key=plan_key,
        role_id=role.role_id,
        posting_file=posting_file,
        created=earlier.created if earlier else date.today().isoformat(),
        url=earlier.url if earlier else None,  # a cv re-run keeps the TUI's link
    )

    return write_application(
        folder,
        pdf=pdf,
        pdf_name=pdf_file_name(check.profile.name),
        posting=role.raw_text,
        record=record,
    )


def export_cv(
    stored: StoredCv, *, profile_name: str, out_dir: Path, url: str | None = None
) -> Path:
    """Write ``stored``'s PDF into its posting's folder. Returns the PDF's path.

    The same folder ``save_application`` claims for the same posting, found by
    ``role_id``, so a re-export replaces the PDF in place. ``url`` is the
    posting's link; an export without one keeps the link already recorded.
    """
    role = stored.manifest.role
    folder = claim_folder(out_dir, folder_name(role, Path(POSTING_FILE).stem), role.role_id)
    earlier = _read_record(folder)
    record = ApplicationRecord(
        title=role.title,
        company=role.company,
        verdict=Verdict.GENERATE.value,
        plan_key=stored.manifest.plan_key,
        role_id=role.role_id,
        posting_file=earlier.posting_file if earlier else POSTING_FILE,
        created=earlier.created if earlier else date.today().isoformat(),
        url=url or (earlier.url if earlier else None),
    )

    return write_application(
        folder,
        pdf=stored.pdf,
        pdf_name=pdf_file_name(profile_name),
        posting=role.raw_text,
        record=record,
    )


def held_version(pdf: Path, plan_key: str, *, live: int, cvs: CvStore) -> int | None:
    """Which stored version of ``plan_key`` the exported file holds, by its bytes.

    Not read from a record, because several things write that file: every job
    with the same posting shares the folder, and so does ``lazyapply revise``.
    The bytes are the one account that cannot be out of date. ``live`` is
    tried first, so two identical versions count as exported. ``None`` when
    the file is another CV, or gone.
    """
    try:
        held = pdf.read_bytes()
    except OSError:
        return None
    for number in sorted(cvs.versions(plan_key), key=lambda n: (n != live, -n)):
        if cvs.pdf_path(plan_key, number).read_bytes() == held:
            return number

    return None
