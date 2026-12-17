"""Shared builders for the service-layer tests, built through the real code."""

import dataclasses
import shutil
from pathlib import Path

from lazyapply_core.cli._shared import current_month
from lazyapply_core.config import REPO_ROOT, load_settings
from lazyapply_core.domain import Move, Revision, Target, TargetKind
from lazyapply_core.ingest.loader import load_evidence_dir
from lazyapply_core.ingest.profile import load_profile
from lazyapply_core.service import (
    Deps,
    FitCheck,
    Moves,
    available_moves,
    build_deps,
    check_fit,
    generate_cv,
    redo_cv,
    revise_cv,
    undo_cv,
)
from lazyapply_core.telemetry import Run

EXAMPLE = REPO_ROOT / "data/example"

_PROJECT = """\
---
kind: project
name: {name}
links:
  Code: https://github.com/example/{slug}
---

## {name} first block
tags: [python]

Built {name} as a small tool.

## {name} second block
tags: [python]

Wrote tests for {name}.
"""


def data_with_projects(tmp_path: Path) -> Path:
    """The example with three more projects, which the posting never asked for."""
    data = tmp_path / "data"
    shutil.copytree(EXAMPLE, data)
    for name in ("Vector Search CLI", "Budget App", "Chess Clock"):
        slug = name.lower().replace(" ", "-")
        (data / "evidence" / f"{slug}.md").write_text(_PROJECT.format(name=name, slug=slug))
    return data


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
    data_dir: Path, cache: Path, role: str, *, model_id: str | None = None, top_k: int = 5
) -> tuple[FitCheck, Deps, CountingComposer]:
    """A fit check on an example posting, with a counting composer in ``Deps``.

    ``top_k=5``: offline the limiter is retrieval, so strong-match reaches
    GENERATE only when the pack holds the whole catalogue.
    """
    settings = load_settings(data_dir, cache)
    deps = build_deps(settings, fake=True, run=Run.off())
    counting = CountingComposer(deps.composer, model_id)
    deps = dataclasses.replace(deps, composer=counting)
    evidence = {ev.evidence_id: ev for ev in load_evidence_dir(settings.evidence_dir)}
    check = check_fit(
        (EXAMPLE / "roles" / role).read_text(),
        profile=load_profile(settings.profile_path),
        evidence=evidence,
        deps=deps,
        top_k=top_k,
    )
    return check, deps, counting


class Started:
    """A stored CV, and the objects every revision call needs."""

    def __init__(self, cache: Path) -> None:
        self.fit: FitCheck
        self.deps: Deps
        self.composer: CountingComposer
        self.fit, self.deps, self.composer = fit_for(EXAMPLE, cache, "strong-match.txt")
        self.key = generate_cv(self.fit, deps=self.deps, now=current_month()).plan_key

    def revise(self, revision: Revision):
        return revise_cv(
            self.key,
            revision,
            profile=self.fit.profile,
            evidence=self.fit.evidence,
            deps=self.deps,
        )

    def undo(self):
        return undo_cv(self.key, deps=self.deps, profile_id=self.fit.profile.profile_id)

    def redo(self):
        return redo_cv(self.key, deps=self.deps, profile_id=self.fit.profile.profile_id)

    def moves(self) -> Moves:
        return available_moves(
            self.key, profile=self.fit.profile, evidence=self.fit.evidence, deps=self.deps
        )

    def current(self) -> int:
        stored = self.deps.cvs.get(self.key)
        assert stored is not None
        return stored.version

    def bullet(self, move: Move, *, term: str | None = None, job: int = 0) -> Revision:
        """A revision of the first line of the ``job``-th employer."""
        stored = self.deps.cvs.get(self.key)
        assert stored is not None
        first = stored.content.experience[job].bullets[0]
        position = self.fit.evidence[first.evidence_ids[0]].position_id
        target = Target(kind=TargetKind.BULLET, position_id=position, index=0)

        return Revision(target=target, move=move, term=term)

    def calls(self) -> int:
        return self.composer.revisions
