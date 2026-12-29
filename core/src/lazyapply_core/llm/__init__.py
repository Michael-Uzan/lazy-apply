"""Who answers a model call: the Anthropic SDK with an API key, or ``claude -p``.

The extractor, the judge and the composer each make one kind of call,
``client.messages.parse(...)``, and read ``.parsed_output`` and ``.usage``
off the answer. Everything here produces an object that answers that call,
so those three modules never learn which backend they are talking to.
"""

from __future__ import annotations

from typing import Any

from lazyapply_core.config import Settings
from lazyapply_core.home import env_file, shown


def no_key(settings: Settings) -> str | None:
    """Why the chosen backend cannot be called for want of a key, or ``None``."""
    if settings.model_backend == "claude-code" or settings.anthropic_api_key.strip():
        return None

    return (
        f"ANTHROPIC_API_KEY is not set; add it to {shown(env_file())}, "
        "or set MODEL_BACKEND=claude-code"
    )


def build_client(settings: Settings) -> Any:
    """The client every Claude module calls ``messages.parse`` on.

    Raises ``ValueError`` -- a user error, printed as one line -- when the API
    backend is chosen with no key. Both imports are local so the offline and
    Claude Code paths never load the SDK.
    """
    if settings.model_backend == "claude-code":
        from lazyapply_core.llm.claude_code import ClaudeCodeClient

        return ClaudeCodeClient(
            max_retries=settings.max_retries, timeout_s=settings.request_timeout_s
        )

    reason = no_key(settings)
    if reason is not None:
        raise ValueError(reason)

    import anthropic

    return anthropic.Anthropic(
        api_key=settings.anthropic_api_key,
        max_retries=settings.max_retries,
        timeout=settings.request_timeout_s,
    )
