"""What a verifier found wrong.

Violations are data, not exceptions, because the graph reacts to them
differently depending on kind: a line budget feeds the trim loop, a citation
failure feeds the repair retry. Raising would collapse that distinction.
"""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, ConfigDict


class ViolationKind(StrEnum):
    PAGE_COUNT = "page_count"
    LINE_BUDGET = "line_budget"
    LINK_MISMATCH = "link_mismatch"


class Violation(BaseModel):
    model_config = ConfigDict(frozen=True)

    kind: ViolationKind
    detail: str
    """One sentence, shown to the user. Names what was wrong and by how much."""
