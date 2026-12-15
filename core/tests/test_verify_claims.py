"""Scope claims: who the work was for, where it ran, how big it was.

The posting describes its own product, customers and scale, and the composer
is told to write toward the posting -- so those words drift onto lines whose
evidence never said them. None of them is technology-shaped, so the term check
cannot see them. A real CV said "for enterprise customers" and "production"
under two employers whose evidence said neither.
"""

import pytest

from lazyapply_core.compose.schema import ComposedBullet, PositionBullets
from lazyapply_core.compose.verify.prose import SUMMARY_ID, verify_prose, verify_summary
from lazyapply_core.domain import Evidence, ViolationKind
from test_compose_brief import evidence

CITED = evidence("triage", "Cut manual triage 60% for the support customer team.")


def claims(text: str, *, cited: Evidence = CITED, pack: tuple[Evidence, ...] = ()) -> list[str]:
    """The CLAIM details one line produces, citing only ``cited``."""
    by_id = {block.evidence_id: block for block in (cited, *pack)}
    violations = verify_prose(line(text, cited), evidence=by_id, vocabulary=frozenset())

    return [v.detail for v in violations if v.kind is ViolationKind.CLAIM]


def line(text: str, cited: Evidence = CITED) -> dict[str, PositionBullets]:
    bullet = ComposedBullet(requirement_id="r1", evidence_ids=[cited.evidence_id], text=text)

    return {"northwind": PositionBullets(bullets=[bullet])}


class TestBullets:
    def test_a_scope_word_the_cited_evidence_never_says_is_a_violation(self) -> None:
        """Catches the gap itself: a line claiming production that nothing
        checked, because "production" is lowercase English to the term check."""
        found = claims("Cut manual triage 60% in production.")

        assert len(found) == 1
        assert "production" in found[0]

    def test_a_scope_word_in_a_block_the_line_does_not_cite_is_a_violation(self) -> None:
        """Catches checking against the whole pack. Another employer's
        production system does not make this one's work production work."""
        elsewhere = evidence("billing", "Ran the billing service in production.")

        assert claims("Cut manual triage 60% in production.", pack=(elsewhere,))

    def test_a_scope_word_the_cited_evidence_says_passes(self) -> None:
        """Catches a check that forbids the words outright, which would fire on
        every correct line about real production work."""
        assert claims("Cut manual triage 60% for the customer team.") == []

    def test_a_longer_word_sharing_the_stem_is_not_the_claim(self) -> None:
        """Catches prefix matching: "productive" claims nothing about where the
        work ran."""
        assert claims("Cut manual triage 60%, a productive change.") == []

    @pytest.mark.parametrize(
        ("written", "stated"),
        [("customers", "customer"), ("large-scale", "large scale"), ("prod", "production")],
    )
    def test_another_form_of_a_stated_claim_passes(self, written: str, stated: str) -> None:
        """Catches comparing the words as written. A plural, a hyphen, or the
        short form is the same claim the evidence made."""
        block = evidence("triage", f"Cut manual triage 60% at {stated} level.")

        assert claims(f"Cut manual triage 60% for {written}.", cited=block) == []

    def test_technical_uses_of_everyday_scope_words_pass(self) -> None:
        """Catches a list holding "client" or "global", which name code as
        often as they name an audience: client-side rendering, global state.
        A check that fires on those gets switched off."""
        assert claims("Moved global state to client-side caching.") == []


class TestSummary:
    def test_a_scope_word_no_line_states_is_a_violation(self) -> None:
        """Catches checking only the bullets. The summary cites nothing, and it
        is where "enterprise" lands when the posting says it."""
        violations = verify_summary("building enterprise tooling.", line("Built triage tools."))

        assert [(v.kind, v.position_id) for v in violations] == [(ViolationKind.CLAIM, SUMMARY_ID)]

    def test_a_scope_word_a_line_states_passes(self) -> None:
        """Catches holding the summary to the evidence directly, which it never
        sees. It restates the page, so the page is what it answers to."""
        bullets = line("Built triage tools for enterprise customers.")

        assert verify_summary("building enterprise tooling.", bullets) == ()
