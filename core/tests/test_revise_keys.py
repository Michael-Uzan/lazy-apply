"""Keys and cache for revisions: repeating a move must be free, and only then."""

from pathlib import Path

from lazyapply_core.compose.cache import RevisionCache
from lazyapply_core.compose.keys import bullet_revision_key, summary_revision_key
from lazyapply_core.compose.schema import ComposedBullet, ComposedSummary
from lazyapply_core.domain import Move
from test_compose_fake import evidence

BLOCK = evidence("dashboard", "Rebuilt the dashboard.")
OTHER = evidence("pipeline", "Built a pipeline.")


def key(**changes: object) -> str:
    args: dict[str, object] = {
        "role_id": "r1",
        "requirement_id": "react_production",
        "text": "Built it.",
        "cited": (BLOCK,),
        "move": Move.SHORTER,
        "term": None,
        "model_id": "fake",
    }
    return bullet_revision_key(**{**args, **changes})  # type: ignore[arg-type]


class TestBulletKey:
    def test_the_same_question_has_the_same_key(self) -> None:
        """Catches a key with anything in it that varies by run, which would
        make 'repeating a move is free' untrue."""
        assert key() == key()

    def test_each_input_the_call_is_shown_changes_the_key(self) -> None:
        """Catches a key that leaves one out. Left out, the text would make
        two lines of one position share an answer; the move or term would make
        SHORTER return REGENERATE's line; the blocks, a stale answer after the
        evidence was reworded."""
        base = key()
        changed = [
            key(text="Another line."),
            key(move=Move.REGENERATE),
            key(term="react", move=Move.EMPHASIZE),
            key(cited=(OTHER,)),
            key(cited=(BLOCK.model_copy(update={"content_hash": "f" * 16}),)),
            key(requirement_id="other"),
            key(role_id="r2"),
            key(model_id="claude-haiku-4-5"),
        ]

        assert all(other != base for other in changed)
        assert len({base, *changed}) == len(changed) + 1

    def test_the_order_blocks_were_offered_in_does_not_matter(self) -> None:
        """Catches a key that misses on a reordering of the same question."""
        assert key(cited=(BLOCK, OTHER)) == key(cited=(OTHER, BLOCK))


def test_a_summary_key_follows_the_lines_it_is_written_from() -> None:
    """Catches a summary key that ignores the bullets: dropping a line would
    return a summary written about the old page."""
    args = {
        "role_id": "r1",
        "text": "t",
        "opening": "",
        "move": Move.REGENERATE,
        "term": None,
        "model_id": "fake",
    }

    assert summary_revision_key(bullets=("a",), **args) != summary_revision_key(
        bullets=("a", "b"), **args
    )  # type: ignore[arg-type]


class TestRevisionCache:
    def test_a_bullet_and_a_summary_round_trip(self, tmp_path: Path) -> None:
        """Catches a cache that stores but reads back the wrong shape."""
        cache = RevisionCache(tmp_path)
        bullet = ComposedBullet(requirement_id="r", evidence_ids=["ev_test__a"], text="Did it.")

        cache.put_bullet("b", bullet)
        cache.put_summary("s", ComposedSummary(text="Hello."))

        assert cache.get_bullet("b") == bullet
        assert cache.get_summary("s") == ComposedSummary(text="Hello.")

    def test_a_miss_and_a_bad_file_are_both_none(self, tmp_path: Path) -> None:
        """Catches a half-written file from an interrupted run being fatal,
        when recomputing it is always correct."""
        cache = RevisionCache(tmp_path)
        (tmp_path / "bad.json").write_bytes(b"\xff\xfe not json")

        assert cache.get_bullet("absent") is None
        assert cache.get_bullet("bad") is None
