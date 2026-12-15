"""What a verifier found wrong.

Violations are data, not exceptions, because the graph reacts to them
differently depending on kind: a line budget feeds the trim loop, a citation
failure feeds the repair retry. Raising would collapse that distinction.
"""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, ConfigDict


class ViolationKind(StrEnum):
    """What a verifier found wrong.

    Split by *what acts on it*, which is why one enum covers both stages:

    - ``PAGE_COUNT`` feeds the trim loop.
    - ``LINE_BUDGET`` and ``LINK_MISMATCH`` are reported; neither is fixable
      by dropping a bullet (see ``render.loop._TRIMMABLE``).
    - ``CITATION``, ``NUMBER``, ``TERM``, ``DURATION``, ``CLAIM`` and ``HARD_FACT`` feed
      the repair cycle: the position that produced them is re-composed once.
    - ``COVERAGE`` is the one content kind repair cannot fix. A missing
      bullet is not a wrongly-written one, and asking the composer again for
      a line it already declined to write would spend a call on the same
      answer.
    """

    # --- layout, after render ----------------------------------------------
    PAGE_COUNT = "page_count"
    LINE_BUDGET = "line_budget"
    LINK_MISMATCH = "link_mismatch"

    # --- content, before render --------------------------------------------
    CITATION = "citation"
    NUMBER = "number"
    TERM = "term"
    DURATION = "duration"
    CLAIM = "claim"
    HARD_FACT = "hard_fact"
    COVERAGE = "coverage"


class Violation(BaseModel):
    model_config = ConfigDict(frozen=True)

    kind: ViolationKind
    detail: str
    """One sentence, shown to the user. Names what was wrong and by how much."""

    position_id: str = ""
    """Which position produced this, where one did.

    The repair cycle re-composes only the failing positions, which is the
    saving the per-position granularity exists for. Empty for a violation
    that belongs to the page rather than to a position -- a page count, a
    link mismatch, a missing must-have.
    """
