"""Pure domain types.

This package imports nothing from its siblings and touches no network, no disk
and no API. Everything here can be constructed in a test in one line.
"""

from lazyapply_core.domain.cv import CvBullet, CvContent, CvEntry
from lazyapply_core.domain.evidence import (
    AiKind,
    EndDate,
    Evidence,
    EvidenceId,
    EvidenceKind,
    ScoredEvidence,
    YearMonth,
    make_evidence_id,
)
from lazyapply_core.domain.fit import (
    FitReport,
    MatchStatus,
    RequirementMatch,
    Verdict,
)
from lazyapply_core.domain.job import Job, JobMatch, JobState, Mode
from lazyapply_core.domain.links import Link
from lazyapply_core.domain.manifest import CvManifest, ManifestBullet
from lazyapply_core.domain.pack import EvidencePack, RequirementEvidence
from lazyapply_core.domain.plan import (
    CutReason,
    PlanEntry,
    PositionCut,
    PositionPlan,
    SelectionPlan,
)
from lazyapply_core.domain.profile import (
    MAX_LINKS,
    Education,
    Position,
    Profile,
    TargetRole,
)
from lazyapply_core.domain.progress import Progress, Stage, no_progress
from lazyapply_core.domain.revision import (
    ALLOWED_MOVES,
    TERM_MOVES,
    Move,
    Revision,
    Target,
    TargetKind,
)
from lazyapply_core.domain.role import (
    Requirement,
    RequirementCategory,
    RequirementKind,
    Role,
)
from lazyapply_core.domain.violation import Violation, ViolationKind

__all__ = [
    "ALLOWED_MOVES",
    "MAX_LINKS",
    "TERM_MOVES",
    "AiKind",
    "CutReason",
    "CvBullet",
    "CvContent",
    "CvEntry",
    "CvManifest",
    "Education",
    "EndDate",
    "Evidence",
    "EvidenceId",
    "EvidenceKind",
    "EvidencePack",
    "FitReport",
    "Job",
    "JobMatch",
    "JobState",
    "Link",
    "ManifestBullet",
    "MatchStatus",
    "Mode",
    "Move",
    "PlanEntry",
    "Position",
    "PositionCut",
    "PositionPlan",
    "Profile",
    "Progress",
    "Requirement",
    "RequirementCategory",
    "RequirementEvidence",
    "RequirementKind",
    "RequirementMatch",
    "Revision",
    "Role",
    "ScoredEvidence",
    "SelectionPlan",
    "Stage",
    "Target",
    "TargetKind",
    "TargetRole",
    "Verdict",
    "Violation",
    "ViolationKind",
    "YearMonth",
    "make_evidence_id",
    "no_progress",
]
