"""The gate, and one call that runs the graph.

Two jobs, both of them the caller's business rather than the graph's:

- **The gate.** A CV is produced only on GENERATE. BORDERLINE and SKIP return
  the gap list, which ``fit`` already prints. Refusing here rather than inside
  the graph keeps every node's state non-optional, and means a posting the
  system has already said no to never costs a token.
- **Turning leftover violations into a failure.** Both cycles return what they
  could not fix rather than raising, so that the caller can report it. This is
  that caller, and it tells the two failures apart by *where the graph
  stopped*: ``give_up`` ends at ``verify`` with no render, the render loop
  always renders something. A state with violations and no PDF is ungrounded
  content; one with both is a layout the trim loop could not fix.
"""

from __future__ import annotations

from dataclasses import dataclass

from lazyapply_core.compose.base import Composer, CompositionError
from lazyapply_core.compose.graph import build_graph
from lazyapply_core.compose.render.measured import RenderedCv
from lazyapply_core.compose.schema import PositionBullets
from lazyapply_core.domain import (
    CvContent,
    Evidence,
    FitReport,
    Profile,
    Role,
    SelectionPlan,
    Verdict,
)


@dataclass(frozen=True)
class ComposeResult:
    """A finished CV, with everything needed to explain and to store it."""

    rendered: RenderedCv
    content: CvContent
    plan: SelectionPlan
    bullets: dict[str, PositionBullets]
    summary: str
    trims: int
    repairs: int


def compose_cv(
    *,
    report: FitReport,
    role: Role,
    profile: Profile,
    evidence: dict[str, Evidence],
    composer: Composer,
) -> ComposeResult:
    """Run the composer graph over a GENERATE verdict.

    Raises:
        CompositionError: if the verdict is not GENERATE, if a bullet cannot
            be placed, if content verification could not be satisfied within
            the repair bound, or if the page could not be made to fit.
    """
    if report.verdict is not Verdict.GENERATE:
        raise CompositionError(
            f"the verdict is {report.verdict.value}, so there is no CV to write -- "
            f"run `lazyapply fit` to see which must-haves are unmet"
        )

    final = build_graph(composer).invoke(
        {"report": report, "role": role, "profile": profile, "evidence": evidence}
    )

    violations = final.get("violations") or ()
    if violations:
        detail = "; ".join(violation.detail for violation in violations)
        if final.get("rendered") is None:
            raise CompositionError(f"the CV could not be grounded: {detail}")
        raise CompositionError(f"the CV could not be laid out: {detail}")

    return ComposeResult(
        rendered=final["rendered"],
        content=final["content"],
        plan=final["plan"],
        bullets=final["bullets"],
        summary=final["summary"],
        trims=final.get("trims", 0),
        repairs=final.get("repairs", 0),
    )
