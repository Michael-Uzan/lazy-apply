"""The pipeline as plain functions.

The CLI and the future API are both thin callers of this package: it takes
text and domain objects, returns domain objects, and never prints or reads a
path.
"""

from __future__ import annotations

from lazyapply_core.service.deps import USER_ERRORS, Deps, build_deps
from lazyapply_core.service.fit import FitCheck, check_fit
from lazyapply_core.service.generate import generate_cv
from lazyapply_core.service.moves import Moves, TargetMoves, available_moves
from lazyapply_core.service.plan import CvPlan, plan_cv
from lazyapply_core.service.revise import RevisedCv, revise_cv, undo_cv

__all__ = [
    "USER_ERRORS",
    "CvPlan",
    "Deps",
    "FitCheck",
    "Moves",
    "RevisedCv",
    "TargetMoves",
    "available_moves",
    "build_deps",
    "check_fit",
    "generate_cv",
    "plan_cv",
    "revise_cv",
    "undo_cv",
]
