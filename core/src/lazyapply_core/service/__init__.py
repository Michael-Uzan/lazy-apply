"""The pipeline as plain functions.

The CLI and the future API are both thin callers of this package: it takes
text and domain objects, returns domain objects, and never prints or reads a
path.
"""

from __future__ import annotations

from lazyapply_core.service.deps import USER_ERRORS, Deps, build_deps

__all__ = ["USER_ERRORS", "Deps", "build_deps"]
