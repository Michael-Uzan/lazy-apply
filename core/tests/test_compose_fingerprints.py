"""Prompt fingerprints: the part of a cache key that says which prompt wrote it.

They replaced hand-bumped version numbers, after a branch changed both compose
prompts without bumping one -- every stored bullet and CV would have been
reused, written under the old wording. These tests are what stop the hash from
having the same hole: a prompt text that feeds no fingerprint is a prompt whose
change nothing notices.
"""

from lazyapply_core.compose import prompts, revise_prompts
from lazyapply_core.compose.fingerprints import (
    COMPOSE_TEXTS,
    PICK_TEXTS,
    RANK_TEXTS,
    REVISE_TEXTS,
    fingerprint,
)


def _texts(module: object) -> list[str]:
    """Every public prompt text a module defines, dict values included.

    Public only: a ``_TEMPLATE`` is formatted into the public constant that is
    actually sent, so hashing what is sent covers the template's wording.
    """
    found: list[str] = []
    for name, value in vars(module).items():
        if not name.isupper() or name.startswith("_"):
            continue
        if isinstance(value, str):
            found.append(value)
        elif isinstance(value, dict):
            found.extend(text for text in value.values() if isinstance(text, str))

    return found


class TestCoverage:
    def test_every_compose_prompt_feeds_exactly_one_fingerprint(self) -> None:
        """Catches a new prompt text added without being hashed -- the
        version-number mistake again, one level down. Exactly one, because a
        text in two fingerprints repays for work it never shaped: a ranking
        prompt in the bullets' hash would recompose every position when only
        the ranking was retuned."""
        groups = (COMPOSE_TEXTS, PICK_TEXTS, RANK_TEXTS)

        for text in _texts(prompts):
            assert sum(text in group for group in groups) == 1, text[:60]

    def test_every_revision_prompt_feeds_the_revision_fingerprint(self) -> None:
        """Catches a revision move added to ``REVISE_BULLET_SYSTEM`` without
        being hashed, which would serve the old move's cached answer."""
        for text in _texts(revise_prompts):
            assert text in REVISE_TEXTS, text[:60]


class TestFingerprint:
    def test_one_changed_word_changes_it(self) -> None:
        """Catches a fingerprint of something coarser than the text, such as
        its length or the names of the constants."""
        assert fingerprint(("Write one line.",)) != fingerprint(("Write two lines.",))

    def test_where_one_text_ends_is_part_of_it(self) -> None:
        """Catches joining with a separator a prompt could contain, which lets
        text move from one prompt to the next with the hash unchanged."""
        assert fingerprint(("a|b", "c")) != fingerprint(("a", "b|c"))
