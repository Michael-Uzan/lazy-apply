"""The one error evidence parsing raises.

It lives apart from ``parser.py`` so ``front_matter.py`` and ``blocks.py`` can raise it
without importing the module that imports them. ``parser.py`` re-exports it, because every
caller has always imported it from there.
"""

from __future__ import annotations


class ParseError(Exception):
    """An evidence file could not be read as written."""
