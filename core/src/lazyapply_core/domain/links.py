"""A labelled URL.

Lives in its own module because both ``profile`` and ``evidence`` need it, and
``profile`` already imports date types from ``evidence``. One more edge in the
other direction would be a cycle.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, HttpUrl

from lazyapply_core.domain.text import NonEmpty


class Link(BaseModel):
    model_config = ConfigDict(frozen=True)

    label: NonEmpty
    url: HttpUrl
