"""One move on a stored page: what is asked, what is refused, what is free.

The page is the real strong-match CV composed offline. The composers here are
small stand-ins that answer a fixed line, because the refusals under test are
about what a *model* might answer, and the offline fake never answers wrongly.
"""

from pathlib import Path
from typing import Any

import pytest

from lazyapply_core.compose.cache import RevisionCache
from lazyapply_core.compose.fake import FakeComposer
from lazyapply_core.compose.revise.refused import RevisionRefused
from lazyapply_core.compose.revise.run import Materials, revise_content
from lazyapply_core.compose.schema import ComposedBullet, ComposedSummary
from lazyapply_core.domain import Evidence, Move, Revision, Target, TargetKind

NORTHWIND = "northwind-trading"
ORCHID = "orchid-labs"
LAZY = "lazy-apply"


def bullet(position: str, index: int) -> Target:
    return Target(kind=TargetKind.BULLET, position_id=position, index=index)


class Scripted:
    """A composer that answers one fixed bullet and counts how often it is asked."""

    def __init__(self, answer: ComposedBullet | None = None, summary: str = "Rewritten.") -> None:
        self.answer = answer
        self.summary = summary
        self.bullet_calls = 0
        self.summary_calls = 0
        self.seen_cited: tuple[Evidence, ...] = ()

    @property
    def model_id(self) -> str:
        return "scripted"

    def revise_bullet(self, move: Move, **kwargs: Any) -> ComposedBullet:
        self.bullet_calls += 1
        self.seen_cited = kwargs["cited"]
        assert self.answer is not None
        return self.answer

    def revise_summary(self, move: Move, **kwargs: Any) -> ComposedSummary:
        self.summary_calls += 1
        return ComposedSummary(text=self.summary)


def materials(
    fixtures: dict[str, Any],
    tmp_path: Path,
    composer: Any,
    *,
    others: tuple[Evidence, ...] = (),
    opening: str = "",
) -> Materials:
    return Materials(
        role=fixtures["role"],
        profile=fixtures["profile"],
        evidence=fixtures["by_id"],
        composer=composer,
        cache=RevisionCache(tmp_path / "revisions"),
        opening=opening,
        other_blocks=lambda requirement_id, position_id, taken: others,
    )


def answer(fixtures: dict[str, Any], text: str, evidence_id: str, *, index: int = 2) -> Any:
    line = fixtures["content"].experience[0].bullets[index]
    return ComposedBullet(requirement_id=line.requirement_id, evidence_ids=[evidence_id], text=text)


def test_a_shorter_bullet_changes_that_line_and_nothing_else(
    content_fixtures: dict[str, Any], tmp_path: Path
) -> None:
    """Catches a move that rebuilds the page from the model's answer, or edits
    the wrong index: every other line, and every heading, must be untouched."""
    content = content_fixtures["content"]
    composer = FakeComposer()
    revision = Revision(target=bullet(NORTHWIND, 2), move=Move.SHORTER)

    revised = revise_content(
        content, revision, materials=materials(content_fixtures, tmp_path, composer)
    )

    before, after = content.experience[0].bullets, revised.content.experience[0].bullets
    assert after[2].text != before[2].text
    assert len(after[2].text) < len(before[2].text)
    assert after[:2] + after[3:] == before[:2] + before[3:]
    assert revised.content.experience[1:] == content.experience[1:]
    assert composer.revisions == 1


def test_repeating_a_move_after_it_was_stored_makes_no_call(
    content_fixtures: dict[str, Any], tmp_path: Path
) -> None:
    """Catches a cache that is written but never read, or keyed on something
    the second ask does not share: repeating a move is meant to be free."""
    content = content_fixtures["content"]
    revision = Revision(target=bullet(NORTHWIND, 2), move=Move.REGENERATE)
    first_composer = FakeComposer()
    first = revise_content(
        content, revision, materials=materials(content_fixtures, tmp_path, first_composer)
    )
    for key, written in first.bullets.items():
        RevisionCache(tmp_path / "revisions").put_bullet(key, written)

    second_composer = FakeComposer()
    second = revise_content(
        content, revision, materials=materials(content_fixtures, tmp_path, second_composer)
    )

    assert first.bullets and not first.cached
    assert second.cached
    assert second_composer.revisions == 0
    assert second.content == first.content


def test_a_revised_line_citing_a_block_it_was_not_shown_is_refused(
    content_fixtures: dict[str, Any], tmp_path: Path
) -> None:
    """Catches a service that runs only ``verify_content``. The other
    employer's block exists, so every existence check passes; only the
    offered-set check sees that this line was never shown it."""
    elsewhere = "ev_orchid__python-etl-for-clinical-data"
    composer = Scripted(answer(content_fixtures, "Built the ingestion pipeline.", elsewhere))
    revision = Revision(target=bullet(NORTHWIND, 2), move=Move.REGENERATE)

    with pytest.raises(RevisionRefused, match="not shown"):
        revise_content(
            content_fixtures["content"],
            revision,
            materials=materials(content_fixtures, tmp_path, composer),
        )


def test_a_revised_line_with_a_new_number_is_refused(
    content_fixtures: dict[str, Any], tmp_path: Path
) -> None:
    """Catches skipping the prose checks on a revision. A shorter line that
    gains '99%' is the Evidence-says-60-the-CV-says-65 failure the whole
    system exists to stop."""
    cited = content_fixtures["content"].experience[0].bullets[2].evidence_ids[0]
    composer = Scripted(answer(content_fixtures, "Cut latency by 99%.", cited))
    revision = Revision(target=bullet(NORTHWIND, 2), move=Move.SHORTER)

    with pytest.raises(RevisionRefused, match="99"):
        revise_content(
            content_fixtures["content"],
            revision,
            materials=materials(content_fixtures, tmp_path, composer),
        )


def test_emphasize_with_a_term_off_the_list_is_refused_before_any_call(
    content_fixtures: dict[str, Any], tmp_path: Path
) -> None:
    """Catches a term check that runs after the model call, which would pay
    for an instruction the menu never offered."""
    composer = Scripted()
    revision = Revision(target=bullet(NORTHWIND, 2), move=Move.EMPHASIZE, term="cobol")

    with pytest.raises(RevisionRefused, match="cobol"):
        revise_content(
            content_fixtures["content"],
            revision,
            materials=materials(content_fixtures, tmp_path, composer),
        )

    assert composer.bullet_calls == 0


def test_drop_removes_the_line_and_makes_no_call(
    content_fixtures: dict[str, Any], tmp_path: Path
) -> None:
    """Catches a drop that asks a model to 'remove' a line: it is code on a
    tuple, and a call would be money for nothing."""
    content = content_fixtures["content"]
    composer = Scripted()
    revision = Revision(target=bullet(ORCHID, 1), move=Move.DROP)

    revised = revise_content(
        content, revision, materials=materials(content_fixtures, tmp_path, composer)
    )

    assert len(revised.content.experience[1].bullets) == 1
    assert composer.bullet_calls == composer.summary_calls == 0


def test_dropping_the_only_line_behind_a_must_have_is_refused(
    content_fixtures: dict[str, Any], tmp_path: Path
) -> None:
    """Catches a drop that never asks coverage. The page would keep a verdict
    its evidence no longer shows, and says nothing about it."""
    composer = Scripted()
    revision = Revision(target=bullet(ORCHID, 0), move=Move.DROP)

    with pytest.raises(RevisionRefused, match="postgres"):
        revise_content(
            content_fixtures["content"],
            revision,
            materials=materials(content_fixtures, tmp_path, composer),
        )


def test_dropping_a_must_have_that_another_line_still_answers_is_allowed(
    content_fixtures: dict[str, Any], tmp_path: Path
) -> None:
    """Catches coverage judged per line instead of per requirement: the
    project's line answers architecture_ownership, and so does Northwind's, so
    the project may go."""
    revision = Revision(target=Target(kind=TargetKind.PROJECT, position_id=LAZY), move=Move.DROP)

    revised = revise_content(
        content_fixtures["content"],
        revision,
        materials=materials(content_fixtures, tmp_path, Scripted()),
    )

    assert revised.content.projects == ()


def test_dropping_a_jobs_only_line_is_refused(
    content_fixtures: dict[str, Any], tmp_path: Path
) -> None:
    """Catches a drop that leaves a gap in the work history: ``drop_bullet``
    removes an entry left empty, which for a job is a missing employer."""
    content = content_fixtures["content"]
    job = content.experience[1].model_copy(update={"bullets": content.experience[1].bullets[:1]})
    narrow = content.model_copy(update={"experience": (content.experience[0], job)})
    revision = Revision(target=bullet(ORCHID, 0), move=Move.DROP)

    with pytest.raises(RevisionRefused, match="only line"):
        revise_content(
            narrow, revision, materials=materials(content_fixtures, tmp_path, Scripted())
        )


def test_a_project_target_naming_a_job_is_refused(
    content_fixtures: dict[str, Any], tmp_path: Path
) -> None:
    """Catches ``drop_project`` trusting the position id: ``Target`` accepts any
    id, and 'project:orchid-labs' would delete an employer."""
    revision = Revision(target=Target(kind=TargetKind.PROJECT, position_id=ORCHID), move=Move.DROP)

    with pytest.raises(RevisionRefused, match="not a project"):
        revise_content(
            content_fixtures["content"],
            revision,
            materials=materials(content_fixtures, tmp_path, Scripted()),
        )


def test_a_bullet_index_past_the_end_is_refused_in_plain_words(
    content_fixtures: dict[str, Any], tmp_path: Path
) -> None:
    """Catches an IndexError escaping to the caller as a traceback."""
    revision = Revision(target=bullet(NORTHWIND, 40), move=Move.SHORTER)

    with pytest.raises(RevisionRefused, match="no line 40"):
        revise_content(
            content_fixtures["content"],
            revision,
            materials=materials(content_fixtures, tmp_path, Scripted()),
        )


def test_different_example_is_shown_the_blocks_code_chose(
    content_fixtures: dict[str, Any], tmp_path: Path
) -> None:
    """Catches DIFFERENT_EXAMPLE reusing the cited block, which would make it
    REGENERATE under another name. The model is shown what code picked."""
    other = content_fixtures["by_id"]["ev_northwind__event-driven-order-pipeline"]
    composer = Scripted(
        answer(content_fixtures, "Replaced a nightly batch job.", other.evidence_id)
    )
    revision = Revision(target=bullet(NORTHWIND, 2), move=Move.DIFFERENT_EXAMPLE)

    revised = revise_content(
        content_fixtures["content"],
        revision,
        materials=materials(content_fixtures, tmp_path, composer, others=(other,)),
    )

    assert composer.seen_cited == (other,)
    assert revised.content.experience[0].bullets[2].evidence_ids == (other.evidence_id,)


def test_different_example_with_nothing_else_to_show_is_refused(
    content_fixtures: dict[str, Any], tmp_path: Path
) -> None:
    """Catches an empty offered set reaching the model, which would then have
    nothing to cite and fail later with a less legible message."""
    composer = Scripted()
    revision = Revision(target=bullet(NORTHWIND, 2), move=Move.DIFFERENT_EXAMPLE)

    with pytest.raises(RevisionRefused, match="no other"):
        revise_content(
            content_fixtures["content"],
            revision,
            materials=materials(content_fixtures, tmp_path, composer),
        )

    assert composer.bullet_calls == 0


def test_a_summary_that_leans_on_a_dropped_line_is_rewritten(
    content_fixtures: dict[str, Any], tmp_path: Path
) -> None:
    """Catches leaving a summary that still promises a span only the dropped
    line stated. The summary is checked, and rewritten only because it failed."""
    content = content_fixtures["content"]
    orchid = content.experience[1]
    mentoring = orchid.bullets[1].model_copy(
        update={"text": "Onboarded four engineers over two years."}
    )
    changed = content.model_copy(
        update={
            "summary": "Mentored teams over two years.",
            "experience": (
                content.experience[0],
                orchid.model_copy(update={"bullets": (orchid.bullets[0], mentoring)}),
            ),
        }
    )
    composer = Scripted(summary="Built products across the stack.")
    revision = Revision(target=bullet(ORCHID, 1), move=Move.DROP)

    revised = revise_content(
        changed, revision, materials=materials(content_fixtures, tmp_path, composer)
    )

    assert revised.content.summary == "Built products across the stack."
    assert composer.summary_calls == 1


def test_a_summary_that_still_holds_is_left_alone(
    content_fixtures: dict[str, Any], tmp_path: Path
) -> None:
    """Catches rewriting the summary on every bullet move, which would cost a
    call each time and change prose the user did not touch."""
    composer = Scripted()
    revision = Revision(target=bullet(ORCHID, 1), move=Move.DROP)

    revised = revise_content(
        content_fixtures["content"],
        revision,
        materials=materials(content_fixtures, tmp_path, composer),
    )

    assert revised.content.summary == content_fixtures["content"].summary
    assert composer.summary_calls == 0


def test_a_summary_move_keeps_the_opening_code_wrote(
    content_fixtures: dict[str, Any], tmp_path: Path
) -> None:
    """Catches a summary revision that hands the model, or takes back, the
    opening: the declared years are code's, and only the part after it is
    written."""
    opening = "Full-Stack Engineer with 6+ years of experience"
    content = content_fixtures["content"].model_copy(
        update={"summary": f"{opening}. Built things."}
    )
    composer = Scripted(summary="Shipped dashboards.")
    revision = Revision(target=Target(kind=TargetKind.SUMMARY), move=Move.REGENERATE)

    revised = revise_content(
        content,
        revision,
        materials=materials(content_fixtures, tmp_path, composer, opening=opening),
    )

    assert revised.content.summary == f"{opening}. Shipped dashboards."


def test_a_summary_claiming_a_span_no_line_states_is_refused(
    content_fixtures: dict[str, Any], tmp_path: Path
) -> None:
    """Catches skipping the duration check on a revised summary: a model
    asked to emphasise a skill will happily add 'ten years of'."""
    composer = Scripted(summary="Ten years of React work.")
    revision = Revision(target=Target(kind=TargetKind.SUMMARY), move=Move.REGENERATE)

    with pytest.raises(RevisionRefused, match="duration"):
        revise_content(
            content_fixtures["content"],
            revision,
            materials=materials(content_fixtures, tmp_path, composer),
        )


class TestOmit:
    """A phrase taken out of the summary, and only the summary."""

    PHRASE = "Google Cloud Platform"
    SUMMARY = "Engineer on Google Cloud Platform. Ships services."

    def _setup(self, fixtures: dict[str, Any]) -> tuple[dict[str, Any], Any]:
        profile = fixtures["profile"].model_copy(update={"stack": (self.PHRASE,)})
        content = fixtures["content"].model_copy(update={"summary": self.SUMMARY})

        return {**fixtures, "profile": profile}, content

    def _omit(self, phrase: str) -> Revision:
        return Revision(target=Target(kind=TargetKind.SUMMARY), move=Move.OMIT, term=phrase)

    def test_omit_changes_the_summary_and_nothing_else(
        self, content_fixtures: dict[str, Any], tmp_path: Path
    ) -> None:
        """Catches an omit that rebuilds the page: the bullets and headings
        are not its to touch, even where they name the phrase."""
        fixtures, content = self._setup(content_fixtures)

        revised = revise_content(
            content,
            self._omit(self.PHRASE),
            materials=materials(fixtures, tmp_path, FakeComposer()),
        )

        assert revised.content.summary == "Engineer on. Ships services."
        assert revised.content.model_copy(update={"summary": content.summary}) == content

    def test_a_phrase_not_on_the_list_is_refused_before_any_call(
        self, content_fixtures: dict[str, Any], tmp_path: Path
    ) -> None:
        """Catches skipping the list: a free phrase is a free instruction to a
        model, and a refusal that came after the call would still cost it."""
        fixtures, content = self._setup(content_fixtures)
        composer = Scripted()

        with pytest.raises(RevisionRefused, match="Kubernetes"):
            revise_content(
                content,
                self._omit("Kubernetes"),
                materials=materials(fixtures, tmp_path, composer),
            )

        assert composer.summary_calls == 0

    def test_a_rewrite_that_keeps_the_phrase_is_refused(
        self, content_fixtures: dict[str, Any], tmp_path: Path
    ) -> None:
        """Catches trusting the model: an answer that still names the phrase
        has done nothing, and must not be stored as a new version."""
        fixtures, content = self._setup(content_fixtures)
        composer = Scripted(summary="Engineer on Google Cloud Platform.")

        with pytest.raises(RevisionRefused, match="still names"):
            revise_content(
                content,
                self._omit(self.PHRASE),
                materials=materials(fixtures, tmp_path, composer),
            )

    def test_the_declared_opening_is_never_rewritten(
        self, content_fixtures: dict[str, Any], tmp_path: Path
    ) -> None:
        """Catches an omit that hands the model the opening: it is code's
        declared words, and the revised summary must still begin with it."""
        fixtures, content = self._setup(content_fixtures)
        content = content.model_copy(update={"summary": f"Staff engineer. {self.SUMMARY}"})

        revised = revise_content(
            content,
            self._omit(self.PHRASE),
            materials=materials(
                fixtures, tmp_path, Scripted(summary="Ships services."), opening="Staff engineer."
            ),
        )

        assert revised.content.summary.startswith("Staff engineer.")
        assert self.PHRASE not in revised.content.summary
