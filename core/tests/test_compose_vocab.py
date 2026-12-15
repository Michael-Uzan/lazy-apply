"""The closed set of technologies anyone has claimed.

Closed is the point: a term outside it means the model introduced a
technology nobody has claimed, which is the failure worth catching. Computed
once at plan time, so the check downstream is set membership with no
judgment in it.
"""

from lazyapply_core.compose.vocab import build_vocabulary
from lazyapply_core.domain import Evidence
from test_compose_brief import PROFILE, ROLE, evidence


def vocab_for(*blocks: Evidence) -> frozenset[str]:
    return build_vocabulary(evidence=blocks, profile=PROFILE, role=ROLE)


class TestSources:
    def test_evidence_tags_are_included(self) -> None:
        block = evidence("dashboard", "body").model_copy(update={"tags": ("kafka", "redis")})

        assert {"kafka", "redis"} <= vocab_for(block)

    def test_the_profiles_stack_is_included(self) -> None:
        """A technology the candidate claims but no single block names --
        which is most of a stack list. Catches a vocabulary built from
        evidence alone, which would flag half the real terms as invented."""
        assert {"react", "typescript", "python"} <= vocab_for()

    def test_the_requirement_text_is_included(self) -> None:
        """The posting's own words. A bullet written toward "event-driven
        architectures" must be allowed to say so even if no block tagged it.
        Catches a vocabulary that omits the role."""
        assert "event-driven" in vocab_for()

    def test_the_cited_blocks_prose_is_included(self) -> None:
        """A term the evidence names in prose but not in its tags -- "Kafka"
        inside a sentence. Catches a tags-only vocabulary, which would flag a
        correctly grounded bullet."""
        block = evidence("pipeline", "Built an event-driven order pipeline on Kafka.")

        assert "kafka" in vocab_for(block)


class TestNormalisation:
    def test_terms_are_lowercased(self) -> None:
        """The check compares bullet tokens against this set, and a CV writes
        "React" where a tag says "react". Catches a case-sensitive set, which
        would flag every correctly capitalised technology."""
        vocabulary = vocab_for()

        assert "react" in vocabulary
        assert "React" not in vocabulary

    def test_punctuation_is_stripped_but_dots_inside_a_name_survive(self) -> None:
        """ "Node.js" and "C++" are technology names; a trailing comma is not
        part of one. Catches a tokeniser that splits on every non-letter,
        which turns "Node.js" into "node" and "js" and so stops matching the
        stack entry it came from."""
        block = evidence("api", "Built services in Node.js, plus a C++ codec.")

        vocabulary = vocab_for(block)

        assert "node.js" in vocabulary
        assert "c++" in vocabulary

    def test_accents_are_folded_rather_than_split_on(self) -> None:
        """Catches a tokeniser that keeps only ASCII letters, which cut
        "Pokédex" into "pok" and "dex" -- two tokens no other spelling of the
        name produces."""
        block = evidence("app", "Shipped a Pokédex for the café.")

        vocabulary = vocab_for(block)

        assert {"pokedex", "cafe"} <= vocabulary
        assert "dex" not in vocabulary
