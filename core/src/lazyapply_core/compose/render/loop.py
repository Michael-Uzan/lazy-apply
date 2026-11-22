"""Render, measure, trim, repeat.

This is one of the two cycles that make the composer a graph rather than a
chain. It lives here as a plain function so it can be tested without
LangGraph; a later slice wires the same steps as nodes.
"""

from __future__ import annotations

from dataclasses import dataclass

from lazyapply_core.compose.render.assemble import assemble
from lazyapply_core.compose.render.trim import TRIM_LIMIT, trim_once
from lazyapply_core.compose.render.weasy import RenderedCv, render_pdf
from lazyapply_core.compose.verify.layout import verify_layout
from lazyapply_core.domain import CvContent, Profile, Violation


@dataclass(frozen=True)
class FitResult:
    rendered: RenderedCv
    content: CvContent
    trims: int
    violations: tuple[Violation, ...]
    """Empty when the CV fits. Non-empty means the loop gave up, and the
    caller should fail rather than ship the PDF."""


def render_to_fit(profile: Profile, content: CvContent) -> FitResult:
    """Render ``content``, dropping the weakest bullet until it fits one page.

    A ``while True`` rather than the obvious ``for trims in range(...)``: the
    loop body always renders and verifies *before* it can return, so
    ``rendered`` and ``violations`` are bound on every path out, including
    giving up at ``TRIM_LIMIT``. A bounded ``for`` loop would need a value for
    those two names to fall back on if the loop ran out without ever
    returning from inside it -- and any such value would be a stale or fake
    render standing in for a real one, which is exactly the kind of bad PDF
    this function exists to refuse to ship.

    Bounded by ``TRIM_LIMIT``. Exhausting it returns the last attempt
    together with its violations rather than raising, so the caller can
    report what was still wrong.
    """
    urls = _profile_urls(profile)
    trims = 0

    while True:
        rendered = render_pdf(assemble(profile, content))
        violations = verify_layout(rendered, urls, found_urls=_pdf_urls(rendered))
        if not violations or trims >= TRIM_LIMIT:
            return FitResult(rendered, content, trims, violations)

        smaller = trim_once(content)
        if smaller is None:
            return FitResult(rendered, content, trims, violations)
        content = smaller
        trims += 1


def _profile_urls(profile: Profile) -> frozenset[str]:
    """Every URL the template is expected to emit, from the profile alone."""
    return frozenset(
        {
            *(str(link.url) for link in profile.links),
            *(str(p.url) for p in profile.positions if p.url),
            *(str(e.url) for e in profile.education if e.url),
        }
    )


def _pdf_urls(rendered: RenderedCv) -> frozenset[str]:
    """URLs the rendered document actually carries as link annotations."""
    return frozenset(rendered.links)
