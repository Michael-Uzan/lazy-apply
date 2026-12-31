"""Loading profile.json — the hard facts.

Dates, degrees, titles and links are injected verbatim into every prompt and
never pass through retrieval or model paraphrase. That removes the most
damaging hallucination class by construction, but it also means a bad file is
the only way these can be wrong — so validation is strict and errors name the
offending field.
"""

from __future__ import annotations

import json
from collections.abc import Iterable
from pathlib import Path

from pydantic import ValidationError

from lazyapply_core.config import Settings
from lazyapply_core.domain import Evidence, EvidenceKind, Position, Profile
from lazyapply_core.hashing import content_hash
from lazyapply_core.ingest.parser import ParseError
from lazyapply_core.ingest.slug import slugify


def load_profile(path: Path) -> Profile:
    """Read and validate ``profile.json``.

    Raises:
        ParseError: if the file is missing, is not valid JSON, or violates the
            Profile schema. The message names the path and the bad field.
    """
    if not path.is_file():
        raise ParseError(f"profile not found: {path}")

    try:
        raw = json.loads(path.read_text())
    except json.JSONDecodeError as exc:
        raise ParseError(f"{path.name} is not valid JSON: {exc}") from exc

    try:
        return Profile.model_validate(raw)
    except ValidationError as exc:
        raise ParseError(f"{path.name}: {_describe(exc)}") from exc


def profile_id_for(settings: Settings) -> str:
    """The id of the profile the settings point at."""
    return load_profile(settings.profile_path).profile_id


def require_matching_id(folder: Path) -> None:
    """Check that a profile's folder is named after its ``profile_id``.

    Copying a folder is the natural way to start a second profile. With the id
    left as it was, the two would share one queue and one set of stored CVs.

    Raises:
        ParseError: if they differ, or ``profile.json`` cannot be read.
    """
    profile_id = load_profile(folder / "profile.json").profile_id
    if profile_id != folder.name:
        raise ParseError(
            f"profile folder {folder.name!r} holds profile_id {profile_id!r} "
            "in profile.json; make them the same"
        )


def profile_version(profile: Profile) -> str:
    """Content hash of the facts, used to invalidate cached fit reports.

    Computed from the validated model rather than the file's bytes, with keys
    sorted — so reformatting or reordering the JSON does not invalidate
    anything, while changing an actual fact does.
    """
    canonical = profile.model_dump_json()
    return content_hash(json.dumps(json.loads(canonical), sort_keys=True))


def unmatched_positions(profile: Profile, evidence: Iterable[Evidence]) -> tuple[Position, ...]:
    """Positions no evidence is filed under, in profile order.

    Evidence reaches a position through ``slugify(company)`` (see
    ``compose.plan``), so a renamed company silently orphans its evidence.
    """
    filed = {item.position_id for item in evidence}
    return tuple(
        position for position in profile.positions if slugify(position.company) not in filed
    )


def every_job_known(profile: Profile, evidence: Iterable[Evidence]) -> bool:
    """Whether each piece of employment evidence has its position in ``profile``.

    ``compose.plan`` refuses to build a CV from one that has none, matched the same way.
    """
    known = {slugify(position.company) for position in profile.positions}

    return all(item.kind is EvidenceKind.PROJECT or item.position_id in known for item in evidence)


def _describe(exc: ValidationError) -> str:
    """Pydantic errors as one readable line naming each bad field."""
    parts = []
    for error in exc.errors():
        field = ".".join(str(p) for p in error["loc"]) or "(root)"
        parts.append(f"{field}: {error['msg']}")
    return "; ".join(parts)
