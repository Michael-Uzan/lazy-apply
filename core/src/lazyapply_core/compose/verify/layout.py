"""Layout checks, run after rendering.

These need real boxes. Arial is proportional, so a character count says
nothing about how many lines an element occupies -- only the renderer knows,
and it is asked.

Over-budget is reported rather than raised, because the trim loop acts on it.
A violation here is a request to drop a bullet when it is a page count, and a
request to rewrite when it is anything else -- see ``render.loop._TRIMMABLE``.

``RenderedCv`` comes from ``render.measured``, not from ``render.weasy``, so
that the claim above about pure code is true of the import as well: importing
``weasy`` loads WeasyPrint's native libraries, which this package needs no
part of.
"""

from __future__ import annotations

from lazyapply_core.compose import layout
from lazyapply_core.compose.render.measured import RenderedCv
from lazyapply_core.domain import Violation, ViolationKind


def verify_layout(
    rendered: RenderedCv,
    expected_urls: frozenset[str],
    *,
    found_urls: frozenset[str],
) -> tuple[Violation, ...]:
    """Check page count, per-element line budgets and link fidelity.

    Args:
        rendered: the laid-out document.
        expected_urls: every URL the template should have emitted -- the
            profile's own, plus the ones the content legitimately carries.
            Not the profile's alone: a project's Code/App links reach the
            template as ``CvEntry.links``, from evidence front matter, and
            ``profile.json`` has no field that could hold them. See
            ``render.loop._expected_urls``.
        found_urls: the URLs the PDF actually carries as link annotations.

    Raises:
        KeyError: if an element declares a ``data-budget`` name that
            ``layout.BUDGET`` does not define. A typo there would silently
            disable a check, so it fails instead.
    """
    return (*_pages(rendered), *_budgets(rendered), *_links(expected_urls, found_urls))


def _pages(rendered: RenderedCv) -> tuple[Violation, ...]:
    if rendered.page_count == 1:
        return ()
    return (
        Violation(
            kind=ViolationKind.PAGE_COUNT,
            detail=f"the CV is {rendered.page_count} pages; the template is one page",
        ),
    )


def _budgets(rendered: RenderedCv) -> tuple[Violation, ...]:
    violations: list[Violation] = []
    for box in rendered.boxes:
        allowed = layout.BUDGET[box.budget]
        used = layout.lines_for(box.height_pt)
        if used > allowed:
            violations.append(
                Violation(
                    kind=ViolationKind.LINE_BUDGET,
                    detail=f"{box.budget} uses {used} lines; the budget is {allowed}",
                )
            )
    return tuple(violations)


def _links(expected: frozenset[str], found: frozenset[str]) -> tuple[Violation, ...]:
    missing = sorted(expected - found)
    unexpected = sorted(found - expected)
    if not missing and not unexpected:
        return ()

    parts = []
    if missing:
        parts.append(f"missing {', '.join(missing)}")
    if unexpected:
        parts.append(f"unexpected {', '.join(unexpected)}")
    return (Violation(kind=ViolationKind.LINK_MISMATCH, detail=f"PDF links: {'; '.join(parts)}"),)
