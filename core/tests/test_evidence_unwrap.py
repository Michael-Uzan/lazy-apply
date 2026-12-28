"""Unwrapping a hand-written paragraph for the single box."""

from __future__ import annotations

from lazyapply_core.tui.profile.evidence_form import unwrap


def test_hard_wrapped_lines_join_and_paragraphs_stay() -> None:
    """Catches an unwrap that drops the blank line between paragraphs."""
    assert unwrap("one\ntwo\n\nthree\nfour") == "one two\n\nthree four"


def test_list_items_and_code_keep_their_own_lines() -> None:
    """Catches an unwrap that joins ``- a`` and ``- b`` into ``- a - b``, a list the owner
    wrote turned into one sentence by merely opening the story."""
    text = "Did:\n- a\n- b\n\n1. x\n2. y\n\n```\ncode\n\nmore\n```\ndone"

    assert unwrap(text) == text


def test_an_indented_block_keeps_its_line() -> None:
    """Catches joining a 4-space indented block into the line above it."""
    assert unwrap("Intro\n    code\n    more") == "Intro\n    code\n    more"
