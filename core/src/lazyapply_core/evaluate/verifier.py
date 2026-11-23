"""Citation verification: every claim must point at evidence we actually sent.

This is the module that makes "grounded" a property of the system rather than
a hope about the prompt. Each of these is a hard failure:

- A cited evidence id that was not in the pack. The model invented its
  justification; the report would still read convincingly, which is precisely
  why this cannot be a warning.
- A STRONG or PARTIAL with no citation at all. A positive claim with nothing
  behind it is the failure the whole design exists to prevent.
- A requirement id that was never asked about. The model drifted from its
  input and nothing downstream could place the answer.
- The same requirement answered twice with two different answers. Nothing
  here can choose which one is real.

Two things are *not* errors. A requirement the model simply did not answer:
the verdict records it as an explicit NONE, and rejecting the whole response
would throw away the judgments that were right. And the same requirement
answered twice with the same answer: a long, uniform list of requirements is
where the matching model loses its place and repeats itself, and a repeat
carrying no new information is noise, not a contradiction. The repeat is
dropped and the first entry stands.
"""

from __future__ import annotations

from lazyapply_core.domain import EvidencePack, MatchStatus
from lazyapply_core.evaluate.schema import JudgedRequirement, Judgment

_NEEDS_CITATION = (MatchStatus.STRONG, MatchStatus.PARTIAL)


class CitationError(Exception):
    """A judgment is not grounded in the evidence it was given."""


def verify(judgment: Judgment, pack: EvidencePack) -> Judgment:
    """Check that every judgment is grounded, and return the canonical one.

    Citations are checked against the whole pack, not against the single
    requirement's own hits. Blocks are a shared catalogue: a story retrieved
    for one requirement can genuinely satisfy another, and forbidding that
    would discard correct matches.

    The returned Judgment holds exactly one entry per requirement answered,
    in the order the model first answered them. Collapsing happens here
    rather than in a separate pass because this is already the one place that
    decides whether a response may be trusted at all.

    Raises:
        CitationError: on an invented citation, an uncited positive claim, an
            unasked requirement, or one requirement answered two ways.
    """
    known_evidence = {e.evidence_id for e in pack.unique_evidence()}
    hard_facts = {i.requirement.id for i in pack.items if i.requirement.is_hard_fact}
    requirement_ids = {i.requirement.id for i in pack.items}
    kept: dict[str, JudgedRequirement] = {}

    for match in judgment.matches:
        rid = match.requirement_id

        if rid not in requirement_ids:
            raise CitationError(f"unknown requirement id: {rid!r}")

        earlier = kept.get(rid)
        if earlier is not None:
            if _answers_differ(earlier, match):
                raise CitationError(f"{rid}: judged twice, with two different answers")
            continue

        for evidence_id in match.evidence_ids:
            if evidence_id not in known_evidence:
                raise CitationError(f"{rid}: cites {evidence_id!r}, which was not in the pack")

        # Hard facts are judged against profile.json, which is injected
        # verbatim and has no evidence ids to cite.
        if match.status in _NEEDS_CITATION and not match.evidence_ids and rid not in hard_facts:
            raise CitationError(f"{rid}: {match.status.value} with no evidence cited")

        kept[rid] = match

    if len(kept) == len(judgment.matches):
        return judgment
    return Judgment(matches=list(kept.values()))


def _answers_differ(first: JudgedRequirement, second: JudgedRequirement) -> bool:
    """Whether two entries for one requirement disagree about anything that matters.

    The status and the set of citations are the answer. Citation *order*
    carries no meaning, and the rationale is prose written for the user to
    read rather than a fact about the match -- so two entries that differ
    only in wording are the same answer said twice.
    """
    return first.status is not second.status or set(first.evidence_ids) != set(second.evidence_ids)
