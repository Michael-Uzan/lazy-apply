"""The disk half of the per-application folder: claim one, fill it, find it again.

``service/application.py`` decides what a folder is called. Deciding whether
that name is free means looking at ``out/``, and ``service/`` reads no paths,
so the looking lives here beside ``_shared.py`` with the other things only
commands need.

A folder is identified by the ``role_id`` in its ``role.json``, not by its
name. Two postings can slug to the same name (the same company hiring the same
title twice), and a name-only check would have the second quietly overwrite
the first. The other way round matters as much: re-running the same posting
must land on the same folder, or ``out/`` fills with ``-2`` and ``-3`` copies
of one application. A folder whose record is missing or unreadable is treated
as someone else's -- suffixed past, never overwritten.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

from pydantic import ValidationError

from lazyapply_core.service import ApplicationRecord, FitCheck, folder_name, pdf_file_name

RECORD_FILE = "role.json"
POSTING_FILE = "posting.txt"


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
    )

    return write_application(
        folder,
        pdf=pdf,
        pdf_name=pdf_file_name(check.profile.name),
        posting=role.raw_text,
        record=record,
    )
