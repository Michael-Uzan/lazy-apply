"""A posting's link: found in what was pasted, or typed beside it.

The owner copies postings from LinkedIn, whose "copy" carries the text and
usually not the address, so the paste box has a link field of its own. When
the pasted text does hold a link, the field fills itself with the first one.

Only ``http`` and ``https`` count. The link is handed to the browser by ``l``,
so a ``file:`` path or a typo is refused at paste time rather than opened.
"""

from __future__ import annotations

import re
from urllib.parse import urlparse

_URL = re.compile(r"https?://[^\s<>\"']+", re.IGNORECASE)
"""A web address up to the first space or quote. Bare domains are left out on
purpose: ``acme.example`` in a posting is a company name as often as a link."""

_TRAILING = ".,;:!?)]}>'\""
"""Punctuation that ends a sentence around a link, never the link itself."""


def find_url(text: str) -> str | None:
    """The first web link in ``text``, without the punctuation after it."""
    match = _URL.search(text)
    if match is None:
        return None
    found = match.group(0).rstrip(_TRAILING)

    return found if is_link(found) else None


def is_link(value: str) -> bool:
    """True for an ``http(s)`` address with a host."""
    parsed = urlparse(value.strip())

    return parsed.scheme in {"http", "https"} and bool(parsed.netloc)
