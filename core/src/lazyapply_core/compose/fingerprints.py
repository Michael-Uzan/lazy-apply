"""Which prompt wrote a cached answer, derived from the prompt itself.

Cache keys used to name a prompt by a version number bumped by hand. A branch
then added a rule to both compose prompts and did not bump it, so every stored
bullet and CV would have been reused, written under the old wording -- caught
in review, not by anything that runs. The judgment cache never had the problem:
it hashes the text it sends, so a changed prompt misses by construction.

The keys here cannot hash the whole text sent, because they deliberately leave
parts of it out -- a bullet is keyed on the requirement's id, not its wording,
and not on the posting's title. So they hash the fixed part instead: every
prompt constant, grouped by which cached artefact it shapes. A test asserts
that each public text in ``prompts`` and ``revise_prompts`` feeds exactly one
group, so a new prompt cannot be added unhashed.

What is left by hand is layout: ``brief.py`` and ``revise_brief.py`` are code,
and hashing source code would bust every cache on a reworded comment. Their
versions below are the only numbers still bumped by hand.
"""

from __future__ import annotations

import json

from lazyapply_core.compose import prompts, revise_prompts
from lazyapply_core.hashing import content_hash

BRIEF_VERSION = 1
"""Bumped whenever ``brief.py`` changes how a prompt is laid out. Folded into
the compose, pick and rank fingerprints, which all read briefs it builds."""

REVISE_BRIEF_VERSION = 1
"""Bumped whenever ``revise_brief.py`` changes how a revision is laid out."""

COMPOSE_TEXTS: tuple[str, ...] = (
    prompts.POSITION_SYSTEM,
    prompts.POSITION_USER,
    prompts.SUMMARY_SYSTEM,
    prompts.SUMMARY_CONTINUE,
    prompts.SUMMARY_USER,
    prompts.HISTORY_LINE,
    prompts.PROJECT_ORDER,
    prompts.FILL_LINE,
    prompts.NO_LINES,
    prompts.RETRY_FEEDBACK,
)
"""What writes a CV's bullets and summary."""

PICK_TEXTS: tuple[str, ...] = (prompts.PICK_SYSTEM, prompts.PICK_USER)
"""What picks a title for a posting."""

RANK_TEXTS: tuple[str, ...] = (prompts.RANK_SYSTEM, prompts.RANK_USER)
"""What ranks the projects. Its own group, so retuning the ranking does not
repay every composed bullet."""

REVISE_TEXTS: tuple[str, ...] = (
    *(
        revise_prompts.REVISE_BULLET_SYSTEM[move]
        for move in sorted(revise_prompts.REVISE_BULLET_SYSTEM)
    ),
    *(
        revise_prompts.REVISE_SUMMARY_SYSTEM[move]
        for move in sorted(revise_prompts.REVISE_SUMMARY_SYSTEM)
    ),
    revise_prompts.REVISE_USER,
)
"""What revises a stored CV. Its own group, so retuning how a line is
shortened does not repay every composed position."""


def fingerprint(texts: tuple[str, ...]) -> str:
    """A digest of ``texts`` that changes when any word in any of them does.

    JSON rather than a separator join: a prompt can contain any separator, and
    then text could move from one prompt to the next with the digest unchanged.
    """
    return content_hash(json.dumps(texts))


COMPOSE_PROMPTS = fingerprint((*COMPOSE_TEXTS, f"brief {BRIEF_VERSION}"))
PICK_PROMPTS = fingerprint((*PICK_TEXTS, f"brief {BRIEF_VERSION}"))
RANK_PROMPTS = fingerprint((*RANK_TEXTS, f"brief {BRIEF_VERSION}"))
REVISE_PROMPTS = fingerprint((*REVISE_TEXTS, f"brief {REVISE_BRIEF_VERSION}"))
