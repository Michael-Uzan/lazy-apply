# CV Composer — Model, Verification and Cache Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Turn the pure-code foundation of slices 1–4 into a working CV generator: a model writes the prose, pure code verifies every fact in it, a repair cycle gets one chance to fix what it got wrong, and a content-hash cache makes the second run free.

**Architecture:** A `Composer` protocol with an offline fake and a Claude implementation, wired as a LangGraph graph whose two cycles — repair and trim — are the reason it is a graph rather than a chain. Every node delegates to a function already unit-tested without LangGraph. Content verification runs before render, so a wrong number never costs a page layout. Reuse is exact hash equality, never a similarity threshold.

**Tech Stack:** Python 3.12, pydantic v2, LangGraph 1.2, Jinja2, WeasyPrint, Anthropic SDK (`claude-haiku-4-5`), typer, pytest, ruff, mypy strict.

**Spec:** `docs/phase-2-design.md`

**Predecessor plan:** `docs/superpowers/plans/2026-11-21-cv-composer-foundation.md` (slices 1–4, shipped). Task numbering continues from Task 14.

## Global Constraints

- Target ~200 lines per source file. Split before a file sprawls.
- `domain/` imports nothing from sibling packages and touches no network or disk.
- Every new pure function is written test-first: failing test, watch it fail, minimal implementation, watch it pass, commit.
- Every test must name the wrong implementation it would catch. A test whose docstring cannot say what bug it detects is not pulling its weight.
- `ruff check`, `ruff format --check` and `mypy` (strict, `files = ["src/lazyapply_core"]`) must pass before every commit. Run from `core/`.
- The whole suite stays offline: no API key, no Qdrant, no network, no LangSmith tracing. Current baseline is 582 tests in ~6 seconds.
- Layout numbers appear in exactly one place, `compose/layout.py`. Never duplicated into CSS by hand.
- **The model writes prose; code owns the facts and the layout.** No model output is ever consulted for an employer, a date, a title, a degree, a rank or a line budget.
- Real career data stays gitignored. Anything committed goes in `data/example/`.
- Commit at the end of every task. **Review gate at the end of every slice** — stop, walk the user through the code, wait before starting the next slice.

---

## Amendments to the design spec

Three gaps in `docs/phase-2-design.md` were identified while planning. Each is resolved here; the spec is updated in the task that implements it.

| # | Gap | Resolution | Task |
|---|---|---|---|
| A | The `SelectionPlan` → `CvContent` bridge is not named as a deliverable in any slice, yet nothing can render without it | `compose/content.py`, slice 5 | 17 |
| B | `BUDGET["project_what"]` and `BUDGET["project_how"]` have nothing to apply to — `CvContent` does not model the what/how split, and the template emits `data-budget="bullet"` for project bullets | `CvBullet` gains a `budget` field, assigned by code from position kind and list index | 15 |
| C | Slice 7's verifier list should name the employer/dates/title byte-identical check explicitly — it is the mitigation for the one hard-fact guarantee that is conventional rather than structural | Named as its own check and its own task | 24 |

Two spec items are **deliberately deferred**, with reasons, and are called out again in Task 30's README:

| Item | Why deferred |
|---|---|
| `manifest.requirement_vector` and the "94% similar to Meridian Systems. Reuse? [y/N]" prompt | The vector's only consumer is that prompt, and the prompt appears in no slice of the design's own build order. It also needs a threshold tuned from labelled role pairs, which the golden set does not yet carry. Deferring it costs nothing: exact `plan_key` reuse is the gate, and the prompt was only ever display. |
| LLM-judge prose quality in `lazyapply eval --cv` | The one non-deterministic metric in the design. It needs a rubric and a sample design that the spec does not specify, and it spends money on every eval run. The deterministic metrics — fact violations, coverage, page count, cache hit rate, cost — all ship in slice 9. |

---

## File Structure

| File | Responsibility | Task |
|---|---|---|
| `core/src/lazyapply_core/domain/cv.py` | `CvBullet` gains `budget` | 15 |
| `core/src/lazyapply_core/templates/cv.html.j2` | emits each bullet's own budget name | 15 |
| `core/src/lazyapply_core/compose/schema.py` | `ComposedBullet`, `PositionBullets`, `ComposedSummary` — structured output | 16 |
| `core/src/lazyapply_core/compose/base.py` | `Composer` protocol, `CompositionError` | 16 |
| `core/src/lazyapply_core/compose/content.py` | `SelectionPlan` + bullets + summary → `CvContent` | 17 |
| `core/src/lazyapply_core/compose/fake.py` | `FakeComposer` — deterministic, offline | 18 |
| `core/src/lazyapply_core/compose/graph.py` | LangGraph wiring; nodes are thin | 19, 25, 28 |
| `core/src/lazyapply_core/compose/pipeline.py` | the gate, `compose_cv`, `ComposeResult` | 19 |
| `core/src/lazyapply_core/compose/prompts.py` | every word the composing model reads | 20 |
| `core/src/lazyapply_core/compose/brief.py` | laying a position and a summary out as prompt text | 20 |
| `core/src/lazyapply_core/compose/claude.py` | `ClaudeComposer` | 21 |
| `core/src/lazyapply_core/compose/__init__.py` | `build_composer` — the only place the fake/real choice is made | 21 |
| `core/src/lazyapply_core/domain/violation.py` | six new `ViolationKind` members | 22 |
| `core/src/lazyapply_core/compose/vocab.py` | the closed term vocabulary, computed at plan time | 23 |
| `core/src/lazyapply_core/compose/verify/content.py` | citations, coverage — the orchestrator | 22 |
| `core/src/lazyapply_core/compose/verify/prose.py` | numbers, terms, durations | 23 |
| `core/src/lazyapply_core/compose/verify/facts.py` | employer/period/title byte-identical to the plan | 24 |
| `core/src/lazyapply_core/compose/cache.py` | `.cache/bullets/` — composed bullets by `position_key` | 26 |
| `core/src/lazyapply_core/domain/manifest.py` | `CvManifest` | 27 |
| `core/src/lazyapply_core/compose/store.py` | `.cache/cvs/<plan_key>/` — pdf, html, manifest | 27 |
| `core/src/lazyapply_core/evals/cv.py` | CV eval cases and metrics | 29 |
| `core/src/lazyapply_core/cli/cv.py` | `lazyapply cv role.txt` | 19, 21, 28 |
| `core/src/lazyapply_core/cli/eval.py` | `lazyapply eval --cv` | 29 |
| `README.md` | measured numbers, the two deferrals | 30 |

---

# Slice 5 — The graph runs end to end, offline

Five tasks, $0. At the end of this slice `lazyapply cv roles/strong-match.txt --fake --in-memory` writes a real PDF with no API key, through the same graph the real composer will run through.

### Task 15: Each bullet carries its own line budget

Amendment B. `layout.BUDGET` declares `project_what: 2` and `project_how: 3`, and nothing can ever reach them: the template hard-codes `data-budget="bullet"` on every `<li>`, including the ones in the Projects section. Two budget entries that cannot fire are two checks the design believes it has.

**Files:**
- Modify: `core/src/lazyapply_core/domain/cv.py`
- Modify: `core/src/lazyapply_core/templates/cv.html.j2`
- Modify: `core/src/lazyapply_core/compose/layout.py` (docstring only)
- Test: `core/tests/test_domain_cv.py`, `core/tests/test_assemble.py`

**Interfaces:**
- Consumes: nothing new.
- Produces: `CvBullet(text=..., rank=..., budget="bullet" | "project_what" | "project_how")`. Default `"bullet"`, so every existing construction site keeps working unchanged.

- [ ] **Step 1: Write the failing tests**

In `core/tests/test_domain_cv.py`:

```python
class TestBulletBudget:
    """A bullet names the BUDGET entry that limits it.

    Before this, every bullet rendered ``data-budget="bullet"`` and the
    template's Projects section -- which the design budgets at two lines for
    *what* and three for *how* -- was checked against the three-line bullet
    budget instead.
    """

    def test_a_bullet_is_budgeted_as_a_bullet_by_default(self) -> None:
        """Catches a required field: every existing caller omits it."""
        assert CvBullet(text="t", rank=0).budget == "bullet"

    def test_a_bullet_can_declare_another_budget(self) -> None:
        assert CvBullet(text="t", rank=0, budget="project_what").budget == "project_what"
```

In `core/tests/test_assemble.py`:

```python
def test_a_project_bullet_renders_its_own_budget_name() -> None:
    """Catches the hard-coded data-budget="bullet" in the template: without
    the fix the string below is absent and the project what/how budgets can
    never fire."""
    profile = _profile()
    content = CvContent(
        summary="s",
        projects=(
            CvEntry(
                label="Lazy Apply",
                period="2026–present",
                detail="",
                bullets=(
                    CvBullet(text="what it is", rank=0, budget="project_what"),
                    CvBullet(text="how it works", rank=1, budget="project_how"),
                ),
            ),
        ),
    )

    html = assemble(profile, content)

    assert 'data-budget="project_what"' in html
    assert 'data-budget="project_how"' in html


def test_an_experience_bullet_still_renders_the_bullet_budget() -> None:
    """The counterpart: catches a template that reads the field but drops the
    default, which would make every employment bullet unbudgeted."""
    profile = _profile()
    content = CvContent(
        summary="s",
        experience=(
            CvEntry(
                label="Northwind",
                period="2022–present",
                detail="Engineer",
                bullets=(CvBullet(text="did the thing", rank=0),),
            ),
        ),
    )

    assert 'data-budget="bullet"' in assemble(profile, content)
```

Reuse the existing `_profile()` helper in that file; if it is named differently, use whatever the file already uses to build a minimal `Profile`.

- [ ] **Step 2: Run them to verify they fail**

```bash
cd core && uv run pytest tests/test_domain_cv.py tests/test_assemble.py -v
```

Expected: the two budget tests fail — `CvBullet` has no `budget` attribute, and `data-budget="project_what"` is not in the HTML.

- [ ] **Step 3: Add the field**

In `core/src/lazyapply_core/domain/cv.py`, inside `CvBullet`, after `rank`:

```python
    budget: str = "bullet"
    """Which ``compose.layout.BUDGET`` entry limits this line's height.

    A plain ``str`` rather than an enum of the budget names, because
    ``domain`` imports nothing from its siblings and so cannot see that
    table. ``verify.layout`` raises ``KeyError`` on a name the table does not
    define, which is the guard that matters: a typo would otherwise disable a
    check silently.

    The field exists because the Projects section is budgeted differently
    from Experience -- the design gives a project a *what* line of two lines
    and *how* lines of three. Before it, the template hard-coded
    ``data-budget="bullet"`` everywhere and ``BUDGET["project_what"]`` /
    ``["project_how"]`` had nothing to apply to.

    Never written by a model. ``compose.content`` assigns it from the
    position's kind and the bullet's place in the list.
    """
```

- [ ] **Step 4: Render it**

In `core/src/lazyapply_core/templates/cv.html.j2`, replace **both** `<li>` lines (the Experience loop and the Projects loop) with:

```jinja
  {% for bullet in entry.bullets %}<li data-budget="{{ bullet.budget }}">{{ bullet.text }}</li>{% endfor %}
```

- [ ] **Step 5: Correct the layout docstring**

In `core/src/lazyapply_core/compose/layout.py`, replace the first paragraph of the `BUDGET` docstring with:

```python
"""Per-element line budgets declared by the template itself.

Each name is matched to a rendered element by its ``data-budget`` attribute:
the summary and the hobbies line carry theirs in the template, and every
bullet carries the one ``compose.content`` assigned it -- ``bullet`` under
Experience, ``project_what`` then ``project_how`` under Projects.
```

Keep the rest of that docstring (the `bullet` is 3 rather than 2 paragraph, and the note about `USABLE_PT`) unchanged.

- [ ] **Step 6: Run the tests and the whole suite**

```bash
cd core && uv run pytest tests/test_domain_cv.py tests/test_assemble.py -v && uv run pytest -q
```

Expected: the new tests pass; every other test still passes (the default keeps old call sites working).

- [ ] **Step 7: Lint, type-check, commit**

```bash
cd core && uv run ruff check . && uv run ruff format --check . && uv run mypy
git add core/src/lazyapply_core/domain/cv.py core/src/lazyapply_core/templates/cv.html.j2 core/src/lazyapply_core/compose/layout.py core/tests/test_domain_cv.py core/tests/test_assemble.py
git commit -m "feat(domain): a bullet names the line budget that limits it

BUDGET declared project_what and project_how, and the template hard-coded
data-budget=\"bullet\" on every <li> -- so two of the five budgets could
never fire. The budget is now a field on CvBullet, assigned by code."
```

### Task 16: The composing seam — schema and protocol

**Files:**
- Create: `core/src/lazyapply_core/compose/schema.py`
- Create: `core/src/lazyapply_core/compose/base.py`
- Test: `core/tests/test_compose_schema.py`

**Interfaces:**
- Produces:
  - `ComposedBullet(requirement_id: str, evidence_ids: list[str], text: str)`
  - `PositionBullets(bullets: list[ComposedBullet])`
  - `ComposedSummary(text: str)`
  - `CompositionError(Exception)`
  - `Composer` protocol:
    ```python
    def write_position(self, position: PositionPlan, *, evidence: dict[str, Evidence],
                       profile: Profile, role: Role) -> PositionBullets: ...
    def write_summary(self, bullets: tuple[ComposedBullet, ...], *, role: Role,
                      profile: Profile) -> ComposedSummary: ...
    ```
  - Every later task in this plan consumes these exact names.

- [ ] **Step 1: Write the failing test**

Create `core/tests/test_compose_schema.py`:

```python
"""What the composing model is allowed to return.

The schema is the first line of the "code owns the facts" rule: a field the
model cannot fill is a fact it cannot invent. These tests pin the absences,
not only the presences -- an absence is the guarantee.
"""

import pytest
from pydantic import ValidationError

from lazyapply_core.compose.schema import ComposedBullet, ComposedSummary, PositionBullets


def bullet(**overrides: object) -> ComposedBullet:
    fields: dict[str, object] = {
        "requirement_id": "react_production",
        "evidence_ids": ["ev_northwind__real-time-trading-dashboard"],
        "text": "Rebuilt the trading dashboard in React and TypeScript.",
    }
    return ComposedBullet.model_validate(fields | overrides)


class TestComposedBullet:
    def test_a_bullet_carries_its_requirement_and_its_citations(self) -> None:
        assert bullet().requirement_id == "react_production"
        assert bullet().evidence_ids == ["ev_northwind__real-time-trading-dashboard"]

    def test_a_bullet_cannot_carry_a_rank(self) -> None:
        """Rank is what the trim loop drops by. A model-supplied rank would
        let the model decide what survives a one-page budget. Catches a schema
        that mirrors CvBullet instead of narrowing it."""
        assert "rank" not in ComposedBullet.model_fields

    def test_a_bullet_cannot_carry_a_budget(self) -> None:
        """Same reason, one step worse: a model that labels its own budget can
        relabel a five-line paragraph as a two-line one."""
        assert "budget" not in ComposedBullet.model_fields

    def test_a_bullet_cannot_carry_an_employer_a_period_or_a_title(self) -> None:
        """The three hard facts on a CV heading. Catches a schema widened to
        let the model "helpfully" restate the job it is writing about."""
        for field in ("label", "company", "period", "detail", "title"):
            assert field not in ComposedBullet.model_fields

    def test_evidence_ids_are_plain_strings(self) -> None:
        """Not the domain's pattern-constrained EvidenceId. A hallucinated
        citation must fail in the content verifier with a message naming the
        id, not as a schema violation somewhere less legible -- the same
        choice evaluate.schema makes, for the same reason."""
        assert bullet(evidence_ids=["nonsense"]).evidence_ids == ["nonsense"]

    def test_a_bullet_with_no_text_is_rejected(self) -> None:
        with pytest.raises(ValidationError):
            bullet(text=None)


class TestPositionBullets:
    def test_an_empty_list_is_allowed(self) -> None:
        """A position whose every requirement was dropped is empty, not
        invalid. compose.content skips it; rejecting it here would turn a
        thin position into a failed run."""
        assert PositionBullets(bullets=[]).bullets == []

    def test_order_is_preserved(self) -> None:
        """Order is load-bearing: compose.content assigns a project's first
        line the project_what budget. Catches a set or a dict."""
        first, second = bullet(requirement_id="a"), bullet(requirement_id="b")
        written = PositionBullets(bullets=[first, second])
        assert [b.requirement_id for b in written.bullets] == ["a", "b"]


class TestComposedSummary:
    def test_the_summary_is_only_text(self) -> None:
        """No name, no headline, no contact line -- those are read off
        Profile. Catches a schema that lets the model write the top of the
        page."""
        assert set(ComposedSummary.model_fields) == {"text"}
        assert ComposedSummary(text="Full-stack engineer.").text == "Full-stack engineer."
```

- [ ] **Step 2: Run it to verify it fails**

```bash
cd core && uv run pytest tests/test_compose_schema.py -v
```

Expected: collection error — `No module named 'lazyapply_core.compose.schema'`.

- [ ] **Step 3: Write the schema**

Create `core/src/lazyapply_core/compose/schema.py`:

```python
"""What the composing model is asked to return.

Separate from ``domain.cv`` for the same reason ``evaluate.schema`` is
separate from ``domain.fit``: the model supplies only what it can write --
prose, and the ids it wrote the prose from. Rank, budget, employer, dates and
title are assigned by code in ``compose.content``, so there is no field here
for the model to put them in. An absent field is a fact the model cannot
invent, which is a stronger guarantee than an instruction telling it not to.

``evidence_ids`` is a plain ``str`` rather than the domain's
pattern-constrained ``EvidenceId``, so a hallucinated citation fails in the
content verifier with a message naming the id instead of as a schema
violation somewhere less legible. Same choice, same reason, as
``evaluate.schema.JudgedRequirement``.
"""

from __future__ import annotations

from pydantic import BaseModel, Field


class ComposedBullet(BaseModel):
    """One line of a CV, and what it was written from."""

    requirement_id: str = Field(
        description="The requirement id this line answers, copied exactly from the brief."
    )

    evidence_ids: list[str] = Field(
        default_factory=list,
        description=(
            "Ids of the evidence blocks this line was written from, copied "
            "exactly. At least one: a line with nothing behind it is rejected."
        ),
    )

    text: str = Field(
        description=(
            "One CV bullet. Past tense, opening with a verb, no first person, "
            "no claim about how long anything took or lasted, at most two "
            "sentences."
        )
    )


class PositionBullets(BaseModel):
    """Everything written about one employer or project."""

    bullets: list[ComposedBullet] = Field(
        default_factory=list,
        description=(
            "One line per requirement listed for this position, in the same "
            "order. For a project, the first line says what the project is "
            "and the rest say how it was built."
        ),
    )


class ComposedSummary(BaseModel):
    """The CV's opening paragraph."""

    text: str = Field(
        description=(
            "At most four sentences, written only from the bullets already "
            "chosen and the verified facts. No claim about how long anything "
            "took or lasted."
        )
    )
```

- [ ] **Step 4: Write the protocol**

Create `core/src/lazyapply_core/compose/base.py`:

```python
"""The composing seam.

One protocol, two implementations: a fake that writes offline and a Claude
implementation. The seam exists so that the graph, the verifiers, the cache
and the CLI can all be exercised with no API key -- the same arrangement
``embed.base``, ``store.base``, ``retrieve.base`` and ``evaluate.base``
already use.
"""

from __future__ import annotations

from typing import Protocol

from lazyapply_core.compose.schema import ComposedBullet, ComposedSummary, PositionBullets
from lazyapply_core.domain import Evidence, PositionPlan, Profile, Role


class CompositionError(Exception):
    """Composition failed, or returned something that cannot be placed.

    Covers provider faults -- rate limits, outages, refusals -- and results
    that validate as JSON but have nowhere to go: a bullet answering a
    requirement this position was never asked about has no rank to inherit,
    so the trim loop could not order it.

    Grounding failures are deliberately *not* here. Those are ``Violation``
    values, because the graph repairs them rather than aborting, and raising
    would collapse that distinction -- the same reason
    ``domain.violation`` exists at all.
    """


class Composer(Protocol):
    """Writes the prose, and nothing else."""

    def write_position(
        self,
        position: PositionPlan,
        *,
        evidence: dict[str, Evidence],
        profile: Profile,
        role: Role,
    ) -> PositionBullets:
        """Write every bullet for one employer or project.

        Args:
            position: what to write about, already selected and ranked.
            evidence: every block in the pack, by id. Not only the blocks this
                position cites: a bullet may legitimately be written from a
                block retrieved for a different requirement, exactly as the
                matching step may cite one.
            profile: the verified facts, injected verbatim.
            role: the posting, for the requirement text behind each id.
        """

    def write_summary(
        self,
        bullets: tuple[ComposedBullet, ...],
        *,
        role: Role,
        profile: Profile,
    ) -> ComposedSummary:
        """Write the opening paragraph from the bullets that were kept.

        Runs last on purpose: a summary written before the bullets would
        promise things the page does not go on to show.
        """
```

- [ ] **Step 5: Run the tests**

```bash
cd core && uv run pytest tests/test_compose_schema.py -v
```

Expected: PASS, 9 tests.

- [ ] **Step 6: Lint, type-check, commit**

```bash
cd core && uv run ruff check . && uv run ruff format --check . && uv run mypy
git add core/src/lazyapply_core/compose/schema.py core/src/lazyapply_core/compose/base.py core/tests/test_compose_schema.py
git commit -m "feat(compose): the composing seam -- schema and Composer protocol

The schema is narrow on purpose: no rank, no budget, no employer, no dates,
no title. A field the model cannot fill is a fact it cannot invent."
```

### Task 17: The bridge — `SelectionPlan` + bullets → `CvContent`

Amendment A. `SelectionPlan` is what the composer is asked to write; `CvContent` is what the renderer lays out. Nothing joins them. This is the task that does, and it is where code takes back every decision the model was not asked to make.

**Files:**
- Create: `core/src/lazyapply_core/compose/content.py`
- Modify: `core/tests/conftest.py` (add a `content_fixtures` fixture)
- Test: `core/tests/test_compose_content.py`

**Interfaces:**
- Consumes: `SelectionPlan`, `PositionPlan`, `PlanEntry` (Task 12–13); `PositionBullets`, `ComposedBullet`, `CompositionError` (Task 16); `CvBullet.budget` (Task 15).
- Produces: `build_content(plan: SelectionPlan, *, bullets: Mapping[str, PositionBullets], summary: str) -> CvContent`. Keyed by `position_id`. Consumed by Task 19's graph and Task 24's repair cycle.

- [ ] **Step 1: Write the failing tests**

Create `core/tests/test_compose_content.py`:

```python
"""Where code takes back what the model was not asked to decide.

Three things the model does not get a say in, each with its own class below:
the rank a bullet inherits, the budget that limits it, and the hard facts on
the heading above it.
"""

import pytest

from lazyapply_core.compose.base import CompositionError
from lazyapply_core.compose.content import build_content
from lazyapply_core.compose.schema import ComposedBullet, PositionBullets
from lazyapply_core.domain import (
    EvidenceKind,
    Link,
    PlanEntry,
    PositionPlan,
    SelectionPlan,
)


def written(*pairs: tuple[str, str]) -> PositionBullets:
    """Bullets as (requirement_id, text), citing one block each."""
    return PositionBullets(
        bullets=[
            ComposedBullet(requirement_id=rid, evidence_ids=[f"ev_test__{rid}"], text=text)
            for rid, text in pairs
        ]
    )


def employer(
    position_id: str = "northwind",
    *,
    period: str = "2022–present",
    entries: tuple[PlanEntry, ...] = (),
) -> PositionPlan:
    return PositionPlan(
        position_id=position_id,
        label=position_id.title(),
        kind=EvidenceKind.EMPLOYMENT,
        detail="Senior Engineer",
        period=period,
        entries=entries,
    )


def project(position_id: str = "lazy-apply", *, entries: tuple[PlanEntry, ...] = ()) -> PositionPlan:
    return PositionPlan(
        position_id=position_id,
        label="Lazy Apply",
        kind=EvidenceKind.PROJECT,
        detail="",
        period="2026–present",
        links=(Link(label="Code", url="https://github.com/example/lazy-apply"),),
        entries=entries,
    )


def entry(requirement_id: str, rank: int) -> PlanEntry:
    return PlanEntry(
        requirement_id=requirement_id, evidence_ids=(f"ev_test__{requirement_id}",), rank=rank
    )


def plan_of(*positions: PositionPlan) -> SelectionPlan:
    return SelectionPlan(role_id="r1", profile_version="v1", positions=positions)


class TestRank:
    def test_a_bullet_inherits_the_rank_of_the_requirement_it_answers(self) -> None:
        """The whole reason the model is not asked for a rank. Catches an
        implementation that enumerates the bullets and uses the index --
        which would look right whenever the model happened to answer in plan
        order, and silently reorder the trim loop's victims when it did not."""
        plan = plan_of(employer(entries=(entry("a", 3), entry("b", 0))))
        content = build_content(plan, bullets={"northwind": written(("b", "B"), ("a", "A"))}, summary="s")

        ranks = {bullet.text: bullet.rank for bullet in content.all_bullets}
        assert ranks == {"B": 0, "A": 3}

    def test_a_bullet_answering_an_unasked_requirement_is_refused(self) -> None:
        """There is no rank to inherit, so the trim loop could not order it.
        Catches a .get(..., 0) default, which would silently promote invented
        content to the rank that survives trimming longest."""
        plan = plan_of(employer(entries=(entry("a", 1),)))

        with pytest.raises(CompositionError, match="invented"):
            build_content(plan, bullets={"northwind": written(("invented", "X"))}, summary="s")


class TestBudget:
    def test_every_employment_bullet_is_budgeted_as_a_bullet(self) -> None:
        plan = plan_of(employer(entries=(entry("a", 0), entry("b", 1))))
        content = build_content(plan, bullets={"northwind": written(("a", "A"), ("b", "B"))}, summary="s")

        assert [b.budget for b in content.experience[0].bullets] == ["bullet", "bullet"]

    def test_a_projects_first_line_is_its_what_and_the_rest_are_how(self) -> None:
        """Amendment B's payoff. Catches a uniform "bullet" assignment, which
        is what the template did before Task 15, and which checks a two-line
        paragraph against a three-line budget."""
        plan = plan_of(project(entries=(entry("a", 0), entry("b", 1), entry("c", 2))))
        content = build_content(
            plan, bullets={"lazy-apply": written(("a", "A"), ("b", "B"), ("c", "C"))}, summary="s"
        )

        assert [b.budget for b in content.projects[0].bullets] == [
            "project_what",
            "project_how",
            "project_how",
        ]

    def test_every_budget_assigned_is_one_the_layout_table_defines(self) -> None:
        """verify.layout raises KeyError on an unknown budget name, which is a
        crash rather than a violation. Catches a typo here, where it is
        cheap, instead of in a render."""
        from lazyapply_core.compose import layout

        plan = plan_of(employer(entries=(entry("a", 0),)), project(entries=(entry("b", 0), entry("c", 1))))
        content = build_content(
            plan,
            bullets={"northwind": written(("a", "A")), "lazy-apply": written(("b", "B"), ("c", "C"))},
            summary="s",
        )

        assert all(bullet.budget in layout.BUDGET for bullet in content.all_bullets)


class TestHardFacts:
    def test_the_heading_is_copied_from_the_plan_not_from_the_model(self) -> None:
        """The plan sourced these from profile.json in Task 13. Catches a
        bridge that reads a label off the composer's output."""
        plan = plan_of(employer(entries=(entry("a", 0),)))
        content = build_content(plan, bullets={"northwind": written(("a", "A"))}, summary="s")

        cv_entry = content.experience[0]
        assert (cv_entry.label, cv_entry.period, cv_entry.detail) == (
            "Northwind",
            "2022–present",
            "Senior Engineer",
        )

    def test_a_projects_links_survive_the_bridge(self) -> None:
        """A project's Code/App URLs exist only in evidence front matter and
        reach the page through PositionPlan.links. Dropping them here is a
        LINK_MISMATCH two steps later, which reads as a renderer bug."""
        plan = plan_of(project(entries=(entry("a", 0),)))
        content = build_content(plan, bullets={"lazy-apply": written(("a", "A"))}, summary="s")

        assert [link.label for link in content.projects[0].links] == ["Code"]

    def test_the_summary_is_passed_through_verbatim(self) -> None:
        plan = plan_of(employer(entries=(entry("a", 0),)))
        content = build_content(plan, bullets={"northwind": written(("a", "A"))}, summary="the summary")

        assert content.summary == "the summary"


class TestShape:
    def test_employment_and_projects_land_in_different_sections(self) -> None:
        """Catches a single flat list, which would render a project under
        Experience with an empty job title."""
        plan = plan_of(employer(entries=(entry("a", 0),)), project(entries=(entry("b", 0),)))
        content = build_content(
            plan, bullets={"northwind": written(("a", "A")), "lazy-apply": written(("b", "B"))}, summary="s"
        )

        assert [e.label for e in content.experience] == ["Northwind"]
        assert [e.label for e in content.projects] == ["Lazy Apply"]

    def test_experience_is_ordered_newest_first(self) -> None:
        """The plan groups by whichever requirement matched first, which is
        not an order anyone reads a CV in. Catches passing plan order
        through."""
        plan = plan_of(
            employer("storyball", period="2019–2021", entries=(entry("a", 0),)),
            employer("leverate", period="2025–present", entries=(entry("b", 0),)),
            employer("faintlines", period="2021–2023", entries=(entry("c", 0),)),
        )
        content = build_content(
            plan,
            bullets={
                "storyball": written(("a", "A")),
                "leverate": written(("b", "B")),
                "faintlines": written(("c", "C")),
            },
            summary="s",
        )

        assert [e.label for e in content.experience] == ["Leverate", "Faintlines", "Storyball"]

    def test_two_positions_sharing_a_period_keep_plan_order(self) -> None:
        """Two jobs held at once -- which this profile really has. Catches an
        unstable sort, which would swap them between runs and so between
        cache entries."""
        plan = plan_of(
            employer("imagine-spaces", period="2024–2025", entries=(entry("a", 0),)),
            employer("byond-xr", period="2024–2025", entries=(entry("b", 0),)),
        )
        bullets = {"imagine-spaces": written(("a", "A")), "byond-xr": written(("b", "B"))}

        first = build_content(plan, bullets=bullets, summary="s")
        again = build_content(plan, bullets=bullets, summary="s")

        assert [e.label for e in first.experience] == ["Imagine-Spaces", "Byond-Xr"]
        assert [e.label for e in again.experience] == [e.label for e in first.experience]

    def test_a_position_with_no_bullets_written_is_left_off_the_page(self) -> None:
        """A heading with nothing under it is a formatting bug, not an entry
        -- the same rule trim.py enforces when it drops an entry's last
        bullet. Catches an implementation that emits an entry per plan
        position regardless."""
        plan = plan_of(employer(entries=(entry("a", 0),)), employer("storyball", entries=(entry("b", 0),)))
        content = build_content(plan, bullets={"northwind": written(("a", "A"))}, summary="s")

        assert [e.label for e in content.experience] == ["Northwind"]

    def test_a_position_written_as_an_empty_list_is_left_off_the_page(self) -> None:
        """Distinct from the case above: the composer answered, with nothing.
        Catches `if written is None` alone."""
        plan = plan_of(employer(entries=(entry("a", 0),)))
        content = build_content(plan, bullets={"northwind": PositionBullets(bullets=[])}, summary="s")

        assert content.experience == ()
```

- [ ] **Step 2: Run them to verify they fail**

```bash
cd core && uv run pytest tests/test_compose_content.py -v
```

Expected: collection error — `No module named 'lazyapply_core.compose.content'`.

- [ ] **Step 3: Write the bridge**

Create `core/src/lazyapply_core/compose/content.py`:

```python
"""SelectionPlan + composed bullets -> CvContent.

The join between what the composer wrote and what the renderer lays out, and
the place where code takes back every decision the model was not asked to
make:

- **Rank** comes from the plan entry the bullet answers, never from the
  model and never from the order it answered in. Rank is what the trim loop
  drops by, so a model-chosen rank would let the model decide what survives a
  one-page budget.
- **Budget** is assigned from the position's kind and the bullet's place in
  the list: an employment line is a ``bullet``, a project's first line is its
  ``project_what`` and the rest are ``project_how``. The model is told to
  write the *what* line first rather than asked to label it, because a model
  that labels its own budget can relabel a five-line paragraph as a two-line
  one.
- **Label, period, detail, url, links** are copied off the ``PositionPlan``,
  which ``compose.plan`` sourced from ``profile.json``. No field of the
  model's output is ever consulted for a hard fact.

Order on the page is newest first. The plan groups by whichever requirement
matched first, which is an artefact of the FitReport rather than an order
anyone reads a CV in.
"""

from __future__ import annotations

from collections.abc import Mapping

from lazyapply_core.compose.base import CompositionError
from lazyapply_core.compose.schema import PositionBullets
from lazyapply_core.domain import (
    CvBullet,
    CvContent,
    CvEntry,
    EvidenceKind,
    PositionPlan,
    SelectionPlan,
)


def build_content(
    plan: SelectionPlan,
    *,
    bullets: Mapping[str, PositionBullets],
    summary: str,
) -> CvContent:
    """Assemble the renderer's input from the plan and the written prose.

    Args:
        plan: what was asked for, with the hard facts and the ranks.
        bullets: what was written, keyed by ``position_id``. A position absent
            from this mapping, or present with an empty list, is left off the
            page -- a heading with nothing under it is a formatting bug.
        summary: the opening paragraph, already written.

    Raises:
        CompositionError: if a bullet answers a requirement its position was
            never asked about.
    """
    experience: list[CvEntry] = []
    projects: list[CvEntry] = []

    for position in plan.positions:
        written = bullets.get(position.position_id)
        if written is None or not written.bullets:
            continue

        entry = _entry(position, written)
        target = projects if position.kind is EvidenceKind.PROJECT else experience
        target.append(entry)

    return CvContent(
        summary=summary,
        experience=_newest_first(experience),
        projects=_newest_first(projects),
    )


def _entry(position: PositionPlan, written: PositionBullets) -> CvEntry:
    """One CV heading, with its bullets ranked and budgeted by code."""
    ranks = {entry.requirement_id: entry.rank for entry in position.entries}
    is_project = position.kind is EvidenceKind.PROJECT

    cv_bullets: list[CvBullet] = []
    for index, bullet in enumerate(written.bullets):
        rank = ranks.get(bullet.requirement_id)
        if rank is None:
            raise CompositionError(
                f"{position.position_id}: a bullet answers "
                f"{bullet.requirement_id!r}, which this position was never "
                f"asked about -- it has no rank to inherit, so the trim loop "
                f"could not order it against the rest of the page"
            )
        cv_bullets.append(
            CvBullet(text=bullet.text, rank=rank, budget=_budget(is_project, index))
        )

    return CvEntry(
        label=position.label,
        url=position.url,
        period=position.period,
        detail=position.detail,
        links=position.links,
        bullets=tuple(cv_bullets),
    )


def _budget(is_project: bool, index: int) -> str:
    """Which ``layout.BUDGET`` entry limits this line.

    Employment lines are all ``bullet``. A project's first line is its *what*
    -- what the thing is -- and the rest are *how* it was built; the template
    budgets those at two and three lines respectively. Position in the list
    decides it rather than a field on the schema: see the module docstring.
    """
    if not is_project:
        return "bullet"
    return "project_what" if index == 0 else "project_how"


def _newest_first(entries: list[CvEntry]) -> tuple[CvEntry, ...]:
    """Most recent first by period, ties keeping the order the plan gave.

    ``period`` is "2024–present" or "2021–2023", so a reverse string sort
    orders by start year and puts an open-ended job ahead of a finished one
    that began the same year ("p" sorts after any digit). ``sorted`` is
    stable, so two positions with identical periods -- two jobs held at once,
    which this profile really has -- keep plan order rather than swapping
    between runs and so between cache entries.
    """
    return tuple(sorted(entries, key=lambda entry: entry.period, reverse=True))
```

- [ ] **Step 4: Run the tests**

```bash
cd core && uv run pytest tests/test_compose_content.py -v
```

Expected: PASS, 13 tests.

- [ ] **Step 5: Add a shared fixture**

Append to `core/tests/conftest.py`:

```python
@pytest.fixture
def content_fixtures(plan_fixtures: dict[str, Any]) -> dict[str, Any]:
    """A real ``CvContent``, composed offline from the real plan.

    Built through ``FakeComposer`` and ``build_content`` rather than typed by
    hand, so the ranks, budgets and headings in it are the ones the shipped
    bridge produces. A hand-typed CvContent would let a bridge bug pass every
    verifier test downstream.
    """
    from lazyapply_core.compose.content import build_content
    from lazyapply_core.compose.fake import FakeComposer

    plan = plan_fixtures["plan"]
    by_id = plan_fixtures["by_id"]
    profile = load_profile(EXAMPLE_DIR / "profile.json")
    role = _cached_role("207aace0a6157aff.json", "strong-match.txt")

    composer = FakeComposer()
    bullets = {
        position.position_id: composer.write_position(
            position, evidence=by_id, profile=profile, role=role
        )
        for position in plan.positions
    }
    summary = composer.write_summary(
        tuple(b for written in bullets.values() for b in written.bullets),
        role=role,
        profile=profile,
    )

    return {
        "content": build_content(plan, bullets=bullets, summary=summary.text),
        "bullets": bullets,
        "plan": plan,
        "by_id": by_id,
        "profile": profile,
        "role": role,
    }
```

This fixture depends on Task 18's `FakeComposer`, so it will not run until that task lands. Add it now anyway — it is the fixture Tasks 22–24 and 26–28 all consume — and verify it in Task 18, Step 6.

- [ ] **Step 6: Lint, type-check, commit**

```bash
cd core && uv run ruff check . && uv run ruff format --check . && uv run mypy
git add core/src/lazyapply_core/compose/content.py core/tests/test_compose_content.py core/tests/conftest.py
git commit -m "feat(compose): bridge the selection plan and the written prose

The join the design never named as a deliverable. Rank comes from the plan,
budget from the position kind, every hard fact from the plan's profile-sourced
heading -- the model supplies text and citations and nothing else."
```

### Task 18: A composer that writes with no model

**Files:**
- Create: `core/src/lazyapply_core/compose/fake.py`
- Test: `core/tests/test_compose_fake.py`

**Interfaces:**
- Consumes: `Composer` protocol, `PositionBullets`, `ComposedBullet`, `ComposedSummary` (Task 16).
- Produces: `FakeComposer()` with `.positions` and `.summaries` call counters. Used by Task 17's `content_fixtures`, Task 19's CLI `--fake`, and every cache test in slice 8.

- [ ] **Step 1: Write the failing test**

Create `core/tests/test_compose_fake.py`:

```python
"""The offline composer.

Not the design -- it writes by quoting evidence, which a real composer must
not do. It exists so the graph, the verifiers, the cache and the CLI can all
be exercised with no API key, which is the same reason ``evaluate.fake``
exists.
"""

from lazyapply_core.compose.fake import FakeComposer
from lazyapply_core.domain import (
    Evidence,
    EvidenceKind,
    PlanEntry,
    PositionPlan,
    Profile,
    Requirement,
    RequirementCategory,
    RequirementKind,
    Role,
)


def evidence(slug: str, body: str) -> Evidence:
    return Evidence(
        evidence_id=f"ev_test__{slug}",
        title=slug,
        body=body,
        composed_text=body,
        content_hash="0" * 16,
        source_file="test.md",
    )


def role_for(*ids: str) -> Role:
    return Role(
        role_id="r1",
        title="Engineer",
        company="Example",
        raw_text="posting",
        requirements=tuple(
            Requirement(
                id=rid,
                text=f"requirement {rid}",
                kind=RequirementKind.MUST_HAVE,
                category=RequirementCategory.SKILL,
            )
            for rid in ids
        ),
    )


PROFILE = Profile(
    name="Dana Levi",
    headline="Senior Full-Stack Engineer",
    location="Tel Aviv, Israel",
    email="dana@example.com",
)

POSITION = PositionPlan(
    position_id="northwind",
    label="Northwind Trading",
    kind=EvidenceKind.EMPLOYMENT,
    detail="Senior Engineer",
    period="2022–present",
    entries=(
        PlanEntry(requirement_id="react_production", evidence_ids=("ev_test__dashboard",), rank=0),
    ),
)

BY_ID = {
    "ev_test__dashboard": evidence(
        "dashboard", "Rebuilt the trading dashboard in React, cutting render time 40%."
    )
}


class TestPositions:
    def test_one_bullet_per_plan_entry(self) -> None:
        written = FakeComposer().write_position(
            POSITION, evidence=BY_ID, profile=PROFILE, role=role_for("react_production")
        )
        assert [b.requirement_id for b in written.bullets] == ["react_production"]

    def test_the_bullet_cites_the_evidence_the_plan_chose(self) -> None:
        """Catches a fake that cites nothing, which would make every offline
        run trip the citation check in slice 7 and hide a real bug in it."""
        written = FakeComposer().write_position(
            POSITION, evidence=BY_ID, profile=PROFILE, role=role_for("react_production")
        )
        assert written.bullets[0].evidence_ids == ["ev_test__dashboard"]

    def test_the_text_is_taken_from_the_cited_block(self) -> None:
        """The fake must stay grounded, or slice 7's number check fails on
        every offline run for reasons that have nothing to do with the
        verifier."""
        written = FakeComposer().write_position(
            POSITION, evidence=BY_ID, profile=PROFILE, role=role_for("react_production")
        )
        assert "trading dashboard" in written.bullets[0].text

    def test_no_duration_claim_survives_into_a_bullet(self) -> None:
        """Slice 7 forbids durations outright. Evidence prose legitimately
        contains them ("over three years"), so a fake that quotes blindly
        would fail its own verifier. Catches exactly that."""
        with_duration = {
            "ev_test__dashboard": evidence(
                "dashboard", "Spent 3 years rebuilding the dashboard in React."
            )
        }
        written = FakeComposer().write_position(
            POSITION, evidence=with_duration, profile=PROFILE, role=role_for("react_production")
        )
        assert "3 years" not in written.bullets[0].text

    def test_the_same_plan_produces_byte_identical_bullets(self) -> None:
        """Determinism is what lets a cache test prove a second run read the
        cache. Catches any randomness or dict-order dependence."""
        first = FakeComposer().write_position(
            POSITION, evidence=BY_ID, profile=PROFILE, role=role_for("react_production")
        )
        again = FakeComposer().write_position(
            POSITION, evidence=BY_ID, profile=PROFILE, role=role_for("react_production")
        )
        assert first == again

    def test_calls_are_counted(self) -> None:
        """Slice 8 proves a cached run makes zero calls. Without a counter
        that test can only assert the output, which a cache miss would also
        satisfy."""
        composer = FakeComposer()
        for _ in range(3):
            composer.write_position(
                POSITION, evidence=BY_ID, profile=PROFILE, role=role_for("react_production")
            )
        assert composer.positions == 3


class TestSummary:
    def test_the_summary_names_the_headline_from_the_profile(self) -> None:
        composer = FakeComposer()
        written = composer.write_position(
            POSITION, evidence=BY_ID, profile=PROFILE, role=role_for("react_production")
        )
        summary = composer.write_summary(
            tuple(written.bullets), role=role_for("react_production"), profile=PROFILE
        )
        assert PROFILE.headline in summary.text

    def test_summaries_are_counted_separately_from_positions(self) -> None:
        """One summary call per CV, however many positions. Catches a single
        shared counter, which would make slice 8's "zero model calls" claim
        unfalsifiable."""
        composer = FakeComposer()
        composer.write_summary((), role=role_for(), profile=PROFILE)
        assert (composer.positions, composer.summaries) == (0, 1)
```

- [ ] **Step 2: Run it to verify it fails**

```bash
cd core && uv run pytest tests/test_compose_fake.py -v
```

Expected: collection error — `No module named 'lazyapply_core.compose.fake'`.

- [ ] **Step 3: Write the fake**

Create `core/src/lazyapply_core/compose/fake.py`:

```python
"""A composer that writes without a model.

Exists for the same reason ``evaluate.fake`` does: the graph, the verifiers,
the cache and the whole ``cv`` command have to be exercisable with no API
key, no network and no cost. It is explicitly *not* the design -- it writes by
quoting the evidence, which is the one thing a real composer must not do.

Two properties are load-bearing rather than incidental:

- **Deterministic.** Two runs over the same plan produce byte-identical
  bullets, so slice 8's cache tests can prove a second run read the cache
  rather than that the model happened to repeat itself.
- **Grounded.** Every number and every term in a line comes from the block
  the line cites, and duration phrases are stripped. So a content-verification
  failure during an offline run means the verifier is wrong, not that the fake
  tripped it -- which is the only way those tests mean anything.
"""

from __future__ import annotations

import re

from lazyapply_core.compose.schema import ComposedBullet, ComposedSummary, PositionBullets
from lazyapply_core.domain import Evidence, PositionPlan, Profile, Role

_MAX_WORDS = 18
"""Long enough to carry a number and a term, short enough to fit a bullet."""

_DURATION = re.compile(r"\b\d+\+?\s*(?:years?|yrs?|months?)\b", re.IGNORECASE)
"""Duration phrasing, stripped rather than quoted. Slice 7 forbids durations
in output outright -- code computes them where one is needed -- and evidence
prose legitimately contains them, so a fake that quoted blindly would fail
its own verifier."""


class FakeComposer:
    """Quotes the evidence. Counts its calls."""

    def __init__(self) -> None:
        self.positions = 0
        self.summaries = 0

    def write_position(
        self,
        position: PositionPlan,
        *,
        evidence: dict[str, Evidence],
        profile: Profile,
        role: Role,
    ) -> PositionBullets:
        self.positions += 1
        return PositionBullets(
            bullets=[
                ComposedBullet(
                    requirement_id=entry.requirement_id,
                    evidence_ids=list(entry.evidence_ids),
                    text=_line(evidence[entry.evidence_ids[0]]),
                )
                for entry in position.entries
            ]
        )

    def write_summary(
        self,
        bullets: tuple[ComposedBullet, ...],
        *,
        role: Role,
        profile: Profile,
    ) -> ComposedSummary:
        self.summaries += 1
        return ComposedSummary(
            text=(
                f"{profile.headline}. Placeholder summary standing in for "
                f"tailored prose, written offline from {len(bullets)} selected lines."
            )
        )


def _line(evidence: Evidence) -> str:
    """The opening words of a block's own prose, as a stand-in bullet."""
    without_durations = _DURATION.sub("", evidence.body)
    words = without_durations.split()[:_MAX_WORDS]
    return " ".join(words).rstrip(".,;:") + "."
```

- [ ] **Step 4: Run the tests**

```bash
cd core && uv run pytest tests/test_compose_fake.py -v
```

Expected: PASS, 8 tests.

- [ ] **Step 5: Verify the shared fixture from Task 17 now works**

```bash
cd core && uv run python -c "
import sys
sys.argv = ['pytest']
" && uv run pytest tests/test_compose_content.py -q
```

Then add a smoke test that exercises the fixture. Append to `core/tests/test_compose_content.py`:

```python
def test_the_shared_fixture_builds_a_renderable_content(content_fixtures: dict[str, object]) -> None:
    """Exercises conftest's content_fixtures end to end. Catches a fixture
    that drifted from the bridge's signature -- which would fail in slices 7
    and 8 as a dozen unrelated errors at once."""
    content = content_fixtures["content"]
    assert content.summary
    assert content.all_bullets
```

- [ ] **Step 6: Run the whole suite**

```bash
cd core && uv run pytest -q
```

Expected: everything green, including the new fixture smoke test.

- [ ] **Step 7: Lint, type-check, commit**

```bash
cd core && uv run ruff check . && uv run ruff format --check . && uv run mypy
git add core/src/lazyapply_core/compose/fake.py core/tests/test_compose_fake.py core/tests/test_compose_content.py
git commit -m "feat(compose): an offline composer that quotes the evidence

Deterministic and grounded on purpose: a cache test can prove a second run
read the cache, and a content-verification failure offline means the verifier
is wrong rather than the fake tripping it."
```

### Task 19: The graph, and `lazyapply cv role.txt --fake`

**Files:**
- Modify: `core/pyproject.toml` (add `langgraph`, add a mypy override)
- Create: `core/src/lazyapply_core/compose/graph.py`
- Create: `core/src/lazyapply_core/compose/pipeline.py`
- Modify: `core/src/lazyapply_core/cli/cv.py`
- Test: `core/tests/test_compose_graph.py`, `core/tests/test_cli_cv.py`

**Interfaces:**
- Consumes: `build_plan` (Task 13), `build_content` (Task 17), `render_to_fit` (Task 10), `Composer` (Task 16), `FakeComposer` (Task 18).
- Produces:
  - `ComposeState` TypedDict with keys `report role pack profile evidence plan bullets summary content rendered violations repairs trims`.
  - `build_graph(composer: Composer) -> CompiledGraph`
  - `compose_cv(*, report, role, profile, evidence, composer) -> ComposeResult`
  - `ComposeResult(rendered, content, plan, bullets, summary, trims)` — a frozen dataclass.
  - Tasks 24, 26 and 28 add nodes and edges to this same graph.

- [ ] **Step 1: Add the dependency**

```bash
cd core && uv add langgraph
```

Then append to `core/pyproject.toml`, after the existing WeasyPrint override:

```toml
[[tool.mypy.overrides]]
# LangGraph's compiled graph is typed as returning the state dict, but the
# builder's generics do not carry the state type through .compile(). The
# nodes themselves are fully typed -- see compose/graph.py, where every one
# takes and returns ComposeState.
module = ["langgraph", "langgraph.*"]
ignore_missing_imports = true
```

Confirm the lock moved and nothing else changed:

```bash
cd core && uv run python -c "import langgraph; print(langgraph.__version__)"
git diff --stat
```

Expected: langgraph 1.2.x; `core/pyproject.toml` and `uv.lock` changed, nothing else.

> **No tracing.** LangGraph pulls `langsmith`, which uploads traces when `LANGSMITH_TRACING` or `LANGCHAIN_TRACING_V2` is set. Neither is set by this project and neither belongs in `.env.example`. The suite stays offline.

- [ ] **Step 2: Write the failing test**

Create `core/tests/test_compose_graph.py`:

```python
"""The composer as a graph.

These tests go through the compiled graph rather than calling the node
functions, because wiring is the only thing this module adds -- the work
inside each node is already tested in its own file. A test that called the
nodes directly would pass against a graph with an edge missing.
"""

from typing import Any

import pytest

from lazyapply_core.compose.base import CompositionError
from lazyapply_core.compose.fake import FakeComposer
from lazyapply_core.compose.pipeline import compose_cv
from lazyapply_core.domain import Verdict


def inputs(fixtures: dict[str, Any]) -> dict[str, Any]:
    return {
        "report": fixtures["report"],
        "role": fixtures["role"],
        "profile": fixtures["profile"],
        "evidence": {ev.evidence_id: ev for ev in fixtures["evidence"]},
    }


class TestEndToEnd:
    def test_a_generate_verdict_produces_a_one_page_pdf(self, fit_fixtures_strong: dict[str, Any]) -> None:
        """The slice's deliverable, offline. Catches any missing edge: a graph
        whose render node is unreachable returns a state with no `rendered`."""
        composer = FakeComposer()
        result = compose_cv(composer=composer, **inputs(fit_fixtures_strong))

        assert result.rendered.page_count == 1
        assert result.rendered.pdf.startswith(b"%PDF")

    def test_one_model_call_per_position_plus_one_summary(self, fit_fixtures_strong: dict[str, Any]) -> None:
        """The composition granularity the design chose. Catches a per-bullet
        implementation (many more calls) and a whole-CV one (a single call),
        both of which would defeat the bullet cache in slice 8."""
        composer = FakeComposer()
        result = compose_cv(composer=composer, **inputs(fit_fixtures_strong))

        assert composer.positions == len(result.plan.positions)
        assert composer.summaries == 1

    def test_the_summary_is_written_after_the_bullets(self, fit_fixtures_strong: dict[str, Any]) -> None:
        """"The summary call runs last so it can see the bullets that were
        actually chosen." Catches an edge order that summarises first, which
        would promise content the page does not go on to show."""

        class RecordingComposer(FakeComposer):
            def __init__(self) -> None:
                super().__init__()
                self.order: list[str] = []

            def write_position(self, position: Any, **kwargs: Any) -> Any:
                self.order.append("position")
                return super().write_position(position, **kwargs)

            def write_summary(self, bullets: Any, **kwargs: Any) -> Any:
                self.order.append(f"summary({len(bullets)})")
                return super().write_summary(bullets, **kwargs)

        composer = RecordingComposer()
        compose_cv(composer=composer, **inputs(fit_fixtures_strong))

        assert composer.order[-1].startswith("summary(")
        assert composer.order[-1] != "summary(0)"

    def test_the_result_carries_the_plan_and_the_bullets(self, fit_fixtures_strong: dict[str, Any]) -> None:
        """Slice 8 persists both into a manifest. Catches a result that
        returns the PDF alone, which would make the manifest unbuildable
        without re-running the graph."""
        result = compose_cv(composer=FakeComposer(), **inputs(fit_fixtures_strong))

        assert result.plan.positions
        assert set(result.bullets) == {p.position_id for p in result.plan.positions}
        assert result.summary


class TestGate:
    def test_a_skip_verdict_never_reaches_the_composer(self, fit_fixtures_weak: dict[str, Any]) -> None:
        """"A CV is produced only on GENERATE." Catches a gate that runs the
        graph and discards the result -- which would spend real money on a
        posting the system has already said no to."""
        assert fit_fixtures_weak["report"].verdict is Verdict.SKIP
        composer = FakeComposer()

        with pytest.raises(CompositionError, match="skip"):
            compose_cv(composer=composer, **inputs(fit_fixtures_weak))

        assert composer.positions == 0

    def test_the_gate_names_the_verdict_it_refused(self, fit_fixtures_weak: dict[str, Any]) -> None:
        """The user has to know which of the three verdicts stopped them.
        Catches a bare "cannot compose"."""
        with pytest.raises(CompositionError, match="skip"):
            compose_cv(composer=FakeComposer(), **inputs(fit_fixtures_weak))
```

- [ ] **Step 3: Run it to verify it fails**

```bash
cd core && uv run pytest tests/test_compose_graph.py -v
```

Expected: collection error — `No module named 'lazyapply_core.compose.pipeline'`.

- [ ] **Step 4: Write the graph**

Create `core/src/lazyapply_core/compose/graph.py`:

```python
"""The composer as a LangGraph graph.

Why a graph and not a chain: two of the steps are cycles. Content
verification can send failing positions back to the composer (once, in slice
7), and the render loop can drop a bullet and lay the page out again (up to
five times). A chain expresses neither, and expressing them as nested
``while`` loops inside one function is how control flow stops being
inspectable.

The nodes are deliberately thin. Every one delegates to a function that is
already unit-tested without LangGraph -- ``build_plan``, ``build_content``,
``render_to_fit`` -- so this module stays wiring, and the suite never needs a
graph to test the work. The trim cycle in particular lives inside
``render.loop``, which predates the graph and is tested on its own; the graph
calls it as one node rather than re-expressing its five iterations as five
edges.

The gate is *not* a node. It lives in ``pipeline.compose_cv``, because a
first node that can end the run with no output would make every later node's
state optional -- and the CLI already has the gap list from ``fit`` to print.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

from lazyapply_core.compose.base import Composer
from lazyapply_core.compose.content import build_content
from lazyapply_core.compose.plan import build_plan
from lazyapply_core.compose.render.loop import render_to_fit
from lazyapply_core.compose.render.measured import RenderedCv
from lazyapply_core.compose.schema import PositionBullets
from lazyapply_core.domain import (
    CvContent,
    Evidence,
    FitReport,
    Profile,
    Role,
    SelectionPlan,
    Violation,
)


class ComposeState(TypedDict, total=False):
    """Everything the graph reads and writes.

    ``total=False`` because the input keys are set by the caller and the rest
    are filled by nodes as they run. A node that reads a key an earlier node
    sets uses ``state["key"]`` -- a KeyError there is a missing edge, which is
    exactly the failure worth crashing on.
    """

    # --- set by the caller --------------------------------------------------
    report: FitReport
    role: Role
    profile: Profile
    evidence: dict[str, Evidence]

    # --- filled by nodes ----------------------------------------------------
    plan: SelectionPlan
    bullets: dict[str, PositionBullets]
    summary: str
    content: CvContent
    rendered: RenderedCv
    violations: tuple[Violation, ...]
    repairs: int
    trims: int


def build_graph(composer: Composer) -> Any:
    """Compile the graph. ``composer`` is closed over, not held in state.

    A Composer in the state would be a live object in a value that LangGraph
    checkpoints and serialises. It is a dependency, not data.
    """
    graph = StateGraph(ComposeState)

    graph.add_node("select", select)
    graph.add_node("compose", compose_node(composer))
    graph.add_node("summarize", summarize_node(composer))
    graph.add_node("assemble", assemble)
    graph.add_node("render", render)

    graph.add_edge(START, "select")
    graph.add_edge("select", "compose")
    graph.add_edge("compose", "summarize")
    graph.add_edge("summarize", "assemble")
    graph.add_edge("assemble", "render")
    graph.add_edge("render", END)

    return graph.compile()


def select(state: ComposeState) -> ComposeState:
    """Decide what will be written, before anything is."""
    return {
        "plan": build_plan(
            report=state["report"],
            role=state["role"],
            profile=state["profile"],
            evidence=tuple(state["evidence"].values()),
        )
    }


def compose_node(composer: Composer) -> Callable[[ComposeState], ComposeState]:
    """One model call per position -- skipping any already written.

    The skip is what makes slice 7's repair and slice 8's bullet cache drop
    in without touching this node: repair clears only the failing positions
    from ``bullets`` and routes back here, and the cache pre-fills the ones it
    already has.
    """

    def compose(state: ComposeState) -> ComposeState:
        written = dict(state.get("bullets") or {})
        for position in state["plan"].positions:
            if position.position_id in written:
                continue
            written[position.position_id] = composer.write_position(
                position,
                evidence=state["evidence"],
                profile=state["profile"],
                role=state["role"],
            )
        return {"bullets": written}

    return compose


def summarize_node(composer: Composer) -> Callable[[ComposeState], ComposeState]:
    """One call, last, seeing the bullets that were actually written."""

    def summarize(state: ComposeState) -> ComposeState:
        bullets = tuple(
            bullet for written in state["bullets"].values() for bullet in written.bullets
        )
        written = composer.write_summary(
            bullets, role=state["role"], profile=state["profile"]
        )
        return {"summary": written.text}

    return summarize


def assemble(state: ComposeState) -> ComposeState:
    """Join the plan's facts with the model's prose."""
    return {
        "content": build_content(
            state["plan"], bullets=state["bullets"], summary=state["summary"]
        )
    }


def render(state: ComposeState) -> ComposeState:
    """Lay the page out, trimming the weakest bullet until it fits."""
    result = render_to_fit(state["profile"], state["content"])
    return {
        "rendered": result.rendered,
        "content": result.content,
        "trims": result.trims,
        "violations": result.violations,
    }
```

- [ ] **Step 5: Write the pipeline**

Create `core/src/lazyapply_core/compose/pipeline.py`:

```python
"""The gate, and one call that runs the graph.

Two jobs, both of them the caller's business rather than the graph's:

- **The gate.** A CV is produced only on GENERATE. BORDERLINE and SKIP return
  the gap list, which ``fit`` already prints. Refusing here rather than inside
  the graph keeps every node's state non-optional, and means a posting the
  system has already said no to never costs a token.
- **Turning leftover violations into a failure.** The render loop returns what
  it could not fix rather than raising, so that the caller can report it. This
  is that caller.
"""

from __future__ import annotations

from dataclasses import dataclass

from lazyapply_core.compose.base import Composer, CompositionError
from lazyapply_core.compose.graph import build_graph
from lazyapply_core.compose.render.measured import RenderedCv
from lazyapply_core.compose.schema import PositionBullets
from lazyapply_core.domain import (
    CvContent,
    Evidence,
    FitReport,
    Profile,
    Role,
    SelectionPlan,
    Verdict,
)


@dataclass(frozen=True)
class ComposeResult:
    """A finished CV, with everything needed to explain and to store it."""

    rendered: RenderedCv
    content: CvContent
    plan: SelectionPlan
    bullets: dict[str, PositionBullets]
    summary: str
    trims: int


def compose_cv(
    *,
    report: FitReport,
    role: Role,
    profile: Profile,
    evidence: dict[str, Evidence],
    composer: Composer,
) -> ComposeResult:
    """Run the composer graph over a GENERATE verdict.

    Raises:
        CompositionError: if the verdict is not GENERATE, if a bullet cannot
            be placed, or if the page could not be made to fit.
    """
    if report.verdict is not Verdict.GENERATE:
        raise CompositionError(
            f"the verdict is {report.verdict.value}, so there is no CV to write -- "
            f"run `lazyapply fit` to see which must-haves are unmet"
        )

    final = build_graph(composer).invoke(
        {"report": report, "role": role, "profile": profile, "evidence": evidence}
    )

    violations = final.get("violations") or ()
    if violations:
        detail = "; ".join(violation.detail for violation in violations)
        raise CompositionError(f"the CV could not be laid out: {detail}")

    return ComposeResult(
        rendered=final["rendered"],
        content=final["content"],
        plan=final["plan"],
        bullets=final["bullets"],
        summary=final["summary"],
        trims=final.get("trims", 0),
    )
```

- [ ] **Step 6: Run the graph tests**

```bash
cd core && uv run pytest tests/test_compose_graph.py -v
```

Expected: PASS, 6 tests.

- [ ] **Step 7: Wire the CLI**

In `core/src/lazyapply_core/cli/cv.py`, replace the whole `cv` function with the version below, and leave `plan` and `_plan_inputs` unchanged.

```python
def cv(
    role_file: OptionalRoleFile = None,
    out: Out = Path("cv.pdf"),
    preview: Preview = False,
    top_k: TopK = 3,
    data_dir: DataDir = None,
    cache_dir: CacheDir = None,
    fake: Fake = False,
    in_memory: InMemory = False,
    no_telemetry: NoTelemetry = False,
) -> None:
    """Render a CV to PDF.

    With ``--preview`` and no posting, renders the template with the profile's
    real hard facts and placeholder prose -- no model, no network, no spend.
    With a posting, runs the fit check and composes a tailored CV from it.
    """
    if preview == bool(role_file):
        raise abort("pass a role file, or --preview, but not both")

    # Imported here, not at module scope. ``cli/__init__`` imports every
    # command module to register it, so a module-level import would load
    # WeasyPrint for ``fit``, ``profile show`` and ``cost`` too -- none of
    # which render anything. That is not free: on Apple Silicon the native
    # libraries are off the loader's default search path, so the import
    # fails, WeasyPrint prints its installation banner, and
    # ``_dyld_bootstrap`` relaunches the whole process to retry. Every
    # command paid that banner and that relaunch.
    from lazyapply_core.compose.render.weasy import (
        FontUnavailableError,
        assert_fonts_available,
        render_pdf,
    )

    settings = settings_for(data_dir, cache_dir)
    run = run_for("cv", settings, no_telemetry=no_telemetry)

    # A missing or malformed profile.json, or a font the machine doesn't have,
    # is a mistake for the user to fix -- not a crash to debug. Same stance as
    # fit.py: name the problem and stop, no traceback.
    try:
        assert_fonts_available()

        if role_file is not None:
            rendered, trims = _compose(
                role_file,
                settings,
                top_k=top_k,
                fake=fake,
                in_memory=in_memory,
                run=run,
            )
        else:
            profile = load_profile(settings.profile_path)
            rendered, trims = render_pdf(assemble(profile, placeholder_content(profile))), 0
    except (
        ParseError,
        FontUnavailableError,
        ExtractionError,
        EmbeddingError,
        EvaluationError,
        CitationError,
        CompositionError,
        ValueError,
    ) as exc:
        raise abort(str(exc)) from exc

    out.write_bytes(rendered.pdf)

    pages = rendered.page_count
    trimmed = f", {trims} bullet{'s' if trims != 1 else ''} trimmed" if trims else ""
    typer.echo(f"wrote {out}  ({pages} page{'s' if pages != 1 else ''}{trimmed})")


def _compose(
    role_file: Path,
    settings: Settings,
    *,
    top_k: int,
    fake: bool,
    in_memory: bool,
    run: Run,
) -> tuple[RenderedCv, int]:
    """Fit check, then compose. Shares ``_plan_inputs`` with ``plan``."""
    if not role_file.is_file():
        raise abort(f"role file not found: {role_file}")

    role, report, profile, evidence = _plan_inputs(
        role_file, settings, top_k=top_k, fake=fake, in_memory=in_memory, run=run
    )
    result = compose_cv(
        report=report,
        role=role,
        profile=profile,
        evidence={ev.evidence_id: ev for ev in evidence},
        composer=build_composer(settings, fake=fake, run=run),
    )
    return result.rendered, result.trims
```

Add these imports to the top of that module:

```python
from lazyapply_core.compose import build_composer
from lazyapply_core.compose.base import CompositionError
from lazyapply_core.compose.pipeline import compose_cv
from lazyapply_core.compose.render.measured import RenderedCv
```

and this option type beside the existing ones:

```python
OptionalRoleFile = Annotated[
    Path | None,
    typer.Argument(help="Plain-text job posting. Omit it and pass --preview for a layout check."),
]
```

`build_composer` does not exist until Task 21. For this task, add a provisional version to `core/src/lazyapply_core/compose/__init__.py`:

```python
def build_composer(settings: Settings, *, fake: bool = False, run: Run | None = None) -> Composer:
    """The only place the fake/real choice is made.

    Task 21 adds the Claude branch. Until then ``--fake`` is the only path,
    and anything else says so rather than failing somewhere less legible.
    """
    if not fake:
        raise CompositionError("only --fake is implemented so far (ClaudeComposer arrives next)")

    from lazyapply_core.compose.fake import FakeComposer

    return FakeComposer()
```

with the imports it needs (`Settings`, `Run`, `Composer`, `CompositionError`).

- [ ] **Step 8: Write the CLI tests**

Append to `core/tests/test_cli_cv.py`:

```python
class TestComposeCommand:
    def test_a_posting_produces_a_one_page_pdf_offline(self, tmp_path: Path, seeded_cache: Path) -> None:
        """The slice's runnable deliverable. Catches a CLI wired to the
        preview path regardless of its arguments."""
        out = tmp_path / "cv.pdf"
        result = runner.invoke(
            app,
            [
                "cv",
                str(EXAMPLE_DIR / "roles/strong-match.txt"),
                "--out", str(out),
                "--data-dir", str(EXAMPLE_DIR),
                "--cache-dir", str(seeded_cache),
                "--fake",
                "--in-memory",
                "--no-telemetry",
            ],
        )

        assert result.exit_code == 0, result.output
        assert out.read_bytes().startswith(b"%PDF")
        assert "1 page" in result.output

    def test_preview_and_a_posting_together_are_refused(self, tmp_path: Path) -> None:
        """They are two different jobs: one renders placeholders, one spends
        money. Catches a silent precedence rule, where --preview would quietly
        win and the user would get a placeholder CV they thought was
        tailored."""
        result = runner.invoke(
            app,
            ["cv", str(EXAMPLE_DIR / "roles/strong-match.txt"), "--preview",
             "--out", str(tmp_path / "cv.pdf"), "--data-dir", str(EXAMPLE_DIR)],
        )

        assert result.exit_code == 1
        assert "not both" in result.output

    def test_neither_a_posting_nor_preview_is_refused(self) -> None:
        result = runner.invoke(app, ["cv", "--data-dir", str(EXAMPLE_DIR)])

        assert result.exit_code == 1
        assert "not both" in result.output

    def test_a_skip_verdict_reports_the_verdict_rather_than_a_traceback(
        self, tmp_path: Path, seeded_cache: Path
    ) -> None:
        """A posting the user does not fit is a fact to report, not a crash.
        Catches a CompositionError escaping the except clause."""
        result = runner.invoke(
            app,
            [
                "cv",
                str(EXAMPLE_DIR / "roles/bad-match.txt"),
                "--out", str(tmp_path / "cv.pdf"),
                "--data-dir", str(EXAMPLE_DIR),
                "--cache-dir", str(seeded_cache),
                "--fake",
                "--in-memory",
                "--no-telemetry",
            ],
        )

        assert result.exit_code == 1
        assert "lazyapply fit" in result.output
        assert "Traceback" not in result.output
```

Reuse whatever `runner`, `app` and `EXAMPLE_DIR` names that file already imports.

- [ ] **Step 9: Run the tests, then the whole suite**

```bash
cd core && uv run pytest tests/test_cli_cv.py tests/test_compose_graph.py -v && uv run pytest -q
```

Expected: all green.

- [ ] **Step 10: Run it by hand**

```bash
cd core && uv run lazyapply cv ../data/example/roles/strong-match.txt \
  --out /tmp/offline-cv.pdf --data-dir ../data/example --fake --in-memory --no-telemetry
open /tmp/offline-cv.pdf
```

Expected: `wrote /tmp/offline-cv.pdf  (1 page)` and a readable page whose bullets are quoted evidence. Confirm the Projects section shows the Lazy Apply entry with its Code link.

- [ ] **Step 11: Lint, type-check, commit**

```bash
cd core && uv run ruff check . && uv run ruff format --check . && uv run mypy
git add core/pyproject.toml core/uv.lock core/src/lazyapply_core/compose/ core/src/lazyapply_core/cli/cv.py core/tests/test_compose_graph.py core/tests/test_cli_cv.py
git commit -m "feat(compose): wire the graph and compose a CV offline

Five nodes, each delegating to a function already tested without LangGraph.
The gate lives in the pipeline rather than the graph, so no node's state is
optional and a SKIP never costs a token."
```

---

## REVIEW GATE — end of slice 5

Stop here. Walk the user through, in this order:

1. `compose/schema.py` — the fields that are *absent*, and why an absent field beats an instruction.
2. `compose/content.py` — the three things code takes back: rank, budget, hard facts.
3. `compose/graph.py` — why a graph, and why `compose_node`'s `if ... in written: continue` is the hook that repair and the cache both use.
4. Run `lazyapply cv ../data/example/roles/strong-match.txt --fake --in-memory --data-dir ../data/example` and open the PDF together.

Then stop and wait. Nothing in slice 6 starts until the user has read this.

---

# Slice 6 — The first model call

Two tasks, ~$0.01 per CV. At the end of this slice `lazyapply cv roles/strong-match.txt` writes a tailored CV with real prose.

### Task 20: The prompts, and the brief

**Files:**
- Create: `core/src/lazyapply_core/compose/prompts.py`
- Create: `core/src/lazyapply_core/compose/brief.py`
- Test: `core/tests/test_compose_brief.py`

**Interfaces:**
- Produces:
  - `prompts.POSITION_SYSTEM`, `prompts.POSITION_USER`, `prompts.SUMMARY_SYSTEM`, `prompts.SUMMARY_USER`
  - `brief.render_position(position, *, evidence, role) -> str`
  - `brief.render_summary(bullets, *, role, profile) -> str`
  - Consumed by Task 21's `ClaudeComposer` only.

> **Why two files.** The same split `evaluate/prompts.py` and `evaluate/render.py` already use: prompts hold every word the model reads, the brief holds the logic that lays the data out. Prompts are tuned far more often than the code that sends them, and the layout is the half worth unit-testing.

- [ ] **Step 1: Write the failing test**

Create `core/tests/test_compose_brief.py`:

```python
"""Laying a position out as prompt text.

The brief is the only thing the model sees. Every test here names a way the
layout could mislead it.
"""

from lazyapply_core.compose.brief import render_position, render_summary
from lazyapply_core.compose.schema import ComposedBullet
from lazyapply_core.domain import (
    Evidence,
    EvidenceKind,
    Link,
    PlanEntry,
    PositionPlan,
    Profile,
    Requirement,
    RequirementCategory,
    RequirementKind,
    Role,
)


def evidence(slug: str, body: str) -> Evidence:
    return Evidence(
        evidence_id=f"ev_test__{slug}",
        title=slug.replace("-", " ").title(),
        body=body,
        composed_text=f"Northwind — {slug}\n{body}",
        content_hash="0" * 16,
        source_file="test.md",
    )


BY_ID = {
    "ev_test__dashboard": evidence("dashboard", "Rebuilt the dashboard; render time fell 40%."),
    "ev_test__pipeline": evidence("pipeline", "Built an event-driven order pipeline on Kafka."),
    "ev_test__unrelated": evidence("unrelated", "Mentored four engineers through code review."),
}

ROLE = Role(
    role_id="r1",
    title="Senior Full-Stack Engineer",
    company="Meridian Systems",
    raw_text="posting",
    requirements=(
        Requirement(
            id="react_production",
            text="5+ years building production React applications",
            kind=RequirementKind.MUST_HAVE,
            category=RequirementCategory.SKILL,
        ),
        Requirement(
            id="event_driven",
            text="Experience with event-driven architectures",
            kind=RequirementKind.NICE_TO_HAVE,
            category=RequirementCategory.SKILL,
        ),
    ),
)

PROFILE = Profile(
    name="Dana Levi",
    headline="Senior Full-Stack Engineer",
    location="Tel Aviv, Israel",
    email="dana@example.com",
    stack=("React", "TypeScript", "Python"),
)

EMPLOYER = PositionPlan(
    position_id="northwind",
    label="Northwind Trading",
    kind=EvidenceKind.EMPLOYMENT,
    detail="Senior Engineer",
    period="2022–present",
    entries=(
        PlanEntry(requirement_id="react_production", evidence_ids=("ev_test__dashboard",), rank=0),
        PlanEntry(requirement_id="event_driven", evidence_ids=("ev_test__pipeline",), rank=2),
    ),
)

PROJECT = PositionPlan(
    position_id="lazy-apply",
    label="Lazy Apply",
    kind=EvidenceKind.PROJECT,
    detail="",
    period="2026–present",
    links=(Link(label="Code", url="https://github.com/example/lazy-apply"),),
    entries=(
        PlanEntry(requirement_id="react_production", evidence_ids=("ev_test__dashboard",), rank=0),
    ),
)


class TestPositionBrief:
    def test_every_requirement_carries_its_own_text(self) -> None:
        """A bare id tells the model nothing to write toward. Catches a brief
        built from PlanEntry alone, which is all the plan carries."""
        brief = render_position(EMPLOYER, evidence=BY_ID, role=ROLE)

        assert "5+ years building production React applications" in brief
        assert "Experience with event-driven architectures" in brief

    def test_the_evidence_is_quoted_with_its_id(self) -> None:
        """The id is what the bullet must cite. Catches a brief that pastes
        prose without the bracketed id, leaving the model nothing exact to
        copy -- which is what makes the citation check possible at all."""
        brief = render_position(EMPLOYER, evidence=BY_ID, role=ROLE)

        assert "[ev_test__dashboard]" in brief
        assert "render time fell 40%" in brief

    def test_a_block_is_quoted_once_however_many_requirements_cite_it(self) -> None:
        """One block answering two requirements costs its tokens once. The
        same catalogue-then-refer layout evaluate.render uses. Catches a
        per-requirement repeat."""
        shared = EMPLOYER.model_copy(
            update={
                "entries": (
                    PlanEntry(
                        requirement_id="react_production",
                        evidence_ids=("ev_test__dashboard",),
                        rank=0,
                    ),
                    PlanEntry(
                        requirement_id="event_driven",
                        evidence_ids=("ev_test__dashboard",),
                        rank=2,
                    ),
                )
            }
        )

        brief = render_position(shared, evidence=BY_ID, role=ROLE)

        assert brief.count("render time fell 40%") == 1

    def test_blocks_this_position_never_cites_are_left_out(self) -> None:
        """``evidence`` is every block in the pack. Pasting all of them would
        pay for the whole catalogue on every position call, and invite the
        model to cite a block from a different employer under this heading."""
        brief = render_position(EMPLOYER, evidence=BY_ID, role=ROLE)

        assert "Mentored four engineers" not in brief

    def test_the_heading_is_shown_as_context_not_as_something_to_write(self) -> None:
        """The model needs to know whose job it is describing. Catches a brief
        that omits it, which produces bullets with no subject."""
        brief = render_position(EMPLOYER, evidence=BY_ID, role=ROLE)

        assert "Northwind Trading" in brief
        assert "Senior Engineer" in brief

    def test_a_project_brief_asks_for_what_then_how(self) -> None:
        """compose.content budgets a project's first line at two lines and the
        rest at three. The order has to be asked for, or the budgets land on
        the wrong paragraphs. Catches one brief shared by both kinds."""
        brief = render_position(PROJECT, evidence=BY_ID, role=ROLE)

        assert "what" in brief.lower()
        assert "how" in brief.lower()

    def test_an_employment_brief_does_not_ask_for_what_then_how(self) -> None:
        """The counterpart: catches a brief that always asks for it, which
        would make the first bullet of every job a definition of the
        employer."""
        brief = render_position(EMPLOYER, evidence=BY_ID, role=ROLE)

        assert "first line" not in brief.lower()


class TestSummaryBrief:
    def test_the_summary_brief_carries_the_chosen_bullets(self) -> None:
        """"The summary call runs last so it can see the bullets that were
        actually chosen." Catches a brief built from the plan instead, which
        would describe content that may since have been trimmed."""
        bullets = (
            ComposedBullet(
                requirement_id="react_production",
                evidence_ids=["ev_test__dashboard"],
                text="Rebuilt the dashboard, cutting render time 40%.",
            ),
        )

        brief = render_summary(bullets, role=ROLE, profile=PROFILE)

        assert "cutting render time 40%" in brief

    def test_the_summary_brief_names_the_role_applied_for(self) -> None:
        brief = render_summary((), role=ROLE, profile=PROFILE)

        assert "Senior Full-Stack Engineer" in brief
        assert "Meridian Systems" in brief

    def test_the_summary_brief_carries_the_verified_facts(self) -> None:
        """The summary may state a fact from the profile without a bullet
        behind it -- a degree, a stack. Catches a brief that shows bullets
        alone, which forces the model to invent or to omit."""
        brief = render_summary((), role=ROLE, profile=PROFILE)

        assert "Dana Levi" in brief
```

- [ ] **Step 2: Run it to verify it fails**

```bash
cd core && uv run pytest tests/test_compose_brief.py -v
```

Expected: collection error — `No module named 'lazyapply_core.compose.brief'`.

- [ ] **Step 3: Write the prompts**

Create `core/src/lazyapply_core/compose/prompts.py`:

```python
"""Prompt text for the composing step.

Instructions only -- the layout logic lives in ``brief.py``. The split, and
the reason for it, mirrors ``evaluate/prompts.py``.

The biases worth fighting here are not the matching step's. A model asked to
write a CV reaches for three things on its own:

- **Inflation.** "Led" for "contributed to", a rounded-up percentage, a
  technology the evidence never names. Rules 2 and 4 forbid it and slice 7
  checks it, which is the design's whole stance: the model writes prose, code
  owns the facts.
- **Durations.** "5+ years of React" is the single hardest claim to verify --
  it needs a span derived from employment dates and a judgment about which
  jobs count. So it is forbidden outright rather than checked. Do not verify
  what you can make impossible.
- **First person and adjectives.** A CV bullet is a past-tense statement of
  what was done. "I am passionate about" is not a fact about anything.
"""

POSITION_SYSTEM = """\
You write the bullet lines of a one-page CV. One line per requirement you are \
given. You do not decide what goes on the page -- that is already decided -- \
and you do not state any fact that is not in front of you.

You will be given:
- <role>: the posting being applied to.
- <position>: the employer or project these lines go under.
- <evidence>: accounts of the candidate's work there, each with an id in
  brackets.
- <requirements>: what each line must answer, with the evidence ids chosen
  for it.

Rules:

1. One entry per requirement listed, in the same order, copying its id
   exactly and citing the evidence ids you wrote the line from. You may cite
   more than one block. You may not cite a block that is not in <evidence>.

2. Every claim comes from the cited evidence. Nothing you know about the
   company, the technology or the industry is evidence. If the block does not
   say it, it did not happen.

3. Past tense, opening with a verb. No "I", "my" or "we". No adjectives about
   the candidate -- no "passionate", "highly skilled", "proven". At most two
   sentences.

4. Numbers are copied, never adjusted. If the evidence says 60%, the line
   says 60%. Do not round, do not convert, do not infer a figure the evidence
   does not state.

5. Name a technology only if the evidence or the requirement names it. A
   REST API is not GraphQL; React is not Angular.

6. Never write how long anything took or lasted -- no "3 years", no "5+
   years", no "over two years". Those are computed from verified dates
   elsewhere. A line that needs one is a line written the wrong way round.

7. Write toward the requirement. The same work can be described many ways;
   describe the part that answers what was asked.\
"""

POSITION_USER = """\
{brief}

Write one line per requirement.\
"""
"""One slot, because ``brief.py`` returns the whole laid-out body.

Two places deciding prompt layout is one too many, and the brief is the half
with tests.
"""

SUMMARY_SYSTEM = """\
You write the opening paragraph of a one-page CV: three or four sentences \
that say who this candidate is, for this posting.

You will be given the verified facts about the candidate, the posting, and \
the bullet lines already written for the page. Those lines are the content of \
the CV; the summary introduces them.

Rules:

1. Use only the facts and the lines given. Every specific -- a technology, a
   number, a domain -- must appear in one of them.

2. Three or four sentences. No bullet points, no headings.

3. Never write how long anything took or lasted. No "5+ years", no "a
   decade of". Seniority is shown by what the lines say, not asserted.

4. No "I", "my" or "we". No adjectives about the candidate -- no
   "passionate", "results-driven", "self-starter".

5. Do not flatter the company and do not say why the candidate wants the job.
   This is a CV summary, not a cover letter.\
"""

SUMMARY_USER = """\
{brief}

Write the summary.\
"""
```

- [ ] **Step 4: Write the brief**

Create `core/src/lazyapply_core/compose/brief.py`:

```python
"""Turning a position and its evidence into prompt text.

Separate from ``prompts.py`` -- that file holds every word the model reads,
this one holds the logic that lays the data out, and the logic is the part
worth unit-testing. Same split, same reason, as ``evaluate/render.py``.

Three layout decisions carry weight:

- **The evidence catalogue lists each block once, with its id**, and the
  requirements then refer to blocks by id. A block answering two
  requirements costs its tokens once, and the model always has an exact id to
  copy -- which is what makes the citation check possible rather than
  advisory.
- **Only the blocks this position cites are included.** The composer is handed
  every block in the pack, because a bullet may legitimately draw on one
  retrieved elsewhere; the brief narrows that to what was selected, so the
  call does not pay for the whole catalogue per position and the model is not
  invited to describe another employer's work under this heading.
- **A project's brief asks for *what* then *how*.** ``compose.content``
  budgets a project's first line at two lines and the rest at three. The
  order has to be requested here, or those budgets land on the wrong
  paragraphs.
"""

from __future__ import annotations

from collections.abc import Mapping

from lazyapply_core.compose.schema import ComposedBullet
from lazyapply_core.domain import (
    Evidence,
    EvidenceKind,
    PositionPlan,
    Profile,
    Requirement,
    Role,
)
from lazyapply_core.evaluate.render import render_facts

_PROJECT_ORDER = (
    "This is a project, not a job. Write the first line about *what* the "
    "project is, in one sentence. Write every later line about *how* it was "
    "built."
)


def render_position(
    position: PositionPlan,
    *,
    evidence: dict[str, Evidence],
    role: Role,
) -> str:
    """The brief for one employer or project."""
    requirements = {requirement.id: requirement for requirement in role.requirements}
    cited = _cited(position, evidence)

    return "\n\n".join(
        [
            f"<role>\n{role.title} at {role.company}\n</role>",
            _position_block(position),
            _catalogue(cited),
            _requirements(position, requirements),
        ]
    )


def render_summary(
    bullets: tuple[ComposedBullet, ...],
    *,
    role: Role,
    profile: Profile,
) -> str:
    """The brief for the summary, written after the bullets exist."""
    lines = [bullet.text for bullet in bullets] or ["(no lines were written)"]
    return "\n\n".join(
        [
            f"<facts>\n{render_facts(profile)}\n</facts>",
            f"<role>\n{role.title} at {role.company}\n</role>",
            "<lines>\n" + "\n".join(f"- {line}" for line in lines) + "\n</lines>",
        ]
    )


def _cited(position: PositionPlan, evidence: dict[str, Evidence]) -> tuple[Evidence, ...]:
    """Every block this position's entries cite, once each, sorted by id.

    Sorted rather than in entry order so the brief is byte-stable for a given
    plan: the same brief is what makes a cached bullet set and a fresh one
    comparable.
    """
    ids = {
        evidence_id for entry in position.entries for evidence_id in entry.evidence_ids
    }
    return tuple(evidence[evidence_id] for evidence_id in sorted(ids))


def _position_block(position: PositionPlan) -> str:
    kind = "project" if position.kind is EvidenceKind.PROJECT else "employment"
    lines = [f"<position kind=\"{kind}\">", f"{position.label} | {position.period}"]
    if position.detail:
        lines.append(position.detail)
    if position.kind is EvidenceKind.PROJECT:
        lines.append(_PROJECT_ORDER)
    lines.append("</position>")
    return "\n".join(lines)


def _catalogue(blocks: tuple[Evidence, ...]) -> str:
    rendered = "\n\n".join(f"[{block.evidence_id}]\n{block.body}" for block in blocks)
    return f"<evidence>\n{rendered}\n</evidence>"


def _requirements(
    position: PositionPlan, requirements: Mapping[str, Requirement]
) -> str:
    lines = ["<requirements>"]
    for entry in position.entries:
        requirement = requirements.get(entry.requirement_id)
        text = requirement.text if requirement is not None else entry.requirement_id
        lines.append(f"{entry.requirement_id}: {text}")
        lines.append(f"  write from: {', '.join(entry.evidence_ids)}")
    lines.append("</requirements>")
    return "\n".join(lines)
```

> `_requirements` degrades to the bare id when a requirement in the plan is absent from the role, rather than raising. That can happen only if a cached extraction and a cached plan disagree, which is a cache-staleness bug — and failing the *whole CV* on it would be worse than writing one line against a bare id. Note the asymmetry with `compose.content`, which *does* raise on an unknown requirement id: there the id has no rank, so there is nothing to do; here there is.

- [ ] **Step 5: Run the tests**

```bash
cd core && uv run pytest tests/test_compose_brief.py -v
```

Expected: PASS, 10 tests.

- [ ] **Step 6: Read a real brief by eye**

```bash
cd core && uv run python - <<'PY'
from pathlib import Path

from lazyapply_core.compose.brief import render_position
from lazyapply_core.compose.plan import build_plan
from lazyapply_core.config import REPO_ROOT

# Build the same plan `lazyapply plan` prints, then show the first brief.
import json, sys
sys.path.insert(0, "tests")
from conftest import _all_evidence, _cached_role, _report_for  # type: ignore[import-not-found]
from lazyapply_core.ingest.profile import load_profile

example = REPO_ROOT / "data/example"
profile = load_profile(example / "profile.json")
evidence = _all_evidence()
role = _cached_role("207aace0a6157aff.json", "strong-match.txt")
by_title = {ev.title: ev for ev in evidence}
hits = {"react_production": (by_title["Real-time trading dashboard"],)}
report = _report_for(role, profile, hits)
plan = build_plan(report=report, role=role, profile=profile, evidence=evidence)
print(render_position(plan.positions[0], evidence={e.evidence_id: e for e in evidence}, role=role))
PY
```

Read it as the model would. Check: the ids are bracketed, the requirement text is present, no block from another employer appears.

- [ ] **Step 7: Lint, type-check, commit**

```bash
cd core && uv run ruff check . && uv run ruff format --check . && uv run mypy
git add core/src/lazyapply_core/compose/prompts.py core/src/lazyapply_core/compose/brief.py core/tests/test_compose_brief.py
git commit -m "feat(compose): prompts and the brief handed to the composer

Durations are forbidden rather than checked -- deriving a span from
employment dates and deciding which jobs count is work no verifier should
have to do. Do not verify what you can make impossible."
```

### Task 21: `ClaudeComposer`, and the first real CV

**Files:**
- Create: `core/src/lazyapply_core/compose/claude.py`
- Modify: `core/src/lazyapply_core/compose/__init__.py` (replace the provisional `build_composer`)
- Test: `core/tests/test_claude_composer.py`

**Interfaces:**
- Consumes: `prompts`, `brief` (Task 20); `Composer`, `CompositionError`, schema (Task 16); `record_anthropic`, `Telemetry` (Phase 1).
- Produces: `ClaudeComposer(api_key=..., model=..., client=..., telemetry=..., command=..., run=...)` — the same constructor shape as `ClaudeEvaluator`, so tests inject a client and the suite stays offline. `build_composer(settings, *, fake, run) -> Composer`.

- [ ] **Step 1: Write the failing test**

Create `core/tests/test_claude_composer.py`, modelled on `tests/test_claude_evaluator.py` — read that file first and reuse its fake-client helper if it has one.

```python
"""The composing model call.

Every test here injects a client, so the suite makes no request and needs no
key. What is being checked is the request shape and the failure handling --
the two things that are easy to get wrong and expensive to find out about
from a real call.
"""

from typing import Any

import pytest

from lazyapply_core.compose.base import CompositionError
from lazyapply_core.compose.claude import ClaudeComposer
from lazyapply_core.compose.schema import ComposedBullet, ComposedSummary, PositionBullets
from tests.test_compose_brief import BY_ID, EMPLOYER, PROFILE, ROLE


class FakeResponse:
    def __init__(self, parsed: Any) -> None:
        self.parsed_output = parsed
        self.usage = type("Usage", (), {"input_tokens": 100, "output_tokens": 50})()
        self.model = "claude-haiku-4-5"


class FakeMessages:
    def __init__(self, *responses: Any, error: Exception | None = None) -> None:
        self._responses = list(responses)
        self._error = error
        self.calls: list[dict[str, Any]] = []

    def parse(self, **kwargs: Any) -> Any:
        self.calls.append(kwargs)
        if self._error is not None:
            raise self._error
        return FakeResponse(self._responses.pop(0))


class FakeClient:
    def __init__(self, *responses: Any, error: Exception | None = None) -> None:
        self.messages = FakeMessages(*responses, error=error)


def bullets_of(*ids: str) -> PositionBullets:
    return PositionBullets(
        bullets=[
            ComposedBullet(requirement_id=rid, evidence_ids=["ev_test__dashboard"], text=f"Did {rid}.")
            for rid in ids
        ]
    )


def composer(client: FakeClient) -> ClaudeComposer:
    return ClaudeComposer(client=client, model="claude-haiku-4-5")


class TestPositionCall:
    def test_the_parsed_bullets_are_returned(self) -> None:
        client = FakeClient(bullets_of("react_production", "event_driven"))
        written = composer(client).write_position(
            EMPLOYER, evidence=BY_ID, profile=PROFILE, role=ROLE
        )
        assert [b.requirement_id for b in written.bullets] == ["react_production", "event_driven"]

    def test_the_request_asks_for_the_schema_as_structured_output(self) -> None:
        """Catches a free-text call with hand-parsing, which is how invented
        citations stop being detectable."""
        client = FakeClient(bullets_of("react_production"))
        composer(client).write_position(EMPLOYER, evidence=BY_ID, profile=PROFILE, role=ROLE)

        assert client.messages.calls[0]["output_format"] is PositionBullets

    def test_the_prompt_carries_the_brief(self) -> None:
        """Catches a call that sends the system prompt and forgets the data --
        which a model will answer anyway, from nothing."""
        client = FakeClient(bullets_of("react_production"))
        composer(client).write_position(EMPLOYER, evidence=BY_ID, profile=PROFILE, role=ROLE)

        prompt = client.messages.calls[0]["messages"][0]["content"]
        assert "[ev_test__dashboard]" in prompt
        assert "Northwind Trading" in prompt

    def test_the_composition_model_is_the_one_asked_for(self) -> None:
        """Catches a hard-coded model id, which would make plan_key lie: the
        key folds in settings.composition_model."""
        client = FakeClient(bullets_of("react_production"))
        ClaudeComposer(client=client, model="claude-sonnet-5").write_position(
            EMPLOYER, evidence=BY_ID, profile=PROFILE, role=ROLE
        )

        assert client.messages.calls[0]["model"] == "claude-sonnet-5"


class TestSummaryCall:
    def test_the_summary_text_is_returned(self) -> None:
        client = FakeClient(ComposedSummary(text="Full-stack engineer."))
        written = composer(client).write_summary((), role=ROLE, profile=PROFILE)
        assert written.text == "Full-stack engineer."

    def test_the_summary_uses_its_own_system_prompt(self) -> None:
        """The two calls have different rules -- the summary must not cite and
        must not repeat the bullets verbatim. Catches one shared prompt."""
        from lazyapply_core.compose.prompts import POSITION_SYSTEM, SUMMARY_SYSTEM

        client = FakeClient(ComposedSummary(text="x"))
        composer(client).write_summary((), role=ROLE, profile=PROFILE)

        assert client.messages.calls[0]["system"] == SUMMARY_SYSTEM
        assert client.messages.calls[0]["system"] != POSITION_SYSTEM


class TestFailures:
    def test_a_provider_error_becomes_a_composition_error(self) -> None:
        """Catches a raw SDK exception reaching the CLI as a traceback."""
        client = FakeClient(error=RuntimeError("rate limited"))

        with pytest.raises(CompositionError, match="rate limited"):
            composer(client).write_position(EMPLOYER, evidence=BY_ID, profile=PROFILE, role=ROLE)

    def test_no_structured_output_becomes_a_composition_error(self) -> None:
        """A refusal, or a stop before the schema was satisfied. Catches
        passing None onward, which surfaces far away as an unrelated error."""
        client = FakeClient(None)

        with pytest.raises(CompositionError, match="no structured output"):
            composer(client).write_position(EMPLOYER, evidence=BY_ID, profile=PROFILE, role=ROLE)

    def test_a_missing_api_key_is_reported_before_any_call(self) -> None:
        with pytest.raises(CompositionError, match="ANTHROPIC_API_KEY"):
            ClaudeComposer(api_key="")


class TestTelemetry:
    def test_every_call_is_recorded(self) -> None:
        """`lazyapply cost` has to report CV spend beside fit spend. Catches a
        composer wired without telemetry, which makes the whole cost report
        quietly wrong rather than visibly missing."""
        from lazyapply_core.telemetry import Run

        run = Run.off("cv")
        recorded: list[Any] = []
        run.telemetry.record = recorded.append  # type: ignore[method-assign]

        client = FakeClient(bullets_of("react_production"))
        ClaudeComposer(
            client=client, model="claude-haiku-4-5", telemetry=run.telemetry, command="cv", run=run.id
        ).write_position(EMPLOYER, evidence=BY_ID, profile=PROFILE, role=ROLE)

        assert len(recorded) == 1
```

If `NullTelemetry.record` cannot be monkeypatched that way, use whatever recording fake `tests/test_telemetry_wiring.py` already defines — read that file and reuse it rather than inventing a second one.

- [ ] **Step 2: Run it to verify it fails**

```bash
cd core && uv run pytest tests/test_claude_composer.py -v
```

Expected: collection error — `No module named 'lazyapply_core.compose.claude'`.

- [ ] **Step 3: Write the composer**

Create `core/src/lazyapply_core/compose/claude.py`:

```python
"""Composing via the Claude API.

The only module that talks to Anthropic for composition. It runs on the cheap
model for the same reason matching does: the hard reading happened at
extraction, and each call here sees one position's worth of pre-selected
evidence rather than a raw posting.

Two calls per CV shape, not one: ``n`` positions plus one summary. That is the
design's granularity decision -- per position caches well and lets the bullets
within a job be written together, where per bullet repeats phrasing and whole
CV defeats the cache entirely.
"""

from __future__ import annotations

from time import perf_counter
from typing import Any

from lazyapply_core.compose.base import CompositionError
from lazyapply_core.compose.brief import render_position, render_summary
from lazyapply_core.compose.prompts import (
    POSITION_SYSTEM,
    POSITION_USER,
    SUMMARY_SYSTEM,
    SUMMARY_USER,
)
from lazyapply_core.compose.schema import ComposedBullet, ComposedSummary, PositionBullets
from lazyapply_core.domain import Evidence, PositionPlan, Profile, Role
from lazyapply_core.telemetry.base import NullTelemetry, Telemetry
from lazyapply_core.telemetry.providers import record_anthropic

DEFAULT_MODEL = "claude-haiku-4-5"

MAX_OUTPUT_TOKENS = 2000
"""One position's bullets, or one summary. Bounded by the entry count rather
than by the posting's length, and smaller than matching's ceiling because the
output is prose for a page that holds 55 lines in total."""


class ClaudeComposer:
    def __init__(
        self,
        *,
        api_key: str | None = None,
        model: str = DEFAULT_MODEL,
        client: Any | None = None,
        telemetry: Telemetry | None = None,
        command: str = "composition",
        run: str = "",
    ) -> None:
        """
        Args:
            client: Pre-built SDK client. Injected by tests so the request
                shape is verified with no key and no network.
        """
        self._model = model
        self._client = client if client is not None else _build_client(api_key)
        self._telemetry = telemetry or NullTelemetry()
        self._command = command
        self._run = run

    def write_position(
        self,
        position: PositionPlan,
        *,
        evidence: dict[str, Evidence],
        profile: Profile,
        role: Role,
    ) -> PositionBullets:
        brief = render_position(position, evidence=evidence, role=role)
        return self._call(
            system=POSITION_SYSTEM,
            prompt=POSITION_USER.format(brief=brief),
            output_format=PositionBullets,
        )

    def write_summary(
        self,
        bullets: tuple[ComposedBullet, ...],
        *,
        role: Role,
        profile: Profile,
    ) -> ComposedSummary:
        brief = render_summary(bullets, role=role, profile=profile)
        return self._call(
            system=SUMMARY_SYSTEM,
            prompt=SUMMARY_USER.format(brief=brief),
            output_format=ComposedSummary,
        )

    def _call(self, *, system: str, prompt: str, output_format: Any) -> Any:
        """One request, with telemetry and one failure mode.

        Shared by both calls because everything that differs between them --
        the system prompt, the brief, the schema -- is an argument, and
        everything that does not differ is the part worth having once:
        timing, the provider-error wrapper, and the refusal check.
        """
        started = perf_counter()
        try:
            response = self._client.messages.parse(
                model=self._model,
                max_tokens=MAX_OUTPUT_TOKENS,
                system=system,
                messages=[{"role": "user", "content": prompt}],
                output_format=output_format,
            )
        except Exception as exc:
            raise CompositionError(f"{self._model}: {exc}") from exc

        record_anthropic(
            self._telemetry,
            response,
            command=self._command,
            run=self._run,
            model=self._model,
            started=started,
        )

        parsed = response.parsed_output
        if not isinstance(parsed, output_format):
            # A refusal, or a stop before the schema was satisfied. Passing
            # None onward would surface far away as an unrelated error.
            raise CompositionError(f"{self._model} returned no structured output")
        return parsed


def _build_client(api_key: str | None) -> Any:
    if not api_key:
        raise CompositionError("ANTHROPIC_API_KEY is not set; add it to .env")

    import anthropic

    return anthropic.Anthropic(api_key=api_key)
```

- [ ] **Step 4: Replace the provisional `build_composer`**

In `core/src/lazyapply_core/compose/__init__.py`:

```python
def build_composer(settings: Settings, *, fake: bool = False, run: Run | None = None) -> Composer:
    """The only place the fake/real choice is made.

    ``settings.composition_model``, not ``judgment_model``: the key that
    identifies composed bullets folds in the composer's model, and the two
    settings coincide today only by accident of having the same default.
    """
    if fake:
        from lazyapply_core.compose.fake import FakeComposer

        return FakeComposer()

    from lazyapply_core.compose.claude import ClaudeComposer

    context = run or Run.off()
    return ClaudeComposer(
        api_key=settings.anthropic_api_key,
        model=settings.composition_model,
        telemetry=context.telemetry,
        command=context.command,
        run=context.id,
    )
```

- [ ] **Step 5: Run the tests, then the whole suite**

```bash
cd core && uv run pytest tests/test_claude_composer.py -v && uv run pytest -q
```

Expected: all green, still offline.

- [ ] **Step 6: Spend the first cent**

```bash
cd core && uv run lazyapply cv ../data/example/roles/strong-match.txt \
  --out /tmp/real-cv.pdf --data-dir ../data/example --in-memory
open /tmp/real-cv.pdf
cd core && uv run lazyapply cost
```

Read the bullets. Check by hand, because slice 7 does not exist yet:
- no first person, no "passionate"
- every number appears in the evidence file it came from
- no "N years" anywhere
- no technology the profile does not list

Note anything wrong — those notes are the test cases slice 7 is built from.

- [ ] **Step 7: Lint, type-check, commit**

```bash
cd core && uv run ruff check . && uv run ruff format --check . && uv run mypy
git add core/src/lazyapply_core/compose/claude.py core/src/lazyapply_core/compose/__init__.py core/src/lazyapply_core/compose/prompts.py core/tests/test_claude_composer.py
git commit -m "feat(compose): ClaudeComposer -- one call per position, one summary

Per-position granularity: bullets within a job are written together, and one
changed position repays one call rather than the whole CV."
```

---

## REVIEW GATE — end of slice 6

Stop. Open `/tmp/real-cv.pdf` with the user and read the prose together against `data/example/evidence/*.md`. Specifically:

1. Find every number on the page and point at the evidence line it came from.
2. Look for anything the evidence does not say. Write each one down — it is a slice 7 test case.
3. Show `lazyapply cost` and the per-command breakdown.

Then stop. Slice 7 starts only after the user has read the output.

---

# Slice 7 — The CV is fact-checked, and gets one chance to be fixed

Four tasks. This is the slice the whole design is built around: **a plausible ungrounded CV is worse than no CV.** Every check is pure code; the only model call in the verification path is one bounded repair.

### Task 22: Citations and coverage

**Files:**
- Modify: `core/src/lazyapply_core/domain/violation.py`
- Create: `core/src/lazyapply_core/compose/verify/content.py`
- Test: `core/tests/test_verify_content.py`

**Interfaces:**
- Produces:
  - `ViolationKind.CITATION`, `.NUMBER`, `.TERM`, `.DURATION`, `.HARD_FACT`, `.COVERAGE` (added alongside the three layout kinds).
  - `verify_content(bullets, *, report, role, plan, evidence, vocabulary) -> tuple[Violation, ...]` — the orchestrator. Tasks 23 and 24 add the prose and facts checks to it; this task implements citations and coverage.
  - `Violation` gains `position_id: str = ""` so the repair cycle can route a failure back to the one position that caused it.

- [ ] **Step 1: Write the failing test**

Create `core/tests/test_verify_content.py`:

```python
"""Content verification: the grounding guarantee for the CV.

The matching step's verifier (slice 8 of Phase 1) answers "did the model cite
a block that exists". This one answers "does the prose say only what the
cited blocks say". A plausible ungrounded CV is worse than no CV, which is
why every check here is a hard failure rather than a warning.

Violations are returned, not raised: the graph repairs them. The repair cycle
is Task 25.
"""

from typing import Any

from lazyapply_core.compose.schema import ComposedBullet, PositionBullets
from lazyapply_core.compose.verify.content import verify_content
from lazyapply_core.domain import MatchStatus, RequirementKind, ViolationKind


def bullets(position_id: str, *specs: tuple[str, list[str], str]) -> dict[str, PositionBullets]:
    return {
        position_id: PositionBullets(
            bullets=[
                ComposedBullet(requirement_id=rid, evidence_ids=ids, text=text)
                for rid, ids, text in specs
            ]
        )
    }


def run(fixtures: dict[str, Any], written: dict[str, PositionBullets]) -> tuple[Any, ...]:
    """Verify ``written`` against the real strong-match plan and report."""
    return verify_content(
        written,
        report=fixtures["report"],
        role=fixtures["role"],
        plan=fixtures["plan"],
        evidence=fixtures["by_id"],
        vocabulary=frozenset(),
    )


class TestCitations:
    def test_a_grounded_bullet_passes(self, content_fixtures: dict[str, Any]) -> None:
        """The fake composer quotes its cited block, so the real offline
        content must verify clean. A failure here means the verifier is
        wrong, not the fake."""
        violations = verify_content(
            content_fixtures["bullets"],
            report=content_fixtures["report"],
            role=content_fixtures["role"],
            plan=content_fixtures["plan"],
            evidence=content_fixtures["by_id"],
            vocabulary=frozenset(),
        )
        assert [v for v in violations if v.kind is ViolationKind.CITATION] == []

    def test_an_invented_evidence_id_is_a_citation_violation(
        self, content_fixtures: dict[str, Any]
    ) -> None:
        """The failure the whole design exists to prevent, in its CV form: a
        line that reads convincingly and cites nothing real."""
        position = content_fixtures["plan"].positions[0]
        entry = position.entries[0]
        written = bullets(
            position.position_id,
            (entry.requirement_id, ["ev_test__invented"], "Did a convincing thing."),
        )

        violations = run(content_fixtures, written)

        assert any(v.kind is ViolationKind.CITATION for v in violations)
        assert any("ev_test__invented" in v.detail for v in violations)

    def test_a_bullet_citing_nothing_is_a_citation_violation(
        self, content_fixtures: dict[str, Any]
    ) -> None:
        """Catches a check that only validates the ids it is given, and so
        passes an empty list."""
        position = content_fixtures["plan"].positions[0]
        written = bullets(
            position.position_id, (position.entries[0].requirement_id, [], "Did a thing.")
        )

        violations = run(content_fixtures, written)

        assert any(v.kind is ViolationKind.CITATION for v in violations)

    def test_a_violation_names_the_position_it_came_from(
        self, content_fixtures: dict[str, Any]
    ) -> None:
        """The repair cycle re-composes only the failing positions. Without
        this field it would have to re-compose all of them, which is the cost
        the per-position granularity exists to avoid."""
        position = content_fixtures["plan"].positions[0]
        written = bullets(
            position.position_id,
            (position.entries[0].requirement_id, ["ev_test__invented"], "x"),
        )

        violations = run(content_fixtures, written)

        assert {v.position_id for v in violations} == {position.position_id}


class TestCoverage:
    def test_a_met_must_have_with_no_bullet_is_a_coverage_violation(
        self, content_fixtures: dict[str, Any]
    ) -> None:
        """"Every must-have scored STRONG or PARTIAL has at least one bullet
        citing the same evidence." A CV that omits the evidence behind the
        verdict is a CV the verdict does not justify. Catches a verifier that
        only checks what *is* written and never what is missing."""
        position = content_fixtures["plan"].positions[0]
        kept = position.entries[0]
        written = bullets(
            position.position_id,
            (kept.requirement_id, list(kept.evidence_ids), "Did the thing."),
        )

        violations = run(content_fixtures, written)

        assert any(v.kind is ViolationKind.COVERAGE for v in violations)

    def test_an_unmet_must_have_needs_no_bullet(self, content_fixtures: dict[str, Any]) -> None:
        """A requirement scored NONE has nothing honest to write, so its
        absence is correct. Catches a coverage check that counts every
        must-have rather than the met ones -- which would make every
        BORDERLINE-adjacent CV unverifiable."""
        report = content_fixtures["report"]
        unmet = [
            m.requirement_id for m in report.matches if m.status is MatchStatus.NONE
        ]
        assert unmet, "the fixture must contain at least one unmet requirement"

        violations = run(content_fixtures, content_fixtures["bullets"])

        assert not any(
            any(rid in v.detail for rid in unmet)
            for v in violations
            if v.kind is ViolationKind.COVERAGE
        )

    def test_a_nice_to_have_needs_no_bullet(self, content_fixtures: dict[str, Any]) -> None:
        """Only must-haves justify the verdict. Catches a check that treats
        both kinds alike, which would fail every trimmed CV."""
        report = content_fixtures["report"]
        nice = {
            r.id for r in content_fixtures["role"].requirements
            if r.kind is RequirementKind.NICE_TO_HAVE
        }
        assert nice, "the fixture must contain at least one nice-to-have"

        violations = run(content_fixtures, {})

        assert not any(
            any(rid in v.detail for rid in nice)
            for v in violations
            if v.kind is ViolationKind.COVERAGE
        )
```

> **Fixture note.** `content_fixtures` in `conftest.py` (Task 17) does not yet expose `report`. Add it: the fixture already receives `plan_fixtures`, which receives `fit_fixtures_strong`. Thread `"report"` through both so `content_fixtures["report"]` works. Do this as the first edit of this task — the tests above are written as if it is already done.

- [ ] **Step 2: Run it to verify it fails**

```bash
cd core && uv run pytest tests/test_verify_content.py -v
```

Expected: collection error — `No module named 'lazyapply_core.compose.verify.content'`.

- [ ] **Step 3: Extend the violation kinds**

In `core/src/lazyapply_core/domain/violation.py`:

```python
class ViolationKind(StrEnum):
    """What a verifier found wrong.

    Split by *what acts on it*, which is why one enum covers both stages:

    - ``PAGE_COUNT`` feeds the trim loop.
    - ``LINE_BUDGET`` and ``LINK_MISMATCH`` are reported; neither is fixable
      by dropping a bullet (see ``render.loop._TRIMMABLE``).
    - ``CITATION``, ``NUMBER``, ``TERM``, ``DURATION`` and ``HARD_FACT`` feed
      the repair cycle: the position that produced them is re-composed once.
    - ``COVERAGE`` is the one content kind repair cannot fix. A missing
      bullet is not a wrongly-written one, and asking the composer again for
      a line it already declined to write would spend a call on the same
      answer.
    """

    # --- layout, after render ----------------------------------------------
    PAGE_COUNT = "page_count"
    LINE_BUDGET = "line_budget"
    LINK_MISMATCH = "link_mismatch"

    # --- content, before render --------------------------------------------
    CITATION = "citation"
    NUMBER = "number"
    TERM = "term"
    DURATION = "duration"
    HARD_FACT = "hard_fact"
    COVERAGE = "coverage"
```

and add to `Violation`:

```python
    position_id: str = ""
    """Which position produced this, where one did.

    The repair cycle re-composes only the failing positions, which is the
    saving the per-position granularity exists for. Empty for a violation
    that belongs to the page rather than to a position -- a page count, a
    link mismatch, a missing must-have.
    """
```

- [ ] **Step 4: Write the orchestrator**

Create `core/src/lazyapply_core/compose/verify/content.py`:

```python
"""Content checks, run before anything is rendered.

Phase 1 verified that the matching model cited blocks that exist. This
verifies that the prose says only what those blocks say -- which is a
different and harder guarantee, and the one the design calls the highest
value in the document:

    Evidence reads "cut manual triage 60%", the CV reads "65%". A reader
    cannot detect it, and it is the failure that makes the whole system
    untrustworthy. It is also a regex and a set membership test.

Checks live in three modules by what they read, not by severity: citations
and coverage here (they read ids), prose checks in ``prose.py`` (they read
text), hard facts in ``facts.py`` (they read the plan). This module is the
only caller of the other two, so there is one place that answers "what is
checked".

Everything is returned rather than raised. The graph repairs what it can and
the pipeline fails on what is left -- see ``domain.violation`` for why that
distinction has to survive.
"""

from __future__ import annotations

from collections.abc import Mapping

from lazyapply_core.compose.schema import ComposedBullet, PositionBullets
from lazyapply_core.domain import (
    Evidence,
    FitReport,
    MatchStatus,
    RequirementKind,
    Role,
    SelectionPlan,
    Violation,
    ViolationKind,
)

_MET = (MatchStatus.STRONG, MatchStatus.PARTIAL)


def verify_content(
    bullets: Mapping[str, PositionBullets],
    *,
    report: FitReport,
    role: Role,
    plan: SelectionPlan,
    evidence: Mapping[str, Evidence],
    vocabulary: frozenset[str],
) -> tuple[Violation, ...]:
    """Every content check, in one pass.

    Args:
        bullets: what was written, keyed by ``position_id``.
        report: the verdict these bullets are supposed to justify.
        role: the posting, for requirement kinds.
        plan: what was asked for, and the source of every hard fact.
        evidence: every block in the pack, by id.
        vocabulary: the closed set of technologies anyone has claimed. Task
            23 computes it; an empty set disables the term check, which is
            what the citation and coverage tests pass.
    """
    return (
        *_citations(bullets, evidence=evidence),
        *_coverage(bullets, report=report, role=role),
    )


def _citations(
    bullets: Mapping[str, PositionBullets], *, evidence: Mapping[str, Evidence]
) -> tuple[Violation, ...]:
    """Every id a bullet cites must be a block that exists, and there must be
    at least one.

    The empty case is checked as well as the unknown case because a bullet
    with no citation is not a bullet with a weak citation -- it is prose with
    nothing behind it, and every later check reads the cited blocks to do its
    work. An uncited line silently passes the number and term checks.
    """
    violations: list[Violation] = []
    for position_id, written in bullets.items():
        for bullet in written.bullets:
            if not bullet.evidence_ids:
                violations.append(
                    _violation(
                        ViolationKind.CITATION,
                        position_id,
                        f"{bullet.requirement_id}: a line with no evidence cited",
                    )
                )
                continue
            for evidence_id in bullet.evidence_ids:
                if evidence_id not in evidence:
                    violations.append(
                        _violation(
                            ViolationKind.CITATION,
                            position_id,
                            f"{bullet.requirement_id}: cites {evidence_id!r}, "
                            f"which is not in the pack",
                        )
                    )
    return tuple(violations)


def _coverage(
    bullets: Mapping[str, PositionBullets], *, report: FitReport, role: Role
) -> tuple[Violation, ...]:
    """Every met must-have needs a line citing the evidence it was met by.

    Met, not merely present: a requirement scored NONE has nothing honest to
    write, so its absence from the page is correct rather than a gap. And
    must-have, not every requirement: the nice-to-haves do not justify the
    verdict, and failing on a trimmed one would make every tight CV
    unverifiable.
    """
    kinds = {requirement.id: requirement.kind for requirement in role.requirements}
    written = _written_pairs(bullets)

    violations: list[Violation] = []
    for match in report.matches:
        if match.status not in _MET:
            continue
        if kinds.get(match.requirement_id) is not RequirementKind.MUST_HAVE:
            continue
        if any(
            (match.requirement_id, evidence_id) in written
            for evidence_id in match.evidence_ids
        ):
            continue
        violations.append(
            _violation(
                ViolationKind.COVERAGE,
                "",
                f"{match.requirement_id} was judged {match.status.value} but no line "
                f"on the page cites the evidence behind it",
            )
        )
    return tuple(violations)


def _written_pairs(bullets: Mapping[str, PositionBullets]) -> frozenset[tuple[str, str]]:
    """Every (requirement_id, evidence_id) the page actually carries.

    Pairs rather than two sets: a line that answers the right requirement
    from the wrong block does not cover it, and a line that cites the right
    block for a different requirement does not either.
    """
    return frozenset(
        (bullet.requirement_id, evidence_id)
        for written in bullets.values()
        for bullet in written.bullets
        for evidence_id in bullet.evidence_ids
    )


def _violation(kind: ViolationKind, position_id: str, detail: str) -> Violation:
    return Violation(kind=kind, detail=detail, position_id=position_id)


def all_bullets(bullets: Mapping[str, PositionBullets]) -> tuple[ComposedBullet, ...]:
    """Every written line, flat. Shared with ``prose.py``."""
    return tuple(bullet for written in bullets.values() for bullet in written.bullets)
```

- [ ] **Step 5: Run the tests**

```bash
cd core && uv run pytest tests/test_verify_content.py -v
```

Expected: PASS, 7 tests.

- [ ] **Step 6: Run the whole suite**

```bash
cd core && uv run pytest -q
```

Expected: green. `Violation.position_id` has a default, so every existing construction site in `verify/layout.py` and its tests keeps working.

- [ ] **Step 7: Lint, type-check, commit**

```bash
cd core && uv run ruff check . && uv run ruff format --check . && uv run mypy
git add core/src/lazyapply_core/domain/violation.py core/src/lazyapply_core/compose/verify/content.py core/tests/test_verify_content.py core/tests/conftest.py
git commit -m "feat(verify): citations and must-have coverage in the CV

Coverage is checked as pairs, not as two sets: a line answering the right
requirement from the wrong block does not cover it."
```

### Task 23: Numbers, terms and durations

The three prose checks. The number check is the one the design calls the highest-value check in the document, and it is also the cheapest: a regex and a set membership test.

**Files:**
- Create: `core/src/lazyapply_core/compose/vocab.py`
- Create: `core/src/lazyapply_core/compose/verify/prose.py`
- Modify: `core/src/lazyapply_core/compose/verify/content.py` (call them)
- Test: `core/tests/test_compose_vocab.py`, `core/tests/test_verify_prose.py`

**Interfaces:**
- Produces:
  - `build_vocabulary(*, evidence: Iterable[Evidence], profile: Profile, role: Role) -> frozenset[str]` — lowercased tokens.
  - `verify_prose(bullets, *, evidence, vocabulary) -> tuple[Violation, ...]` — `NUMBER`, `TERM`, `DURATION`.
  - Called from `verify_content`; the `vocabulary` argument it already takes is now used.

- [ ] **Step 1: Write the failing vocabulary test**

Create `core/tests/test_compose_vocab.py`:

```python
"""The closed set of technologies anyone has claimed.

Closed is the point: a term outside it means the model introduced a
technology nobody has claimed, which is the failure worth catching. Computed
once at plan time, so the check downstream is set membership with no
judgment in it.
"""

from lazyapply_core.compose.vocab import build_vocabulary
from tests.test_compose_brief import PROFILE, ROLE, evidence


def vocab_for(*blocks: object) -> frozenset[str]:
    return build_vocabulary(evidence=blocks, profile=PROFILE, role=ROLE)


class TestSources:
    def test_evidence_tags_are_included(self) -> None:
        block = evidence("dashboard", "body").model_copy(update={"tags": ("kafka", "redis")})
        assert {"kafka", "redis"} <= vocab_for(block)

    def test_the_profiles_stack_is_included(self) -> None:
        """A technology the candidate claims but no single block names --
        which is most of a stack list. Catches a vocabulary built from
        evidence alone, which would flag half the real terms as invented."""
        assert {"react", "typescript", "python"} <= vocab_for()

    def test_the_requirement_text_is_included(self) -> None:
        """The posting's own words. A bullet written toward "event-driven
        architectures" must be allowed to say so even if no block tagged it.
        Catches a vocabulary that omits the role."""
        assert "event-driven" in vocab_for() or "event" in vocab_for()

    def test_the_cited_blocks_prose_is_included(self) -> None:
        """A term the evidence names in prose but not in its tags -- "Kafka"
        inside a sentence. Catches a tags-only vocabulary, which would flag a
        correctly grounded bullet."""
        block = evidence("pipeline", "Built an event-driven order pipeline on Kafka.")
        assert "kafka" in vocab_for(block)


class TestNormalisation:
    def test_terms_are_lowercased(self) -> None:
        """The check compares bullet tokens against this set, and a CV writes
        "React" where a tag says "react". Catches a case-sensitive set, which
        would flag every correctly capitalised technology."""
        assert "react" in vocab_for()
        assert "React" not in vocab_for()

    def test_punctuation_is_stripped_but_dots_inside_a_name_survive(self) -> None:
        """"Node.js" and "C++" are technology names; a trailing comma is not
        part of one. Catches a tokeniser that splits on every non-letter,
        which turns "Node.js" into "node" and "js" and so stops matching the
        stack entry it came from."""
        block = evidence("api", "Built services in Node.js, plus a C++ codec.")
        vocabulary = vocab_for(block)
        assert "node.js" in vocabulary
        assert "c++" in vocabulary
```

- [ ] **Step 2: Write the failing prose test**

Create `core/tests/test_verify_prose.py`:

```python
"""Numbers, terms and durations.

The number check is the highest-value check in the design: evidence reads
"cut manual triage 60%", the CV reads "65%", and no reader can tell. It is
also the cheapest -- a regex and a set membership test.
"""

from lazyapply_core.compose.schema import ComposedBullet, PositionBullets
from lazyapply_core.compose.verify.prose import verify_prose
from lazyapply_core.domain import ViolationKind
from tests.test_compose_brief import evidence

BLOCK = evidence("triage", "Cut manual triage 60% across 4 teams, on Kafka.")
BY_ID = {BLOCK.evidence_id: BLOCK}
VOCAB = frozenset({"kafka", "react", "python"})


def check(text: str, *, ids: list[str] | None = None) -> tuple[ViolationKind, ...]:
    written = {
        "northwind": PositionBullets(
            bullets=[
                ComposedBullet(
                    requirement_id="r1",
                    evidence_ids=[BLOCK.evidence_id] if ids is None else ids,
                    text=text,
                )
            ]
        )
    }
    return tuple(v.kind for v in verify_prose(written, evidence=BY_ID, vocabulary=VOCAB))


class TestNumbers:
    def test_a_number_the_evidence_states_passes(self) -> None:
        assert ViolationKind.NUMBER not in check("Cut manual triage 60%.")

    def test_an_adjusted_number_is_a_violation(self) -> None:
        """The failure the design singles out. Catches a verifier that checks
        only that *some* number matches."""
        assert ViolationKind.NUMBER in check("Cut manual triage 65%.")

    def test_a_number_from_a_block_this_line_does_not_cite_is_a_violation(self) -> None:
        """Numbers are checked against the *cited* blocks, not against every
        block in the pack. Catches a global number set, which would let a
        bullet borrow another employer's metric."""
        other = evidence("other", "Shipped 97 releases.")
        BY_ID[other.evidence_id] = other
        try:
            assert ViolationKind.NUMBER in check("Shipped 97 releases.")
        finally:
            del BY_ID[other.evidence_id]

    def test_a_decimal_is_compared_as_written(self) -> None:
        """Catches an int-only regex, which skips "1.5x" entirely."""
        assert ViolationKind.NUMBER in check("Improved throughput 1.5x.")

    def test_an_ordinal_year_in_the_period_is_not_a_claim(self) -> None:
        """A four-digit year is a date, and dates come from the profile, not
        from a bullet. Catches a check that flags "2022" as an unsupported
        metric, which would fail a legitimate bullet that mentions when
        something shipped -- while the number that matters, the percentage,
        is still checked."""
        assert ViolationKind.NUMBER not in check("Cut manual triage 60% after the 2022 rebuild.")


class TestTerms:
    def test_a_term_in_the_vocabulary_passes(self) -> None:
        assert ViolationKind.TERM not in check("Cut manual triage 60% on Kafka.")

    def test_a_technology_nobody_claimed_is_a_violation(self) -> None:
        """"A term outside the union means the model introduced a technology
        nobody has claimed." Catches a missing term check entirely."""
        assert ViolationKind.TERM in check("Cut manual triage 60% on RabbitMQ.")

    def test_a_term_the_cited_evidence_names_passes_even_if_untagged(self) -> None:
        """The vocabulary is built with the evidence prose in it, so this is
        belt and braces -- but a verifier that consults only the passed-in
        vocabulary would fail a grounded bullet whenever the vocabulary was
        built from a different evidence set than the one cited."""
        assert ViolationKind.TERM not in check("Cut manual triage 60% across 4 teams on Kafka.")

    def test_an_ordinary_capitalised_word_is_not_a_technology(self) -> None:
        """Sentence-initial words and plain English. Catches a check that
        flags every capital letter, which would make the term check fire on
        almost every correct bullet and so get switched off."""
        assert ViolationKind.TERM not in check("Cut manual triage 60% across 4 teams.")


class TestDurations:
    def test_a_duration_claim_is_a_violation(self) -> None:
        """Forbidden rather than verified: deriving a span from employment
        dates and deciding which jobs count is work no verifier should do."""
        assert ViolationKind.DURATION in check("Spent 3 years cutting manual triage 60%.")

    def test_a_plus_duration_is_a_violation(self) -> None:
        """"5+ years" is the exact phrasing postings use and models echo.
        Catches a regex without the +."""
        assert ViolationKind.DURATION in check("5+ years cutting manual triage 60%.")

    def test_a_spelled_out_duration_is_a_violation(self) -> None:
        """"over two years" dodges a digit-only regex."""
        assert ViolationKind.DURATION in check("Over two years, cut manual triage 60%.")

    def test_a_month_in_a_date_is_not_a_duration(self) -> None:
        """Catches a regex so broad it flags any mention of time."""
        assert ViolationKind.DURATION not in check("Cut manual triage 60% in 2022.")
```

- [ ] **Step 3: Run both to verify they fail**

```bash
cd core && uv run pytest tests/test_compose_vocab.py tests/test_verify_prose.py -v
```

Expected: two collection errors — neither module exists.

- [ ] **Step 4: Write the vocabulary**

Create `core/src/lazyapply_core/compose/vocab.py`:

```python
"""The closed set of technologies anyone has claimed.

The union of three sources, as the design specifies: every ``tags:`` entry
across all evidence, ``profile.stack``, and the tokens of the role's own
requirement text. The evidence *prose* is folded in too -- a block that names
Kafka in a sentence without tagging it has still claimed Kafka, and flagging
that would fail a correctly grounded bullet.

Closed is what makes the downstream check free of judgment: a term outside
this union means the model introduced a technology nobody has claimed, which
is exactly the failure worth catching. Nothing here decides whether a word
*is* a technology -- that question lives in ``verify.prose``, where it is a
shape test rather than a lookup.
"""

from __future__ import annotations

import re
from collections.abc import Iterable

from lazyapply_core.domain import Evidence, Profile, Role

_SPLIT = re.compile(r"[^a-z0-9+.#-]+")
"""Splits on everything that cannot be part of a technology name.

``+``, ``.``, ``#`` and ``-`` survive, because "C++", "Node.js", "C#" and
"event-driven" are single names. Splitting on them would turn "Node.js" into
"node" and "js" and so stop it matching the stack entry it came from.
"""

_TRIM = ".,;:-"


def build_vocabulary(
    *,
    evidence: Iterable[Evidence],
    profile: Profile,
    role: Role,
) -> frozenset[str]:
    """Every term a bullet is allowed to name, lowercased."""
    blocks = tuple(evidence)
    sources = [
        *(tag for block in blocks for tag in block.tags),
        *(block.composed_text for block in blocks),
        *profile.stack,
        *(requirement.text for requirement in role.requirements),
    ]
    return frozenset(token for source in sources for token in tokenize(source))


def tokenize(text: str) -> frozenset[str]:
    """Lowercased tokens, with trailing punctuation trimmed.

    Shared with ``verify.prose`` so the two sides of the membership test are
    tokenised identically. Two tokenisers would mean a bullet saying "React,"
    failing against a vocabulary holding "react" -- a false violation that
    reads exactly like a real one.
    """
    tokens = (token.strip(_TRIM) for token in _SPLIT.split(text.lower()))
    return frozenset(token for token in tokens if token)
```

- [ ] **Step 5: Write the prose checks**

Create `core/src/lazyapply_core/compose/verify/prose.py`:

```python
"""The three checks that read the prose itself.

| Check | Rule |
|---|---|
| numbers | every numeral in a line appears in a block that line cites |
| terms | every technology-shaped token is in the vocabulary or the cited text |
| durations | no line may contain a duration claim at all |

Numbers are checked against the *cited* blocks rather than against every
block in the pack, so a bullet cannot borrow another employer's metric.

Durations are forbidden rather than verified. Checking "6 years with React"
would mean deriving a span from employment dates and deciding which jobs
count as React work -- judgment, in a module that has none. Code computes a
duration where one is needed and injects it. *Do not verify what you can make
impossible.*
"""

from __future__ import annotations

import re
from collections.abc import Mapping

from lazyapply_core.compose.schema import ComposedBullet, PositionBullets
from lazyapply_core.compose.vocab import tokenize
from lazyapply_core.domain import Evidence, Violation, ViolationKind

_NUMBER = re.compile(r"\d+(?:[.,]\d+)*")
"""Any numeral, decimals and thousands separators included. "1.5x" and
"1,200" are single figures; an int-only pattern skips the first entirely and
reads the second as two."""

_YEAR = re.compile(r"^(?:19|20)\d{2}$")
"""A four-digit year is a date, and dates are the profile's business. Checking
it against evidence numerals would fail a legitimate bullet that says when
something shipped, while the figure that matters is still checked."""

_DURATION = re.compile(
    r"\b(?:\d+\+?|one|two|three|four|five|six|seven|eight|nine|ten|several|many)"
    r"[\s-]*(?:years?|yrs?|months?|decades?)\b",
    re.IGNORECASE,
)
"""Duration phrasing, including the spelled-out forms a digit-only pattern
misses: "over two years" is the same claim as "2+ years"."""

_TECH_SHAPED = re.compile(r"[A-Z0-9].*[A-Za-z]|.*[0-9+#.].*")
"""Which tokens are even candidates for the term check.

The term check needs to know which words in a bullet are technology claims,
and no closed set can answer that. This is the shape filter instead: a token
qualifies if it starts with a capital or a digit, or contains a digit, ``+``,
``#`` or ``.`` -- "GraphQL", "S3", "Node.js", "C++". Plain lowercase English
never qualifies, and a sentence-initial capital is excluded separately, so
the check does not fire on every correct bullet and get switched off.
"""


def verify_prose(
    bullets: Mapping[str, PositionBullets],
    *,
    evidence: Mapping[str, Evidence],
    vocabulary: frozenset[str],
) -> tuple[Violation, ...]:
    """Check every written line's numbers, terms and durations."""
    violations: list[Violation] = []
    for position_id, written in bullets.items():
        for bullet in written.bullets:
            cited = tuple(
                evidence[eid] for eid in bullet.evidence_ids if eid in evidence
            )
            violations.extend(_numbers(bullet, position_id, cited))
            violations.extend(_terms(bullet, position_id, cited, vocabulary))
            violations.extend(_durations(bullet, position_id))
    return tuple(violations)


def _numbers(
    bullet: ComposedBullet, position_id: str, cited: tuple[Evidence, ...]
) -> list[Violation]:
    supported = {
        figure for block in cited for figure in _NUMBER.findall(block.composed_text)
    }
    return [
        _violation(
            ViolationKind.NUMBER,
            position_id,
            f"{bullet.requirement_id}: the line says {figure!r}, which the "
            f"evidence it cites does not",
        )
        for figure in _NUMBER.findall(bullet.text)
        if not _YEAR.match(figure) and figure not in supported
    ]


def _terms(
    bullet: ComposedBullet,
    position_id: str,
    cited: tuple[Evidence, ...],
    vocabulary: frozenset[str],
) -> list[Violation]:
    if not vocabulary:
        # An empty vocabulary disables the check rather than failing every
        # token: the citation and coverage tests pass one, and a caller that
        # forgot to build it should not get a hundred violations it cannot
        # read.
        return []

    allowed = vocabulary | {
        token for block in cited for token in tokenize(block.composed_text)
    }
    return [
        _violation(
            ViolationKind.TERM,
            position_id,
            f"{bullet.requirement_id}: the line names {token!r}, which appears "
            f"in no evidence, no tag, the stack or the posting",
        )
        for token in _candidates(bullet.text)
        if token not in allowed
    ]


def _candidates(text: str) -> frozenset[str]:
    """Tokens in ``text`` that are shaped like a technology name.

    The first word of each sentence is excluded: "Built" and "Cut" are
    capitalised by grammar rather than by being names, and flagging them
    would make the check fire on nearly every bullet.
    """
    candidates: set[str] = set()
    for sentence in re.split(r"(?<=[.!?])\s+", text.strip()):
        words = sentence.split()
        for word in words[1:]:
            token = word.strip(".,;:()\"'")
            if token and _TECH_SHAPED.fullmatch(token):
                candidates.update(tokenize(token))
    return frozenset(candidates)


def _durations(bullet: ComposedBullet, position_id: str) -> list[Violation]:
    match = _DURATION.search(bullet.text)
    if match is None:
        return []
    return [
        _violation(
            ViolationKind.DURATION,
            position_id,
            f"{bullet.requirement_id}: the line claims a duration "
            f"({match.group(0)!r}); durations are computed from verified dates, "
            f"never written",
        )
    ]


def _violation(kind: ViolationKind, position_id: str, detail: str) -> Violation:
    return Violation(kind=kind, detail=detail, position_id=position_id)
```

- [ ] **Step 6: Call them from the orchestrator**

In `core/src/lazyapply_core/compose/verify/content.py`, add the import and extend `verify_content`'s return:

```python
from lazyapply_core.compose.verify.prose import verify_prose
```

```python
    return (
        *_citations(bullets, evidence=evidence),
        *verify_prose(bullets, evidence=evidence, vocabulary=vocabulary),
        *_coverage(bullets, report=report, role=role),
    )
```

Citations run first on purpose: an uncited line has no blocks for the number or term checks to read, so its violations would be meaningless noise beside the real one.

- [ ] **Step 7: Run the tests, then the whole suite**

```bash
cd core && uv run pytest tests/test_compose_vocab.py tests/test_verify_prose.py tests/test_verify_content.py -v && uv run pytest -q
```

Expected: all green. If the term check fires on the fake composer's output in `test_verify_content.py`, that is the shape filter being too broad — tighten `_TECH_SHAPED` or widen `_candidates`' exclusions, and add the case that caught it as a test.

- [ ] **Step 8: Lint, type-check, commit**

```bash
cd core && uv run ruff check . && uv run ruff format --check . && uv run mypy
git add core/src/lazyapply_core/compose/vocab.py core/src/lazyapply_core/compose/verify/ core/tests/test_compose_vocab.py core/tests/test_verify_prose.py
git commit -m "feat(verify): numbers, terms and durations in the CV's prose

Numbers are checked against the blocks each line cites, so a bullet cannot
borrow another employer's metric. Durations are forbidden rather than
verified -- do not verify what you can make impossible."
```

### Task 24: Hard facts, byte for byte

Amendment C. `CvContent` structurally cannot carry a generated name, email or degree — there is no field. Employer, period and title are different: they *are* fields, filled by convention. This is the check that makes the convention enforced.

**Files:**
- Create: `core/src/lazyapply_core/compose/verify/facts.py`
- Modify: `core/src/lazyapply_core/compose/verify/content.py`
- Modify: `docs/phase-2-design.md` (name the check in the verification table)
- Test: `core/tests/test_verify_facts.py`

**Interfaces:**
- Produces: `verify_facts(content: CvContent, *, plan: SelectionPlan, profile: Profile) -> tuple[Violation, ...]`.
- Called from `verify_content`, which gains a `content: CvContent | None = None` argument — the content exists only after the bridge has run, and the citation/prose checks run on the bullets before that. See Step 5.

- [ ] **Step 1: Write the failing test**

Create `core/tests/test_verify_facts.py`:

```python
"""The employer, the dates and the job title, byte for byte.

CvContent has no field for a name, an email or a degree, so the template
cannot render a generated one -- that guarantee is structural. These three
*are* fields, copied from profile.json by convention. This is the check that
makes the convention enforced, and it is the mitigation the design names for
the one hard-fact gap that is not structural.
"""

from typing import Any

from lazyapply_core.compose.verify.facts import verify_facts
from lazyapply_core.domain import ViolationKind


def run(fixtures: dict[str, Any], content: Any) -> tuple[Any, ...]:
    return verify_facts(content, plan=fixtures["plan"], profile=fixtures["profile"])


class TestAgainstThePlan:
    def test_the_real_content_verifies_clean(self, content_fixtures: dict[str, Any]) -> None:
        """compose.content copies these off the plan, so the shipped bridge
        must pass. A failure here means the bridge changed, which is exactly
        what this check exists to notice."""
        assert run(content_fixtures, content_fixtures["content"]) == ()

    def test_a_changed_employer_is_a_hard_fact_violation(
        self, content_fixtures: dict[str, Any]
    ) -> None:
        """Catches the whole class: anything that lets a model's spelling of
        an employer reach the page."""
        content = content_fixtures["content"]
        tampered = content.model_copy(
            update={
                "experience": (
                    content.experience[0].model_copy(update={"label": "Northwind Trading Ltd"}),
                    *content.experience[1:],
                )
            }
        )

        violations = run(content_fixtures, tampered)

        assert [v.kind for v in violations] == [ViolationKind.HARD_FACT]
        assert "Northwind Trading Ltd" in violations[0].detail

    def test_a_changed_period_is_a_hard_fact_violation(
        self, content_fixtures: dict[str, Any]
    ) -> None:
        """Dates are the thing an LLM invents most confidently. Catches a
        check that compares the label alone."""
        content = content_fixtures["content"]
        tampered = content.model_copy(
            update={
                "experience": (
                    content.experience[0].model_copy(update={"period": "2020–present"}),
                    *content.experience[1:],
                )
            }
        )

        assert any(v.kind is ViolationKind.HARD_FACT for v in run(content_fixtures, tampered))

    def test_a_changed_title_is_a_hard_fact_violation(
        self, content_fixtures: dict[str, Any]
    ) -> None:
        """"Senior Engineer" promoted to "Staff Engineer" is the single most
        damaging line on a CV. Catches a check that skips detail because a
        project's is empty."""
        content = content_fixtures["content"]
        tampered = content.model_copy(
            update={
                "experience": (
                    content.experience[0].model_copy(update={"detail": "Staff Engineer"}),
                    *content.experience[1:],
                )
            }
        )

        assert any(v.kind is ViolationKind.HARD_FACT for v in run(content_fixtures, tampered))

    def test_an_entry_with_no_matching_position_is_a_hard_fact_violation(
        self, content_fixtures: dict[str, Any]
    ) -> None:
        """An employer the plan never selected. Catches a check that iterates
        the plan and ignores extra content entries -- which is the direction
        an invented job would arrive from."""
        content = content_fixtures["content"]
        invented = content.experience[0].model_copy(
            update={"label": "Acme Corp", "period": "2015–2016", "detail": "Engineer"}
        )
        tampered = content.model_copy(update={"experience": (*content.experience, invented)})

        assert any(v.kind is ViolationKind.HARD_FACT for v in run(content_fixtures, tampered))


class TestAgainstTheProfile:
    def test_the_plans_own_employment_facts_are_checked_against_the_profile(
        self, content_fixtures: dict[str, Any]
    ) -> None:
        """The chain is content -> plan -> profile. Checking only the first
        link would pass a plan whose own heading drifted -- which is how the
        front-matter bug in Task 13 reached a rendered page. Catches a
        verifier that trusts the plan."""
        plan = content_fixtures["plan"]
        drifted = plan.model_copy(
            update={
                "positions": (
                    plan.positions[0].model_copy(update={"label": "northwind trading"}),
                    *plan.positions[1:],
                )
            }
        )

        violations = verify_facts(
            content_fixtures["content"],
            plan=drifted,
            profile=content_fixtures["profile"],
        )

        assert any(v.kind is ViolationKind.HARD_FACT for v in violations)

    def test_a_project_is_not_checked_against_the_profile(
        self, content_fixtures: dict[str, Any]
    ) -> None:
        """A project has no Profile.position by design -- its name and dates
        exist only in evidence front matter. Catches a check that looks every
        heading up in the profile and so fails every CV that cites a
        project."""
        content = content_fixtures["content"]
        assert content.projects, "the fixture must contain a project"

        assert not any(
            entry.label in violation.detail
            for entry in content.projects
            for violation in run(content_fixtures, content)
        )
```

- [ ] **Step 2: Run it to verify it fails**

```bash
cd core && uv run pytest tests/test_verify_facts.py -v
```

Expected: collection error — `No module named 'lazyapply_core.compose.verify.facts'`.

- [ ] **Step 3: Write the check**

Create `core/src/lazyapply_core/compose/verify/facts.py`:

```python
"""Employer, dates and job title -- byte for byte, both links of the chain.

Identity and education are safe by construction: ``CvContent`` has no field
for a name, an email or a degree, so the template cannot render a generated
one. Employer, period and title are the exception. They *are* ``CvEntry``
fields, filled from ``profile.json`` by ``compose.plan`` and copied forward by
``compose.content`` -- convention rather than structure. This module is what
the design names as the mitigation for that gap.

Two links, both checked:

    CvContent entry  ==  SelectionPlan position  ==  profile.json

Checking only the first would pass a plan whose own heading had drifted,
which is not hypothetical: ``compose.plan`` used to read these four fields off
an arbitrary evidence block's front matter, so a CV could print the front
matter's spelling of an employer and a check against the plan alone would
have agreed with it.

Projects are checked against the plan only. A project has no
``Profile.position`` by design -- its name, dates and links exist in evidence
front matter and nowhere else -- so looking one up would fail every CV that
cites a project.
"""

from __future__ import annotations

from lazyapply_core.domain import (
    CvContent,
    CvEntry,
    EvidenceKind,
    PositionPlan,
    Profile,
    SelectionPlan,
    Violation,
    ViolationKind,
)
from lazyapply_core.ingest.slug import slugify


def verify_facts(
    content: CvContent,
    *,
    plan: SelectionPlan,
    profile: Profile,
) -> tuple[Violation, ...]:
    """Check every heading on the page against the plan, and the plan against
    the profile."""
    by_label = {position.label: position for position in plan.positions}

    violations: list[Violation] = []
    for entry in (*content.experience, *content.projects):
        position = by_label.get(entry.label)
        if position is None:
            violations.append(
                _violation(
                    "",
                    f"the page carries a heading for {entry.label!r}, which the "
                    f"selection plan never chose",
                )
            )
            continue
        violations.extend(_against_plan(entry, position))

    violations.extend(_plan_against_profile(plan, profile))
    return tuple(violations)


def _against_plan(entry: CvEntry, position: PositionPlan) -> list[Violation]:
    """The three fields a model could have rewritten on the way through."""
    return [
        _violation(
            position.position_id,
            f"{position.position_id}: the page says {field} {written!r}, the plan "
            f"says {expected!r}",
        )
        for field, written, expected in (
            ("period", entry.period, position.period),
            ("title", entry.detail, position.detail),
        )
        if written != expected
    ]


def _plan_against_profile(plan: SelectionPlan, profile: Profile) -> list[Violation]:
    """The second link: every employment heading exists in profile.json.

    Joined on the slug, not on ``company ==``, because the slug is already the
    key the plan groups by -- an exact string join is a second, stricter
    notion of identity living beside the first, and it fails open. Same
    reasoning, same function, as ``compose.plan._position_for``.
    """
    by_slug = {slugify(position.company): position for position in profile.positions}

    violations: list[Violation] = []
    for position in plan.positions:
        if position.kind is EvidenceKind.PROJECT:
            continue
        verified = by_slug.get(position.position_id)
        if verified is None:
            violations.append(
                _violation(
                    position.position_id,
                    f"{position.position_id}: no position in profile.json matches "
                    f"this heading",
                )
            )
            continue
        if position.label != verified.company:
            violations.append(
                _violation(
                    position.position_id,
                    f"{position.position_id}: the plan says employer "
                    f"{position.label!r}, profile.json says {verified.company!r}",
                )
            )
        if position.detail != verified.title:
            violations.append(
                _violation(
                    position.position_id,
                    f"{position.position_id}: the plan says title "
                    f"{position.detail!r}, profile.json says {verified.title!r}",
                )
            )
    return violations


def _violation(position_id: str, detail: str) -> Violation:
    return Violation(kind=ViolationKind.HARD_FACT, detail=detail, position_id=position_id)
```

> Note what `_against_plan` does **not** compare: `label`. The entry was looked up *by* its label, so a mismatch there is already the "heading the plan never chose" violation above — comparing it again would report one tampered employer twice.

- [ ] **Step 4: Run the tests**

```bash
cd core && uv run pytest tests/test_verify_facts.py -v
```

Expected: PASS, 7 tests.

- [ ] **Step 5: Call it from the orchestrator**

`verify_content` runs on the bullets, before the bridge. The facts check needs the assembled `CvContent`, which exists only after it. Rather than reorder the pipeline, give `verify_content` an optional `content`:

```python
def verify_content(
    bullets: Mapping[str, PositionBullets],
    *,
    report: FitReport,
    role: Role,
    plan: SelectionPlan,
    evidence: Mapping[str, Evidence],
    vocabulary: frozenset[str],
    content: CvContent | None = None,
) -> tuple[Violation, ...]:
```

```python
    facts = verify_facts(content, plan=plan, profile=profile) if content is not None else ()
```

This needs `profile` too, so add `profile: Profile` as a required keyword argument and thread it from the graph. Update the existing tests in `test_verify_content.py` to pass `profile=content_fixtures["profile"]`.

> **Why optional rather than a separate call site.** One function answers "what is checked", which is the property the module docstring claims. A second call site in the graph would make that false the first time someone adds a check to only one of them.

- [ ] **Step 6: Amend the design doc**

In `docs/phase-2-design.md`, in the **Content stage — before render** table, replace the `hard facts` row with two rows:

```
| hard facts (page) | employer, title and dates on the page are byte-identical to the selection plan | hard |
| hard facts (plan) | every employment heading in the plan is byte-identical to `profile.json` | hard |
```

and add below the table:

> Both links are checked. Checking only the first would pass a plan whose own
> heading had drifted from the profile — which is not hypothetical: the plan
> builder once read these fields off evidence front matter.

- [ ] **Step 7: Run the whole suite, lint, type-check, commit**

```bash
cd core && uv run pytest -q && uv run ruff check . && uv run ruff format --check . && uv run mypy
git add core/src/lazyapply_core/compose/verify/ core/tests/test_verify_facts.py core/tests/test_verify_content.py docs/phase-2-design.md
git commit -m "feat(verify): employer, dates and title byte-identical, both links

content == plan == profile.json. Checking only the first link would pass a
plan whose own heading had drifted, which is how front-matter spellings once
reached a rendered page."
```

### Task 25: The repair cycle, and the proof

The second cycle, and the reason this is a graph. Content verification routes failing positions back to the composer — **once**. One bounded retry, not retry-until-success: exhausting it is a hard failure with a readable reason, never a silently worse CV.

**Files:**
- Modify: `core/src/lazyapply_core/compose/graph.py`
- Modify: `core/src/lazyapply_core/compose/pipeline.py`
- Test: `core/tests/test_compose_repair.py`, `core/tests/test_cli_cv.py`

**Interfaces:**
- Produces: a `verify` node, a `repair` node, and two conditional edges. `ComposeResult` gains `repairs: int`.
- Graph after this task:
  ```
  select → compose → summarize → assemble → verify ─clean──→ render → coverage → END
                        ↑                      │
                        └──── repair ←─failed──┘  (once)
  ```

> **Why `coverage` runs again after `render`.** The trim loop drops bullets, and a dropped bullet can be the only line covering a met must-have. Rank makes that unlikely — must-have STRONG is rank 0 and dropped last — but "unlikely" is not "cannot", and a CV whose verdict the page no longer justifies is exactly the artefact this design refuses to ship. The re-check is three lines and costs nothing.

- [ ] **Step 1: Write the failing test**

Create `core/tests/test_compose_repair.py`:

```python
"""The repair cycle: one bounded retry, then an honest failure.

Every test here drives the compiled graph through ``compose_cv``, because the
cycle is wiring -- the verifiers and the composer are each tested on their
own, and a test that called them directly would pass against a graph with the
conditional edge missing.
"""

from typing import Any

import pytest

from lazyapply_core.compose.base import CompositionError
from lazyapply_core.compose.fake import FakeComposer
from lazyapply_core.compose.pipeline import compose_cv
from lazyapply_core.compose.schema import ComposedBullet, PositionBullets


class BadThenGood(FakeComposer):
    """Writes an ungrounded line first, a grounded one on the retry.

    The shape the repair cycle exists for: a model that got one position
    wrong and gets it right when told what was wrong.
    """

    def __init__(self, *, bad_rounds: int = 1) -> None:
        super().__init__()
        self._bad_rounds = bad_rounds
        self.seen: list[str] = []

    def write_position(self, position: Any, **kwargs: Any) -> PositionBullets:
        self.seen.append(position.position_id)
        written = super().write_position(position, **kwargs)
        if self.positions > self._bad_rounds:
            return written
        return PositionBullets(
            bullets=[
                ComposedBullet(
                    requirement_id=bullet.requirement_id,
                    evidence_ids=["ev_test__invented"],
                    text=bullet.text,
                )
                for bullet in written.bullets
            ]
        )


class AlwaysBad(FakeComposer):
    """Never grounded. Proves the bound, not the recovery."""

    def write_position(self, position: Any, **kwargs: Any) -> PositionBullets:
        written = super().write_position(position, **kwargs)
        return PositionBullets(
            bullets=[
                ComposedBullet(
                    requirement_id=bullet.requirement_id,
                    evidence_ids=["ev_test__invented"],
                    text=bullet.text,
                )
                for bullet in written.bullets
            ]
        )


def inputs(fixtures: dict[str, Any]) -> dict[str, Any]:
    return {
        "report": fixtures["report"],
        "role": fixtures["role"],
        "profile": fixtures["profile"],
        "evidence": {ev.evidence_id: ev for ev in fixtures["evidence"]},
    }


class TestTheHappyPath:
    def test_clean_content_never_reaches_repair(self, fit_fixtures_strong: dict[str, Any]) -> None:
        """The common case must cost nothing extra. Catches a cycle that
        always runs one repair round, which would double the bill."""
        composer = FakeComposer()
        result = compose_cv(composer=composer, **inputs(fit_fixtures_strong))

        assert result.repairs == 0
        assert composer.positions == len(result.plan.positions)


class TestRepair:
    def test_a_failing_position_is_recomposed_and_the_cv_ships(
        self, fit_fixtures_strong: dict[str, Any]
    ) -> None:
        """The cycle working. Catches a verify node wired straight to render,
        which would ship an ungrounded CV."""
        composer = BadThenGood()
        result = compose_cv(composer=composer, **inputs(fit_fixtures_strong))

        assert result.repairs == 1
        assert result.rendered.page_count == 1

    def test_only_the_failing_positions_are_recomposed(
        self, fit_fixtures_strong: dict[str, Any]
    ) -> None:
        """The saving the per-position granularity exists for, and the reason
        Violation carries a position_id. Catches a repair that clears the
        whole bullets dict, which would pay for every position to fix one."""

        class OneBadPosition(FakeComposer):
            def __init__(self) -> None:
                super().__init__()
                self.bad = ""
                self.seen: list[str] = []

            def write_position(self, position: Any, **kwargs: Any) -> PositionBullets:
                self.seen.append(position.position_id)
                written = super().write_position(position, **kwargs)
                if not self.bad:
                    self.bad = position.position_id
                if position.position_id == self.bad and self.seen.count(self.bad) == 1:
                    return PositionBullets(
                        bullets=[
                            ComposedBullet(
                                requirement_id=b.requirement_id,
                                evidence_ids=["ev_test__invented"],
                                text=b.text,
                            )
                            for b in written.bullets
                        ]
                    )
                return written

        composer = OneBadPosition()
        compose_cv(composer=composer, **inputs(fit_fixtures_strong))

        recomposed = [pid for pid in composer.seen if composer.seen.count(pid) > 1]
        assert set(recomposed) == {composer.bad}

    def test_the_summary_is_rewritten_after_a_repair(
        self, fit_fixtures_strong: dict[str, Any]
    ) -> None:
        """The summary is written from the bullets. Repairing a position and
        keeping the old summary leaves the page introducing content it no
        longer carries. Catches a repair edge that routes back to assemble
        instead of to compose."""
        composer = BadThenGood()
        compose_cv(composer=composer, **inputs(fit_fixtures_strong))

        assert composer.summaries == 2


class TestTheBound:
    def test_a_second_failure_is_a_hard_failure(self, fit_fixtures_strong: dict[str, Any]) -> None:
        """"Exhausting either counter is a hard failure with a readable
        reason, not a silently worse CV." Catches retry-until-success, which
        on a model that cannot ground its claims spends money forever."""
        with pytest.raises(CompositionError, match="could not be grounded"):
            compose_cv(composer=AlwaysBad(), **inputs(fit_fixtures_strong))

    def test_the_failure_names_what_was_wrong(self, fit_fixtures_strong: dict[str, Any]) -> None:
        """The user has to be able to act on it. Catches a bare "composition
        failed"."""
        with pytest.raises(CompositionError, match="ev_test__invented"):
            compose_cv(composer=AlwaysBad(), **inputs(fit_fixtures_strong))

    def test_exactly_two_rounds_are_spent_before_giving_up(
        self, fit_fixtures_strong: dict[str, Any]
    ) -> None:
        """One original round and one repair. The summary is written once per
        round, so its call count *is* the round count. Catches an off-by-one
        that buys a third round, and one that never repairs at all."""
        composer = AlwaysBad()
        with pytest.raises(CompositionError):
            compose_cv(composer=composer, **inputs(fit_fixtures_strong))

        assert composer.summaries == 2


class TestPostTrimCoverage:
    def test_a_trim_that_drops_the_last_covering_bullet_fails_the_run(
        self, fit_fixtures_strong: dict[str, Any]
    ) -> None:
        """The gap the design does not name: content verification runs before
        render, and trim drops bullets after it. Rank makes this unlikely --
        must-have STRONG is rank 0 and dropped last -- but a CV whose verdict
        the page no longer justifies must never ship. Catches a graph that
        ends at render.

        Driven by an over-long composer, so the trim loop really runs rather
        than being simulated.
        """

        class Verbose(FakeComposer):
            def write_position(self, position: Any, **kwargs: Any) -> PositionBullets:
                written = super().write_position(position, **kwargs)
                return PositionBullets(
                    bullets=[
                        ComposedBullet(
                            requirement_id=b.requirement_id,
                            evidence_ids=b.evidence_ids,
                            text=(b.text + " ") * 40,
                        )
                        for b in written.bullets
                    ]
                )

        with pytest.raises(CompositionError):
            compose_cv(composer=Verbose(), **inputs(fit_fixtures_strong))
```

- [ ] **Step 2: Run it to verify it fails**

```bash
cd core && uv run pytest tests/test_compose_repair.py -v
```

Expected: the repair and bound tests fail — `result.repairs` does not exist and nothing raises.

- [ ] **Step 3: Add the nodes and the edges**

In `core/src/lazyapply_core/compose/graph.py`:

```python
REPAIR_LIMIT = 1
"""How many times a failing position may be re-composed.

A bound, not a retry budget. A model that could not ground its claim when
told exactly which claim was wrong will not ground it on the third ask, and
spending a call to find that out costs money and hides the failure behind a
CV that happens to pass on a later round for a different reason.
"""
```

```python
def verify(state: ComposeState) -> ComposeState:
    """Every content check, before anything is rendered.

    Before, because a CV that fails fact-checking should not cost a render,
    and because an early repair is cheaper than a late one.
    """
    vocabulary = build_vocabulary(
        evidence=state["evidence"].values(),
        profile=state["profile"],
        role=state["role"],
    )
    return {
        "violations": verify_content(
            state["bullets"],
            report=state["report"],
            role=state["role"],
            plan=state["plan"],
            profile=state["profile"],
            evidence=state["evidence"],
            vocabulary=vocabulary,
            content=state["content"],
        )
    }


def repair(state: ComposeState) -> ComposeState:
    """Forget the failing positions so ``compose`` writes them again.

    Clearing the entries rather than calling the composer here is what keeps
    ``compose`` the only node that talks to a model: one place to count calls,
    one place the cache hooks into. ``compose``'s skip-what-is-written rule
    does the rest.

    Only the failing positions are cleared. That is the saving the
    per-position granularity exists for, and the reason ``Violation`` carries
    a ``position_id``.
    """
    failing = {v.position_id for v in state["violations"] if v.position_id}
    kept = {pid: written for pid, written in state["bullets"].items() if pid not in failing}
    return {"bullets": kept, "repairs": state.get("repairs", 0) + 1}


def after_verify(state: ComposeState) -> str:
    """Clean content renders; failed content repairs once, then gives up.

    A violation with no ``position_id`` cannot be repaired -- it belongs to
    the page rather than to a position, and the only content kind like that
    is ``COVERAGE``: a missing bullet is not a wrongly-written one, and asking
    the composer again for a line it already declined to write spends a call
    on the same answer.
    """
    violations = state.get("violations") or ()
    if not violations:
        return "render"
    repairable = any(v.position_id for v in violations)
    if repairable and state.get("repairs", 0) < REPAIR_LIMIT:
        return "repair"
    return "give_up"


def recheck_coverage(state: ComposeState) -> ComposeState:
    """Coverage again, after trimming.

    Content verification runs before render; ``trim`` drops bullets after it.
    Rank makes losing the last line behind a met must-have unlikely -- that
    line is rank 0 and dropped last -- but unlikely is not impossible, and a
    page whose verdict it no longer justifies must not ship.
    """
    return {
        "violations": (
            *state.get("violations", ()),
            *verify_content(
                _bullets_of(state["content"], state["bullets"]),
                report=state["report"],
                role=state["role"],
                plan=state["plan"],
                profile=state["profile"],
                evidence=state["evidence"],
                vocabulary=frozenset(),
            ),
        )
    }
```

`recheck_coverage` needs the bullets that *survived* trimming, which live on the rendered `CvContent` rather than in `state["bullets"]`. Add the helper:

```python
def _bullets_of(
    content: CvContent, written: dict[str, PositionBullets]
) -> dict[str, PositionBullets]:
    """The written bullets, narrowed to the lines still on the page.

    Trimming removes ``CvBullet``s, which carry no requirement id -- the
    coverage check needs ``ComposedBullet``s, which do. Matching on the text
    is how the two are joined, and the text is exactly what trim never
    changes: it drops whole bullets and never rewrites one.
    """
    surviving = {bullet.text for bullet in content.all_bullets}
    return {
        position_id: PositionBullets(
            bullets=[b for b in bullets.bullets if b.text in surviving]
        )
        for position_id, bullets in written.items()
    }
```

Then rewire `build_graph`:

```python
    graph.add_node("verify", verify)
    graph.add_node("repair", repair)
    graph.add_node("coverage", recheck_coverage)

    graph.add_edge(START, "select")
    graph.add_edge("select", "compose")
    graph.add_edge("compose", "summarize")
    graph.add_edge("summarize", "assemble")
    graph.add_edge("assemble", "verify")
    graph.add_conditional_edges(
        "verify",
        after_verify,
        {"render": "render", "repair": "repair", "give_up": END},
    )
    graph.add_edge("repair", "compose")
    graph.add_edge("render", "coverage")
    graph.add_edge("coverage", END)
```

Import `build_vocabulary`, `verify_content`, `CvContent` and `PositionBullets` at the top.

- [ ] **Step 4: Make the pipeline report it**

In `core/src/lazyapply_core/compose/pipeline.py`, add `repairs: int` to `ComposeResult`, and replace the violations check:

```python
    violations = final.get("violations") or ()
    if violations:
        detail = "; ".join(violation.detail for violation in violations)
        if final.get("rendered") is None:
            raise CompositionError(f"the CV could not be grounded: {detail}")
        raise CompositionError(f"the CV could not be laid out: {detail}")
```

The `rendered is None` test distinguishes the two failures by *where the graph stopped*, which is the honest signal: the `give_up` edge goes straight to `END` without rendering, so a state with violations and no PDF is a content failure, and one with both is a layout failure. Then:

```python
        repairs=final.get("repairs", 0),
```

- [ ] **Step 5: Run the tests**

```bash
cd core && uv run pytest tests/test_compose_repair.py tests/test_compose_graph.py -v
```

Expected: PASS. If `TestPostTrimCoverage` passes for the wrong reason — a `LINE_BUDGET` violation rather than a `COVERAGE` one — that is still the run failing rather than shipping, but tighten the test to assert `ViolationKind.COVERAGE` appears, and make the `Verbose` composer produce many short bullets instead of a few long ones so the failure is page count rather than one over-tall element.

- [ ] **Step 6: Prove it from the CLI**

Add to `core/tests/test_cli_cv.py`:

```python
def test_a_corrupted_number_fails_the_command(
    tmp_path: Path, seeded_cache: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The slice's deliverable, from the outside: corrupting a number is a
    hard failure. Catches a verifier wired into the graph but not into the
    exit code -- which would print a warning and still write the PDF.

    The corruption is applied to the composer rather than to the evidence
    file, because the fake quotes whatever the file says: editing the file
    moves both sides of the comparison and proves nothing. Inflating the
    composer's output moves exactly the one thing under test.
    """
    import re

    from lazyapply_core.compose import fake as fake_module

    original = fake_module.FakeComposer.write_position

    def inflating(self: object, position: object, **kwargs: object) -> object:
        written = original(self, position, **kwargs)  # type: ignore[arg-type]
        return written.model_copy(
            update={
                "bullets": [
                    bullet.model_copy(update={"text": re.sub(r"\d+", "999", bullet.text)})
                    for bullet in written.bullets
                ]
            }
        )

    monkeypatch.setattr(fake_module.FakeComposer, "write_position", inflating)

    out = tmp_path / "cv.pdf"
    result = runner.invoke(
        app,
        ["cv", str(EXAMPLE_DIR / "roles/strong-match.txt"), "--out", str(out),
         "--data-dir", str(EXAMPLE_DIR), "--cache-dir", str(seeded_cache),
         "--fake", "--in-memory", "--no-telemetry"],
    )

    assert result.exit_code == 1
    assert "999" in result.output
    assert not out.exists()
```

If the evidence happens to carry no numerals at all, this test passes for the
wrong reason -- nothing is inflated and nothing fails. Guard it by asserting
first that the example evidence contains a figure:

```python
    assert re.search(r"\d", (EXAMPLE_DIR / "evidence/northwind.md").read_text())
```

- [ ] **Step 7: Run the whole suite, lint, type-check, commit**

```bash
cd core && uv run pytest -q && uv run ruff check . && uv run ruff format --check . && uv run mypy
git add core/src/lazyapply_core/compose/graph.py core/src/lazyapply_core/compose/pipeline.py core/tests/test_compose_repair.py core/tests/test_cli_cv.py
git commit -m "feat(compose): one bounded repair, and coverage re-checked after trim

Repair clears only the failing positions, so fixing one costs one call. The
bound is one: a model that could not ground a claim when told which claim was
wrong will not ground it on the third ask."
```

- [ ] **Step 8: Spend a cent on the real thing**

```bash
cd core && uv run lazyapply cv ../data/example/roles/strong-match.txt \
  --out /tmp/verified-cv.pdf --data-dir ../data/example --in-memory
```

Expected: either a CV that passed every check, or a readable failure naming the claim that could not be grounded. Both are correct outcomes. Record which one happened and what it said.

---

## REVIEW GATE — end of slice 7

Stop. This is the most important gate in the plan. Walk the user through:

1. `verify/prose.py` — the number check, and why it is both the highest-value and the cheapest check in the system.
2. `_DURATION` — forbid rather than verify, and the general principle behind it.
3. `verify/facts.py` — the two links of the chain, and the front-matter bug that proves the second one matters.
4. `graph.py` — the repair cycle, why repair clears instead of calling, and why the bound is 1.
5. Run the corrupted-number test and read the failure message together.

Then stop. Slice 8 starts after the user has read this.

---

# Slice 8 — The second run is free

Three tasks. Cost after this slice: a repeated CV is $0, and a CV for a role that shares a position with an earlier one pays only for what changed.

### Task 26: The bullet cache

**Files:**
- Create: `core/src/lazyapply_core/compose/cache.py`
- Modify: `core/src/lazyapply_core/compose/graph.py`
- Modify: `core/src/lazyapply_core/config.py` (two cache paths)
- Test: `core/tests/test_compose_cache.py`

**Interfaces:**
- Produces:
  - `settings.bullets_cache -> Path` (`.cache/bullets/`), `settings.cvs_cache -> Path` (`.cache/cvs/`).
  - `BulletCache(directory: Path)` with `get(key: str) -> PositionBullets | None` and `put(key: str, bullets: PositionBullets) -> None`.
  - `ComposeState` gains `cache: BulletCache | None` and `model_id: str`; `compose_cv` gains `cache=` and `model_id=`.

- [ ] **Step 1: Add the cache paths**

In `core/src/lazyapply_core/config.py`, beside `roles_cache`:

```python
    @property
    def bullets_cache(self) -> Path:
        """Composed bullets, keyed by ``position_key``. One file per position
        per (evidence, requirements, model, prompt) combination."""
        return self.cache_dir / "bullets"

    @property
    def cvs_cache(self) -> Path:
        """Finished CVs, keyed by ``plan_key``. One directory each, holding
        the PDF, the HTML it was rendered from, and a manifest saying why."""
        return self.cache_dir / "cvs"
```

- [ ] **Step 2: Write the failing test**

Create `core/tests/test_compose_cache.py`:

```python
"""The bullet cache.

Filesystem with content-hash keys, not SQLite. Phase 1's character is
artefacts you can ``cat``: a hash-keyed directory is inspectable,
git-diffable, testable with ``tmp_path``, and needs no migrations.

Reuse fixes a quality problem as well as a cost one. The model is not a pure
function of its input -- Phase 1 watched Opus rename a slug on byte-identical
text -- so without a cache two near-identical roles yield two differently
worded CVs. With one, the cache is the source of truth.
"""

from pathlib import Path

from lazyapply_core.compose.cache import BulletCache
from lazyapply_core.compose.schema import ComposedBullet, PositionBullets

BULLETS = PositionBullets(
    bullets=[
        ComposedBullet(
            requirement_id="react_production",
            evidence_ids=["ev_test__dashboard"],
            text="Rebuilt the dashboard in React.",
        )
    ]
)


class TestRoundTrip:
    def test_what_goes_in_comes_back_out(self, tmp_path: Path) -> None:
        cache = BulletCache(tmp_path)
        cache.put("abc123", BULLETS)
        assert cache.get("abc123") == BULLETS

    def test_a_miss_is_none_not_an_error(self, tmp_path: Path) -> None:
        """A cold cache is the normal first run. Catches a FileNotFoundError
        escaping, which would make every first run a crash."""
        assert BulletCache(tmp_path).get("nothing-here") is None

    def test_the_directory_is_created_on_first_write(self, tmp_path: Path) -> None:
        """Catches a cache that assumes .cache/bullets/ already exists --
        which it does not on a fresh clone."""
        cache = BulletCache(tmp_path / "deep" / "bullets")
        cache.put("abc123", BULLETS)
        assert cache.get("abc123") == BULLETS

    def test_the_file_is_readable_json_named_by_its_key(self, tmp_path: Path) -> None:
        """Inspectable by hand is the reason this is not SQLite. Catches a
        pickle, a blob, or a hashed filename nobody can trace back to a
        position."""
        BulletCache(tmp_path).put("abc123", BULLETS)
        stored = (tmp_path / "abc123.json").read_text()
        assert "Rebuilt the dashboard in React." in stored


class TestCorruption:
    def test_unreadable_json_is_a_miss_not_a_crash(self, tmp_path: Path) -> None:
        """A half-written file after an interrupted run. The cache is derived
        data -- recomputing is always correct, and crashing on it would make
        a stale byte fatal. Catches a bare json.loads."""
        (tmp_path / "abc123.json").write_text("{not json")
        assert BulletCache(tmp_path).get("abc123") is None

    def test_json_of_the_wrong_shape_is_a_miss_not_a_crash(self, tmp_path: Path) -> None:
        """A file written by an older schema. Catches validation left out,
        which would surface as an AttributeError inside the graph."""
        (tmp_path / "abc123.json").write_text('{"unexpected": true}')
        assert BulletCache(tmp_path).get("abc123") is None
```

- [ ] **Step 3: Run it to verify it fails**

```bash
cd core && uv run pytest tests/test_compose_cache.py -v
```

Expected: collection error — `No module named 'lazyapply_core.compose.cache'`.

- [ ] **Step 4: Write the cache**

Create `core/src/lazyapply_core/compose/cache.py`:

```python
"""Composed bullets on disk, keyed by ``position_key``.

Filesystem, not SQLite, for the reason the design gives: Phase 1's character
is artefacts you can ``cat``. A hash-keyed directory of JSON is inspectable,
git-diffable, testable with ``tmp_path`` and needs no migrations, and Phase 3
can put a Protocol seam in front of it the way ``VectorStore`` already has
one.

Everything here treats a bad file as a miss rather than as an error.
Composed bullets are derived data: recomputing them is always correct, and
the alternative -- a half-written file from an interrupted run being fatal --
trades a free recomputation for a crash.
"""

from __future__ import annotations

import json
from pathlib import Path

from pydantic import ValidationError

from lazyapply_core.compose.schema import PositionBullets


class BulletCache:
    """One JSON file per ``position_key``."""

    def __init__(self, directory: Path) -> None:
        self._directory = directory

    def get(self, key: str) -> PositionBullets | None:
        """The stored bullets for ``key``, or None on a miss or a bad file."""
        path = self._path(key)
        if not path.is_file():
            return None
        try:
            return PositionBullets.model_validate_json(path.read_text())
        except (OSError, ValidationError, json.JSONDecodeError):
            return None

    def put(self, key: str, bullets: PositionBullets) -> None:
        """Store ``bullets`` under ``key``, creating the directory if needed."""
        self._directory.mkdir(parents=True, exist_ok=True)
        self._path(key).write_text(bullets.model_dump_json(indent=2))

    def _path(self, key: str) -> Path:
        return self._directory / f"{key}.json"
```

- [ ] **Step 5: Wire it into the compose node**

In `core/src/lazyapply_core/compose/graph.py`, extend `ComposeState`:

```python
    cache: BulletCache | None
    model_id: str
```

and `compose_node`:

```python
def compose_node(composer: Composer) -> Callable[[ComposeState], ComposeState]:
    """One model call per position -- skipping any already written or cached.

    Three sources feed ``written``, in order of cost: what a previous round
    left in state (nothing, or everything a repair did not clear), what the
    cache holds, and the model. The skip rule is what lets all three share
    one node, which keeps "how many model calls did this cost" answerable in
    one place.
    """

    def compose(state: ComposeState) -> ComposeState:
        cache = state.get("cache")
        by_id = state["evidence"]
        written = dict(state.get("bullets") or {})

        for position in state["plan"].positions:
            if position.position_id in written:
                continue

            key = position_key(
                position, by_id=by_id, model_id=state.get("model_id", "")
            )
            cached = cache.get(key) if cache is not None else None
            if cached is not None:
                written[position.position_id] = cached
                continue

            fresh = composer.write_position(
                position,
                evidence=by_id,
                profile=state["profile"],
                role=state["role"],
            )
            written[position.position_id] = fresh
            if cache is not None:
                cache.put(key, fresh)

        return {"bullets": written}

    return compose
```

> **A repaired position must not be served from the cache on the next run.** It would be, as written: `position_key` does not change when the bullets do, so a position that failed verification and was repaired stores its *repaired* bullets under the same key — which is correct and desirable. What must never happen is storing the *failing* bullets. It does not: `cache.put` runs on the way out of `compose`, and the failing round's output is cleared by `repair` before the next `compose`. But the failing round already wrote them. Fix it by moving the write: only cache bullets that passed verification. Add to the `verify` node, after the checks:
> ```python
>     if not violations and (cache := state.get("cache")) is not None:
>         for position in state["plan"].positions:
>             written = state["bullets"].get(position.position_id)
>             if written is not None:
>                 cache.put(
>                     position_key(position, by_id=state["evidence"],
>                                  model_id=state.get("model_id", "")),
>                     written,
>                 )
> ```
> and remove the `cache.put` from `compose_node`. Caching only verified output is the stronger rule anyway: a cache of prose that failed fact-checking is a cache that serves a known-bad CV for free.

Add `cache` and `model_id` to `compose_cv`'s signature and to the state it invokes with, and thread them from the CLI (`BulletCache(settings.bullets_cache)`, `settings.composition_model`).

- [ ] **Step 6: Write the wiring test**

Append to `core/tests/test_compose_cache.py`:

```python
class TestInTheGraph:
    def test_a_second_run_makes_no_model_calls(
        self, fit_fixtures_strong: dict[str, object], tmp_path: Path
    ) -> None:
        """The slice's deliverable. Catches a cache that is written but never
        read, which looks identical from the output and costs full price."""
        from lazyapply_core.compose.fake import FakeComposer
        from lazyapply_core.compose.pipeline import compose_cv

        cache = BulletCache(tmp_path / "bullets")
        inputs = {
            "report": fit_fixtures_strong["report"],
            "role": fit_fixtures_strong["role"],
            "profile": fit_fixtures_strong["profile"],
            "evidence": {ev.evidence_id: ev for ev in fit_fixtures_strong["evidence"]},
            "cache": cache,
            "model_id": "claude-haiku-4-5",
        }

        first = FakeComposer()
        compose_cv(composer=first, **inputs)
        assert first.positions > 0

        second = FakeComposer()
        compose_cv(composer=second, **inputs)
        assert second.positions == 0

    def test_the_summary_is_still_written_on_a_cached_run(
        self, fit_fixtures_strong: dict[str, object], tmp_path: Path
    ) -> None:
        """The bullet cache covers bullets. A cached run still pays for one
        summary call -- the whole-CV cache in Task 28 is what makes a repeat
        truly free. Catches a cache that claims more than it stores."""
        from lazyapply_core.compose.fake import FakeComposer
        from lazyapply_core.compose.pipeline import compose_cv

        cache = BulletCache(tmp_path / "bullets")
        inputs = {
            "report": fit_fixtures_strong["report"],
            "role": fit_fixtures_strong["role"],
            "profile": fit_fixtures_strong["profile"],
            "evidence": {ev.evidence_id: ev for ev in fit_fixtures_strong["evidence"]},
            "cache": cache,
            "model_id": "claude-haiku-4-5",
        }

        compose_cv(composer=FakeComposer(), **inputs)
        second = FakeComposer()
        compose_cv(composer=second, **inputs)

        assert second.summaries == 1

    def test_rewording_a_cited_block_repays_only_its_position(
        self, fit_fixtures_strong: dict[str, object], tmp_path: Path
    ) -> None:
        """position_key folds in each cited block's content_hash, so editing
        one block busts one position. Catches a key built from the position id
        alone, which would serve stale prose for reworded evidence."""
        from lazyapply_core.compose.fake import FakeComposer
        from lazyapply_core.compose.pipeline import compose_cv

        cache = BulletCache(tmp_path / "bullets")
        evidence = {ev.evidence_id: ev for ev in fit_fixtures_strong["evidence"]}
        inputs = {
            "report": fit_fixtures_strong["report"],
            "role": fit_fixtures_strong["role"],
            "profile": fit_fixtures_strong["profile"],
            "cache": cache,
            "model_id": "claude-haiku-4-5",
        }

        first = FakeComposer()
        result = compose_cv(composer=first, evidence=evidence, **inputs)
        positions = len(result.plan.positions)
        assert positions > 1, "the fixture must cover more than one position"

        cited = next(iter(result.plan.positions[0].entries)).evidence_ids[0]
        reworded = {
            **evidence,
            cited: evidence[cited].model_copy(update={"content_hash": "f" * 16}),
        }

        second = FakeComposer()
        compose_cv(composer=second, evidence=reworded, **inputs)

        assert second.positions == 1
```

- [ ] **Step 7: Run the tests, the suite, lint, type-check, commit**

```bash
cd core && uv run pytest tests/test_compose_cache.py -v && uv run pytest -q
cd core && uv run ruff check . && uv run ruff format --check . && uv run mypy
git add core/src/lazyapply_core/compose/cache.py core/src/lazyapply_core/compose/graph.py core/src/lazyapply_core/compose/pipeline.py core/src/lazyapply_core/config.py core/src/lazyapply_core/cli/cv.py core/tests/test_compose_cache.py
git commit -m "feat(compose): cache composed bullets by position_key

Only verified bullets are stored: a cache of prose that failed fact-checking
would serve a known-bad CV for free. Rewording one block repays one position."
```

### Task 27: The manifest, and the CV store

A stored PDF alone cannot be safely reused, because nothing records why it was built.

**Files:**
- Create: `core/src/lazyapply_core/domain/manifest.py`
- Create: `core/src/lazyapply_core/compose/store.py`
- Modify: `core/src/lazyapply_core/domain/__init__.py` (export `CvManifest`, `ManifestBullet`)
- Test: `core/tests/test_domain_manifest.py`, `core/tests/test_cv_store.py`

**Interfaces:**
- Produces:
  - `ManifestBullet(requirement_id, evidence_id, position_key)`
  - `CvManifest(plan_key, role_id, role_title, company, profile_version, template_version, created_at, bullets)`
  - `StoredCv(pdf: bytes, html: str, manifest: CvManifest)`
  - `CvStore(directory: Path)` with `get(plan_key) -> StoredCv | None` and `put(plan_key, *, pdf, html, manifest) -> None`

- [ ] **Step 1: Write the failing manifest test**

Create `core/tests/test_domain_manifest.py`:

```python
"""What a stored CV records about itself.

A PDF on disk is not reusable on its own: nothing in it says which posting it
was aimed at, which profile it was built from, or which template laid it out.
The manifest is what makes "reuse this" a decision rather than a guess.
"""

from lazyapply_core.domain import CvManifest, ManifestBullet


def manifest(**overrides: object) -> CvManifest:
    fields: dict[str, object] = {
        "plan_key": "a" * 16,
        "role_id": "207aace0a6157aff",
        "role_title": "Senior Full-Stack Engineer",
        "company": "Meridian Systems",
        "profile_version": "f9bf16560de73b1e",
        "template_version": 1,
        "created_at": "2026-11-23T20:04:00Z",
        "bullets": [
            ManifestBullet(
                requirement_id="react_production",
                evidence_id="ev_northwind__real-time-trading-dashboard",
                position_key="b" * 16,
            )
        ],
    }
    return CvManifest.model_validate(fields | overrides)


class TestInvalidation:
    def test_the_profile_version_is_recorded(self) -> None:
        """"profile_version and template_version correctly invalidate every
        stored CV when the profile or the template changes." A manifest
        without it cannot tell a current CV from one built before the user
        corrected a date."""
        assert manifest().profile_version == "f9bf16560de73b1e"

    def test_the_template_version_is_recorded(self) -> None:
        assert manifest().template_version == 1


class TestProvenance:
    def test_the_posting_is_named_in_words_as_well_as_by_id(self) -> None:
        """A role_id is a hash. "Reuse the CV you made for Meridian Systems?"
        needs the title and the company. Catches a manifest that stores the
        id alone, which is unreadable in exactly the moment it is needed."""
        assert manifest().role_title == "Senior Full-Stack Engineer"
        assert manifest().company == "Meridian Systems"

    def test_every_bullet_records_the_position_key_it_came_from(self) -> None:
        """So a stored CV can say which of its positions a bullet-cache entry
        belongs to. Catches a manifest that records text, which would
        duplicate the PDF's content without adding provenance."""
        assert manifest().bullets[0].position_key == "b" * 16

    def test_a_manifest_is_frozen(self) -> None:
        """It describes something already written to disk. Catches a mutable
        model, where a later edit would silently describe a PDF that no
        longer matches."""
        import pytest
        from pydantic import ValidationError

        with pytest.raises(ValidationError):
            manifest().plan_key = "c" * 16  # type: ignore[misc]


class TestRoundTrip:
    def test_a_manifest_survives_json(self) -> None:
        """It is written and read as a file. Catches a field whose type does
        not serialise -- the reason created_at is a string here rather than a
        datetime."""
        assert CvManifest.model_validate_json(manifest().model_dump_json()) == manifest()
```

- [ ] **Step 2: Write the failing store test**

Create `core/tests/test_cv_store.py`:

```python
"""Finished CVs on disk, one directory per plan_key."""

from pathlib import Path

from lazyapply_core.compose.store import CvStore
from tests.test_domain_manifest import manifest

PDF = b"%PDF-1.7\nfake\n"
HTML = "<html><body>fake</body></html>"


class TestRoundTrip:
    def test_what_goes_in_comes_back_out(self, tmp_path: Path) -> None:
        store = CvStore(tmp_path)
        store.put("key123", pdf=PDF, html=HTML, manifest=manifest())

        stored = store.get("key123")

        assert stored is not None
        assert (stored.pdf, stored.html) == (PDF, HTML)
        assert stored.manifest.role_title == "Senior Full-Stack Engineer"

    def test_a_miss_is_none(self, tmp_path: Path) -> None:
        assert CvStore(tmp_path).get("nothing") is None

    def test_the_three_files_are_named_for_what_they_are(self, tmp_path: Path) -> None:
        """Inspectable by hand -- open the PDF, diff the HTML, read the
        manifest. Catches one opaque blob, which is the thing the design
        chose a filesystem over SQLite to avoid."""
        CvStore(tmp_path).put("key123", pdf=PDF, html=HTML, manifest=manifest())

        names = sorted(p.name for p in (tmp_path / "key123").iterdir())
        assert names == ["cv.html", "cv.pdf", "manifest.json"]


class TestPartialWrites:
    def test_a_directory_missing_its_manifest_is_a_miss(self, tmp_path: Path) -> None:
        """An interrupted run. Reusing a PDF with no manifest is reusing a CV
        nothing can explain -- exactly what the manifest exists to prevent.
        Catches a store that checks only for the PDF."""
        (tmp_path / "key123").mkdir(parents=True)
        (tmp_path / "key123" / "cv.pdf").write_bytes(PDF)

        assert CvStore(tmp_path).get("key123") is None

    def test_a_directory_missing_its_pdf_is_a_miss(self, tmp_path: Path) -> None:
        (tmp_path / "key123").mkdir(parents=True)
        (tmp_path / "key123" / "manifest.json").write_text(manifest().model_dump_json())

        assert CvStore(tmp_path).get("key123") is None

    def test_an_unreadable_manifest_is_a_miss_not_a_crash(self, tmp_path: Path) -> None:
        """Derived data: recomputing is always correct. Catches a bare
        model_validate_json, which makes one stale byte fatal."""
        CvStore(tmp_path).put("key123", pdf=PDF, html=HTML, manifest=manifest())
        (tmp_path / "key123" / "manifest.json").write_text("{not json")

        assert CvStore(tmp_path).get("key123") is None
```

- [ ] **Step 3: Run both to verify they fail**

```bash
cd core && uv run pytest tests/test_domain_manifest.py tests/test_cv_store.py -v
```

Expected: two collection errors.

- [ ] **Step 4: Write the manifest**

Create `core/src/lazyapply_core/domain/manifest.py`:

```python
"""What a stored CV records about itself.

A PDF on disk is not reusable on its own. Nothing in the bytes says which
posting it was aimed at, which profile's facts it carries, or which template
laid it out -- so nothing can tell a current CV from one built before the user
corrected a date. The manifest is what makes reuse a decision rather than a
guess.

``profile_version`` and ``template_version`` are the two fields that do the
invalidating, and both are already folded into ``plan_key`` -- so a changed
profile produces a different key and never reaches a stale directory. They
are recorded here as well because a key explains nothing to a human reading
``.cache/cvs/`` by hand.

``created_at`` is a string, not a ``datetime``: the manifest's whole purpose
is to survive a round trip through a JSON file, and a string that is exactly
what was written is one fewer serialisation convention to get wrong.

The design's ``requirement_vector`` field is deliberately absent. Its only
consumer is the "94% similar to Meridian Systems. Reuse? [y/N]" prompt, which
appears in no slice of the design's own build order and needs a threshold
tuned from labelled role pairs the golden set does not yet carry. Exact
``plan_key`` equality is the reuse gate; the vector was only ever display.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict


class ManifestBullet(BaseModel):
    """One line's provenance: what it answered, from what, written when."""

    model_config = ConfigDict(frozen=True)

    requirement_id: str
    evidence_id: str
    position_key: str
    """Which bullet-cache entry this line belongs to.

    Recorded rather than the text, which the PDF already carries -- a
    manifest that duplicated the prose would double the storage and add no
    provenance.
    """


class CvManifest(BaseModel):
    """Why a stored CV was built, and what would invalidate it."""

    model_config = ConfigDict(frozen=True)

    plan_key: str
    role_id: str

    role_title: str
    company: str
    """The posting in words as well as by hash. "Reuse the CV you made for
    Meridian Systems?" cannot be asked from a role_id."""

    profile_version: str
    template_version: int
    created_at: str
    bullets: tuple[ManifestBullet, ...] = ()
```

Export both from `core/src/lazyapply_core/domain/__init__.py`, keeping `__all__` sorted.

- [ ] **Step 5: Write the store**

Create `core/src/lazyapply_core/compose/store.py`:

```python
"""Finished CVs on disk, one directory per ``plan_key``.

Three files, each named for what it is: ``cv.pdf`` to open, ``cv.html`` to
diff, ``manifest.json`` to read. The design chose a filesystem over SQLite
precisely so that this directory is inspectable by hand, and one opaque blob
would give that back.

A directory missing any of the three is a miss. Reusing a PDF whose manifest
did not survive an interrupted run means reusing a CV nothing can explain --
which is the thing the manifest exists to prevent, so the half-written case
must not be the one that slips past it.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from pydantic import ValidationError

from lazyapply_core.domain import CvManifest

_PDF = "cv.pdf"
_HTML = "cv.html"
_MANIFEST = "manifest.json"


@dataclass(frozen=True)
class StoredCv:
    pdf: bytes
    html: str
    manifest: CvManifest


class CvStore:
    def __init__(self, directory: Path) -> None:
        self._directory = directory

    def get(self, plan_key: str) -> StoredCv | None:
        """The stored CV for ``plan_key``, or None on a miss or a bad write."""
        folder = self._directory / plan_key
        pdf, html, manifest = folder / _PDF, folder / _HTML, folder / _MANIFEST
        if not (pdf.is_file() and html.is_file() and manifest.is_file()):
            return None
        try:
            return StoredCv(
                pdf=pdf.read_bytes(),
                html=html.read_text(),
                manifest=CvManifest.model_validate_json(manifest.read_text()),
            )
        except (OSError, ValidationError, ValueError):
            return None

    def put(self, plan_key: str, *, pdf: bytes, html: str, manifest: CvManifest) -> None:
        """Store a finished CV, manifest last.

        Order matters: ``get`` requires all three files, so writing the
        manifest last means an interrupted ``put`` leaves a directory that
        reads as a miss rather than as a CV with no explanation.
        """
        folder = self._directory / plan_key
        folder.mkdir(parents=True, exist_ok=True)
        (folder / _PDF).write_bytes(pdf)
        (folder / _HTML).write_text(html)
        (folder / _MANIFEST).write_text(manifest.model_dump_json(indent=2))
```

- [ ] **Step 6: Run the tests, the suite, lint, type-check, commit**

```bash
cd core && uv run pytest tests/test_domain_manifest.py tests/test_cv_store.py -v && uv run pytest -q
cd core && uv run ruff check . && uv run ruff format --check . && uv run mypy
git add core/src/lazyapply_core/domain/manifest.py core/src/lazyapply_core/domain/__init__.py core/src/lazyapply_core/compose/store.py core/tests/test_domain_manifest.py core/tests/test_cv_store.py
git commit -m "feat(compose): a manifest, and a CV store keyed by plan_key

Three files named for what they are, manifest written last -- so an
interrupted write reads as a miss rather than as a CV nothing can explain."
```

### Task 28: Reuse, end to end

**Files:**
- Modify: `core/src/lazyapply_core/compose/graph.py` (a `reuse` entry branch, a `persist` exit)
- Modify: `core/src/lazyapply_core/compose/pipeline.py`
- Modify: `core/src/lazyapply_core/cli/cv.py`
- Test: `core/tests/test_compose_graph.py`, `core/tests/test_cli_cv.py`

**Interfaces:**
- Graph after this task:
  ```
  select → reuse? ─hit──────────────────────────────────────→ END
             │miss
           compose → summarize → assemble → verify ─clean→ render → coverage → persist → END
                        ↑                      │
                        └──── repair ←─failed──┘
  ```
- `ComposeResult` gains `reused: bool` and `plan_key: str`.

- [ ] **Step 1: Write the failing test**

Append to `core/tests/test_compose_graph.py`:

```python
class TestReuse:
    def test_a_repeated_run_returns_the_stored_pdf_and_calls_nothing(
        self, fit_fixtures_strong: dict[str, Any], tmp_path: Path
    ) -> None:
        """The slice's deliverable: a second run costs nothing. Catches a
        store that is written but never consulted -- which looks identical
        from the output and pays full price every time."""
        from lazyapply_core.compose.cache import BulletCache
        from lazyapply_core.compose.store import CvStore

        store = CvStore(tmp_path / "cvs")
        args = {
            **inputs(fit_fixtures_strong),
            "cache": BulletCache(tmp_path / "bullets"),
            "store": store,
            "model_id": "claude-haiku-4-5",
        }

        first = FakeComposer()
        original = compose_cv(composer=first, **args)
        assert not original.reused

        second = FakeComposer()
        again = compose_cv(composer=second, **args)

        assert again.reused
        assert (second.positions, second.summaries) == (0, 0)
        assert again.rendered.pdf == original.rendered.pdf

    def test_a_reused_cv_is_byte_identical_not_merely_equivalent(
        self, fit_fixtures_strong: dict[str, Any], tmp_path: Path
    ) -> None:
        """Reuse fixes a quality problem as well as a cost one: the model is
        not a pure function of its input, so without this two near-identical
        roles yield two differently worded CVs. Catches a "reuse" that
        re-renders from cached bullets -- cheaper, but no longer the same
        document."""
        from lazyapply_core.compose.cache import BulletCache
        from lazyapply_core.compose.store import CvStore

        args = {
            **inputs(fit_fixtures_strong),
            "cache": BulletCache(tmp_path / "bullets"),
            "store": CvStore(tmp_path / "cvs"),
            "model_id": "claude-haiku-4-5",
        }

        first = compose_cv(composer=FakeComposer(), **args)
        again = compose_cv(composer=FakeComposer(), **args)

        assert again.rendered.pdf == first.rendered.pdf

    def test_a_changed_profile_version_does_not_reuse(
        self, fit_fixtures_strong: dict[str, Any], tmp_path: Path
    ) -> None:
        """plan_key folds in profile_version, so correcting a date in
        profile.json must invalidate every stored CV. Catches a key built
        from the positions alone, which would keep serving a CV carrying the
        old date."""
        from lazyapply_core.compose.cache import BulletCache
        from lazyapply_core.compose.store import CvStore

        args = {
            **inputs(fit_fixtures_strong),
            "cache": BulletCache(tmp_path / "bullets"),
            "store": CvStore(tmp_path / "cvs"),
            "model_id": "claude-haiku-4-5",
        }
        compose_cv(composer=FakeComposer(), **args)

        report = fit_fixtures_strong["report"]
        moved = report.model_copy(update={"profile_version": "0" * 16})

        composer = FakeComposer()
        result = compose_cv(composer=composer, **{**args, "report": moved})

        assert not result.reused
        assert composer.positions > 0

    def test_a_stored_cv_carries_a_manifest_naming_the_posting(
        self, fit_fixtures_strong: dict[str, Any], tmp_path: Path
    ) -> None:
        """Catches a persist step that writes the PDF and skips the manifest,
        which would make every stored CV unreusable on the next run (the
        store treats a missing manifest as a miss) -- a cache that silently
        never hits."""
        from lazyapply_core.compose.cache import BulletCache
        from lazyapply_core.compose.store import CvStore

        store = CvStore(tmp_path / "cvs")
        result = compose_cv(
            composer=FakeComposer(),
            **inputs(fit_fixtures_strong),
            cache=BulletCache(tmp_path / "bullets"),
            store=store,
            model_id="claude-haiku-4-5",
        )

        stored = store.get(result.plan_key)
        assert stored is not None
        assert stored.manifest.role_title == fit_fixtures_strong["role"].title
        assert stored.manifest.bullets

    def test_a_failed_run_stores_nothing(
        self, fit_fixtures_strong: dict[str, Any], tmp_path: Path
    ) -> None:
        """persist runs after coverage, on the only path that produced a
        verified page. Catches a persist wired to render, which would store a
        CV whose verdict the page does not justify and then serve it free
        forever."""
        from lazyapply_core.compose.cache import BulletCache
        from lazyapply_core.compose.schema import ComposedBullet, PositionBullets
        from lazyapply_core.compose.store import CvStore

        class AlwaysBad(FakeComposer):
            def write_position(self, position: Any, **kwargs: Any) -> PositionBullets:
                written = super().write_position(position, **kwargs)
                return PositionBullets(
                    bullets=[
                        ComposedBullet(
                            requirement_id=b.requirement_id,
                            evidence_ids=["ev_test__invented"],
                            text=b.text,
                        )
                        for b in written.bullets
                    ]
                )

        store = CvStore(tmp_path / "cvs")
        with pytest.raises(CompositionError):
            compose_cv(
                composer=AlwaysBad(),
                **inputs(fit_fixtures_strong),
                cache=BulletCache(tmp_path / "bullets"),
                store=store,
                model_id="claude-haiku-4-5",
            )

        assert not (tmp_path / "cvs").exists() or not any((tmp_path / "cvs").iterdir())
```

Add `from pathlib import Path` to that file's imports.

- [ ] **Step 2: Run it to verify it fails**

```bash
cd core && uv run pytest tests/test_compose_graph.py -k Reuse -v
```

Expected: `TypeError: compose_cv() got an unexpected keyword argument 'store'`.

- [ ] **Step 3: Add the reuse branch and the persist node**

In `core/src/lazyapply_core/compose/graph.py`, extend `ComposeState` with `store: CvStore | None`, `plan_key: str`, `reused: bool`, `html: str`, and add:

```python
def compute_key(state: ComposeState) -> ComposeState:
    """The whole-CV key, computed from the plan before anything is written.

    Its own node rather than a line inside ``select`` because both the reuse
    branch and ``persist`` read it, and a value two nodes depend on should be
    produced once and visibly.
    """
    return {
        "plan_key": plan_key(
            state["plan"],
            by_id=state["evidence"],
            model_id=state.get("model_id", ""),
        )
    }


def load_stored(state: ComposeState) -> ComposeState:
    """Return the stored CV if there is one. Pure lookup, no model, no render.

    The PDF is returned byte for byte rather than re-rendered from cached
    bullets. Re-rendering would be cheaper than composing and still wrong:
    the stored document is the source of truth, and "the same CV" has to mean
    the same bytes or the dedup design buys nothing a reader would notice.
    """
    store = state.get("store")
    stored = store.get(state["plan_key"]) if store is not None else None
    if stored is None:
        return {"reused": False}
    return {
        "reused": True,
        "rendered": RenderedCv(pdf=stored.pdf, page_count=1, boxes=()),
        "html": stored.html,
        "violations": (),
    }


def after_reuse(state: ComposeState) -> str:
    return "hit" if state.get("reused") else "miss"


def persist(state: ComposeState) -> ComposeState:
    """Store the finished CV and its manifest.

    Reached only after ``coverage``, which is the only path that produced a
    page whose verdict it justifies. Wiring this to ``render`` instead would
    store a CV that failed its last check and then serve it free forever.
    """
    store = state.get("store")
    if store is None:
        return {}

    store.put(
        state["plan_key"],
        pdf=state["rendered"].pdf,
        html=state["html"],
        manifest=_manifest(state),
    )
    return {}
```

`persist` needs the HTML, which `render_to_fit` does not currently return. Add it: `FitResult` gains `html: str`, set from the `assemble(...)` call the loop already makes, and `render` puts it in state. That is a two-line change in `render/loop.py` plus one assertion in `tests/test_render_loop.py`:

```python
def test_the_fit_result_carries_the_html_it_rendered() -> None:
    """The CV store keeps the HTML beside the PDF so a stored CV can be
    diffed. Catches a loop that returns the PDF alone, which would make
    persist re-assemble -- and a re-assembled document is not necessarily the
    one that was measured."""
```

And `_manifest`:

```python
def _manifest(state: ComposeState) -> CvManifest:
    """Provenance for the stored CV, from the state that produced it."""
    by_id = state["evidence"]
    keys = {
        position.position_id: position_key(
            position, by_id=by_id, model_id=state.get("model_id", "")
        )
        for position in state["plan"].positions
    }
    bullets = tuple(
        ManifestBullet(
            requirement_id=bullet.requirement_id,
            evidence_id=evidence_id,
            position_key=keys[position_id],
        )
        for position_id, written in state["bullets"].items()
        for bullet in written.bullets
        for evidence_id in bullet.evidence_ids
    )
    role = state["role"]
    return CvManifest(
        plan_key=state["plan_key"],
        role_id=role.role_id,
        role_title=role.title,
        company=role.company,
        profile_version=state["report"].profile_version,
        template_version=TEMPLATE_VERSION,
        created_at=datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z"),
        bullets=bullets,
    )
```

Rewire:

```python
    graph.add_node("key", compute_key)
    graph.add_node("reuse", load_stored)
    graph.add_node("persist", persist)

    graph.add_edge("select", "key")
    graph.add_edge("key", "reuse")
    graph.add_conditional_edges("reuse", after_reuse, {"hit": END, "miss": "compose"})
    graph.add_edge("coverage", "persist")
    graph.add_edge("persist", END)
```

and remove the old `select → compose` edge.

> **`page_count=1` in `load_stored` is an assumption, and it is a safe one.** A CV only reaches the store after `coverage`, and it only reaches `coverage` after `verify_layout` found no `PAGE_COUNT` violation. The alternative — re-opening the stored PDF to count its pages — would import WeasyPrint on the reuse path, which is the one path that currently needs no renderer at all. Note it in the docstring.

- [ ] **Step 4: Thread it through the pipeline and the CLI**

`compose_cv` gains `store: CvStore | None = None`, passes it into the state, and returns `reused=final.get("reused", False)` and `plan_key=final["plan_key"]`. The CLI builds `CvStore(settings.cvs_cache)` and prints the reuse:

```python
    reused = ", reused" if result.reused else ""
    typer.echo(f"wrote {out}  ({pages} page{'s' if pages != 1 else ''}{trimmed}{reused})")
```

- [ ] **Step 5: Prove it from the CLI**

Append to `core/tests/test_cli_cv.py`:

```python
def test_a_second_identical_run_reports_reuse(tmp_path: Path, seeded_cache: Path) -> None:
    """Catches a CLI that builds a store but never passes it, which would make
    every run pay full price with no visible difference."""
    args = [
        "cv", str(EXAMPLE_DIR / "roles/strong-match.txt"),
        "--out", str(tmp_path / "cv.pdf"),
        "--data-dir", str(EXAMPLE_DIR),
        "--cache-dir", str(tmp_path / "cache"),
        "--fake", "--in-memory", "--no-telemetry",
    ]

    first = runner.invoke(app, args)
    second = runner.invoke(app, args)

    assert first.exit_code == 0, first.output
    assert "reused" not in first.output
    assert second.exit_code == 0, second.output
    assert "reused" in second.output
```

- [ ] **Step 6: Run the tests, the suite, lint, type-check, commit**

```bash
cd core && uv run pytest tests/test_compose_graph.py tests/test_cli_cv.py tests/test_render_loop.py -v && uv run pytest -q
cd core && uv run ruff check . && uv run ruff format --check . && uv run mypy
git add core/src/lazyapply_core/compose/ core/src/lazyapply_core/cli/cv.py core/tests/
git commit -m "feat(compose): reuse a stored CV on an exact plan_key match

The stored PDF is returned byte for byte, not re-rendered: the model is not a
pure function of its input, so the cache is the source of truth for what the
CV says. persist runs after coverage, so a failed run stores nothing."
```

- [ ] **Step 7: Prove it with real money, twice**

```bash
cd core
rm -rf ../.cache/cvs ../.cache/bullets
time uv run lazyapply cv ../data/example/roles/strong-match.txt --out /tmp/cold.pdf --data-dir ../data/example --in-memory
time uv run lazyapply cv ../data/example/roles/strong-match.txt --out /tmp/warm.pdf --data-dir ../data/example --in-memory
uv run lazyapply cost
cmp /tmp/cold.pdf /tmp/warm.pdf && echo "byte-identical"
```

Expected: the second run reports `reused`, finishes far faster, adds nothing to `lazyapply cost`, and produces an identical file. Record both timings and both costs — they go in the README in Task 30.

---

## REVIEW GATE — end of slice 8

Stop. Walk the user through:

1. `.cache/bullets/` and `.cache/cvs/` — open the files, read a manifest.
2. Why reuse is exact hash equality and not an 85% similarity threshold: the three reasons in `compose/keys.py`, with Phase 1's own measured numbers.
3. Why only *verified* bullets are cached.
4. The two timings and two costs from Step 7.

Then stop.

---

# Slice 9 — Measured, and written down

Two tasks. The numbers are the deliverable that makes this read as engineering rather than as API calling.

### Task 29: CV evals

**Files:**
- Create: `core/src/lazyapply_core/evals/cv.py`
- Modify: `core/evals/golden.yaml` (a `cv_cases:` section)
- Modify: `core/src/lazyapply_core/evals/golden.py` (load it)
- Modify: `core/src/lazyapply_core/cli/eval.py`, `core/src/lazyapply_core/cli/_eval_print.py`
- Test: `core/tests/test_eval_cv.py`, `core/tests/test_golden.py`, `core/tests/test_cli_eval.py`

**Interfaces:**
- Produces:
  - `GoldenCvCase(role: str, expect_page_count: int, expect_covered: tuple[str, ...])`
  - `CvMetrics(fact_violations, covered, expected_covered, page_count, cache_hits, cache_total, cold_cost, warm_cost)`
  - `run_cv_evals(cases, *, settings, composer, ...) -> tuple[CvMetrics, ...]`
  - `lazyapply eval --cv`

- [ ] **Step 1: Label the cases**

Append to `core/evals/golden.yaml`:

```yaml
# ---------------------------------------------------------------------
# CV cases. Separate from the fit cases above because they label a
# different artefact: what must appear on the page, not what must be
# retrieved for it. Only GENERATE postings appear here -- the others
# produce no CV by design.
#
# Most of these are assertions rather than scores. A non-zero
# fact_violations count is a bug, not a number to improve.
# ---------------------------------------------------------------------
cv_cases:
  - role: strong-match.txt
    expect_page_count: 1
    expect_covered:
      - react_production
      - typescript
      - api_design
      - nodejs_services
      - postgres_data_modelling
      - realtime_browser
      - performance_work
      - architecture_ownership
    note: >
      every must-have the fit case labels strong or partial. A CV that omits
      one of these is a CV the GENERATE verdict does not justify.
```

Check the ids against the fit case above it — `expect_covered` must list exactly the must-haves whose labelled `status` is `strong` or `partial`. If a must-have is labelled `none`, it does not belong here.

- [ ] **Step 2: Write the failing test**

Create `core/tests/test_eval_cv.py`:

```python
"""CV evaluation.

As in Phase 1, most metrics here are assertions rather than judgments: a
non-zero fact-violation count is a bug, not a score to improve. Everything
runs offline through the fake composer, so the suite measures the pipeline
rather than the model.
"""

from pathlib import Path
from typing import Any

from lazyapply_core.evals.cv import CvMetrics, evaluate_cv
from lazyapply_core.evals.golden import load_golden


class TestLabels:
    def test_cv_cases_load_from_the_golden_set(self) -> None:
        """Catches a loader that ignores the new section, which would make
        every CV metric silently measure nothing."""
        golden = load_golden()
        assert golden.cv_cases
        assert golden.cv_cases[0].expect_page_count == 1

    def test_an_unknown_field_in_a_cv_case_is_refused(self, tmp_path: Path) -> None:
        """The golden set is the one thing in this project that cannot be
        regenerated, so a typo must fail by name. Catches a permissive
        loader, where `expect_page_counts: 1` would silently default to
        something else."""
        import pytest

        from lazyapply_core.evals.golden import GoldenError

        path = tmp_path / "golden.yaml"
        path.write_text(
            "version: 1\ncases: []\ncv_cases:\n  - role: r.txt\n    expect_pages: 1\n"
        )

        with pytest.raises(GoldenError, match="expect_pages"):
            load_golden(path)


class TestMetrics:
    def test_a_clean_run_reports_zero_fact_violations(
        self, content_fixtures: dict[str, Any], tmp_path: Path
    ) -> None:
        """The headline metric. Catches a metric wired to count something
        else -- a zero that means "nothing was checked" rather than "nothing
        was wrong"."""
        metrics = _run(content_fixtures, tmp_path)
        assert metrics.fact_violations == 0

    def test_coverage_is_reported_against_the_labels(
        self, content_fixtures: dict[str, Any]
    ) -> None:
        """"100% of met must-haves represented." Catches a metric that counts
        bullets, which would read as full coverage on a page that answers one
        requirement eight times."""
        metrics = _run(content_fixtures, Path("/tmp"))
        assert metrics.expected_covered > 0
        assert metrics.covered <= metrics.expected_covered

    def test_the_page_count_is_measured_not_assumed(
        self, content_fixtures: dict[str, Any], tmp_path: Path
    ) -> None:
        assert _run(content_fixtures, tmp_path).page_count == 1

    def test_the_second_run_reports_a_full_cache_hit_rate(
        self, content_fixtures: dict[str, Any], tmp_path: Path
    ) -> None:
        """"Cache hit rate on a second run: 100%." Catches a metric computed
        from one run, which can only ever report 0%."""
        metrics = _run(content_fixtures, tmp_path, runs=2)
        assert metrics.cache_hits == metrics.cache_total
        assert metrics.cache_total > 0


def _run(fixtures: dict[str, Any], cache_root: Path, *, runs: int = 1) -> CvMetrics:
    """Evaluate the strong-match case offline, ``runs`` times."""
    from lazyapply_core.compose.cache import BulletCache
    from lazyapply_core.compose.fake import FakeComposer
    from lazyapply_core.compose.store import CvStore

    metrics = None
    cache, store = BulletCache(cache_root / "bullets"), CvStore(cache_root / "cvs")
    for _ in range(runs):
        metrics = evaluate_cv(
            report=fixtures["report"],
            role=fixtures["role"],
            profile=fixtures["profile"],
            evidence={ev.evidence_id: ev for ev in fixtures["by_id"].values()},
            expect_covered=tuple(
                m.requirement_id for m in fixtures["report"].matches if m.evidence_ids
            ),
            composer=FakeComposer(),
            cache=cache,
            store=store,
            model_id="claude-haiku-4-5",
        )
    assert metrics is not None
    return metrics
```

- [ ] **Step 3: Run it to verify it fails**

```bash
cd core && uv run pytest tests/test_eval_cv.py -v
```

Expected: collection error — `No module named 'lazyapply_core.evals.cv'`.

- [ ] **Step 4: Load the new section**

In `core/src/lazyapply_core/evals/golden.py`, add:

```python
_CV_FIELDS = frozenset({"role", "expect_page_count", "expect_covered", "note"})


@dataclass(frozen=True)
class GoldenCvCase:
    """One posting, and what its CV must carry.

    A different labelling job from ``GoldenCase``: that one says what should
    be *retrieved*, this one says what must reach the *page*. Keeping them
    apart means a retrieval label and a CV label can disagree, which is
    information rather than a conflict.
    """

    role: str
    expect_page_count: int
    expect_covered: frozenset[str]
    note: str | None = None
```

```python
def _cv_case(entry: dict[str, Any]) -> GoldenCvCase:
    role = str(entry.get("role", "(unnamed)"))
    unknown = sorted(set(entry) - _CV_FIELDS)
    if unknown:
        raise GoldenError(f"{role}: unknown cv_case field(s): {', '.join(unknown)}")
    ...
```

Strict on unknown fields, for the reason the module docstring already gives: these labels cannot be regenerated, so a typo must fail here by name rather than default silently. Add `cv_cases: tuple[GoldenCvCase, ...] = ()` to `GoldenSet` and populate it in `load_golden`.

- [ ] **Step 5: Write the metrics**

Create `core/src/lazyapply_core/evals/cv.py`. It composes a CV offline and reports, per case:

```python
@dataclass(frozen=True)
class CvMetrics:
    """What one CV case measured.

    Four assertions and two numbers, which is the split the design asks for:

    - ``fact_violations`` must be 0. Non-zero is a bug, not a score.
    - ``covered`` / ``expected_covered`` must be equal.
    - ``page_count`` must be 1.
    - ``cache_hits`` / ``cache_total`` must be equal on a second run.
    - ``cold_cost`` and ``warm_cost`` are reported, not targeted. Cost is a
      consequence of the design, and a target would invite tuning the one
      number that should fall out of the others.
    """

    role: str
    fact_violations: int
    covered: int
    expected_covered: int
    page_count: int
    cache_hits: int
    cache_total: int
    cold_cost: float
    warm_cost: float
```

`evaluate_cv` runs `compose_cv`, counts `ViolationKind` members in the content category against the composed bullets, intersects `expect_covered` with the requirement ids the page's bullets answer, and reads the two costs out of the telemetry log for the run ids it created. Keep it under 200 lines; if it grows past that, split the cost reading into `evals/cv_cost.py`.

> **Why the evals go through `FakeComposer` by default.** The metrics measure the *pipeline* — does verification catch things, does the cache hit, does the page fit — and those are properties of code. Prose quality is the one metric that needs the real model, and it is the one deferred (see the Amendments table). `lazyapply eval --cv --real` may run against Claude for a spot check; it is not the default, because a default that costs money is a default nobody runs.

- [ ] **Step 6: Add the flag**

In `core/src/lazyapply_core/cli/eval.py`, add `--cv` (and `--real`), and in `_eval_print.py` a block that prints the metrics as a small table with a ✓ or ✗ per assertion. Follow the existing printer's shape — read it first.

- [ ] **Step 7: Run it**

```bash
cd core && uv run pytest tests/test_eval_cv.py tests/test_golden.py tests/test_cli_eval.py -v && uv run pytest -q
cd core && uv run lazyapply eval --cv --data-dir ../data/example --fake --in-memory
```

Expected: every assertion ✓, both costs $0.00 on the fake path.

- [ ] **Step 8: Lint, type-check, commit**

```bash
cd core && uv run ruff check . && uv run ruff format --check . && uv run mypy
git add core/src/lazyapply_core/evals/ core/evals/golden.yaml core/src/lazyapply_core/cli/ core/tests/
git commit -m "feat(evals): CV cases -- fact violations, coverage, pages, cache

Four assertions and two reported numbers. A non-zero fact-violation count is
a bug, not a score to improve."
```

### Task 30: The README, and the diagram

**Files:**
- Modify: `README.md`
- Modify: `docs/phase-2-design.md` (mark the two deferrals)
- Create: `docs/diagrams/compose.svg` (+ light/dark variants, via `docs/diagrams/build.py`)

- [ ] **Step 1: Collect the numbers**

```bash
cd core
rm -rf ../.cache/cvs ../.cache/bullets
time uv run lazyapply cv ../data/example/roles/strong-match.txt --out /tmp/cold.pdf --data-dir ../data/example --in-memory
time uv run lazyapply cv ../data/example/roles/strong-match.txt --out /tmp/warm.pdf --data-dir ../data/example --in-memory
uv run lazyapply cost
uv run lazyapply eval --data-dir ../data/example
uv run lazyapply eval --cv --data-dir ../data/example --fake --in-memory
uv run pytest -q | tail -1
```

Write every number down. They are the deliverable.

- [ ] **Step 2: Draw the graph**

Extend `docs/diagrams/build.py` with a `compose` diagram showing the twelve-node graph as shipped — the two cycles, the reuse short-circuit, and which three nodes call a model. Follow that script's existing token pattern (values in Python, `var(--token)` in the stylesheet, `KeyError` on an unknown token), and emit the same light/dark/default trio as the existing diagrams.

Draw it from the shipped code, not from the design doc: the graph differs from the design's diagram in two places that are worth showing honestly — the gate lives outside the graph, and the trim cycle lives inside `render.loop` rather than as graph edges.

- [ ] **Step 3: Write the README section**

Add a Phase 2 section covering:

- **What it does.** `lazyapply cv role.txt` → a tailored one-page PDF, from a GENERATE verdict only.
- **The rule.** The model writes prose; code owns the facts and the layout. Then the six content checks and the four layout checks, as a table.
- **The measured numbers** from Step 1: cold cost, warm cost, cold time, warm time, test count and runtime, the CV eval assertions.
- **The two deferrals**, with the reasons from the Amendments table at the top of this plan. A design doc with an unbuilt feature and no note is a design doc that lies; a note saying why is a decision.
- **The diagram** from Step 2.

Keep the voice the rest of the README has: what was decided, and why, with the number that settled it.

- [ ] **Step 4: Mark the deferrals in the design doc**

In `docs/phase-2-design.md`, add a `> **Deferred.**` note under the manifest JSON block (for `requirement_vector` and the similarity prompt) and under the Evaluation table's prose-quality row. Each note gives the reason and points at this plan.

- [ ] **Step 5: Commit**

```bash
git add README.md docs/phase-2-design.md docs/diagrams/
git commit -m "docs: Phase 2 -- measured numbers, the shipped graph, two deferrals

The diagram is drawn from the code rather than the design, so the two places
they differ are visible: the gate is outside the graph, and the trim cycle
lives inside render.loop."
```

---

## REVIEW GATE — end of slice 9, end of Phase 2

Stop. Read the README section with the user, open the diagram, and compare the measured numbers against the design's targets. Then decide together whether to:

- pick up either deferral (the similarity prompt needs labelled role pairs; the prose judge needs a rubric),
- tighten `position_key` to normalise requirement *text* rather than ids (the known limit carried from slice 4 — cost, never correctness),
- remove `verdict._align`'s last-wins dedupe, which is a latent silent collapse flagged since Phase 1,
- or start Phase 3.

---

## After this plan

| Carried forward | Why it was left |
|---|---|
| `position_key` normalises requirement *ids*, not prose | Extraction assigns the ids, so two postings wording a requirement differently already differ before normalisation runs. Costs cache hits, never correctness. |
| `verdict._align` deduplicates by last-wins, silently | Pre-dates the verifier's collapse. Harmless today because the verifier now returns a canonical judgment, but it is a second, weaker notion of the same rule. |
| Suite requires macOS + Arial | `PAGEFUL = 45` and a wrap-width test pin machine-specific measurements. A CI run on Linux needs a font-availability skip first. |
| Employment evidence with no `company:` hard-fails in `build_plan` | The refusal is right; it belongs in the parser, where the message can name the file. |
| `requirement_vector` + the similarity prompt | Deferred — see the Amendments table. |
| LLM-judge prose quality | Deferred — see the Amendments table. |

---

## Self-review

Run against the spec before dispatching Task 15.

**Spec coverage.** Every row of `docs/phase-2-design.md`'s build order for slices 5–9 maps to a task: slice 5 → Tasks 15–19, slice 6 → Tasks 20–21, slice 7 → Tasks 22–25, slice 8 → Tasks 26–28, slice 9 → Tasks 29–30. Every check in the Verification tables maps to a task: citations and coverage → 22, numbers/terms/durations → 23, hard facts → 24 (both links). Every cache directory maps to a task: `bullets/` → 26, `cvs/` + manifest → 27, reuse → 28. Two spec items are deferred with stated reasons and are named in the README (Task 30).

**Known deviations from the spec, each deliberate and documented in the task that makes it:**

| Spec says | Plan does | Why |
|---|---|---|
| twelve nodes including `gate`, `trim`, `measure` | gate in `pipeline`; trim and measure inside `render.loop`, one `render` node | both predate the graph and are tested without it; a first node that can end the run makes every later node's state optional |
| `BUDGET` has `project_what` / `project_how` with no carrier | `CvBullet.budget`, assigned by code | amendment B |
| `manifest.requirement_vector` | absent | deferred, with reason |
| prose quality via LLM judge | absent | deferred, with reason |

**Placeholder scan.** One function in this plan is described rather than written out: `evaluate_cv` in Task 29, Step 5. Its exact shape depends on the telemetry reader's current signature, so the implementer reads `telemetry/report.py` first; the dataclass it returns *is* written out in full, and so are every one of its tests. Two tasks say "read the existing file first and reuse its helper" rather than restating code that already exists — Task 21 (`tests/test_claude_evaluator.py`'s fake client) and Task 29, Step 6 (`cli/_eval_print.py`'s printer). Both are deliberate: restating a helper invites a second, divergent copy.

**Type consistency.** `Composer.write_position` takes `(position, *, evidence, profile, role)` in Tasks 16, 18, 21 and in both graph call sites. `write_summary` takes `(bullets, *, role, profile)` in all four. `verify_content` gains `profile` (Task 24) and `content` (Task 24) after Tasks 22–23 define it — the tasks that add them also say to update the earlier tests. `build_content(plan, *, bullets, summary)` is called identically in Task 17's tests, Task 19's graph and Task 17's conftest fixture. `position_key(position, *, by_id, model_id, prompt_version=...)` and `plan_key(plan, *, by_id, model_id, ...)` are called with the shipped slice-4 signatures throughout.
