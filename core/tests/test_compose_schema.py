"""What the composing model is allowed to return.

The schema is the first line of the "code owns the facts" rule: a field the
model cannot fill is a fact it cannot invent. These tests pin the absences,
not only the presences -- an absence is the guarantee.
"""

import pytest
from pydantic import ValidationError

from lazyapply_core.compose.schema import ComposedBullet, ComposedSummary, PositionBullets


def bullet(**overrides: object) -> ComposedBullet:
    fields: dict[str, object] = {
        "requirement_id": "react_production",
        "evidence_ids": ["ev_northwind__real-time-trading-dashboard"],
        "text": "Rebuilt the trading dashboard in React and TypeScript.",
    }
    return ComposedBullet.model_validate(fields | overrides)


class TestComposedBullet:
    def test_a_bullet_carries_its_requirement_and_its_citations(self) -> None:
        assert bullet().requirement_id == "react_production"
        assert bullet().evidence_ids == ["ev_northwind__real-time-trading-dashboard"]

    def test_a_bullet_cannot_carry_a_rank(self) -> None:
        """Rank is what the trim loop drops by. A model-supplied rank would
        let the model decide what survives a one-page budget. Catches a schema
        that mirrors CvBullet instead of narrowing it."""
        assert "rank" not in ComposedBullet.model_fields

    def test_a_bullet_cannot_carry_a_budget(self) -> None:
        """Same reason, one step worse: a model that labels its own budget can
        relabel a five-line paragraph as a two-line one."""
        assert "budget" not in ComposedBullet.model_fields

    def test_a_bullet_cannot_carry_an_employer_a_period_or_a_title(self) -> None:
        """The three hard facts on a CV heading. Catches a schema widened to
        let the model "helpfully" restate the job it is writing about."""
        for field in ("label", "company", "period", "detail", "title"):
            assert field not in ComposedBullet.model_fields

    def test_evidence_ids_are_plain_strings(self) -> None:
        """Not the domain's pattern-constrained EvidenceId. A hallucinated
        citation must fail in the content verifier with a message naming the
        id, not as a schema violation somewhere less legible -- the same
        choice evaluate.schema makes, for the same reason."""
        assert bullet(evidence_ids=["nonsense"]).evidence_ids == ["nonsense"]

    def test_citations_are_required_by_the_schema_the_model_sees(self) -> None:
        """Catches a defaulted ``evidence_ids``, which drops it from the JSON
        schema's ``required`` list. The first real run on the example data
        failed that way: the model left the field out for a whole position,
        did so again on repair, and every grounding check then failed."""
        assert "evidence_ids" in ComposedBullet.model_json_schema()["required"]

    def test_a_bullet_with_no_text_is_rejected(self) -> None:
        with pytest.raises(ValidationError):
            bullet(text=None)


class TestPositionBullets:
    def test_an_empty_list_is_allowed(self) -> None:
        """A position whose every requirement was dropped is empty, not
        invalid. compose.content skips it; rejecting it here would turn a
        thin position into a failed run."""
        assert PositionBullets(bullets=[]).bullets == []

    def test_order_is_preserved(self) -> None:
        """Order is load-bearing: compose.content assigns a project's first
        line the project_what budget. Catches a set or a dict."""
        first, second = bullet(requirement_id="a"), bullet(requirement_id="b")
        written = PositionBullets(bullets=[first, second])
        assert [b.requirement_id for b in written.bullets] == ["a", "b"]


class TestComposedSummary:
    def test_the_summary_is_only_text(self) -> None:
        """No name, no headline, no contact line -- those are read off
        Profile. Catches a schema that lets the model write the top of the
        page."""
        assert set(ComposedSummary.model_fields) == {"text"}
        assert ComposedSummary(text="Full-stack engineer.").text == "Full-stack engineer."
