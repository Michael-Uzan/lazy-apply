"""Naming one application's folder, and the record that says what it was for.

The CV used to land in a single ``cv.pdf`` that was renamed by hand for every
upload and overwritten by the next run, so a month later nothing said which
role a file had been written for. An application now gets a folder holding
the PDF under the candidate's own name, a copy of the posting, and a
``role.json`` -- the folder is the memory.

This module is only the names and the record. It reads no path and writes no
file: choosing a folder means looking at what is already on disk, which is
the CLI's business (``cli/_application.py``), the same line ``service/``
draws everywhere else.

An empty slug is a real answer here, not an error. A title written wholly in
a script with no ASCII form folds to nothing, and returning ``-`` or
``unknown`` would stop ``folder_name`` noticing and falling back to the posting's
file name.
"""

from __future__ import annotations

import re
import unicodedata

from pydantic import BaseModel, ConfigDict

from lazyapply_core.domain import Role

LAST_RESORT_FOLDER = "role"
"""Used when the company, the title and the file name all fold to nothing.
Some name has to exist, or the PDF would be written straight into ``out/``."""


def slugify(text: str) -> str:
    """Lowercase ASCII words joined by single hyphens, or ``""`` if none."""
    folded = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    words = re.sub(r"[^a-z0-9]+", "-", folded.lower())

    return words.strip("-")


def folder_name(role: Role, fallback_stem: str) -> str:
    """The folder for ``role``: ``<company>-<title>``, else the posting file's name."""
    label = f"{role.company} {role.title}" if role.company else role.title

    return slugify(label) or slugify(fallback_stem) or LAST_RESORT_FOLDER


def pdf_file_name(profile_name: str) -> str:
    """``<profile name>.pdf``, as written, minus anything that could leave the folder."""
    safe = profile_name.replace("/", "").replace("\\", "")

    return f"{safe}.pdf"


class ApplicationRecord(BaseModel):
    """``role.json``: what the folder was for. No prompt or response text."""

    model_config = ConfigDict(frozen=True)

    title: str
    company: str | None
    verdict: str
    plan_key: str
    role_id: str
    """Content hash of the posting. Tells a re-run of the same posting from a
    different one that happens to slug to the same folder name."""

    posting_file: str
    created: str
    """ISO date the folder was first written."""

    url: str | None = None
    """The posting online, when the TUI was given one. ``lazyapply cv`` reads
    a file and has none."""
