"""Turning a position and its evidence into prompt text.

Separate from ``prompts.py`` -- that file holds every word the model reads,
this one holds the logic that lays the data out, and the logic is the part
worth unit-testing. Same split, same reason, as ``evaluate/render.py``.

Three layout decisions carry weight:

- **The evidence catalogue lists each block once, with its id**, and the
  requirements then refer to blocks by id. A block answering two
  requirements costs its tokens once, and the model always has an exact id to
  copy -- which is what makes the citation check possible rather than
  advisory.
- **Only the blocks this position cites are included.** The composer is handed
  every block in the pack, because a bullet may legitimately draw on one
  retrieved elsewhere; the brief narrows that to what was selected, so the
  call does not pay for the whole catalogue per position and the model is not
  invited to describe another employer's work under this heading.
- **A project's brief asks for *what* then *how*.** ``compose.content``
  budgets a project's first line at two lines and the rest at three, by list
  position. The order has to be requested here, or those budgets land on the
  wrong paragraphs.

Everything here is deterministic for a given plan. A ``position_key`` hit has
to mean the model would have been asked the same question, so no set
iteration order may reach the text.
"""

from __future__ import annotations

from collections.abc import Mapping

from lazyapply_core.compose.base import ProjectDigest
from lazyapply_core.compose.floor import is_fill_id
from lazyapply_core.compose.history import HISTORY_ID
from lazyapply_core.compose.prompts import (
    FILL_LINE,
    HISTORY_LINE,
    NO_LINES,
    PROJECT_ORDER,
    SUMMARY_CONTINUE,
    SUMMARY_MAX_WORDS,
)
from lazyapply_core.compose.schema import ComposedBullet
from lazyapply_core.domain import Evidence, EvidenceKind, PositionPlan, Profile, Requirement, Role
from lazyapply_core.evaluate.render import render_facts


def render_position(
    position: PositionPlan,
    *,
    evidence: Mapping[str, Evidence],
    role: Role,
) -> str:
    """The brief for one employer or project."""
    requirements = {requirement.id: requirement for requirement in role.requirements}

    return "\n\n".join(
        [
            f"<role>\n{role.title} at {role.company}\n</role>",
            _position_block(position),
            catalogue(_cited(position, evidence)),
            _requirements(position, requirements),
        ]
    )


def render_pick(role: Role, titles: tuple[str, ...]) -> str:
    """The brief for choosing a title: the posting, then the numbered list.

    Titles only. The years beside them are no part of the question.
    """
    requirements = [f"- {requirement.text}" for requirement in role.requirements]
    numbered = [f"{number}. {title}" for number, title in enumerate(titles, start=1)]

    return "\n\n".join(
        [
            f"<role>\n{role.title} at {role.company}\n</role>",
            "<requirements>\n" + "\n".join(requirements) + "\n</requirements>",
            "<titles>\n" + "\n".join(numbered) + "\n</titles>",
        ]
    )


def render_ranking(role: Role, candidates: tuple[ProjectDigest, ...]) -> str:
    """The brief for ranking projects: the posting, then each project's blocks."""
    requirements = [f"- {requirement.text}" for requirement in role.requirements]
    projects = [
        f'<project id="{digest.position_id}" name="{digest.name}">\n'
        + "\n".join(f"- {block}" for block in digest.blocks)
        + "\n</project>"
        for digest in candidates
    ]

    return "\n\n".join(
        [
            f"<role>\n{role.title} at {role.company}\n</role>",
            "<requirements>\n" + "\n".join(requirements) + "\n</requirements>",
            "<projects>\n" + "\n".join(projects) + "\n</projects>",
        ]
    )


def render_summary(
    bullets: tuple[ComposedBullet, ...],
    *,
    role: Role,
    profile: Profile,
    opening: str = "",
) -> str:
    """The brief for the summary, written after the bullets exist."""
    lines = [f"- {bullet.text}" for bullet in bullets] or [NO_LINES]
    sections = [
        f"<facts>\n{render_facts(profile)}\n</facts>",
        f"<role>\n{role.title} at {role.company}\n</role>",
    ]
    if opening:
        max_words = SUMMARY_MAX_WORDS - len(opening.split())
        order = SUMMARY_CONTINUE.format(opening=opening, max_words=max_words)
        sections.append(f"<opening>\n{order}\n</opening>")
    sections.append("<lines>\n" + "\n".join(lines) + "\n</lines>")

    return "\n\n".join(sections)


def _cited(position: PositionPlan, evidence: Mapping[str, Evidence]) -> tuple[Evidence, ...]:
    """Every block this position's entries cite, once each, sorted by id.

    Sorted rather than left in entry order so the brief is byte-stable for a
    given plan: the same brief is what makes a cached bullet set and a fresh
    one comparable.
    """
    ids = {evidence_id for entry in position.entries for evidence_id in entry.evidence_ids}
    return tuple(evidence[evidence_id] for evidence_id in sorted(ids) if evidence_id in evidence)


def _position_block(position: PositionPlan) -> str:
    kind = "project" if position.kind is EvidenceKind.PROJECT else "employment"
    lines = [f'<position kind="{kind}">', f"{position.label} | {position.period}"]
    if position.detail:
        lines.append(position.detail)
    if position.kind is EvidenceKind.PROJECT:
        lines.append(PROJECT_ORDER)
    lines.append("</position>")
    return "\n".join(lines)


def catalogue(blocks: tuple[Evidence, ...]) -> str:
    """The blocks, each once, with the id the bullet must cite.

    ``body`` rather than ``composed_text``: the composed form folds in the
    employer and the tags for the embedder's benefit, and the heading it
    prepends is already in ``<position>``. Showing it twice invites the model
    to write the employer's name into the bullet.
    """
    rendered = "\n\n".join(f"[{block.evidence_id}]\n{block.body}" for block in blocks)
    return f"<evidence>\n{rendered}\n</evidence>"


def _requirements(position: PositionPlan, requirements: Mapping[str, Requirement]) -> str:
    """What to answer, in plan order, with the ids chosen for each.

    A requirement in the plan but missing from the role degrades to its bare
    id rather than raising. That can only happen when a cached extraction and
    a cached plan disagree, and failing the whole CV over it would be worse
    than writing one line against a bare id. Note the asymmetry with
    ``compose.content``, which *does* raise on an unknown requirement id:
    there the id has no rank, so there is nothing to do with it.
    """
    lines = ["<requirements>"]
    for entry in position.entries:
        text = requirement_line(entry.requirement_id, requirements)
        lines.append(f"{entry.requirement_id}: {text}")
        lines.append(f"  write from: {', '.join(entry.evidence_ids)}")
    lines.append("</requirements>")
    return "\n".join(lines)


def requirement_line(requirement_id: str, requirements: Mapping[str, Requirement]) -> str:
    """What a line answering ``requirement_id`` is asked to say.

    The two ids code makes up -- the history line and the project fill -- have
    no requirement behind them and are told what is wanted in words. One
    function so a revision is briefed on a line exactly as the first draft was.
    """
    if requirement_id == HISTORY_ID:
        return HISTORY_LINE
    if is_fill_id(requirement_id):
        return FILL_LINE

    requirement = requirements.get(requirement_id)

    return requirement.text if requirement is not None else requirement_id
