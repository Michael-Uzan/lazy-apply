"""Shared builders for the service-layer tests, built through the real code."""

import dataclasses
from pathlib import Path

from lazyapply_core.config import REPO_ROOT, load_settings
from lazyapply_core.ingest.loader import load_evidence_dir
from lazyapply_core.ingest.profile import load_profile
from lazyapply_core.service import Deps, FitCheck, build_deps, check_fit
from lazyapply_core.telemetry import Run

EXAMPLE = REPO_ROOT / "data/example"


class CountingComposer:
    """Delegates to the real fake and counts calls, per kind.

    ``model_id`` can be overridden: the fake is free, so a spend-cap test needs
    a composer that prices as a real model while still making no request.
    """

    def __init__(self, inner, model_id: str | None = None) -> None:
        self._inner = inner
        self._model_id = model_id
        self.calls = 0
        self.writes = 0

    @property
    def model_id(self) -> str:
        return self._model_id or self._inner.model_id

    def pick_title(self, *args, **kwargs):
        self.calls += 1
        return self._inner.pick_title(*args, **kwargs)

    def rank_projects(self, *args, **kwargs):
        self.calls += 1
        return self._inner.rank_projects(*args, **kwargs)

    def __getattr__(self, name: str):
        """Anything else the composer protocol grows (``write_summary``) passes through."""
        return getattr(self._inner, name)

    def write_position(self, *args, **kwargs):
        self.calls += 1
        self.writes += 1
        return self._inner.write_position(*args, **kwargs)


def fit_for(
    data_dir: Path, cache: Path, role: str, *, model_id: str | None = None
) -> tuple[FitCheck, Deps, CountingComposer]:
    """A fit check on an example posting, with a counting composer in ``Deps``.

    ``top_k=5``: offline the limiter is retrieval, so strong-match reaches
    GENERATE only when the pack holds the whole catalogue.
    """
    settings = load_settings(data_dir, cache)
    deps = build_deps(settings, fake=True, in_memory=True, run=Run.off())
    counting = CountingComposer(deps.composer, model_id)
    deps = dataclasses.replace(deps, composer=counting)
    evidence = {ev.evidence_id: ev for ev in load_evidence_dir(settings.evidence_dir)}
    check = check_fit(
        (EXAMPLE / "roles" / role).read_text(),
        profile=load_profile(settings.profile_path),
        evidence=evidence,
        deps=deps,
        top_k=5,
    )
    return check, deps, counting
