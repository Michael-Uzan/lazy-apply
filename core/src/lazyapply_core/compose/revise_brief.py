"""Laying out what a revision call is shown.

The brief holds the current text, the blocks the model may draw on, what the
line answers, and for ``EMPHASIZE`` the one term. That is every input, and
none of them is something a user typed: the text and blocks come from the
stored CV and the evidence, the term from ``compose.revise.terms``. The
move itself is not in the brief at all -- it is the system prompt, chosen from
a table -- so the user's whole influence is which button they pressed.

Deterministic for the same reason ``compose.brief`` is: a cache hit has to mean
the model would have been asked the same question.
"""

from __future__ import annotations

from lazyapply_core.compose.brief import catalogue, render_summary, requirement_line
from lazyapply_core.compose.schema import ComposedBullet
from lazyapply_core.domain import Evidence, Profile, Role


def render_bullet_revision(
    *,
    text: str,
    requirement_id: str,
    cited: tuple[Evidence, ...],
    term: str | None,
    role: Role,
) -> str:
    """The brief for revising one bullet."""
    requirements = {requirement.id: requirement for requirement in role.requirements}
    answer = requirement_line(requirement_id, requirements)
    sections = [
        f"<role>\n{role.title} at {role.company}\n</role>",
        f'<requirement id="{requirement_id}">\n{answer}\n</requirement>',
        catalogue(tuple(sorted(cited, key=lambda block: block.evidence_id))),
        f"<line>\n{text}\n</line>",
    ]
    sections.extend(_emphasis(term))

    return "\n\n".join(sections)


def render_summary_revision(
    *,
    text: str,
    bullets: tuple[ComposedBullet, ...],
    term: str | None,
    role: Role,
    profile: Profile,
    opening: str,
) -> str:
    """The brief for revising the summary: the one the first draft got, plus
    the draft."""
    sections = [
        render_summary(bullets, role=role, profile=profile, opening=opening),
        f"<current>\n{text}\n</current>",
    ]
    sections.extend(_emphasis(term))

    return "\n\n".join(sections)


def _emphasis(term: str | None) -> list[str]:
    return [] if term is None else [f"<emphasis>\n{term}\n</emphasis>"]
