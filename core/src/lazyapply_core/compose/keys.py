"""Cache keys for composed bullets and whole CVs.

Reuse is decided by exact equality, never by a similarity threshold. Three
reasons, all from Phase 1's own measurements:

- Cosine in this system is not calibrated. A correct match scored 0.353 and a
  nonsensical one 0.333 -- 0.020 apart. A figure like "85% similar" assumes a
  range the metric does not have.
- Job postings are mostly boilerplate, so two genuinely different roles
  already score high against each other.
- The failure is asymmetric. A false reuse means sending a CV aimed at a
  different job, which costs far more than the fraction of a cent it saves.

``position_key`` folds in ``normalize_requirement(entry.requirement_id)`` --
but a requirement id is a slug such as "react_production", assigned upstream
by the extraction model, not the requirement's prose text. Two postings that
word the same requirement differently already get different ids before
normalisation ever runs here, so this does *not* collapse "5+ years React"
and "5 years of experience with React" written on two different postings --
it only collapses the rarer case of the same id's own text being rephrased
after extraction. Keying on requirement text instead would catch the common
case too, at the cost of a slower, fuzzier key; that trade is deferred (see
Task 14's brief). The effect of this limit is on cost, never correctness:
fewer avoided model calls, never a wrongly reused one.

Similarity still has a job -- telling the user "this looks like the CV you
made for Meridian" -- but a human confirms it. See docs/phase-2-design.md.
"""

from __future__ import annotations

import re

from lazyapply_core.compose.base import ProjectDigest
from lazyapply_core.domain import Evidence, EvidenceKind, Move, PositionPlan, SelectionPlan
from lazyapply_core.hashing import content_hash

PROMPT_VERSION = 3
"""Bumped whenever a compose prompt changes. In the key because the same
inputs through a different prompt are different output."""

PROJECT_RANK_PROMPT_VERSION = 1
"""Bumped whenever the ranking prompt changes. Separate from ``PROMPT_VERSION``:
retuning how projects are ranked must not repay every composed bullet."""

REVISE_PROMPT_VERSION = 1
"""Bumped whenever a revision prompt or its brief changes. Separate from
``PROMPT_VERSION``: retuning how a bullet is shortened must not repay every
composed position."""

TEMPLATE_VERSION = 6
"""Bumped whenever the CV template, or what the render loop removes to fit it,
changes. In the plan key so either one invalidates every stored CV."""

_STOPWORDS = frozenset(
    {"a", "an", "and", "at", "experience", "for", "in", "of", "or", "the", "to", "with", "years"}
)
_NOT_ALLOWED = re.compile(r"[^a-z0-9]+")


def normalize_requirement(text: str) -> str:
    """Reduce requirement wording to its content tokens, sorted.

    "5+ years React" and "5 years of experience with React" are the same
    requirement written twice, and should share a cache entry. Normalisation
    stops here deliberately: chasing true semantic equivalence would buy a
    tunable threshold to save a Haiku call worth fractions of a cent.
    """
    tokens = (token for token in _NOT_ALLOWED.split(text.lower()) if token)
    return " ".join(sorted(token for token in tokens if token not in _STOPWORDS))


def position_key(
    position: PositionPlan,
    *,
    by_id: dict[str, Evidence],
    model_id: str,
    prompt_version: int = PROMPT_VERSION,
) -> str:
    """Identify one position's composed bullets.

    Includes each cited block's ``content_hash``, so rewording a piece of
    evidence correctly repays for the bullets that cite it. Deliberately
    ignores everything in ``by_id`` that this position never cites, so
    editing unrelated evidence elsewhere in the profile never busts a cache
    entry it had nothing to do with.
    """
    parts = [position.position_id]
    for entry in sorted(position.entries, key=lambda e: e.requirement_id):
        parts.append(normalize_requirement(entry.requirement_id))
        parts.extend(sorted(f"{eid}:{by_id[eid].content_hash}" for eid in entry.evidence_ids))
    parts.extend([model_id, str(prompt_version)])
    return content_hash("|".join(parts))


def pick_key(
    role_id: str,
    titles: tuple[str, ...],
    *,
    model_id: str,
    prompt_version: int = PROMPT_VERSION,
) -> str:
    """Identify which title was picked for a posting.

    Titles in order, because the cached answer is a position in the list. The
    years are left out: they change what is printed, not which entry fits.
    """
    parts = [role_id, *titles, model_id, str(prompt_version)]

    return content_hash("|".join(parts))


def ranking_key(
    role_id: str,
    candidates: tuple[ProjectDigest, ...],
    *,
    model_id: str,
    prompt_version: int = PROJECT_RANK_PROMPT_VERSION,
) -> str:
    """Identify one ranking of projects for a posting.

    Folds in every block line, so rewording a project's evidence re-asks.
    Candidates sorted by id: the ranking is of a set, and the order they were
    offered in carries no meaning.
    """
    parts = [role_id]
    for digest in sorted(candidates, key=lambda candidate: candidate.position_id):
        parts.append(digest.position_id)
        parts.extend(digest.blocks)
    parts.extend([model_id, str(prompt_version)])

    return content_hash("|".join(parts))


def _heading_facts(position: PositionPlan) -> tuple[str, ...]:
    """The heading text only front matter supplies, so only a project's."""
    if position.kind is not EvidenceKind.PROJECT:
        return ()

    return (position.period, position.detail, position.ai)


def plan_key(
    plan: SelectionPlan,
    *,
    by_id: dict[str, Evidence],
    model_id: str,
    prompt_version: int = PROMPT_VERSION,
    template_version: int = TEMPLATE_VERSION,
) -> str:
    """Identify a whole CV.

    Position order does not affect the key: the same set of positions is the
    same CV however it was grouped. Sorting the per-position keys before
    joining them is what makes that true -- joining them in ``plan.positions``
    order would make the key depend on grouping order, which carries no
    meaning of its own.

    A project's year, tagline and AI label are in it too: they are printed on
    its heading but belong to neither a bullet nor a cited block, so without
    them an edited year would return the stored CV with the old one. An
    employer's equivalents are not, because ``profile_version`` already covers
    them and a reworded job title is not a reason to repay for bullets.

    The summary's opening is in the key because which one applies depends on
    the posting, and two postings can share every position.
    """
    keys = sorted(
        "|".join(
            (
                position_key(p, by_id=by_id, model_id=model_id, prompt_version=prompt_version),
                *_heading_facts(p),
            )
        )
        for p in plan.positions
    )
    parts = [
        *keys,
        plan.profile_version,
        plan.summary_opening,
        ",".join(plan.project_order),
        str(template_version),
    ]
    return content_hash("|".join(parts))


def bullet_revision_key(
    *,
    role_id: str,
    requirement_id: str,
    text: str,
    cited: tuple[Evidence, ...],
    move: Move,
    term: str | None,
    model_id: str,
    prompt_version: int = REVISE_PROMPT_VERSION,
) -> str:
    """Identify one revised bullet, so repeating a move is free.

    Keyed on everything the call is shown rather than on ``position_key``: a
    position has several lines and ``position_key`` names none of them, and
    ``DIFFERENT_EXAMPLE`` shows blocks the position's plan never cited. The
    current text is in it, which is what separates one line from another and a
    revised line from the one it replaced. Blocks by hash, sorted: rewording
    one repays, and the order they were offered in means nothing.
    """
    blocks = sorted(f"{block.evidence_id}:{block.content_hash}" for block in cited)
    parts = [role_id, requirement_id, text, *blocks, move.value, term or "", model_id]
    parts.append(str(prompt_version))

    return content_hash("|".join(parts))


def summary_revision_key(
    *,
    role_id: str,
    text: str,
    bullets: tuple[str, ...],
    opening: str,
    move: Move,
    term: str | None,
    model_id: str,
    prompt_version: int = REVISE_PROMPT_VERSION,
) -> str:
    """Identify one revised summary: the same idea, with the page's lines in
    place of the cited blocks, because the summary is written from them."""
    parts = [role_id, opening, text, *bullets, move.value, term or "", model_id]
    parts.append(str(prompt_version))

    return content_hash("|".join(parts))
