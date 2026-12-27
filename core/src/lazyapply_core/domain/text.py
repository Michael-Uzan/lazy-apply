"""Text types shared by the profile's models.

Its own module because ``links`` is imported by ``evidence`` and ``profile``
imports both, so a type that all three need cannot live in any of them.
"""

from __future__ import annotations

from typing import Annotated

from pydantic import StringConstraints

NonEmpty = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
"""A text fact that must say something. A profile with an empty company would load,
and its CV would print a blank where an employer goes."""
