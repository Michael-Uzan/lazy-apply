"""The one request every stage makes, on whichever client it was given.

The four stages each called ``messages.parse`` themselves, with the same five arguments. That
was fine until a model could be the user's choice: then a model that is gone has to be told
apart from any other failure, on both backends, and the message has to name the setting to
change. Four copies of that would drift, so the call is here and the stages keep what differs:
the prompt, the schema and their own error type.

The SDK's error is known by its status and not by its class, so this module never imports
``anthropic``, which the Claude Code path must not load.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel

from lazyapply_core.llm.base import ModelNotFound, ModelUnavailable
from lazyapply_core.models import LABELS, LOW_EFFORT, ModelJob, output_cap

NOT_FOUND = 404
"""The SDK's ``NotFoundError``. The Messages endpoint is always there, so what it does not find
is the model."""

EFFORT = {"effort": "low"}
"""What the versions in ``models.LOW_EFFORT`` are asked for, in the SDK's shape."""


def ask(
    client: Any,
    *,
    job: ModelJob,
    model: str,
    max_tokens: int,
    system: str,
    prompt: str,
    output_format: type[BaseModel],
) -> Any:
    """The client's answer to one user message, in the shape of ``output_format``.

    ``max_tokens`` is for the answer alone. A version that thinks first gets room for that on top.

    Raises:
        ModelUnavailable: if Claude does not offer ``model``. Any other failure is raised as
            the client raised it.
    """
    extra = {"output_config": EFFORT} if model in LOW_EFFORT else {}
    try:
        return client.messages.parse(
            model=model,
            max_tokens=output_cap(model, max_tokens),
            system=system,
            messages=[{"role": "user", "content": prompt}],
            output_format=output_format,
            **extra,
        )
    except Exception as exc:
        if isinstance(exc, ModelNotFound) or getattr(exc, "status_code", None) == NOT_FOUND:
            raise ModelUnavailable(_not_offered(model, job)) from exc
        raise


def _not_offered(model: str, job: ModelJob) -> str:
    return (
        f"Claude does not offer {model} to you: it may be retired, or not in your plan. "
        f'Choose another model for "{LABELS[job]}" on Settings (1), or update the app.'
    )
