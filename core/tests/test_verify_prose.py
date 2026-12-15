"""Numbers, terms and durations.

The number check is the highest-value check in the design: evidence reads
"cut manual triage 60%", the CV reads "65%", and no reader can tell. It is
also the cheapest -- a regex and a set membership test.
"""

import pytest

from lazyapply_core.compose.schema import ComposedBullet, PositionBullets
from lazyapply_core.compose.verify.prose import SUMMARY_ID, verify_prose, verify_summary
from lazyapply_core.domain import Evidence, ViolationKind
from test_compose_brief import evidence

BLOCK = evidence("triage", "Cut manual triage 60% across 4 teams, on Kafka.")
VOCAB = frozenset({"kafka", "react", "python"})


def check(
    text: str,
    *,
    ids: list[str] | None = None,
    pack: tuple[Evidence, ...] = (),
) -> tuple[ViolationKind, ...]:
    """The kinds one bullet produces.

    ``pack`` adds blocks the line does *not* cite, which is how the
    "borrowed another employer's metric" case is set up: the figure exists
    in the pack and nowhere in the cited evidence.
    """
    by_id = {block.evidence_id: block for block in (BLOCK, *pack)}
    written = {
        "northwind": PositionBullets(
            bullets=[
                ComposedBullet(
                    requirement_id="r1",
                    evidence_ids=[BLOCK.evidence_id] if ids is None else ids,
                    text=text,
                )
            ]
        )
    }
    return tuple(v.kind for v in verify_prose(written, evidence=by_id, vocabulary=VOCAB))


class TestNumbers:
    def test_a_number_the_evidence_states_passes(self) -> None:
        assert ViolationKind.NUMBER not in check("Cut manual triage 60%.")

    def test_an_adjusted_number_is_a_violation(self) -> None:
        """The failure the design singles out. Catches a verifier that checks
        only that *some* number matches."""
        assert ViolationKind.NUMBER in check("Cut manual triage 65%.")

    def test_a_number_from_a_block_this_line_does_not_cite_is_a_violation(self) -> None:
        """Numbers are checked against the *cited* blocks, not against every
        block in the pack. Catches a global number set, which would let a
        bullet borrow another employer's metric."""
        other = evidence("other", "Shipped 97 releases.")

        assert ViolationKind.NUMBER in check("Shipped 97 releases.", pack=(other,))

    def test_a_decimal_is_compared_as_written(self) -> None:
        """Catches an int-only regex, which skips "1.5x" entirely."""
        assert ViolationKind.NUMBER in check("Improved throughput 1.5x.")

    def test_an_ordinal_year_is_not_a_claim(self) -> None:
        """A four-digit year is a date, and dates come from the profile, not
        from a bullet. Catches a check that flags "2022" as an unsupported
        metric, which would fail a legitimate bullet that mentions when
        something shipped -- while the number that matters, the percentage,
        is still checked."""
        assert ViolationKind.NUMBER not in check("Cut manual triage 60% after the 2022 rebuild.")


class TestTerms:
    def test_a_term_in_the_vocabulary_passes(self) -> None:
        assert ViolationKind.TERM not in check("Cut manual triage 60% on Kafka.")

    def test_a_technology_nobody_claimed_is_a_violation(self) -> None:
        """ "A term outside the union means the model introduced a technology
        nobody has claimed." Catches a missing term check entirely."""
        assert ViolationKind.TERM in check("Cut manual triage 60% on RabbitMQ.")

    def test_a_term_the_cited_evidence_names_passes_even_if_untagged(self) -> None:
        """The vocabulary is built with the evidence prose in it, so this is
        belt and braces -- but a verifier that consults only the passed-in
        vocabulary would fail a grounded bullet whenever the vocabulary was
        built from a different evidence set than the one cited."""
        assert ViolationKind.TERM not in check("Cut manual triage 60% across 4 teams on Kafka.")

    def test_an_ordinary_capitalised_word_is_not_a_technology(self) -> None:
        """Sentence-initial words and plain English. Catches a check that
        flags every capital letter, which would make the term check fire on
        almost every correct bullet and so get switched off."""
        assert ViolationKind.TERM not in check("Cut manual triage 60% across 4 teams.")

    @pytest.mark.parametrize("plural", ["PDFs", "CVs", "PRs"])
    def test_an_acronym_plural_of_a_claimed_name_passes(self, plural: str) -> None:
        """Catches exact-token matching, which rejected a real CV for writing
        "PDFs" where the evidence says "PDF"."""
        block = evidence("docs", "Rendered each PDF, parsed each CV and opened a PR.")

        assert ViolationKind.TERM not in check(
            f"Automated the {plural}.", ids=[block.evidence_id], pack=(block,)
        )

    def test_an_acronym_plural_nobody_claimed_is_a_violation(self) -> None:
        """Catches a plural rule that forgives the word instead of checking
        its singular."""
        assert ViolationKind.TERM in check("Cut manual triage 60% with SDKs.")

    def test_an_ordinary_word_ending_in_s_is_not_read_as_a_plural(self) -> None:
        """Catches stripping any trailing "s", which would let "Reacts" -- or
        "Rails" on the strength of "rail" -- pass as somebody else's name."""
        assert ViolationKind.TERM in check("Cut manual triage 60% on Reacts.")

    @pytest.mark.parametrize("compound", ["Kafka-based", "React-powered", "Python-driven"])
    def test_a_claimed_name_with_a_modifier_passes(self, compound: str) -> None:
        """Catches treating the compound as one unknown name, which rejected a
        real CV for "LLM-powered" beside evidence that says "LLM"."""
        assert ViolationKind.TERM not in check(f"Built a {compound} triage flow.")

    def test_an_unclaimed_name_with_a_modifier_is_a_violation(self) -> None:
        """Catches skipping hyphenated words altogether, which would let any
        invented technology through by adding "-based"."""
        assert ViolationKind.TERM in check("Built a RabbitMQ-based triage flow.")

    def test_a_hyphen_that_is_part_of_a_name_is_not_split_off(self) -> None:
        """Catches checking only the text before any hyphen, which would pass
        "React-Native" for someone who has only claimed React."""
        assert ViolationKind.TERM in check("Built a React-Native triage app.")

    @pytest.mark.parametrize(
        ("written", "stated"), [("Pokédex", "Pokedex"), ("Pokedex", "Pokédex")]
    )
    def test_a_name_spelled_with_or_without_its_accent_passes(
        self, written: str, stated: str
    ) -> None:
        """Catches folding only one side. A real CV was rejected for "Pokédex"
        beside evidence saying "Pokedex", and the evidence was reworded to
        match rather than the check fixed."""
        block = evidence("app", f"Shipped a {stated} app.")

        assert ViolationKind.TERM not in check(
            f"Shipped the {written} app.", ids=[block.evidence_id], pack=(block,)
        )

    def test_a_count_joined_to_a_plain_word_is_not_a_technology(self) -> None:
        """Catches reading "4-team" as one unknown name because it holds a
        digit. A real CV was rejected for "21-requirement" beside evidence
        saying "21 requirements". The figure is the number check's to verify."""
        assert ViolationKind.TERM not in check("Cut manual triage 60% for a 4-team rota.")

    def test_a_count_joined_to_an_unclaimed_name_is_a_violation(self) -> None:
        """Catches forgiving every word that opens with a numeral, which would
        let any invented technology through behind a count."""
        assert ViolationKind.TERM in check("Cut manual triage 60% on a 4-RabbitMQ pool.")

    def test_an_empty_vocabulary_disables_the_check(self) -> None:
        """The citation and coverage tests pass one, and a caller that forgot
        to build it should get nothing rather than a violation per token.
        Catches a check that treats an empty set as "nothing is allowed"."""
        written = {
            "northwind": PositionBullets(
                bullets=[
                    ComposedBullet(
                        requirement_id="r1",
                        evidence_ids=[BLOCK.evidence_id],
                        text="Cut manual triage 60% on RabbitMQ.",
                    )
                ]
            )
        }

        violations = verify_prose(
            written,
            evidence={BLOCK.evidence_id: BLOCK},
            vocabulary=frozenset(),
        )

        assert [v for v in violations if v.kind is ViolationKind.TERM] == []


class TestDurations:
    def test_an_invented_duration_is_a_violation(self) -> None:
        """Never derived: computing a span from employment dates and deciding
        which jobs count is work no verifier should do, so a span the cited
        evidence does not state cannot appear."""
        assert ViolationKind.DURATION in check("Spent 3 years cutting manual triage 60%.")

    def test_a_duration_the_cited_evidence_states_passes(self) -> None:
        """The case that broke the first version of this check, found by the
        offline fixture: ``data/example/evidence/orchid.md`` writes "over two
        years", the fake composer quotes it, and a blanket ban failed a line
        quoting its own evidence verbatim. Catches a reversion to that ban,
        which would make the check fire on correct content and so get it
        switched off."""
        block = evidence("mentoring", "Onboarded four junior engineers over two years.")

        assert ViolationKind.DURATION not in check(
            "Onboarded four junior engineers over two years.",
            ids=[block.evidence_id],
            pack=(block,),
        )

    def test_a_duration_from_a_block_this_line_does_not_cite_is_a_violation(self) -> None:
        """Same rule as numbers: a line cannot borrow another employer's
        timeline. Catches a check that searches the whole pack."""
        other = evidence("mentoring", "Onboarded four junior engineers over two years.")

        assert ViolationKind.DURATION in check("Mentored engineers over two years.", pack=(other,))

    def test_a_plus_duration_is_a_violation(self) -> None:
        """ "5+ years" is the exact phrasing postings use and models echo.
        Catches a regex without the +."""
        assert ViolationKind.DURATION in check("5+ years cutting manual triage 60%.")

    def test_a_spelled_out_duration_is_a_violation(self) -> None:
        """ "over two years" dodges a digit-only regex."""
        assert ViolationKind.DURATION in check("Over two years, cut manual triage 60%.")

    def test_a_month_in_a_date_is_not_a_duration(self) -> None:
        """Catches a regex so broad it flags any mention of time."""
        assert ViolationKind.DURATION not in check("Cut manual triage 60% in 2022.")


class TestProvenance:
    def test_a_violation_names_the_position_it_came_from(self) -> None:
        """The repair cycle re-composes only failing positions. A prose
        violation with no position_id would force a whole-CV re-write."""
        written = {
            "northwind": PositionBullets(
                bullets=[
                    ComposedBullet(
                        requirement_id="r1",
                        evidence_ids=[BLOCK.evidence_id],
                        text="Cut manual triage 65%.",
                    )
                ]
            )
        }

        violations = verify_prose(written, evidence={BLOCK.evidence_id: BLOCK}, vocabulary=VOCAB)

        assert violations
        assert {v.position_id for v in violations} == {"northwind"}


def written_line(text: str) -> dict[str, PositionBullets]:
    bullet = ComposedBullet(requirement_id="r1", evidence_ids=[BLOCK.evidence_id], text=text)

    return {"northwind": PositionBullets(bullets=[bullet])}


class TestSummaryDurations:
    def test_a_span_no_bullet_states_is_a_violation(self) -> None:
        """Catches a summary that works out its own years from the employment
        dates it was shown. The id is what makes the graph rewrite it."""
        violations = verify_summary("building APIs for four years.", written_line("Built APIs."))

        assert [(v.kind, v.position_id) for v in violations] == [
            (ViolationKind.DURATION, SUMMARY_ID)
        ]

    def test_a_span_a_bullet_states_passes(self) -> None:
        """Catches a blanket ban, which fails a summary quoting its own page."""
        bullets = written_line("Mentored engineers over two years.")

        assert verify_summary("mentoring over two years.", bullets) == ()

    @pytest.mark.parametrize(
        "restated",
        ["a two-year effort.", "2 years of mentoring.", "two yrs of mentoring."],
    )
    def test_the_same_span_written_another_way_passes(self, restated: str) -> None:
        """Catches a literal string match, which fails a correct CV for
        restating its own page."""
        bullets = written_line("Mentored engineers over two years.")

        assert verify_summary(restated, bullets) == ()

    @pytest.mark.parametrize("inflated", ["2 years.", "12+ years.", "12 months."])
    def test_a_different_span_is_still_caught(self, inflated: str) -> None:
        """Catches matching inside a bigger number, dropping the plus, or
        ignoring the unit."""
        bullets = written_line("Ran the platform for 12 years.")

        assert verify_summary(inflated, bullets)

    def test_a_summary_without_a_span_passes(self) -> None:
        """Catches a check that fires on every summary."""
        assert verify_summary("building APIs.", written_line("Built APIs.")) == ()
