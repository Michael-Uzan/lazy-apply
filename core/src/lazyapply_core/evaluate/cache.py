"""Judgments on disk, so one question gets one answer.

The judge is not a pure function of its input: asked four times about one
posting, it cited four different sets of evidence. The verdict survived that,
but the plan is built from the citations, so every run had a new ``plan_key``
and composed, and paid for, a CV that already existed. The offline fake is
deterministic, which is why no test saw it.

The key is a hash of the model and the exact text sent to it. Anything that
changes the question -- the posting, a block of evidence, a hard fact, the
prompt wording -- misses by construction, with no version number to remember
to bump.

To have a posting judged again, delete the directory.

Only a grounded judgment is stored. Verification runs here as well as in the
engine, because a stored invented citation would fail every later run.
"""

from __future__ import annotations

from pathlib import Path

from pydantic import ValidationError

from lazyapply_core.atomic import write_text_atomic
from lazyapply_core.domain import EvidencePack, Profile
from lazyapply_core.embed.tokens import estimate_tokens, schema_text
from lazyapply_core.evaluate.base import Evaluator
from lazyapply_core.evaluate.prompts import MATCHING_SYSTEM, MATCHING_USER
from lazyapply_core.evaluate.render import render_facts, render_pack
from lazyapply_core.evaluate.schema import Judgment
from lazyapply_core.evaluate.verifier import verify
from lazyapply_core.hashing import content_hash
from lazyapply_core.telemetry import Run


class CachingEvaluator:
    """An ``Evaluator`` that asks ``inner`` only what it has not asked before."""

    def __init__(
        self, inner: Evaluator, *, directory: Path, model_id: str, run: Run | None = None
    ) -> None:
        self._run = run or Run.off()
        self._inner = inner
        self._directory = directory
        self._model_id = model_id

    def judge(self, pack: EvidencePack, profile: Profile) -> Judgment:
        """The stored judgment for this exact question, or a new one.

        Raises:
            EvaluationError: from ``inner``.
            CitationError: a new judgment is not grounded. Nothing is stored.
        """
        path = self._directory / f"{self._key(pack, profile)}.json"
        stored = _read(path)
        if stored is not None:
            sent = [MATCHING_SYSTEM, self._prompt(pack, profile), schema_text(Judgment)]
            self._run.record_hit(
                self._model_id,
                input_tokens=estimate_tokens(sent),
                output_tokens=estimate_tokens([stored.model_dump_json()]),
            )
            return stored

        judgment = verify(self._inner.judge(pack, profile), pack)
        write_text_atomic(path, judgment.model_dump_json(indent=2))

        return judgment

    def _key(self, pack: EvidencePack, profile: Profile) -> str:
        parts = [self._model_id, MATCHING_SYSTEM, self._prompt(pack, profile)]

        return content_hash("|".join(parts))

    def _prompt(self, pack: EvidencePack, profile: Profile) -> str:
        return MATCHING_USER.format(facts=render_facts(profile), pack=render_pack(pack))


def _read(path: Path) -> Judgment | None:
    """A bad file is a miss, for the reasons in ``compose.cache``."""
    if not path.is_file():
        return None
    try:
        return Judgment.model_validate_json(path.read_text())
    except (OSError, ValidationError, UnicodeDecodeError):
        return None
