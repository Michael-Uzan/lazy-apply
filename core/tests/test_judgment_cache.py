"""The same question to the judge must get the same answer.

The judge cites different evidence from one call to the next, and the cited
evidence decides the plan, so the plan_key, so whether a finished CV can be
reused. Four runs of one posting once produced four keys.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from lazyapply_core.config import Settings
from lazyapply_core.domain import MatchStatus
from lazyapply_core.evaluate import build_evaluator
from lazyapply_core.evaluate.cache import CachingEvaluator
from lazyapply_core.evaluate.fake import FakeEvaluator, OverlapEvaluator
from lazyapply_core.evaluate.schema import Judgment
from lazyapply_core.evaluate.verifier import CitationError
from test_evaluate_engine import PACK, PROFILE, judged

GROUNDED = Judgment(matches=[judged("a", MatchStatus.STRONG, "ev_test__one")])
OTHER = Judgment(matches=[judged("a", MatchStatus.PARTIAL, "ev_test__one")])


def caching(inner: FakeEvaluator, directory: Path, model: str = "model-a") -> CachingEvaluator:
    return CachingEvaluator(inner, directory=directory, model_id=model)


def test_a_second_identical_check_does_not_ask_again(tmp_path: Path) -> None:
    """Catches a cache held in memory: every command is its own process, so
    the second run would pay again and could answer differently."""
    first = caching(FakeEvaluator(GROUNDED), tmp_path).judge(PACK, PROFILE)
    inner = FakeEvaluator(OTHER)

    second = caching(inner, tmp_path).judge(PACK, PROFILE)

    assert second == first
    assert inner.calls == 0


def test_changed_facts_are_judged_again(tmp_path: Path) -> None:
    """Catches a key built from the role id alone, which would keep an old
    verdict after profile.json or the evidence changed."""
    caching(FakeEvaluator(GROUNDED), tmp_path).judge(PACK, PROFILE)
    inner = FakeEvaluator(GROUNDED)

    caching(inner, tmp_path).judge(PACK, PROFILE.model_copy(update={"location": "Porto"}))

    assert inner.calls == 1


def test_another_model_is_judged_again(tmp_path: Path) -> None:
    """Catches a key that omits the model, so switching it changes nothing."""
    caching(FakeEvaluator(GROUNDED), tmp_path).judge(PACK, PROFILE)
    inner = FakeEvaluator(GROUNDED)

    caching(inner, tmp_path, model="model-b").judge(PACK, PROFILE)

    assert inner.calls == 1


def test_an_ungrounded_judgment_is_never_stored(tmp_path: Path) -> None:
    """Catches storing before verifying, which would turn one bad answer into
    a posting that fails forever."""
    invented = Judgment(matches=[judged("a", MatchStatus.STRONG, "ev_test__invented")])
    with pytest.raises(CitationError):
        caching(FakeEvaluator(invented), tmp_path).judge(PACK, PROFILE)
    inner = FakeEvaluator(GROUNDED)

    caching(inner, tmp_path).judge(PACK, PROFILE)

    assert inner.calls == 1


def test_a_half_written_file_is_a_miss(tmp_path: Path) -> None:
    """Catches an interrupted write becoming a crash on every later run."""
    caching(FakeEvaluator(GROUNDED), tmp_path).judge(PACK, PROFILE)
    next(tmp_path.glob("*.json")).write_bytes(b"\xff{")
    inner = FakeEvaluator(GROUNDED)

    caching(inner, tmp_path).judge(PACK, PROFILE)

    assert inner.calls == 1


class TestBuildEvaluator:
    def test_the_real_judge_is_cached_by_default(self, tmp_path: Path) -> None:
        """Catches a cache that exists but that no command is wired to."""
        settings = Settings(anthropic_api_key="test-key", cache_dir=tmp_path)

        assert isinstance(build_evaluator(settings), CachingEvaluator)

    def test_an_eval_can_ask_for_a_fresh_judgment(self, tmp_path: Path) -> None:
        """Catches an eval that scores yesterday's answer instead of the
        model as it behaves now."""
        settings = Settings(anthropic_api_key="test-key", cache_dir=tmp_path)

        assert not isinstance(build_evaluator(settings, cached=False), CachingEvaluator)

    def test_the_fake_is_never_cached(self, tmp_path: Path) -> None:
        """Catches word-overlap judgments written where a real run would read
        them back as the model's."""
        settings = Settings(cache_dir=tmp_path)

        assert isinstance(build_evaluator(settings, fake=True), OverlapEvaluator)
