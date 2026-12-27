"""PROMOTE: a link-line project written out as a full entry.

The page comes from the real offline pipeline over the example plus enough extra
projects that two of them end up on the link line, so what is promoted is what
``lazyapply cv`` would have left there.
"""

import dataclasses
import shutil
from pathlib import Path
from typing import Any

import pytest

from lazyapply_core.cli._shared import current_month
from lazyapply_core.compose.render import loop
from lazyapply_core.compose.revise.promote import promote_to_page
from lazyapply_core.compose.revise.refused import RevisionRefused
from lazyapply_core.compose.schema import ComposedBullet, PositionBullets
from lazyapply_core.domain import Move, Revision, Target, TargetKind, Violation, ViolationKind
from lazyapply_core.service import generate_cv
from service_fixtures import _PROJECT, EXAMPLE, Started, fit_for

LAZY = "lazy-apply"
NAMES = (
    "Vector Search CLI",
    "Budget App",
    "Chess Clock",
    "Alpha Tool",
    "Beta Tool",
    "Gamma Tool",
    "Delta Tool",
)


class Crowded(Started):
    """A stored CV with two projects left on the link line."""

    def __init__(self, cache: Path) -> None:
        data = cache / "data"
        cache = cache / "cache"
        shutil.copytree(EXAMPLE, data)
        for name in NAMES:
            slug = name.lower().replace(" ", "-")
            (data / "evidence" / f"{slug}.md").write_text(_PROJECT.format(name=name, slug=slug))
        self.fit, self.deps, self.composer = fit_for(data, cache, "strong-match.txt")
        self.key = generate_cv(self.fit, deps=self.deps, now=current_month()).plan_key

    def page(self) -> Any:
        stored = self.deps.cvs.get(self.key)
        assert stored is not None
        return stored.content

    def promote(self, position_id: str) -> Revision:
        target = Target(kind=TargetKind.PROJECT, position_id=position_id)

        return Revision(target=target, move=Move.PROMOTE)


@pytest.fixture
def crowded(tmp_path: Path) -> Crowded:
    """Unseeded: the fake extractor keeps this posting at GENERATE with the extras."""
    return Crowded(tmp_path)


def named(page: Any) -> list[str]:
    return [entry.label for entry in page.more_projects]


def test_promote_puts_the_project_on_the_page_and_off_the_link_line(crowded: Crowded) -> None:
    """Catches a promote that adds the entry and leaves the name on the link
    line too, so the reader sees the project twice."""
    before = crowded.page()
    assert "Lazy Apply" in named(before)

    revised = crowded.revise(crowded.promote(LAZY))

    assert "Lazy Apply" in [entry.label for entry in revised.content.projects]
    assert "Lazy Apply" not in named(revised.content)


def test_promoted_bullets_survive_a_full_page(
    crowded: Crowded, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Catches the #9 failure: the fit trims the new lines first, because they
    carry the fill rank, and the project is back on the link line. The page is
    made full by letting it hold nine lines fewer than it held before, so every
    extra project ahead of the promoted one has to go first."""
    allowed = len(crowded.page().all_bullets) - 9
    seen: list[Any] = []
    real_assemble, real_verify = loop.assemble, loop.verify_layout

    def assemble(profile: Any, content: Any) -> Any:
        seen.append(content)
        return real_assemble(profile, content)

    def verify(*args: Any, **kwargs: Any) -> Any:
        found = real_verify(*args, **kwargs)
        if len(seen[-1].all_bullets) <= allowed:
            return found
        return (*found, Violation(kind=ViolationKind.PAGE_COUNT, detail="the page runs to two"))

    monkeypatch.setattr(loop, "assemble", assemble)
    monkeypatch.setattr(loop, "verify_layout", verify)

    revised = crowded.revise(crowded.promote(LAZY))

    entry = next(e for e in revised.content.projects if e.label == "Lazy Apply")
    assert len(entry.bullets) >= 2


def test_promote_on_a_full_entry_is_refused(crowded: Crowded) -> None:
    """Catches a promote that writes a second entry for a project already shown."""
    shown = crowded.page().projects[0]
    position = crowded.fit.evidence[shown.bullets[0].evidence_ids[0]].position_id

    with pytest.raises(RevisionRefused, match="already a full entry"):
        crowded.revise(crowded.promote(position))

    assert crowded.current() == 1


def test_promote_of_a_project_the_page_never_named_is_refused(crowded: Crowded) -> None:
    """Catches a promote that writes any project in the evidence, named or not."""
    with pytest.raises(RevisionRefused):
        crowded.revise(crowded.promote("no-such-project"))


def test_drop_on_a_link_line_project_says_where_it_is(crowded: Crowded) -> None:
    """Catches the stock "no line is on this CV", which tells the owner nothing
    about the project they can plainly see on the page."""
    revision = Revision(target=Target(kind=TargetKind.PROJECT, position_id=LAZY), move=Move.DROP)

    with pytest.raises(RevisionRefused, match="link line"):
        crowded.revise(revision)


def test_promote_refuses_when_the_composer_writes_an_ungrounded_line(crowded: Crowded) -> None:
    """Catches a promote that skips the first draft's checks: a line citing a
    block from another employer must not reach the page."""
    other = next(block for block in crowded.fit.evidence.values() if block.position_id != LAZY)

    inner = crowded.deps.composer

    class Wrong:
        model_id = inner.model_id

        def __getattr__(self, name: str) -> Any:
            return getattr(inner, name)

        def write_position(self, position: Any, **kwargs: Any) -> PositionBullets:
            return PositionBullets(
                bullets=[
                    ComposedBullet(
                        requirement_id=entry.requirement_id,
                        evidence_ids=[other.evidence_id],
                        text="Built it.",
                    )
                    for entry in position.entries
                ]
            )

    crowded.deps = dataclasses.replace(crowded.deps, composer=Wrong())

    with pytest.raises(RevisionRefused, match="could not be written"):
        crowded.revise(crowded.promote(LAZY))

    assert crowded.current() == 1


def test_undo_after_promote_returns_the_project_to_the_link_line(crowded: Crowded) -> None:
    """Catches an undo that restores the page but not the link line."""
    first = crowded.deps.cvs.get(crowded.key)
    assert first is not None
    crowded.revise(crowded.promote(LAZY))

    restored = crowded.undo()

    assert restored.pdf == first.pdf
    assert "Lazy Apply" in named(restored.content)


def test_the_promoted_project_has_a_manifest_key(crowded: Crowded) -> None:
    """Catches a manifest built from the old keys alone: it would raise on the
    new project's lines, or store them with no key a later check can read."""
    crowded.revise(crowded.promote(LAZY))

    stored = crowded.deps.cvs.get(crowded.key)
    assert stored is not None
    keyed = {
        crowded.fit.evidence[line.evidence_id].position_id
        for line in stored.manifest.bullets
        if line.position_key
    }
    assert LAZY in keyed


def test_a_promote_that_still_overflows_is_refused_and_spends_no_revision(
    crowded: Crowded, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Catches a promote stored after the trim loop gave up: a two-page PDF
    labelled one page, and a revision spent on it."""
    real = loop.render_to_fit

    def too_long(*args: Any, **kwargs: Any) -> Any:
        result = real(*args, **kwargs)
        overflow = Violation(kind=ViolationKind.PAGE_COUNT, detail="the page runs to two")

        return dataclasses.replace(result, violations=(overflow,))

    monkeypatch.setattr(loop, "render_to_fit", too_long)

    with pytest.raises(RevisionRefused, match="one page"):
        crowded.revise(crowded.promote(LAZY))

    assert crowded.deps.cvs.versions(crowded.key) == (1,)


def test_promote_keeps_every_must_have_the_page_answered(
    crowded: Crowded, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Catches a promote that skips coverage after the fit: the trim can cost
    the page the only showing of a must-have, and promote adds lines, so a
    check that only compares before and after the move would never see it."""
    real = loop.render_to_fit
    first_job = crowded.page().experience[0].label

    def trims_the_wrong_line(*args: Any, **kwargs: Any) -> Any:
        result = real(*args, **kwargs)
        thinner = tuple(
            entry.model_copy(update={"bullets": entry.bullets[1:]})
            if entry.label == first_job
            else entry
            for entry in result.content.experience
        )

        return dataclasses.replace(
            result, content=result.content.model_copy(update={"experience": thinner})
        )

    monkeypatch.setattr(loop, "render_to_fit", trims_the_wrong_line)

    with pytest.raises(RevisionRefused, match="unanswered"):
        crowded.revise(crowded.promote(LAZY))

    assert crowded.deps.cvs.versions(crowded.key) == (1,)


def test_two_link_entries_with_one_label_are_not_promoted(crowded: Crowded) -> None:
    """Catches a promote that takes the first of two same-named entries: a
    label cannot name a project, so it could write the wrong one."""
    page = crowded.page()
    twin = next(entry for entry in page.more_projects if entry.label == "Lazy Apply")
    doubled = page.model_copy(update={"more_projects": (*page.more_projects, twin)})
    stored = crowded.deps.cvs.get(crowded.key)
    assert stored is not None

    with pytest.raises(RevisionRefused, match="more than one"):
        promote_to_page(
            doubled,
            LAZY,
            role=stored.manifest.role,
            profile=crowded.fit.profile,
            evidence=crowded.fit.evidence,
            composer=crowded.deps.composer,
        )
