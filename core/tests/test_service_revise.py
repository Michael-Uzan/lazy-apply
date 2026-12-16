"""`revise_cv`, `undo_cv` and `available_moves` on the committed example.

Every test starts from a real CV: the strong-match posting composed offline and
stored, so what is revised is what ``lazyapply cv`` would have written. The
composer counts its calls, because "no model call" is half of what these
functions promise.
"""

import dataclasses
from pathlib import Path

import pytest

from lazyapply_core.cli._shared import current_month
from lazyapply_core.compose.render import loop
from lazyapply_core.compose.revise.refused import RevisionRefused
from lazyapply_core.domain import Move, Revision, Target, TargetKind, Violation, ViolationKind
from lazyapply_core.service import (
    Deps,
    FitCheck,
    Moves,
    available_moves,
    generate_cv,
    redo_cv,
    revise_cv,
    undo_cv,
)
from service_fixtures import EXAMPLE, CountingComposer, fit_for


class Started:
    """A stored CV, and the objects every revision call needs."""

    def __init__(self, cache: Path) -> None:
        self.fit: FitCheck
        self.deps: Deps
        self.composer: CountingComposer
        self.fit, self.deps, self.composer = fit_for(EXAMPLE, cache, "strong-match.txt")
        self.key = generate_cv(self.fit, deps=self.deps, now=current_month()).plan_key

    def revise(self, revision: Revision):
        return revise_cv(
            self.key,
            revision,
            profile=self.fit.profile,
            evidence=self.fit.evidence,
            deps=self.deps,
        )

    def undo(self):
        return undo_cv(self.key, deps=self.deps)

    def redo(self):
        return redo_cv(self.key, deps=self.deps)

    def moves(self) -> Moves:
        return available_moves(
            self.key, profile=self.fit.profile, evidence=self.fit.evidence, deps=self.deps
        )

    def current(self) -> int:
        stored = self.deps.cvs.get(self.key)
        assert stored is not None
        return stored.version

    def bullet(self, move: Move, *, term: str | None = None, job: int = 0) -> Revision:
        """A revision of the first line of the ``job``-th employer."""
        stored = self.deps.cvs.get(self.key)
        assert stored is not None
        first = stored.content.experience[job].bullets[0]
        position = self.fit.evidence[first.evidence_ids[0]].position_id
        target = Target(kind=TargetKind.BULLET, position_id=position, index=0)

        return Revision(target=target, move=move, term=term)

    def calls(self) -> int:
        return self.composer.revisions


@pytest.fixture
def started(seeded_cache: Path) -> Started:
    return Started(seeded_cache)


def test_a_revision_is_a_new_version_and_the_old_one_stays(started: Started) -> None:
    """Catches a revision that overwrites version 1: undo would then have
    nothing to go back to, and the owner's 'inspect it by hand' promise breaks."""
    first = started.deps.cvs.get(started.key)
    assert first is not None

    revised = started.revise(started.bullet(Move.SHORTER))

    assert revised.version == 2
    assert started.current() == 2
    assert started.deps.cvs.get(started.key, 1) == first
    assert revised.pdf != first.pdf
    assert started.deps.cvs.get(started.key, 2).content == revised.content


def test_undo_restores_the_first_pdf_byte_for_byte(started: Started) -> None:
    """Catches an undo that re-renders: a re-render could differ in a byte, and
    'undo' that returns a different file is not undo."""
    first = started.deps.cvs.get(started.key)
    assert first is not None
    started.revise(started.bullet(Move.SHORTER))

    restored = started.undo()

    assert restored.pdf == first.pdf
    assert started.current() == 1


def test_undo_with_nothing_before_it_is_refused(started: Started) -> None:
    """Catches an undo at version 1 that checks out version 0 and crashes, or
    silently succeeds."""
    with pytest.raises(RevisionRefused, match="nothing to undo"):
        started.undo()

    assert started.current() == 1


def test_undo_after_a_branch_goes_back_to_the_version_it_was_revised_from(
    started: Started,
) -> None:
    """Catches undo as 'current minus one'. After v1 -> v2 -> undo -> v3, minus
    one is v2: the revision the user already took back."""
    started.revise(started.bullet(Move.SHORTER))
    started.undo()
    started.revise(started.bullet(Move.REGENERATE))

    assert started.current() == 3

    started.undo()

    assert started.current() == 1
    assert started.deps.cvs.versions(started.key) == (1, 2, 3)


def test_a_repeated_move_makes_no_model_call(started: Started) -> None:
    """Catches a revision cache that is never written, or written under a key
    the second ask does not reproduce."""
    revision = started.bullet(Move.REGENERATE)
    started.revise(revision)
    after_first = started.calls()
    started.undo()

    again = started.revise(revision)

    assert after_first >= 1
    assert started.calls() == after_first
    assert again.reused is True


def test_drop_makes_no_model_call(started: Started) -> None:
    """Catches a drop routed through the composer."""
    moves = started.moves()
    droppable = next(
        t for t in moves.targets if t.target.kind is TargetKind.BULLET and Move.DROP in t.moves
    )

    revised = started.revise(Revision(target=droppable.target, move=Move.DROP))

    assert started.calls() == 0
    assert revised.reused is False
    assert (
        len(revised.content.all_bullets)
        == len(started.deps.cvs.get(started.key, 1).content.all_bullets) - 1
    )


def test_a_refused_revision_leaves_current_where_it_was(started: Started) -> None:
    """Catches a store written before the checks finish: a refusal that left a
    half-made version 2 current would show the user a CV nobody approved."""
    bad = started.bullet(Move.EMPHASIZE, term="cobol")

    with pytest.raises(RevisionRefused, match="cobol"):
        started.revise(bad)

    assert started.current() == 1
    assert started.deps.cvs.versions(started.key) == (1,)


def test_a_move_that_will_not_fit_the_page_is_refused_and_stores_nothing(
    started: Started, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Catches a revision stored after the trim loop gave up. The PDF would be
    two pages, the verdict 'one page', and nothing would say so."""
    real = loop.render_to_fit

    def too_long(*args, **kwargs):
        result = real(*args, **kwargs)
        overflow = Violation(kind=ViolationKind.PAGE_COUNT, detail="the page runs to two")
        return dataclasses.replace(result, violations=(overflow,))

    monkeypatch.setattr(loop, "render_to_fit", too_long)

    with pytest.raises(RevisionRefused, match="one page"):
        started.revise(started.bullet(Move.REGENERATE))

    assert started.deps.cvs.versions(started.key) == (1,)


def test_the_cap_refuses_a_revision_but_not_an_undo(
    started: Started, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Catches an undo that counts toward the cap, which would lock a user out
    of going back at exactly the moment they most need to."""
    monkeypatch.setattr("lazyapply_core.service.revise.MAX_REVISIONS_PER_CV", 1)
    started.revise(started.bullet(Move.SHORTER))

    with pytest.raises(RevisionRefused, match="at most 1"):
        started.revise(started.bullet(Move.REGENERATE))

    started.undo()

    assert started.current() == 1


def test_the_cap_counts_abandoned_branches(
    started: Started, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Catches a cap read from the current version number: undoing and
    revising again would then be a way to run past it for ever."""
    monkeypatch.setattr("lazyapply_core.service.revise.MAX_REVISIONS_PER_CV", 1)
    started.revise(started.bullet(Move.SHORTER))
    started.undo()

    with pytest.raises(RevisionRefused, match="at most 1"):
        started.revise(started.bullet(Move.REGENERATE))


def test_an_unknown_key_says_to_generate_the_cv_again(started: Started) -> None:
    """Catches a crash on a CV stored before provenance existed. The store
    reads one as a miss, so the caller sees the same plain line."""
    with pytest.raises(RevisionRefused, match="generate"):
        revise_cv(
            "no-such-key",
            started.bullet(Move.SHORTER),
            profile=started.fit.profile,
            evidence=started.fit.evidence,
            deps=started.deps,
        )


def test_evidence_that_changed_since_the_cv_was_written_is_refused(started: Started) -> None:
    """Catches a KeyError from a cited block that has since been deleted: the
    CV cites a block the pack no longer has, which is a stale CV, not a bug."""
    shrunk = {
        k: v for k, v in started.fit.evidence.items() if k != next(iter(started.fit.evidence))
    }
    stored = started.deps.cvs.get(started.key)
    assert stored is not None
    gone = stored.content.experience[0].bullets[0].evidence_ids[0]
    shrunk = {k: v for k, v in started.fit.evidence.items() if k != gone}

    with pytest.raises(RevisionRefused, match="generate"):
        revise_cv(
            started.key,
            started.bullet(Move.SHORTER),
            profile=started.fit.profile,
            evidence=shrunk,
            deps=started.deps,
        )


def test_available_moves_makes_no_model_call(started: Started) -> None:
    """Catches a menu that asks a model: it is drawn on every page load."""
    before = started.calls()

    moves = started.moves()

    assert started.calls() == before
    assert moves.suggestions
    kinds = {t.target.kind for t in moves.targets}
    assert kinds == {TargetKind.SUMMARY, TargetKind.BULLET, TargetKind.PROJECT}


def test_the_menu_never_offers_a_move_the_service_would_refuse(
    started: Started, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Catches a menu and a service that disagree: a button that only ever
    produces an error. Every offered move is run, and none may be refused.
    The cap is lifted: every run is undone, and undone versions still count."""
    monkeypatch.setattr("lazyapply_core.service.revise.MAX_REVISIONS_PER_CV", 10_000)
    moves = started.moves()
    offered = [
        Revision(
            target=item.target,
            move=move,
            term=item.terms.allowed[0] if move is Move.EMPHASIZE and item.terms else None,
        )
        for item in moves.targets
        for move in item.moves
    ]

    assert offered
    for revision in offered:
        started.revise(revision)
        started.undo()


def test_every_suggestion_is_a_move_the_service_accepts(
    started: Started, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Catches suggestions built apart from the term list: the greyed-out list
    and the button list must not disagree."""
    monkeypatch.setattr("lazyapply_core.service.revise.MAX_REVISIONS_PER_CV", 10_000)
    suggestions = started.moves().suggestions

    assert suggestions
    for suggestion in suggestions:
        started.revise(suggestion.revision)
        started.undo()


def test_a_trim_that_costs_the_page_a_must_have_is_refused(
    started: Started, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Catches coverage checked only before the render. The trim loop drops
    lines to fit, and a page that lost its only showing of a must-have in that
    loop would be stored with a verdict it no longer justifies."""
    real = loop.render_to_fit
    first_job = started.deps.cvs.get(started.key).content.experience[0].label

    def trims_the_wrong_line(*args, **kwargs):
        result = real(*args, **kwargs)
        thinner = tuple(
            entry.model_copy(update={"bullets": entry.bullets[1:]})
            if entry.label == first_job
            else entry
            for entry in result.content.experience
        )
        return dataclasses.replace(
            result, content=result.content.model_copy(update={"experience": thinner})
        )

    monkeypatch.setattr(loop, "render_to_fit", trims_the_wrong_line)

    with pytest.raises(RevisionRefused, match="unanswered"):
        started.revise(started.bullet(Move.SHORTER))

    assert started.deps.cvs.versions(started.key) == (1,)


def test_redo_goes_forward_to_the_version_undone(started: Started) -> None:
    """Catches a redo that re-renders or re-composes: like undo, redo that
    hands back a different file is not redo."""
    revised = started.revise(started.bullet(Move.SHORTER))
    started.undo()

    started.redo()

    assert started.current() == 2
    stored = started.deps.cvs.get(started.key)
    assert stored is not None
    assert stored.pdf == revised.pdf


def test_redo_after_a_branch_takes_the_newest_branch(started: Started) -> None:
    """Catches redo as 'current plus one', the mirror of the undo test above.
    After v1 -> v2, undo, v3, undo, plus one is v2: the revision the user
    abandoned when they made v3."""
    started.revise(started.bullet(Move.SHORTER))
    started.undo()
    started.revise(started.bullet(Move.REGENERATE))
    started.undo()

    started.redo()

    assert started.current() == 3


def test_redo_walks_a_chain_one_step_at_a_time(started: Started) -> None:
    """Catches a redo that jumps to the newest version anywhere in the tree
    instead of the newest child of the live one: from v1 in v1 -> v2 -> v3,
    one redo is v2, not v3."""
    started.revise(started.bullet(Move.SHORTER))
    started.revise(started.bullet(Move.REGENERATE))
    started.undo()
    started.undo()

    started.redo()
    assert started.current() == 2
    started.redo()
    assert started.current() == 3


def test_redo_at_the_newest_version_is_refused(started: Started) -> None:
    """Catches a redo with nothing ahead of it that crashes on a missing
    version or silently succeeds, so the key would look broken."""
    started.revise(started.bullet(Move.SHORTER))

    with pytest.raises(RevisionRefused, match="nothing to redo"):
        started.redo()

    assert started.current() == 2


def test_redo_makes_no_model_call(started: Started) -> None:
    """Catches a redo implemented as 'revise again': the TUI promises redo
    is instant, and it is read from the manifests, so it survives a restart."""
    started.revise(started.bullet(Move.SHORTER))
    started.undo()
    calls = started.calls()

    started.redo()

    assert started.calls() == calls
