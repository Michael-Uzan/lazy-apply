"""The pipeline as plain functions.

The CLI and the future API are both thin callers of this package: it takes
text and domain objects, returns domain objects, and never prints or reads a
path.
"""

from __future__ import annotations

from lazyapply_core.service.application import (
    ApplicationRecord,
    folder_name,
    pdf_file_name,
)
from lazyapply_core.service.deps import USER_ERRORS, Deps, build_deps, with_models
from lazyapply_core.service.fit import FitCheck, check_fit
from lazyapply_core.service.generate import generate_cv
from lazyapply_core.service.moves import Moves, TargetMoves, available_moves
from lazyapply_core.service.plan import CvPlan, plan_cv
from lazyapply_core.service.polish import polish_story
from lazyapply_core.service.revise import RevisedCv, redo_cv, revise_cv, undo_cv
from lazyapply_core.service.stored import current_cv

__all__ = [
    "USER_ERRORS",
    "ApplicationRecord",
    "CvPlan",
    "Deps",
    "FitCheck",
    "Moves",
    "RevisedCv",
    "TargetMoves",
    "available_moves",
    "build_deps",
    "check_fit",
    "current_cv",
    "folder_name",
    "generate_cv",
    "pdf_file_name",
    "plan_cv",
    "polish_story",
    "redo_cv",
    "revise_cv",
    "undo_cv",
    "with_models",
]
