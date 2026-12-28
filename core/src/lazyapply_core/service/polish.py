"""One round of polishing a story: a draft, and what the check refuses in it.

The two go together so that no caller can show a draft it forgot to check. A draft that fails
is returned, not raised: the owner sees it and what is wrong with it, edits or redrafts. An
empty paragraph is not an error either, since the questions beside it are how it gets filled;
the caller refuses to accept it.
"""

from __future__ import annotations

from lazyapply_core.polish.check import Failure, check_draft
from lazyapply_core.polish.request import Draft, PolishRequest, brief, to_draft
from lazyapply_core.service.deps import Deps


def polish_story(request: PolishRequest, *, deps: Deps) -> tuple[Draft, tuple[Failure, ...]]:
    """One model call for ``request``, and every claim in the draft the owner did not make.

    Raises:
        PolishError: there is no draft to show.
    """
    answer = deps.polisher.polish(brief(request))
    draft = to_draft(answer, request)
    failures = check_draft(draft.paragraph, request)

    return draft, failures
