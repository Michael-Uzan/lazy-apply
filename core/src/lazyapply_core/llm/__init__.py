"""Who answers a model call: the Anthropic SDK with an API key, or ``claude -p``.

The extractor, the judge and the composer each make one kind of call,
``client.messages.parse(...)``, and read ``.parsed_output`` and ``.usage``
off the answer. Everything here produces an object that answers that call,
so those three modules never learn which backend they are talking to.
"""

from __future__ import annotations
