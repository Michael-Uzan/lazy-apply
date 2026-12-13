"""The revision eval: every legal move on a real example CV, run offline."""

from pathlib import Path

import pytest

from lazyapply_core.cli._eval_revise import measure_revisions
from lazyapply_core.compose.revise.refused import RevisionRefused
from lazyapply_core.config import REPO_ROOT, load_settings
from lazyapply_core.evals.golden import load_golden


@pytest.fixture
def settings(seeded_cache: Path):
    return load_settings(REPO_ROOT / "data/example", seeded_cache)


def test_every_legal_move_on_the_example_cvs_passes(settings) -> None:
    """Catches a menu offering a move that breaks the page: each offered move
    must come back one page, every line cited, and a repeat must be free."""
    metrics = measure_revisions(load_golden().cv_cases, settings)

    assert metrics
    for item in metrics:
        assert item.tried > 0, item.role
        assert item.refused == (), item.refused
        assert item.uncited == 0
        assert item.repeat_hit is True


def test_a_refused_move_is_reported_not_swallowed(settings, monkeypatch) -> None:
    """Catches a harness that catches every error and so can never fail: the
    eval exists to say the menu and the service have drifted apart."""

    def refuse(*args, **kwargs):
        raise RevisionRefused("nope")

    monkeypatch.setattr("lazyapply_core.cli._eval_revise.revise_cv", refuse)

    metrics = measure_revisions(load_golden().cv_cases, settings)

    assert all(item.refused for item in metrics if item.tried)
