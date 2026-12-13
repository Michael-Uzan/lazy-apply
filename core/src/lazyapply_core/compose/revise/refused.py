"""A revision the system will not make, in a sentence a user can read.

A ``CompositionError`` so ``service.USER_ERRORS`` already covers it: a refused
move is the system working, not a bug, and the caller prints one line and
leaves the stored CV where it was. Its own module because three layers raise
it -- the move, the coverage check and the service -- and none should import
another's internals to do so.
"""

from __future__ import annotations

from lazyapply_core.compose.base import CompositionError


class RevisionRefused(CompositionError):
    """The move was legal but its result cannot be put on the page."""
