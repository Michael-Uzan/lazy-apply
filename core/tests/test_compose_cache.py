"""The bullet cache.

Filesystem with content-hash keys, not SQLite. Phase 1's character is
artefacts you can ``cat``: a hash-keyed directory is inspectable,
git-diffable, testable with ``tmp_path``, and needs no migrations.

Reuse fixes a quality problem as well as a cost one. The model is not a pure
function of its input -- Phase 1 watched Opus rename a slug on byte-identical
text -- so without a cache two near-identical roles yield two differently
worded CVs. With one, the cache is the source of truth.
"""

from pathlib import Path
from typing import Any

import pytest

from conftest import NOW
from lazyapply_core.compose.base import CompositionError
from lazyapply_core.compose.cache import BulletCache
from lazyapply_core.compose.fake import FakeComposer
from lazyapply_core.compose.pipeline import compose_cv
from lazyapply_core.compose.schema import ComposedBullet, PositionBullets
from lazyapply_core.domain import Evidence, PositionPlan, Profile, Role, SelectionPlan

BULLETS = PositionBullets(
    bullets=[
        ComposedBullet(
            requirement_id="react_production",
            evidence_ids=["ev_test__dashboard"],
            text="Rebuilt the dashboard in React.",
        )
    ]
)


class TestRoundTrip:
    def test_what_goes_in_comes_back_out(self, tmp_path: Path) -> None:
        cache = BulletCache(tmp_path)
        cache.put("abc123", BULLETS)
        assert cache.get("abc123") == BULLETS

    def test_a_miss_is_none_not_an_error(self, tmp_path: Path) -> None:
        """A cold cache is the normal first run. Catches a FileNotFoundError
        escaping, which would make every first run a crash."""
        assert BulletCache(tmp_path).get("nothing-here") is None

    def test_the_directory_is_created_on_first_write(self, tmp_path: Path) -> None:
        """Catches a cache that assumes .cache/bullets/ already exists --
        which it does not on a fresh clone."""
        cache = BulletCache(tmp_path / "deep" / "bullets")
        cache.put("abc123", BULLETS)
        assert cache.get("abc123") == BULLETS

    def test_the_file_is_readable_json_named_by_its_key(self, tmp_path: Path) -> None:
        """Inspectable by hand is the reason this is not SQLite. Catches a
        pickle, a blob, or a hashed filename nobody can trace back to a
        position."""
        BulletCache(tmp_path).put("abc123", BULLETS)
        stored = (tmp_path / "abc123.json").read_text()
        assert "Rebuilt the dashboard in React." in stored


class TestCorruption:
    def test_unreadable_json_is_a_miss_not_a_crash(self, tmp_path: Path) -> None:
        """A half-written file after an interrupted run. The cache is derived
        data -- recomputing is always correct, and crashing on it would make
        a stale byte fatal. Catches a bare json.loads."""
        (tmp_path / "abc123.json").write_text("{not json")
        assert BulletCache(tmp_path).get("abc123") is None

    def test_json_of_the_wrong_shape_is_a_miss_not_a_crash(self, tmp_path: Path) -> None:
        """A bullet missing its citation fields. Catches validation left out,
        which would surface as an AttributeError inside the graph -- the
        bullets reach ``verify.citations`` expecting ``evidence_ids``."""
        (tmp_path / "abc123.json").write_text('{"bullets": [{"text": "no citation"}]}')
        assert BulletCache(tmp_path).get("abc123") is None

    def test_a_file_of_invalid_utf8_is_a_miss_not_a_crash(self, tmp_path: Path) -> None:
        """A write cut off mid-character, which is what an interrupted run
        actually leaves behind. Catches an except clause that lists
        ``json.JSONDecodeError`` -- unreachable, because
        ``model_validate_json`` raises ``ValidationError`` for malformed JSON
        -- while leaving ``UnicodeDecodeError`` from ``read_text`` to escape.
        The whole point of this class is that a stale byte is never fatal."""
        (tmp_path / "abc123.json").write_bytes(b'{"bullets": [\xff\xfe')

        assert BulletCache(tmp_path).get("abc123") is None

    def test_a_file_with_no_bullets_key_reads_back_empty_rather_than_missing(
        self, tmp_path: Path
    ) -> None:
        """A limitation, recorded rather than guarded.

        ``PositionBullets.bullets`` has ``default_factory=list`` -- the
        composer's output schema needs that -- so a file written by an older
        schema whose field was renamed validates to zero bullets instead of
        failing. Rejecting an empty result here would be a check that fires
        on correct content, since nothing in the schema forbids a position
        the model wrote nothing for.

        Schema drift is handled a level up instead, by invalidation rather
        than validation: ``position_key`` folds in the compose prompts'
        fingerprint, so a changed output schema -- which changes what the
        prompt asks for -- changes the key and no old file is ever looked up.
        This test exists to say so, and to fail loudly if someone later
        decides an empty read should be a miss without changing the key.
        """
        (tmp_path / "abc123.json").write_text('{"unexpected": true}')

        stored = BulletCache(tmp_path).get("abc123")

        assert stored is not None
        assert stored.bullets == []


class TestInTheGraph:
    """The cache seen from ``compose_cv``.

    ``model_id`` is not passed in: ``pipeline`` seeds it from
    ``composer.model_id``, so these runs key under ``"fake"`` and a later
    real run cannot be served the fake's quoted evidence.
    """

    def test_a_second_run_makes_no_model_calls_for_positions(
        self, fit_fixtures_strong: dict[str, Any], tmp_path: Path
    ) -> None:
        """The slice's deliverable. Catches a cache that is written but never
        read, which looks identical from the output and costs full price."""
        cache = BulletCache(tmp_path / "bullets")
        args = {**_inputs(fit_fixtures_strong), "cache": cache}

        first = FakeComposer()
        compose_cv(composer=first, **args)
        assert first.positions > 0

        second = FakeComposer()
        compose_cv(composer=second, **args)

        assert second.positions == 0

    def test_the_summary_is_still_written_on_a_cached_run(
        self, fit_fixtures_strong: dict[str, Any], tmp_path: Path
    ) -> None:
        """The bullet cache covers bullets. A cached run still pays for one
        summary call -- the whole-CV store in Task 28 is what makes a repeat
        truly free. Catches a cache that claims more than it stores."""
        args = {**_inputs(fit_fixtures_strong), "cache": BulletCache(tmp_path / "bullets")}

        compose_cv(composer=FakeComposer(), **args)
        second = FakeComposer()
        compose_cv(composer=second, **args)

        assert second.summaries == 1

    def test_rewording_a_cited_block_repays_only_its_position(
        self, fit_fixtures_strong: dict[str, Any], tmp_path: Path
    ) -> None:
        """position_key folds in each cited block's content_hash, so editing
        one block busts one position. Catches a key built from the position id
        alone, which would serve stale prose for reworded evidence."""
        cache = BulletCache(tmp_path / "bullets")
        evidence = {ev.evidence_id: ev for ev in fit_fixtures_strong["evidence"]}
        args = {**_inputs(fit_fixtures_strong), "cache": cache}

        first = FakeComposer()
        result = compose_cv(composer=first, **args)
        assert len(result.plan.positions) > 1, "the fixture must cover more than one position"

        cited = _cited_by_one_position(result.plan)
        reworded = {
            **evidence,
            cited: evidence[cited].model_copy(update={"content_hash": "f" * 16}),
        }

        second = FakeComposer()
        compose_cv(composer=second, **{**args, "evidence": reworded})

        assert second.positions == 1

    def test_bullets_that_failed_verification_are_not_cached(
        self, fit_fixtures_strong: dict[str, Any], tmp_path: Path
    ) -> None:
        """The reason the write does not live in ``compose``. A
        cache of prose that failed fact-checking serves a known-bad CV for
        free, forever, and nothing ever pays the call that would notice.
        Catches a cache.put in compose_node."""
        directory = tmp_path / "bullets"
        with pytest.raises(CompositionError):
            compose_cv(
                composer=_Ungrounded(),
                **_inputs(fit_fixtures_strong),
                cache=BulletCache(directory),
            )

        assert not directory.exists() or not any(directory.iterdir())

    def test_bullets_that_broke_the_page_are_written_again(
        self, fit_fixtures_strong: dict[str, Any], tmp_path: Path
    ) -> None:
        """Catches a cache written once the facts pass but before the page
        does. The over-long lines were stored, so every later run read them
        back, never asked the model, and failed the same way until someone
        deleted the directory."""
        args = {**_inputs(fit_fixtures_strong), "cache": BulletCache(tmp_path / "bullets")}
        with pytest.raises(CompositionError, match="could not be laid out"):
            compose_cv(composer=_Overlong(), **args)

        second = FakeComposer()
        compose_cv(composer=second, **args)

        assert second.positions > 0


class _Overlong(FakeComposer):
    """Grounded lines, each far past its line budget."""

    def write_position(
        self,
        position: PositionPlan,
        *,
        evidence: dict[str, Evidence],
        profile: Profile,
        role: Role,
    ) -> PositionBullets:
        written = super().write_position(position, evidence=evidence, profile=profile, role=role)
        return PositionBullets(
            bullets=[
                bullet.model_copy(update={"text": bullet.text + " engineering" * 60})
                for bullet in written.bullets
            ]
        )


class _Ungrounded(FakeComposer):
    """Cites a block that is not in the evidence, so every position fails.

    Subclasses the fake rather than hand-writing bullets so the lines are
    otherwise exactly what a passing run produces -- the citation is the only
    difference, which is what makes the assertion about caching rather than
    about some other check firing first.
    """

    def write_position(
        self,
        position: PositionPlan,
        *,
        evidence: dict[str, Evidence],
        profile: Profile,
        role: Role,
    ) -> PositionBullets:
        written = super().write_position(position, evidence=evidence, profile=profile, role=role)
        return PositionBullets(
            bullets=[
                ComposedBullet(
                    requirement_id=bullet.requirement_id,
                    evidence_ids=["ev_test__invented"],
                    text=bullet.text,
                )
                for bullet in written.bullets
            ]
        )


def _inputs(fixtures: dict[str, Any]) -> dict[str, Any]:
    return {
        "report": fixtures["report"],
        "role": fixtures["role"],
        "profile": fixtures["profile"],
        "evidence": {ev.evidence_id: ev for ev in fixtures["evidence"]},
        "now": NOW,
    }


def _cited_by_one_position(plan: SelectionPlan) -> str:
    """An evidence id that exactly one position cites.

    Chosen rather than hardcoded because the fixture deliberately answers
    ``architecture_ownership`` from two positions -- picking the first id of
    the first position could land on a block two positions share, and the
    test would then be asserting the wrong number for the right reason.
    """
    counts: dict[str, set[str]] = {}
    for position in plan.positions:
        for entry in position.entries:
            for evidence_id in entry.evidence_ids:
                counts.setdefault(evidence_id, set()).add(position.position_id)

    for evidence_id, positions in counts.items():
        if len(positions) == 1:
            return evidence_id

    raise AssertionError("the fixture has no block cited by exactly one position")
