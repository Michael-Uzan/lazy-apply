"""Dropping ranked content until a CV fits.

The model is never asked to be shorter. It writes more than will fit, each
bullet carries the rank its requirement earned in the FitReport, and code
removes from the bottom. Deterministic, free, and it keeps exactly the
content that justifies the verdict.
"""

from lazyapply_core.compose.floor import FILL_RANK
from lazyapply_core.compose.history import HISTORY_RANK
from lazyapply_core.compose.render import loop
from lazyapply_core.compose.render.loop import render_to_fit
from lazyapply_core.compose.render.trim import TRIM_LIMIT, trim_extra, trim_once
from lazyapply_core.domain import CvBullet, CvContent, CvEntry, Link, Violation, ViolationKind


def entry(label: str, *ranks: int, period: str = "2022 - present") -> CvEntry:
    return CvEntry(
        label=label,
        period=period,
        detail="Engineer",
        bullets=tuple(CvBullet(text=f"{label} bullet {r}", rank=r) for r in ranks),
    )


def content(*entries: CvEntry) -> CvContent:
    return CvContent(summary="A summary.", experience=entries, projects=())


def projects(*entries: CvEntry) -> CvContent:
    return CvContent(summary="A summary.", projects=entries)


class TestDropOrder:
    def test_drops_the_highest_rank_first(self) -> None:
        trimmed = trim_once(content(entry("Northwind", 0, 2, 1)))
        assert [b.rank for b in trimmed.all_bullets] == [0, 1]

    def test_drops_across_entries_not_only_the_last(self) -> None:
        """Rank is global. The weakest bullet goes, wherever it lives -- here
        in the middle entry, which is neither the newest job nor the last."""
        trimmed = trim_once(
            content(entry("Northwind", 0), entry("Orchid", 1, 3), entry("Acme", 0, 2))
        )
        assert [b.text for b in trimmed.all_bullets] == [
            "Northwind bullet 0",
            "Orchid bullet 1",
            "Acme bullet 0",
            "Acme bullet 2",
        ]

    def test_a_tie_drops_the_older_entrys_bullet_wherever_it_sits(self) -> None:
        """Catches breaking a tie by document order alone. That only drops the
        older project while the page happens to be sorted newest-first, so a
        recent project (2026) would lose to an old one (2021)
        the moment the order changed."""
        older_first = projects(
            entry("Old Project", 0, period="2021"), entry("New Project", 0, period="2026")
        )
        trimmed = trim_once(older_first)
        assert [b.text for b in trimmed.all_bullets] == ["New Project bullet 0"]

    def test_an_undated_entry_counts_as_the_oldest(self) -> None:
        """Catches treating a missing period as newest, which would keep a
        project nobody dated over one the author did."""
        trimmed = trim_once(
            projects(entry("Undated", 0, period=""), entry("Dated", 0, period="2021"))
        )
        assert [b.text for b in trimmed.all_bullets] == ["Dated bullet 0"]

    def test_rank_still_beats_age(self) -> None:
        """Catches a tie-break that outranks rank: a weak bullet on a new
        project must still go before a strong one on an old project."""
        trimmed = trim_once(
            projects(entry("Old", 0, period="2019"), entry("New", 3, period="2026"))
        )
        assert [b.text for b in trimmed.all_bullets] == ["Old bullet 0"]

    def test_the_newest_job_keeps_three_lines_while_a_project_can_go(self) -> None:
        """Catches trimming by rank alone on the rendered page: the current
        job's two nice-to-have lines (rank 2) went before an old project's
        must-have line (rank 0), so a role about AI agents ended up with one
        line from the employer that did the AI work."""
        cv = CvContent(
            summary="A summary.",
            experience=(entry("Current", 0, 2, 2), entry("Older", 0, period="2019 - 2021")),
            projects=(entry("Tutorial", 0, period="2021"),),
        )
        trimmed = trim_once(cv)
        assert trimmed is not None
        assert [e.label for e in trimmed.projects] == []
        assert len(trimmed.experience[0].bullets) == 3

    def test_only_the_newest_job_is_protected(self) -> None:
        """Catches a floor on every job: the older job's weak line must still
        go before the page gives up."""
        cv = content(entry("Current", 0, 2, 2), entry("Older", 0, 2, period="2019 - 2021"))
        trimmed = trim_once(cv)
        assert trimmed is not None
        assert [len(e.bullets) for e in trimmed.experience] == [3, 1]

    def test_a_tie_drops_the_later_bullet(self) -> None:
        """Ties are broken by document order so trimming is deterministic."""
        trimmed = trim_once(projects(entry("Northwind", 1), entry("Orchid", 1)))
        assert [b.text for b in trimmed.all_bullets] == ["Northwind bullet 1"]

    def test_a_value_equal_bullet_elsewhere_is_not_also_dropped(self) -> None:
        """Two bullets can be equal by value and still be different bullets.

        `_without` drops by identity for this reason: `!=` would remove every
        bullet that compares equal to the victim, silently deleting content
        from an entry the trim loop never chose.
        """
        first = CvBullet(text="Shared duplicate bullet", rank=9)
        second = CvBullet(text="Shared duplicate bullet", rank=9)
        cv = projects(
            CvEntry(label="Northwind", period="2022", detail="", bullets=(first,)),
            CvEntry(label="Orchid", period="2021", detail="", bullets=(second,)),
        )

        trimmed = trim_once(cv)

        assert [e.label for e in trimmed.projects] == ["Northwind"]


class TestEmptying:
    def test_a_jobs_only_line_is_never_dropped(self) -> None:
        """Catches trimming by rank alone, which removes a whole job from the
        page -- the gap the plan went out of its way to close."""
        trimmed = trim_once(content(entry("Northwind", 0, 1), entry("Orchid", 4)))
        assert [e.label for e in trimmed.experience] == ["Northwind", "Orchid"]
        assert [b.rank for b in trimmed.all_bullets] == [0, 4]

    def test_nothing_is_dropped_when_every_job_is_down_to_one_line(self) -> None:
        """Catches a loop that, with no spare line left, takes a job anyway."""
        assert trim_once(content(entry("Northwind", 0), entry("Orchid", 4))) is None

    def test_a_project_with_no_bullets_left_is_removed(self) -> None:
        """A project heading with nothing under it is a formatting bug."""
        trimmed = trim_once(projects(entry("Northwind", 0), entry("Orchid", 1)))
        assert [e.label for e in trimmed.projects] == ["Northwind"]

    def test_a_project_losing_its_last_line_moves_to_the_link_line(self) -> None:
        """Catches deleting the entry outright. On a full page no line was
        reserved for it, nothing after the trim could fit one, and a real CV
        lost a project entirely -- the case the link line exists for."""
        link = Link(label="Code", url="https://example.com/orchid")
        orchid = entry("Orchid", 1).model_copy(update={"links": (link,)})
        named = CvEntry(label="Acme", period="", detail="")
        page = projects(entry("Northwind", 0), orchid).model_copy(
            update={"more_projects": (named,)}
        )

        trimmed = trim_once(page)

        assert [e.label for e in trimmed.more_projects] == ["Orchid", "Acme"]
        moved = trimmed.more_projects[0]
        assert (moved.links, moved.bullets, moved.period) == ((link,), (), "")

    def test_a_project_the_header_links_is_not_moved(self) -> None:
        """Catches naming a project the reader already reaches from the top of
        the page, which ``link_entries`` leaves out for the same reason."""
        url = "https://example.com/orchid"
        orchid = entry("Orchid", 1).model_copy(update={"links": (Link(label="Code", url=url),)})

        trimmed = trim_once(projects(entry("Northwind", 0), orchid), linked=frozenset({url}))

        assert trimmed.more_projects == ()

    def test_returns_none_when_nothing_is_left_to_drop(self) -> None:
        assert trim_once(content()) is None

    def test_summary_is_never_trimmed(self) -> None:
        """The summary is the role-specific part. Losing it defeats the point."""
        trimmed = trim_once(content(entry("Northwind", 0, 1)))
        assert trimmed is not None
        assert trimmed.summary == "A summary."


class TestMustHaves:
    def test_the_only_line_for_a_must_have_is_not_dropped(self) -> None:
        """Catches trimming by rank alone, which can remove the one line a
        verdict rests on and fail the whole CV afterwards."""
        cv = projects(entry("Northwind", 1), entry("Orchid", 2))
        covers = {"Orchid bullet 2": frozenset({"python"})}

        trimmed = trim_once(cv, covers)

        assert [b.text for b in trimmed.all_bullets] == ["Orchid bullet 2"]

    def test_a_must_have_shown_twice_can_lose_one(self) -> None:
        """Catches protecting every line that mentions a must-have, which
        leaves nothing to drop when the page repeats itself."""
        cv = projects(entry("Northwind", 0), entry("Orchid", 0))
        covers = {
            "Northwind bullet 0": frozenset({"python"}),
            "Orchid bullet 0": frozenset({"python"}),
        }

        trimmed = trim_once(cv, covers)

        assert [b.text for b in trimmed.all_bullets] == ["Northwind bullet 0"]


class TestExtras:
    def test_a_floor_bullet_goes_before_a_job_history_line(self) -> None:
        """Catches a floor ranked level with, or above, history: the trim
        would cut a job's only line to keep a project nobody asked about."""
        page = CvContent(
            summary="A summary.",
            experience=(entry("Northwind", 0, HISTORY_RANK),),
            projects=(entry("Atlas", FILL_RANK),),
        )

        trimmed = trim_once(page)

        assert [b.rank for e in trimmed.experience for b in e.bullets] == [0, HISTORY_RANK]

    def test_trim_extra_removes_a_floor_bullet(self) -> None:
        """Catches an extras pass that does nothing, leaving the hobbies line
        to go first."""
        page = CvContent(
            summary="A summary.",
            experience=(entry("Northwind", 0),),
            projects=(entry("Atlas", FILL_RANK, FILL_RANK),),
        )

        trimmed = trim_extra(page)

        assert trimmed is not None
        assert [b.rank for p in trimmed.projects for b in p.bullets] == [FILL_RANK]

    def test_trim_extra_never_touches_work_the_plan_asked_for(self) -> None:
        """Catches an extras pass that is just ``trim_once``: with no floor
        bullet left it would cut real evidence without counting the trim."""
        page = content(entry("Northwind", 0, 3, HISTORY_RANK))

        assert trim_extra(page) is None


class TestKept:
    """Lines a revision has just put on the page and must not trim away."""

    def _page(self) -> CvContent:
        return CvContent(
            summary="A summary.",
            experience=(entry("Northwind", 0, 1),),
            projects=(entry("Atlas", FILL_RANK, FILL_RANK), entry("Beta", FILL_RANK)),
        )

    def test_a_kept_fill_line_is_not_trimmed_first(self) -> None:
        """Catches protecting ``trim_once`` only. A promoted project is written
        at ``FILL_RANK``, which ``trim_extra`` removes first and uncounted, so
        an unprotected extras pass trims the project straight back out."""
        kept = frozenset({f"Atlas bullet {FILL_RANK}", f"Beta bullet {FILL_RANK}"})

        assert trim_extra(self._page(), keep=kept) is None

    def test_an_unkept_fill_line_still_goes_first(self) -> None:
        """Catches a ``keep`` that disables the extras pass: lines nobody
        protected must still be the first to go."""
        trimmed = trim_extra(self._page(), keep=frozenset({f"Atlas bullet {FILL_RANK}"}))

        assert trimmed is not None
        assert [p.label for p in trimmed.projects] == ["Atlas"]

    def test_trim_once_skips_kept_lines(self) -> None:
        """Catches a ``keep`` honoured by the extras pass but not by the main
        trim, which would cut the promoted line once the extras ran out."""
        kept = frozenset({f"Atlas bullet {FILL_RANK}", f"Beta bullet {FILL_RANK}"})

        trimmed = trim_once(self._page(), keep=kept)

        assert trimmed is not None
        assert "Northwind bullet 1" not in [b.text for b in trimmed.all_bullets]
        assert kept <= {b.text for b in trimmed.all_bullets}

    def test_nothing_spare_but_kept_returns_none(self) -> None:
        """Catches a trim that gives up the protected line when nothing else is
        left, which would report a fit by deleting what the user asked for."""
        page = CvContent(summary="A summary.", projects=(entry("Atlas", FILL_RANK),))

        assert trim_once(page, keep=frozenset({f"Atlas bullet {FILL_RANK}"})) is None

    def test_render_to_fit_never_cuts_a_kept_line(
        self, fit_fixtures_strong: dict, monkeypatch
    ) -> None:
        """Catches ``render_to_fit`` not passing ``keep`` down: the unit tests
        above would pass and the page would still lose the promoted project."""

        def too_many_lines(rendered: object, urls: object, *, found_urls: object) -> tuple:
            if len(self._current.all_bullets) <= 4:
                return ()
            return (Violation(kind=ViolationKind.PAGE_COUNT, detail="two pages"),)

        self._current = self._page()
        real_assemble = loop.assemble

        def watching(profile, content):  # type: ignore[no-untyped-def]
            self._current = content
            return real_assemble(profile, content)

        monkeypatch.setattr(loop, "assemble", watching)
        monkeypatch.setattr(loop, "verify_layout", too_many_lines)
        profile = fit_fixtures_strong["profile"].model_copy(update={"hobbies": ""})
        kept = frozenset({f"Atlas bullet {FILL_RANK}", f"Beta bullet {FILL_RANK}"})

        fit = render_to_fit(profile, self._page(), keep=kept)

        assert kept <= {b.text for b in fit.content.all_bullets}


class TestLimit:
    def test_the_loop_is_bounded(self) -> None:
        """An unbounded trim loop would silently return a one-bullet CV."""
        assert TRIM_LIMIT == 5
