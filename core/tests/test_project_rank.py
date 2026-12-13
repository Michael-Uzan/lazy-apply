"""Ranking the profile's unplanned projects for a role.

The model only orders ids it was offered; everything after is code. These
tests pin the part code owns: the result is always a permutation of the
candidates, and a repeated question is never asked twice.
"""

from pathlib import Path

import pytest

from lazyapply_core.compose.base import CompositionError, ProjectDigest
from lazyapply_core.compose.cache import ProjectRankCache
from lazyapply_core.compose.fake import FakeComposer
from lazyapply_core.compose.keys import ranking_key
from lazyapply_core.compose.rank import rank_projects
from lazyapply_core.compose.schema import ProjectPick, RankedProjects
from test_compose_brief import ROLE

A = ProjectDigest(position_id="a", name="Alpha", blocks=("Alpha one [rag]",))
B = ProjectDigest(position_id="b", name="Beta", blocks=("Beta one [react]",))
C = ProjectDigest(position_id="c", name="Gamma", blocks=("Gamma one [css]",))


class _Scripted(FakeComposer):
    def __init__(self, *ids: str) -> None:
        super().__init__()
        self._ids = ids

    def rank_projects(self, role, candidates):  # type: ignore[no-untyped-def]
        self.ranks += 1
        return RankedProjects(
            order=[ProjectPick(position_id=pid, reason="because") for pid in self._ids]
        )


def test_omitted_ids_are_appended_in_candidate_order() -> None:
    """Catches a result that is only what the model named: a model that
    returns one id would silently drop every other project from the CV."""
    order = rank_projects(ROLE, (A, B, C), composer=_Scripted("c"), cache=None)

    assert order == ("c", "a", "b")


def test_an_id_that_was_not_offered_is_a_composition_error() -> None:
    """Catches trusting the model's ids: an invented project would reach the
    plan, and with it a heading nothing in the evidence supports."""
    with pytest.raises(CompositionError, match="zzz"):
        rank_projects(ROLE, (A, B), composer=_Scripted("zzz"), cache=None)


def test_a_duplicate_id_is_a_composition_error() -> None:
    """Catches a dedupe-by-accident: a repeated id would promote one project
    twice and print its heading twice."""
    with pytest.raises(CompositionError, match="twice"):
        rank_projects(ROLE, (A, B), composer=_Scripted("a", "a"), cache=None)


def test_no_candidates_means_no_call() -> None:
    """Catches paying for a ranking of nothing on a profile with no projects."""
    composer = FakeComposer()

    assert rank_projects(ROLE, (), composer=composer, cache=None) == ()
    assert composer.ranks == 0


def test_the_second_identical_call_is_served_from_cache(tmp_path: Path) -> None:
    """Catches a ranking that is re-asked every run: the model is not a pure
    function, so two runs of one role could order the projects differently
    and print two different CVs."""
    composer = FakeComposer()
    cache = ProjectRankCache(tmp_path)

    first = rank_projects(ROLE, (A, B, C), composer=composer, cache=cache)
    second = rank_projects(ROLE, (A, B, C), composer=composer, cache=cache)

    assert first == second
    assert composer.ranks == 1


def test_the_key_changes_when_a_project_block_changes() -> None:
    """Catches a key built from ids alone: rewording a project's evidence
    must re-ask, or the cached order describes work that is no longer there."""
    reworded = A.model_copy(update={"blocks": ("Alpha one [rag, embeddings]",)})

    assert ranking_key("r", (A, B), model_id="m") != ranking_key("r", (reworded, B), model_id="m")
