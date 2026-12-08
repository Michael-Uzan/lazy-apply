"""Estimating token counts before a request is made.

Rough on purpose. It answers "cents or dollars?" before spending, and prices
the requests a cache avoided -- a hit has no provider count to read, because
there was no request. Anything actually billed is recorded from the provider's
own count instead.
"""

from __future__ import annotations

import json
from collections.abc import Sequence

from pydantic import BaseModel

CHARS_PER_TOKEN = 4
"""Rough bytes-per-token for English prose."""


def schema_text(model: type[BaseModel]) -> str:
    """The JSON schema a structured-output request carries beside its prompt.
    Counted in an estimate because the provider counts it."""
    return json.dumps(model.model_json_schema())


def estimate_tokens(texts: Sequence[str]) -> int:
    """Approximate tokens in ``texts``."""
    return int(sum(len(text) for text in texts) / CHARS_PER_TOKEN)
