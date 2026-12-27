"""Render, measure, trim, repeat.

This is one of the two cycles that make the composer a graph rather than a
chain. It lives here as a plain function so it can be tested without
LangGraph; a later slice wires the same steps as nodes.
"""

from __future__ import annotations

from collections.abc import Collection, Mapping
from dataclasses import dataclass

from lazyapply_core.compose.render.assemble import assemble
from lazyapply_core.compose.render.trim import TRIM_LIMIT, trim_extra, trim_once
from lazyapply_core.compose.render.weasy import RenderedCv, render_pdf
from lazyapply_core.compose.verify.layout import verify_layout
from lazyapply_core.domain import CvContent, Profile, Violation, ViolationKind

_TRIMMABLE = frozenset({ViolationKind.PAGE_COUNT})
"""The only violation kind dropping a bullet can plausibly fix.

Trimming removes whole bullets; it never shortens one. So it can only ever
change how much content the page carries:

- ``PAGE_COUNT`` is exactly that -- too much content for one page. Fixable.
- ``LINE_BUDGET`` is one element being too tall *by itself*. Dropping a
  different bullet leaves the offending element identical, and ``trim_once``
  chooses its victim by rank, so it cannot be aimed at the culprit either.
  The honest fix is a rewrite, which is the composer's job, not the loop's.
- ``LINK_MISMATCH`` is content fidelity, not size. Worse, trimming *can*
  silently "fix" one: ``trim.py`` drops an entry whose last bullet goes, so
  enough rounds would delete the very entry whose links did not match. A
  loop that trimmed on a link mismatch would be a loop that deletes a real
  project to make a check pass.
"""


@dataclass(frozen=True)
class FitResult:
    rendered: RenderedCv
    content: CvContent
    trims: int
    violations: tuple[Violation, ...]
    """Empty when the CV fits. Non-empty means the loop gave up, and the
    caller should fail rather than ship the PDF."""

    profile: Profile
    """The profile as rendered: the loop removes the hobbies line to fit, and a
    later stage re-rendering this page must not bring it back."""

    html: str
    """The markup this exact PDF was rendered from.

    Returned rather than left for the caller to rebuild, because the CV store
    keeps it beside the PDF so a stored CV can be diffed by hand -- and
    re-assembling from ``content`` would only *probably* reproduce it. The
    loop trims between renders, so the pair must come from the same pass or
    the stored HTML can show bullets the stored PDF does not have.
    """


def render_to_fit(
    profile: Profile,
    content: CvContent,
    *,
    covers: Mapping[str, frozenset[str]] | None = None,
    keep: Collection[str] = frozenset(),
) -> FitResult:
    """Render ``content``, dropping the weakest bullet until it fits one page.

    Bullets of projects the floor added go first and cost no trim, then the
    hobbies line, which costs none either: it says nothing about the work.
    ``covers`` and ``keep`` are ``trim_once``'s.

    A ``while True`` rather than the obvious ``for trims in range(...)``: the
    loop body always renders and verifies *before* it can return, so
    ``rendered`` and ``violations`` are bound on every path out, including
    giving up at ``TRIM_LIMIT``. A bounded ``for`` loop would need a value for
    those two names to fall back on if the loop ran out without ever
    returning from inside it -- and any such value would be a stale or fake
    render standing in for a real one, which is exactly the kind of bad PDF
    this function exists to refuse to ship.

    Only a ``PAGE_COUNT`` violation drives another round -- see
    ``_TRIMMABLE`` for why the other two kinds cannot be trimmed away. Anything
    else returns on the first render rather than spending four more on a
    verdict that cannot change, which is the bug this discrimination fixes: a
    single over-long bullet used to exhaust the whole budget and then report
    the violation it had reported all along.

    Bounded by ``TRIM_LIMIT``. Exhausting it returns the last attempt
    together with its violations rather than raising, so the caller can
    report what was still wrong.
    """
    trims = 0

    while True:
        html = assemble(profile, content)
        rendered = render_pdf(html)
        urls = expected_urls(profile, content)
        violations = verify_layout(rendered, urls, found_urls=pdf_urls(rendered))
        if not violations or any(v.kind not in _TRIMMABLE for v in violations):
            return FitResult(rendered, content, trims, violations, profile, html)
        linked = {str(link.url) for link in profile.links}
        # Before the hobbies and before the count: an added project is an
        # extra, and costs the page nothing the plan asked for.
        extra = trim_extra(content, linked=linked, keep=keep)
        if extra is not None:
            content = extra
            continue
        if profile.hobbies:
            profile = profile.model_copy(update={"hobbies": ""})
            continue
        if trims >= TRIM_LIMIT:
            return FitResult(rendered, content, trims, violations, profile, html)

        smaller = trim_once(content, covers, linked=linked, keep=keep)
        if smaller is None:
            return FitResult(rendered, content, trims, violations, profile, html)
        content = smaller
        trims += 1


def render_as_is(profile: Profile, content: CvContent, *, trims: int = 0) -> FitResult:
    """One render and one layout check, with nothing removed to make it pass.

    For stages that add to a page that already fits and must not pay for it
    with content: the answer to "does it still fit" is read off ``violations``,
    and a caller that gets any back keeps the page it had. ``render_to_fit``
    cannot serve them -- it drops the hobbies line, then bullets, to get a yes.
    """
    html = assemble(profile, content)
    rendered = render_pdf(html)
    violations = verify_layout(
        rendered, expected_urls(profile, content), found_urls=pdf_urls(rendered)
    )

    return FitResult(rendered, content, trims, violations, profile, html)


def expected_urls(profile: Profile, content: CvContent) -> frozenset[str]:
    """Every URL the template is expected to emit, from both of its inputs.

    The profile is not the only source, and treating it as one was a bug.
    Project links -- a project's Code and App URLs -- come from evidence front
    matter and reach the template as ``CvEntry.links``; ``profile.json`` has no
    field that could hold them. Expecting the profile's URLs alone therefore
    made every CV that cites a project a ``LINK_MISMATCH``, and the trim loop's
    response to that would have been to drop bullets until the project entry
    disappeared -- "fixing" the mismatch by deleting the content it was
    complaining about (``trim.py`` drops an entry with its last bullet).

    Recomputed on every pass of the loop rather than once, for the same
    reason: trimming can remove an entry, and the URLs it carried stop being
    expected the moment it does.
    """
    entries = (*content.experience, *content.projects, *content.more_projects)
    return frozenset(
        {
            *(str(link.url) for link in profile.links),
            *(str(e.url) for e in profile.education if e.url),
            *(str(entry.url) for entry in entries if entry.url),
            *(str(link.url) for entry in entries for link in entry.links),
        }
    )


def pdf_urls(rendered: RenderedCv) -> frozenset[str]:
    """URLs the rendered document actually carries as link annotations."""
    return frozenset(rendered.links)
