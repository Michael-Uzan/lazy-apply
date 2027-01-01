"""Every cache that avoids a Claude call says so in the usage log.

Only the embedding cache did. A warm run reused an extraction, a judgment and
a whole CV, and ``lazyapply cost`` reported $0.0000 saved.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from conftest import NOW
from lazyapply_core.compose.cache import BulletCache
from lazyapply_core.compose.fake import FakeComposer
from lazyapply_core.compose.pipeline import compose_cv
from lazyapply_core.compose.store import CvStore
from lazyapply_core.domain import MatchStatus
from lazyapply_core.embed.tokens import estimate_tokens
from lazyapply_core.evaluate.cache import CachingEvaluator
from lazyapply_core.evaluate.fake import FakeEvaluator
from lazyapply_core.evaluate.schema import Judgment
from lazyapply_core.models import VERSIONS
from lazyapply_core.retrieve.claude import ClaudeExtractor
from lazyapply_core.retrieve.fake import canned_extractor
from lazyapply_core.retrieve.prompts import EXTRACTION_SYSTEM, EXTRACTION_USER
from lazyapply_core.retrieve.requirements import extract_role
from lazyapply_core.retrieve.schema import ExtractedRole
from lazyapply_core.telemetry import Run, Usage, summarise
from test_evaluate_engine import PACK, PROFILE, judged

POSTING = "Senior engineer. You must have built React applications in production."


class Recording:
    def __init__(self) -> None:
        self.events: list[Usage] = []

    def record(self, event: Usage) -> None:
        self.events.append(event)


def test_a_reused_extraction_is_logged(tmp_path: Path) -> None:
    """Catches a cache read that returns early and records nothing, which
    hides the most expensive call the caches avoid."""
    extract_role(POSTING, extractor=canned_extractor(), cache_dir=tmp_path)
    log = Recording()
    extractor = ClaudeExtractor(client=object(), telemetry=log)

    extract_role(POSTING, extractor=extractor, cache_dir=tmp_path)

    (event,) = log.events
    assert event.cached and event.model == VERSIONS["opus"]
    assert event.output_tokens > 0
    # The schema goes out with every request, so an estimate without it prices
    # well under the input the provider counts.
    sent = [
        EXTRACTION_SYSTEM,
        EXTRACTION_USER.format(role_text=POSTING),
        json.dumps(ExtractedRole.model_json_schema()),
    ]
    assert event.input_tokens == estimate_tokens(sent)


def test_a_reused_judgment_is_logged_and_a_new_one_is_not(tmp_path: Path) -> None:
    """Catches a hit recorded on every call, which would report savings for a
    request that was just paid for."""
    log = Recording()
    judge = CachingEvaluator(
        FakeEvaluator(Judgment(matches=[judged("a", MatchStatus.STRONG, "ev_test__one")])),
        directory=tmp_path,
        model_id="claude-haiku-4-5",
        run=Run(telemetry=log, command="fit"),
    )

    judge.judge(PACK, PROFILE)
    assert log.events == []
    judge.judge(PACK, PROFILE)

    (event,) = log.events
    assert event.cached and event.command == "fit" and event.input_tokens > 0


def test_cached_bullets_are_logged_per_position(
    fit_fixtures_strong: dict[str, Any], tmp_path: Path
) -> None:
    """Catches a bullet cache that serves positions silently."""
    log = Recording()
    args = _inputs(fit_fixtures_strong, log, cache=BulletCache(tmp_path))
    composer = FakeComposer()
    compose_cv(composer=composer, **args)
    assert log.events == []

    compose_cv(composer=FakeComposer(), **args)

    assert len(log.events) == composer.positions
    assert all(event.cached and event.output_tokens > 0 for event in log.events)


def test_a_reused_cv_logs_everything_it_took_to_write(
    fit_fixtures_strong: dict[str, Any], tmp_path: Path
) -> None:
    """Catches a reuse that returns the stored PDF without a word, or counts
    the positions and forgets the summary."""
    bullets_log, cv_log = Recording(), Recording()
    cache = BulletCache(tmp_path / "bullets")
    store = CvStore(tmp_path / "cvs")
    compose_cv(composer=FakeComposer(), **_inputs(fit_fixtures_strong, Recording(), cache=cache))
    compose_cv(composer=FakeComposer(), **_inputs(fit_fixtures_strong, bullets_log, cache=cache))
    compose_cv(composer=FakeComposer(), **_inputs(fit_fixtures_strong, Recording(), store=store))

    compose_cv(composer=FakeComposer(), **_inputs(fit_fixtures_strong, cv_log, store=store))

    (event,) = cv_log.events
    assert event.cached
    assert event.input_tokens > sum(e.input_tokens for e in bullets_log.events)
    assert event.output_tokens > sum(e.output_tokens for e in bullets_log.events)


def test_the_report_counts_only_requests_that_were_made() -> None:
    """Catches totals that add a hit's estimated tokens to the ones billed,
    so the report claims calls and tokens nobody sent."""
    common = {"command": "cv", "provider": "anthropic", "model": "claude-haiku-4-5"}
    made = Usage(**common, input_tokens=100, output_tokens=10, latency_ms=5)
    hit = Usage(**common, input_tokens=900, output_tokens=90, latency_ms=0, cached=True)

    summary = summarise([made, hit])

    assert (summary.calls, summary.input_tokens, summary.output_tokens) == (1, 100, 10)
    assert summary.cached_calls == 1 and summary.saved_usd > 0


def _inputs(fixtures: dict[str, Any], log: Recording, **extra: Any) -> dict[str, Any]:
    return {
        "report": fixtures["report"],
        "role": fixtures["role"],
        "profile": fixtures["profile"],
        "evidence": {ev.evidence_id: ev for ev in fixtures["evidence"]},
        "now": NOW,
        "run": Run(telemetry=log, command="cv"),
        **extra,
    }
