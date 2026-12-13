"""The room fill: add ranked projects while the page still fits.

Real renderer and parser, fictional projects. The contract under test is that
a project is added only when the page is *exactly as good* with it -- one page,
no trimmed bullet, hobbies kept, bullets grounded -- and that the first miss
stops the fill.
"""

from typing import Any

from conftest import NOW
from lazyapply_core.compose.cache import BulletCache
from lazyapply_core.compose.content import build_content
from lazyapply_core.compose.fake import FakeComposer
from lazyapply_core.compose.fill import fill_projects
from lazyapply_core.compose.pipeline import compose_cv
from lazyapply_core.compose.plan import build_plan
from lazyapply_core.compose.render.loop import FitResult, render_as_is, render_to_fit
from lazyapply_core.compose.schema import ComposedBullet, PositionBullets
from lazyapply_core.domain import CvBullet, Evidence
from lazyapply_core.ingest.parser import parse_evidence


def _project(name: str) -> tuple[Evidence, ...]:
    head = f"---\nkind: project\nname: {name}\nlinks:\n  Code: https://example.com/{name}\n---\n\n"
    blocks = "".join(f"## {name} {n}\ntags: [rag]\n\nBuilt {name} part {n}.\n\n" for n in (1, 2))
    return parse_evidence(head + blocks, source_file=f"evidence/{name}.md")


class _Setup:
    """A rendered page for the strong fixture plus three unplanned projects."""

    def __init__(
        self, fixtures: dict[str, Any], *, order: tuple[str, ...], hobbies: str = ""
    ) -> None:
        self.profile = fixtures["profile"].model_copy(update={"hobbies": hobbies})
        self.role = fixtures["role"]
        self.evidence = (
            *fixtures["evidence"],
            *_project("alpha"),
            *_project("beta"),
            *_project("gamma"),
        )
        self.by_id = {ev.evidence_id: ev for ev in self.evidence}
        plan = build_plan(
            report=fixtures["report"], role=self.role, profile=self.profile, evidence=self.evidence
        )
        self.plan = plan.model_copy(update={"project_order": order})
        self.composer = FakeComposer()
        self.bullets = {
            p.position_id: self.composer.write_position(
                p, evidence=self.by_id, profile=self.profile, role=self.role
            )
            for p in self.plan.positions
        }
        self.summary = "A summary."
        content = build_content(self.plan, bullets=self.bullets, summary=self.summary)
        self.previous = render_to_fit(self.profile, content)

    def fill(self, **overrides: Any) -> Any:
        args: dict[str, Any] = {
            "previous": self.previous,
            "plan": self.plan,
            "bullets": self.bullets,
            "summary": self.summary,
            "role": self.role,
            "profile": self.profile,
            "evidence": self.by_id,
            "composer": self.composer,
            "cache": None,
            "model_id": "fake",
        }
        return fill_projects(**{**args, **overrides})


def _packed(setup: _Setup) -> FitResult:
    """The previous page with experience bullets added until one more would not fit."""
    current = setup.previous
    filler = CvBullet(text="Shipped a thing.", rank=0)
    while True:
        first, *rest = current.content.experience
        bigger = current.content.model_copy(
            update={
                "experience": (
                    first.model_copy(update={"bullets": (*first.bullets, filler)}),
                    *rest,
                )
            }
        )
        attempt = render_as_is(current.profile, bigger, trims=current.trims)
        if attempt.violations:
            return current
        current = attempt


def test_a_project_that_fits_is_added_in_rank_order(fit_fixtures_strong) -> None:
    """Catches filling in file order: the model's judgment of fit would decide
    nothing and the alphabet would."""
    setup = _Setup(fit_fixtures_strong, order=("beta", "alpha", "gamma"))

    result = setup.fill()

    assert result.added[:2] == ("beta", "alpha")
    labels = [entry.label for entry in result.fit.content.projects]
    assert labels.index("beta") < labels.index("alpha")
    assert result.fit.violations == ()
    assert result.fit.rendered.page_count == 1


def test_a_project_that_does_not_fit_is_rejected_and_stops_the_fill(fit_fixtures_strong) -> None:
    """Catches accepting a project the page cannot hold: it would be trimmed
    away or push the CV to a second page. The first miss stops the fill so a
    smaller project later in the ranking cannot jump the queue."""
    setup = _Setup(fit_fixtures_strong, order=("alpha", "beta"), hobbies="Bouldering.")
    packed = _packed(setup)

    result = setup.fill(previous=packed)

    assert result.added == ()
    assert result.fit.content.projects == packed.content.projects
    assert result.fit.profile.hobbies == "Bouldering."


def test_trimmed_bullets_are_not_brought_back(fit_fixtures_strong) -> None:
    """Catches rebuilding the page from the plan: every bullet the trim loop
    removed would return, and the page would no longer be the one checked."""
    setup = _Setup(fit_fixtures_strong, order=("alpha",))
    first, *rest = setup.previous.content.experience
    slimmer = setup.previous.content.model_copy(
        update={"experience": (first.model_copy(update={"bullets": first.bullets[:1]}), *rest)}
    )
    previous = render_as_is(setup.previous.profile, slimmer, trims=1)

    result = setup.fill(previous=previous)

    assert result.added
    assert result.fit.content.experience == slimmer.experience


def test_the_fill_stops_at_the_ceiling(fit_fixtures_strong) -> None:
    """Catches an unbounded fill: a profile with thirty projects would be asked
    for thirty compositions."""
    setup = _Setup(fit_fixtures_strong, order=("alpha", "beta", "gamma"))

    result = setup.fill(limit=1)

    assert result.added == ("alpha",)


def test_an_added_project_leaves_the_link_line(fit_fixtures_strong) -> None:
    """Catches a line built before the fill: a project would appear as a full
    entry and again as a name below it."""
    setup = _Setup(fit_fixtures_strong, order=("alpha", "beta", "gamma"))

    result = setup.fill(limit=1)

    assert [entry.label for entry in result.fit.content.more_projects] == ["beta", "gamma"]


def test_an_ungrounded_bullet_is_not_added(fit_fixtures_strong) -> None:
    """Catches skipping verification for the fill: it runs after the graph's
    own verify node, so nothing else would ever check these lines."""

    class Ungrounded(FakeComposer):
        def write_position(self, position: Any, **kwargs: Any) -> PositionBullets:
            if not position.entries[0].requirement_id.startswith("project_fill_"):
                return super().write_position(position, **kwargs)
            return PositionBullets(
                bullets=[
                    ComposedBullet(
                        requirement_id=position.entries[0].requirement_id,
                        evidence_ids=["ev_nowhere__nothing"],
                        text="Built something.",
                    )
                ]
            )

    setup = _Setup(fit_fixtures_strong, order=("alpha",))

    result = setup.fill(composer=Ungrounded())

    assert result.added == ()


def test_no_ranking_means_no_change(fit_fixtures_strong) -> None:
    """Catches a fill that invents candidates when the ranking is empty."""
    setup = _Setup(fit_fixtures_strong, order=())

    result = setup.fill()

    assert result.added == ()
    assert result.fit == setup.previous


def test_a_cached_position_is_not_composed_again(fit_fixtures_strong, tmp_path) -> None:
    """Catches a fill that bypasses the bullet cache: every run would repay
    for the same project."""
    setup = _Setup(fit_fixtures_strong, order=("alpha",))
    cache = BulletCache(tmp_path)
    first = setup.fill(cache=cache, limit=1)
    position = first.plan.positions[-1]
    from lazyapply_core.compose.keys import position_key

    cache.put(position_key(position, by_id=setup.by_id, model_id="fake"), first.bullets["alpha"])
    before = setup.composer.positions

    setup.fill(cache=cache, limit=1)

    assert setup.composer.positions == before


def test_the_whole_run_adds_projects_to_the_final_plan(fit_fixtures_strong) -> None:
    """Catches a fill node that is not wired into the graph: the floor alone
    would give two projects, never three."""
    evidence = (*fit_fixtures_strong["evidence"], *_project("alpha"), *_project("beta"))
    by_id = {ev.evidence_id: ev for ev in evidence}
    result = compose_cv(
        report=fit_fixtures_strong["report"],
        role=fit_fixtures_strong["role"],
        profile=fit_fixtures_strong["profile"],
        evidence=by_id,
        composer=FakeComposer(),
        now=NOW,
    )

    labels = {p.label for p in result.plan.positions}
    assert {"alpha", "beta"} <= labels
    assert result.rendered.page_count == 1
