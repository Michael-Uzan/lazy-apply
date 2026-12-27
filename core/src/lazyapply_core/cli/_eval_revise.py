"""The revision eval behind ``lazyapply eval --cv``.

For each posting that earns a CV: make the CV, then try every move the menu
offers on it, each against its own copy of the store so one revision cannot
use up another's cap. What is asserted is the menu's promise -- an offered move
is accepted, the page stays one page (``revise_cv`` refuses otherwise), every
line still cites blocks in the pack -- and that repeating a move costs no
model call.

Always the fake composer. A check that spends money to say the menu and the
service agree is a check nobody runs, and the question is about code, not
about prose.
"""

from __future__ import annotations

import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path

from lazyapply_core.cli._shared import current_month
from lazyapply_core.compose.base import CompositionError
from lazyapply_core.config import Settings
from lazyapply_core.domain import Evidence, Move, Profile, Revision, Verdict
from lazyapply_core.evals.golden import GoldenCvCase, posting_text
from lazyapply_core.ingest.loader import load_evidence_dir
from lazyapply_core.ingest.profile import load_profile
from lazyapply_core.service import (
    Deps,
    TargetMoves,
    available_moves,
    build_deps,
    check_fit,
    generate_cv,
    revise_cv,
    undo_cv,
)
from lazyapply_core.telemetry import Run

_TOP_K = 5
"""As ``_eval_cv``: offline, three candidates leave the example BORDERLINE."""


@dataclass(frozen=True)
class ReviseMetrics:
    role: str
    tried: int
    """Moves the menu offered and the eval ran. Zero when the posting earns no CV."""

    refused: tuple[str, ...]
    """One line per offered move the service refused: menu and service disagree."""

    uncited: int
    """Lines left with no block in the pack behind them, summed over every move."""

    repeat_hit: bool | None
    """Whether repeating a model-written move came from the cache. None if no
    offered move needs a model."""


def measure_revisions(
    cases: tuple[GoldenCvCase, ...], settings: Settings
) -> tuple[ReviseMetrics, ...]:
    profile = load_profile(settings.profile_path)
    evidence = {ev.evidence_id: ev for ev in load_evidence_dir(settings.evidence_dir)}
    found: list[ReviseMetrics] = []

    with tempfile.TemporaryDirectory() as scratch:
        for number, case in enumerate(cases):
            master = _master(settings, Path(scratch) / f"master{number}")
            deps = _deps(master)
            check = check_fit(
                posting_text(settings.roles_dir, case.role),
                profile=profile,
                evidence=evidence,
                deps=deps,
                top_k=_TOP_K,
            )
            if check.report.verdict is not Verdict.GENERATE:
                found.append(ReviseMetrics(case.role, 0, (), 0, None))
                continue

            key = generate_cv(check, deps=deps, now=current_month()).plan_key
            menu = available_moves(key, profile=profile, evidence=evidence, deps=deps)
            revisions = [
                Revision(
                    target=item.target,
                    move=move,
                    term=_term(item, move),
                )
                for item in menu.targets
                for move in item.moves
            ]
            work = Path(scratch) / f"runs{number}"
            found.append(_run_all(case.role, key, revisions, master, work, profile, evidence))

    return tuple(found)


def _term(item: TargetMoves, move: Move) -> str | None:
    """The first thing the menu offered to give ``move``, or None if it takes none."""
    if move is Move.OMIT:
        return item.phrases[0] if item.phrases else None
    if move is Move.EMPHASIZE and item.terms:
        return item.terms.allowed[0]

    return None


def _run_all(
    role: str,
    key: str,
    revisions: list[Revision],
    master: Settings,
    work: Path,
    profile: Profile,
    evidence: dict[str, Evidence],
) -> ReviseMetrics:
    refused: list[str] = []
    uncited = 0
    repeat: bool | None = None

    for index, revision in enumerate(revisions):
        deps = _deps(_branch(master, work / str(index)))
        label = f"{revision.target.spec()} {revision.move.value}"
        try:
            revised = revise_cv(key, revision, profile=profile, evidence=evidence, deps=deps)
        except CompositionError as exc:
            refused.append(f"{label}: {exc}")
            continue

        uncited += sum(
            1
            for line in revised.content.all_bullets
            if not line.evidence_ids or any(eid not in evidence for eid in line.evidence_ids)
        )
        if repeat is None and revision.move is not Move.DROP:
            undo_cv(key, deps=deps, profile_id=profile.profile_id)
            repeat = revise_cv(key, revision, profile=profile, evidence=evidence, deps=deps).reused

    return ReviseMetrics(role, len(revisions), tuple(refused), uncited, repeat)


def _master(settings: Settings, directory: Path) -> Settings:
    """Settings with an empty cache beside the role extractions, so the labelled
    requirement ids hold and nothing touches the user's own cache."""
    cache = directory / "cache"
    cache.mkdir(parents=True)
    if settings.roles_cache.is_dir():
        shutil.copytree(settings.roles_cache, cache / "roles")

    return settings.model_copy(update={"cache_dir": cache})


def _branch(master: Settings, directory: Path) -> Settings:
    """A private copy of ``master``'s cache: one move's cap and versions are its own."""
    shutil.copytree(master.cache_dir, directory)

    return master.model_copy(update={"cache_dir": directory})


def _deps(settings: Settings) -> Deps:
    return build_deps(settings, fake=True, run=Run.off())
