"""Which Claude answers each job: the words a user picks from, and the names they stand for.

A setting holds a word, ``haiku``, ``sonnet`` or ``opus``, and this table says which version
that is. So an app update moves to a newer version by changing one line here, and nobody's
saved choice goes stale with it. Handing the bare word to ``claude`` would have been simpler,
but there it means "the latest": the version would change unannounced, and neither a cached
answer nor a price could say which model it came from.

An exact name is accepted too, for someone who needs a version the app does not know yet. It
passes through as it is.

A list fetched from the API was the other way. It needs an API key, which a subscription user
does not have, and would offer models nobody here has checked.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from enum import StrEnum
from types import MappingProxyType
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from lazyapply_core.config import Settings


class ModelJob(StrEnum):
    """What Claude is asked to do. The value is the field in ``Settings`` that picks its model."""

    READ = "extraction_model"
    JUDGE = "judgment_model"
    WRITE = "composition_model"
    POLISH = "polish_model"


LABELS: Mapping[ModelJob, str] = MappingProxyType(
    {
        ModelJob.READ: "Read a posting",
        ModelJob.JUDGE: "Judge the fit",
        ModelJob.WRITE: "Write and edit the CV",
        ModelJob.POLISH: "Polish a story",
    }
)
"""What the Settings tab calls each job. Here and not there, because an error names the row too."""

VERSIONS: Mapping[str, str] = MappingProxyType(
    {
        "haiku": "claude-haiku-4-5",
        "sonnet": "claude-sonnet-5",
        "opus": "claude-opus-5",
    }
)
"""The version each word means, lightest first: the order the Settings row steps through."""

_EXACT_NAME = re.compile(r"claude-[a-z0-9][a-z0-9.\-]*")
"""A full model name. No spaces, because the name becomes an argument of ``claude``."""

_REFUSAL = "use haiku, sonnet or opus, or a full name that starts with claude-"


def accepted(text: str) -> str:
    """``text`` as a setting keeps it: a word or an exact name, in lower case.

    Raises:
        ValueError: if it is neither. The message does not repeat it.
    """
    value = text.strip().lower()
    if value not in VERSIONS and not _EXACT_NAME.fullmatch(value):
        raise ValueError(_REFUSAL)

    return value


def resolve(value: str) -> str:
    """The exact name to send for a setting's value."""
    return VERSIONS.get(value, value)


def reading_tag(value: str) -> str:
    """What a stored reading of a posting carries in its name for the model set to ``value``.

    The word and not the version, so an app update does not read every posting again. Empty for
    ``opus``, which read every posting stored before there was a choice, the committed example
    ones included. A name of no known kind stands for itself.
    """
    word = next((part for part in value.split("-") if part in VERSIONS), value)

    return "" if word == "opus" else word


def chosen(settings: Settings) -> dict[ModelJob, str]:
    """The four values as they are set, for telling whether one changed."""
    return {job: getattr(settings, job.value) for job in ModelJob}
