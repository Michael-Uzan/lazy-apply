# CV Composer Foundation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Produce a real one-page PDF of the user's CV template from `profile.json`, with page-budget verification, a ranked trim loop, and a computed selection plan — before any model call exists.

**Architecture:** Four slices, all pure code. Evidence gains a project shape so projects are retrievable and citable. Layout constants transcribed from the `.docx` live in Python and are injected into a Jinja stylesheet, so the trim loop and the renderer cannot disagree about line height. The renderer's input is a `CvContent` view-model that knows nothing about `FitReport`, which is what lets the PDF exist two slices before the composer does.

**Tech Stack:** Python 3.12, pydantic v2, Jinja2, WeasyPrint, typer, pytest, ruff, mypy strict.

**Spec:** `docs/phase-2-design.md`

## Global Constraints

- Target ~200 lines per source file. Split before a file sprawls.
- `domain/` imports nothing from sibling packages and touches no network or disk.
- Every new pure function is written test-first: failing test, watch it fail, minimal implementation, watch it pass, commit.
- `ruff check`, `ruff format --check` and `mypy` (strict, `files = ["src/lazyapply_core"]`) must pass before every commit. Run from `core/`.
- The whole suite stays offline: no API key, no Qdrant, no network. Current baseline is 451 tests in under 2 seconds.
- Layout numbers appear in exactly one place, `compose/layout.py`, transcribed from `docs/cv-template/cv_template.docx`. Never duplicated into CSS by hand.
- Real career data stays gitignored. Anything committed goes in `data/example/`.
- Commit at the end of every task. Review gate at the end of every slice.

---

## File Structure

| File | Responsibility |
|---|---|
| `core/src/lazyapply_core/domain/links.py` | `Link`, shared by `profile.py` and `evidence.py` without a cycle |
| `core/src/lazyapply_core/domain/evidence.py` | gains `EvidenceKind`, `kind`, `name`, `links`, `position_id`, `context` |
| `core/src/lazyapply_core/domain/cv.py` | `CvBullet`, `CvEntry`, `CvContent` — the renderer's input contract |
| `core/src/lazyapply_core/domain/plan.py` | `PlanEntry`, `PositionPlan`, `SelectionPlan` |
| `core/src/lazyapply_core/ingest/parser.py` | parses `kind: project` front matter |
| `core/src/lazyapply_core/compose/layout.py` | constants from the docx + derived page arithmetic |
| `core/src/lazyapply_core/compose/plan.py` | select, group, rank, `position_key`, `plan_key` |
| `core/src/lazyapply_core/compose/render/assemble.py` | `Profile` + `CvContent` → HTML via Jinja |
| `core/src/lazyapply_core/compose/render/weasy.py` | HTML → PDF bytes, page count, box geometry |
| `core/src/lazyapply_core/compose/render/trim.py` | drop the highest-ranked bullet |
| `core/src/lazyapply_core/compose/verify/layout.py` | page count, line budgets, link annotations |
| `core/src/lazyapply_core/templates/cv.html.j2` | document structure |
| `core/src/lazyapply_core/templates/cv.css.j2` | print stylesheet, values injected from `layout.py` |
| `core/src/lazyapply_core/cli/cv.py` | `lazyapply cv --preview`, `lazyapply plan` |

---

# Slice 1 — Project evidence shape

Evidence is company-scoped today. Projects need a name, a period and links so
that Lazy Apply itself can be cited against an LLM/RAG requirement.

### Task 1: Extract `Link` into its own module

`profile.py` already imports `YearMonth` and `EndDate` from `evidence.py`. If
`evidence.py` imports `Link` from `profile.py`, that is a circular import. Move
the type to a module both can depend on.

**Files:**
- Create: `core/src/lazyapply_core/domain/links.py`
- Modify: `core/src/lazyapply_core/domain/profile.py`
- Modify: `core/src/lazyapply_core/domain/__init__.py`
- Test: `core/tests/test_domain.py`

**Interfaces:**
- Consumes: nothing
- Produces: `Link(label: str, url: HttpUrl)`, importable from both
  `lazyapply_core.domain.links` and `lazyapply_core.domain`

- [ ] **Step 1: Write the failing test**

Append to `core/tests/test_domain.py`:

```python
def test_link_is_importable_without_profile() -> None:
    """Evidence needs Link too, and profile.py already imports from evidence.py."""
    from lazyapply_core.domain.links import Link

    link = Link(label="Code", url="https://github.com/Michael-Uzan/lazy-apply")
    assert link.label == "Code"
    assert str(link.url).startswith("https://github.com/")
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd core && uv run pytest tests/test_domain.py::test_link_is_importable_without_profile -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'lazyapply_core.domain.links'`

- [ ] **Step 3: Write minimal implementation**

Create `core/src/lazyapply_core/domain/links.py`:

```python
"""A labelled URL.

Lives in its own module because both ``profile`` and ``evidence`` need it, and
``profile`` already imports date types from ``evidence``. One more edge in the
other direction would be a cycle.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, HttpUrl


class Link(BaseModel):
    model_config = ConfigDict(frozen=True)

    label: str
    url: HttpUrl
```

In `core/src/lazyapply_core/domain/profile.py`, delete the local `Link` class
and replace it with an import placed with the other imports:

```python
from lazyapply_core.domain.links import Link
```

Add `Link` to that module's `__all__` if it has one; if not, leave it — the
re-export happens through `domain/__init__.py`, which already lists `Link`.
Change `domain/__init__.py` to import it from the new home:

```python
from lazyapply_core.domain.links import Link
from lazyapply_core.domain.profile import Education, Position, Profile
```

- [ ] **Step 4: Run the full suite to verify nothing broke**

Run: `cd core && uv run pytest -q && uv run ruff check . && uv run ruff format --check . && uv run mypy`
Expected: all pass, 452 tests

- [ ] **Step 5: Commit**

```bash
git add core/src/lazyapply_core/domain/ core/tests/test_domain.py
git commit -m "refactor: move Link to its own domain module

Evidence needs Link for project URLs, and profile.py already imports
date types from evidence.py. Importing the other way would be a cycle,
so the type moves to a module both can depend on."
```

### Task 2: Add the project shape to `Evidence`

**Files:**
- Modify: `core/src/lazyapply_core/domain/evidence.py`
- Modify: `core/src/lazyapply_core/domain/__init__.py`
- Test: `core/tests/test_domain.py`

**Interfaces:**
- Consumes: `Link` from Task 1
- Produces:
  - `EvidenceKind.EMPLOYMENT` / `EvidenceKind.PROJECT`
  - `Evidence.kind: EvidenceKind` (default `EMPLOYMENT`)
  - `Evidence.name: str | None` — the project name; `None` for employment
  - `Evidence.links: tuple[Link, ...]`
  - `Evidence.position_id: str` — slug of the context, set by the parser
  - `Evidence.context: str | None` — property returning the employer or project name

- [ ] **Step 1: Write the failing test**

Append to `core/tests/test_domain.py`:

```python
class TestEvidenceKind:
    def test_employment_is_the_default(self, evidence: Evidence) -> None:
        from lazyapply_core.domain import EvidenceKind

        assert evidence.kind is EvidenceKind.EMPLOYMENT

    def test_employment_context_is_the_company(self, evidence: Evidence) -> None:
        assert evidence.context == "Northwind Trading"

    def test_project_context_is_the_project_name(self) -> None:
        from lazyapply_core.domain import EvidenceKind, Link

        project = Evidence(
            evidence_id="ev_lazy-apply__grounded-rag-fit-engine",
            title="Grounded RAG fit engine",
            body="Built a citation-verified retrieval pipeline.",
            composed_text="Lazy Apply — Grounded RAG fit engine\nBuilt a pipeline.",
            content_hash="abcdef0123456789",
            kind=EvidenceKind.PROJECT,
            name="Lazy Apply",
            links=(Link(label="Code", url="https://github.com/Michael-Uzan/lazy-apply"),),
            position_id="lazy-apply",
            tags=("rag", "qdrant"),
            source_file="evidence/lazy-apply.md",
        )
        assert project.context == "Lazy Apply"
        assert project.company is None
        assert project.links[0].label == "Code"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd core && uv run pytest tests/test_domain.py::TestEvidenceKind -v`
Expected: FAIL with `ImportError: cannot import name 'EvidenceKind'`

- [ ] **Step 3: Write minimal implementation**

In `core/src/lazyapply_core/domain/evidence.py`, add after the imports:

```python
from enum import StrEnum

from lazyapply_core.domain.links import Link


class EvidenceKind(StrEnum):
    """What a block of evidence belongs to.

    Both kinds are retrieved, matched and cited identically. The distinction
    exists because they render differently on a CV: employment carries a job
    title, a project carries links.
    """

    EMPLOYMENT = "employment"
    PROJECT = "project"
```

Add these fields to `Evidence`, beside the existing `company` / `role` block:

```python
    kind: EvidenceKind = EvidenceKind.EMPLOYMENT

    name: str | None = None
    """Project name. ``None`` for employment, where the company is the label."""

    links: tuple[Link, ...] = ()
    """Code / App URLs for a project. Rendered verbatim, never generated."""

    position_id: str = ""
    """Slug of the context, e.g. "northwind" or "lazy-apply".

    Computed by the parser rather than derived here, because slugging lives in
    ``ingest`` and ``domain`` imports nothing from its siblings. It groups
    bullets on the CV and keys the bullet cache, so it must be stable across
    runs for the same reason evidence ids are readable.
    """

    @property
    def context(self) -> str | None:
        """The label this block appears under: an employer or a project."""
        return self.name if self.kind is EvidenceKind.PROJECT else self.company
```

Export `EvidenceKind` from `domain/__init__.py` — add it to both the
`from lazyapply_core.domain.evidence import (...)` list and `__all__`,
keeping both alphabetised.

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd core && uv run pytest tests/test_domain.py -v && uv run mypy`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add core/src/lazyapply_core/domain/ core/tests/test_domain.py
git commit -m "feat: evidence can describe a project, not only employment

Projects flow through the same retrieve, match and cite path as
employment evidence, which is what lets Lazy Apply be cited as evidence
against an LLM/RAG requirement."
```

### Task 3: Parse `kind: project` front matter

**Files:**
- Modify: `core/src/lazyapply_core/ingest/parser.py`
- Test: `core/tests/test_parser.py`

**Interfaces:**
- Consumes: `EvidenceKind`, `Evidence.name`, `.links`, `.position_id` from Task 2
- Produces: `parse_evidence` sets all four; `ParseError` on a project without a
  `name`, on an unknown `kind`, and on a malformed `links` mapping

- [ ] **Step 1: Write the failing test**

Append to `core/tests/test_parser.py`:

```python
PROJECT_DOC = dedent("""\
    ---
    kind: project
    name: Lazy Apply
    start: 2026-11
    end: present
    links:
      Code: https://github.com/Michael-Uzan/lazy-apply
      App: https://lazy-apply.vercel.app
    ---

    ## Grounded RAG fit engine
    tags: [rag, qdrant, voyage]

    Built a citation-verified retrieval pipeline over hand-authored evidence.
    """)


class TestProjectEvidence:
    def parse_project(self):
        return parse_evidence(PROJECT_DOC, source_file="evidence/lazy-apply.md")

    def test_kind_is_project(self) -> None:
        from lazyapply_core.domain import EvidenceKind

        assert self.parse_project()[0].kind is EvidenceKind.PROJECT

    def test_name_replaces_company(self) -> None:
        ev = self.parse_project()[0]
        assert ev.name == "Lazy Apply"
        assert ev.company is None
        assert ev.context == "Lazy Apply"

    def test_links_are_parsed_in_order(self) -> None:
        links = self.parse_project()[0].links
        assert [link.label for link in links] == ["Code", "App"]
        assert str(links[0].url) == "https://github.com/Michael-Uzan/lazy-apply"

    def test_project_name_leads_the_composed_text(self) -> None:
        """The embedded text folds in the context, so a project matches on its name."""
        assert self.parse_project()[0].composed_text.startswith(
            "Lazy Apply — Grounded RAG fit engine"
        )

    def test_position_id_is_the_slugged_context(self) -> None:
        assert self.parse_project()[0].position_id == "lazy-apply"

    def test_employment_position_id_is_the_slugged_company(self) -> None:
        assert parse()[0].position_id == "northwind-trading"


class TestProjectErrors:
    def test_project_without_a_name_is_rejected(self) -> None:
        doc = PROJECT_DOC.replace("name: Lazy Apply\n", "")
        with pytest.raises(ParseError, match="project .* needs a 'name'"):
            parse_evidence(doc, source_file="evidence/lazy-apply.md")

    def test_unknown_kind_is_rejected(self) -> None:
        doc = PROJECT_DOC.replace("kind: project", "kind: hobby")
        with pytest.raises(ParseError, match="unknown kind 'hobby'"):
            parse_evidence(doc, source_file="evidence/lazy-apply.md")

    def test_malformed_links_are_rejected(self) -> None:
        doc = PROJECT_DOC.replace("https://lazy-apply.vercel.app", "not-a-url")
        with pytest.raises(ParseError, match="invalid link 'App'"):
            parse_evidence(doc, source_file="evidence/lazy-apply.md")
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd core && uv run pytest tests/test_parser.py::TestProjectEvidence -v`
Expected: FAIL — `kind` is `EvidenceKind.EMPLOYMENT`, `name` is `None`

- [ ] **Step 3: Write minimal implementation**

In `core/src/lazyapply_core/ingest/parser.py`, add to the imports:

```python
from pydantic import TypeAdapter, ValidationError

from lazyapply_core.domain import EndDate, Evidence, EvidenceKind, Link, YearMonth, make_evidence_id

_HTTP_URL = TypeAdapter(Link)
```

Add two helpers:

```python
def _read_kind(meta: dict[str, Any], source_file: str) -> EvidenceKind:
    raw = meta.get("kind")
    if raw is None:
        return EvidenceKind.EMPLOYMENT
    try:
        return EvidenceKind(str(raw))
    except ValueError as exc:
        allowed = ", ".join(k.value for k in EvidenceKind)
        raise ParseError(f"{source_file}: unknown kind {str(raw)!r} (expected one of: {allowed})") from exc


def _read_links(meta: dict[str, Any], source_file: str) -> tuple[Link, ...]:
    """Parse the ``links:`` mapping, preserving author order.

    Order is the author's call — "Code" before "App" reads better than
    alphabetical — so the YAML mapping order is kept rather than sorted.
    """
    raw = meta.get("links")
    if raw is None:
        return ()
    if not isinstance(raw, dict):
        raise ParseError(f"{source_file}: 'links' must be a mapping of label to URL")

    links: list[Link] = []
    for label, url in raw.items():
        try:
            links.append(Link(label=str(label), url=str(url)))
        except ValidationError as exc:
            raise ParseError(f"{source_file}: invalid link {str(label)!r}: {url!r}") from exc
    return tuple(links)
```

Rewrite `_build` so the context drives both composition and `position_id`:

```python
def _build(
    title: str,
    raw: str,
    *,
    meta: dict[str, Any],
    file_slug: str,
    source_file: str,
) -> Evidence:
    tags = _extract_tags(raw)
    prose = _TAGS_LINE.sub("", raw).strip()
    if not prose:
        raise ParseError(f"{source_file}: block '{title}' has an empty body")

    try:
        title_slug = slugify(title)
    except ValueError as exc:
        raise ParseError(f"{source_file}: {exc}") from exc

    kind = _read_kind(meta, source_file)
    company = _as_str(meta.get("company"))
    name = _as_str(meta.get("name"))

    if kind is EvidenceKind.PROJECT and not name:
        raise ParseError(f"{source_file}: project evidence needs a 'name' in its front matter")

    context = name if kind is EvidenceKind.PROJECT else company
    composed = _compose(context=context, title=title, tags=tags, prose=prose)

    return Evidence(
        evidence_id=make_evidence_id(file_slug, title_slug),
        title=title,
        body=prose,
        composed_text=composed,
        content_hash=content_hash(composed),
        kind=kind,
        company=company,
        name=name,
        links=_read_links(meta, source_file),
        position_id=slugify(context) if context else file_slug,
        role=_as_str(meta.get("role")),
        start=_validate(_YEAR_MONTH, meta.get("start"), "start", source_file),
        end=_validate(_END_DATE, meta.get("end"), "end", source_file),
        tags=tags,
        source_file=source_file,
    )
```

Rename `_compose`'s parameter from `company` to `context` — the body is
otherwise unchanged:

```python
def _compose(*, context: str | None, title: str, tags: tuple[str, ...], prose: str) -> str:
    """Build the text that actually gets embedded.

    Requirement queries are terse ("5+ years of React"), so the context — an
    employer or a project name — and the tags are folded in. Prose alone
    matches them poorly.
    """
    headline = f"{context} — {title}" if context else title
    lines = [headline]
    if tags:
        lines.append(f"tags: {', '.join(tags)}")
    lines.append(prose)
    return "\n".join(lines)
```

Delete the now-unused `_HTTP_URL = TypeAdapter(Link)` line if you added it —
`Link(...)` is constructed directly.

- [ ] **Step 4: Run the full suite**

Run: `cd core && uv run pytest -q && uv run ruff check . && uv run ruff format --check . && uv run mypy`
Expected: PASS. Existing parser tests still pass because `kind` defaults to
`EMPLOYMENT` and `context` falls back to `company`.

- [ ] **Step 5: Commit**

```bash
git add core/src/lazyapply_core/ingest/parser.py core/tests/test_parser.py
git commit -m "feat: parse project evidence front matter

kind, name and links, with position_id computed from the context.
content_hash already covers composed_text, so changing composition for
projects re-embeds correctly rather than serving a stale vector."
```

### Task 4: Commit an example project and surface the kind in the CLI

**Files:**
- Create: `data/example/evidence/lazy-apply.md`
- Modify: `core/src/lazyapply_core/cli/evidence.py`
- Test: `core/tests/test_cli_evidence.py`

**Interfaces:**
- Consumes: everything from Tasks 2 and 3
- Produces: `lazyapply evidence list` prints a `kind` column

- [ ] **Step 1: Write the failing test**

Append to `core/tests/test_cli_evidence.py`, following the invocation style
already used in that file:

```python
def test_list_marks_project_evidence(example_data_dir) -> None:
    result = runner.invoke(app, ["evidence", "list", "--data-dir", str(example_data_dir)])

    assert result.exit_code == 0
    assert "ev_lazy-apply__" in result.stdout
    assert "project" in result.stdout
```

If `example_data_dir` does not already exist as a fixture in that file, use the
literal path the other tests in the file use for `data/example`.

- [ ] **Step 2: Run test to verify it fails**

Run: `cd core && uv run pytest tests/test_cli_evidence.py::test_list_marks_project_evidence -v`
Expected: FAIL — no such evidence file, and no `kind` column

- [ ] **Step 3: Write minimal implementation**

Create `data/example/evidence/lazy-apply.md`:

```markdown
---
kind: project
name: Lazy Apply
start: 2026-09
end: present
links:
  Code: https://github.com/example/lazy-apply
  App: https://lazy-apply.example.app
---

## Grounded RAG fit engine
tags: [rag, python, qdrant, embeddings, evals]

Built a retrieval pipeline that decides whether a candidate fits a job posting
and cites the evidence behind every judgment. Hard facts are injected verbatim
and never pass through retrieval; the model emits only a per-requirement status,
and a pure function owns the verdict. Measured recall@3 of 0.955 and MRR of
1.000 against a hand-labelled golden set of 21 requirements.

## Offline-testable AI architecture
tags: [python, pytest, protocols, testing]

Put protocol seams behind every external service — embedder, vector store,
extractor, evaluator — each with an offline fake. The whole suite runs in under
two seconds with no API key and no database, which is what made it practical to
unit-test the parts that decide a user-visible outcome.
```

In `core/src/lazyapply_core/cli/evidence.py`, widen the list output:

```python
@app.command("list")
def list_evidence(data_dir: DataDir = None) -> None:
    """List every parsed evidence block."""
    evidence = _load(data_dir)

    width = max(len(ev.evidence_id) for ev in evidence)
    for ev in evidence:
        tags = ", ".join(ev.tags) or "-"
        typer.echo(f"{ev.evidence_id:<{width}}  {ev.kind.value:<10}  {len(ev.body):>5} chars  {tags}")

    files = len({ev.source_file for ev in evidence})
    typer.echo(f"\n{len(evidence)} blocks from {files} file(s)")
```

- [ ] **Step 4: Run the test and inspect the output by eye**

Run: `cd core && uv run pytest tests/test_cli_evidence.py -v`
Expected: PASS

Run: `cd core && uv run lazyapply evidence list --data-dir ../data/example`
Expected: project blocks listed with `project` in the kind column, employment
blocks with `employment`.

- [ ] **Step 5: Commit**

```bash
git add data/example/evidence/lazy-apply.md core/src/lazyapply_core/cli/evidence.py core/tests/test_cli_evidence.py
git commit -m "feat: example project evidence, and show kind in evidence list"
```

> **REVIEW GATE — Slice 1.** Stop. Walk the user through `EvidenceKind`,
> the `context` property, why `position_id` is computed in the parser rather
> than derived in `domain`, and why the `Link` move was necessary. Do not
> start Slice 2 until they have seen it.

---

# Slice 2 — The template renders, with no model

The highest-value slice: the user sees their template as a real PDF before a
single token is spent.

### Task 5: Layout constants and page arithmetic

**Files:**
- Create: `core/src/lazyapply_core/compose/__init__.py` (empty docstring module)
- Create: `core/src/lazyapply_core/compose/layout.py`
- Test: `core/tests/test_layout.py`

**Interfaces:**
- Consumes: nothing
- Produces: `FONT_STACK`, `BODY_PT`, `NAME_PT`, `CONTACT_PT`, `SECTION_PT`,
  `LINE_HEIGHT`, `PAGE`, `MARGIN_IN`, `LINE_PT`, `BUDGET: dict[str, int]`,
  `lines_for(height_pt: float) -> int`

  (As shipped. `PAGE_WIDTH_IN`, `PAGE_HEIGHT_IN`, `USABLE_PT` and `MAX_LINES`
  were planned here and removed in the final review: nothing read them — the
  trim loop measures real boxes rather than predicting them — so their only
  reader was a test asserting the number back. The 55-line derivation they
  encoded is now prose on `BUDGET`. See `docs/phase-2-design.md`.)

- [ ] **Step 1: Write the failing test**

Create `core/tests/test_layout.py`:

```python
"""Page arithmetic derived from the CV template.

These numbers are transcribed from docs/cv-template/cv_template.docx. If the
template changes, these tests are the first thing that should fail.
"""

import pytest

from lazyapply_core.compose import layout


class TestConstants:
    def test_body_text_is_eleven_point_arial(self) -> None:
        assert layout.BODY_PT == 11.0
        assert layout.FONT_STACK.startswith("Arial")

    def test_line_height_matches_the_docx(self) -> None:
        """w:line=276 auto is 276/240 = 1.15."""
        assert layout.LINE_HEIGHT == 1.15

    def test_the_page_is_a4(self) -> None:
        """The stylesheet's @page size comes from here, not from CSS."""
        assert layout.PAGE == "A4"


class TestDerivedBudget:
    def test_one_body_line_is_twelve_point_six_five(self) -> None:
        assert round(layout.LINE_PT, 2) == 12.65

    def test_usable_height_excludes_both_margins(self) -> None:
        assert round(layout.USABLE_PT, 1) == 697.7

    def test_a_page_holds_fifty_five_body_lines(self) -> None:
        assert layout.MAX_LINES == 55


class TestLinesFor:
    def test_an_exact_single_line(self) -> None:
        assert layout.lines_for(layout.LINE_PT) == 1

    def test_rounds_to_the_nearest_whole_line(self) -> None:
        """Renderers return heights a hair off; 2.96 lines is three lines."""
        assert layout.lines_for(layout.LINE_PT * 2.96) == 3

    def test_zero_height_is_zero_lines(self) -> None:
        assert layout.lines_for(0.0) == 0

    def test_negative_height_is_rejected(self) -> None:
        with pytest.raises(ValueError, match="negative"):
            layout.lines_for(-1.0)


class TestSectionBudget:
    def test_every_budgeted_section_is_named(self) -> None:
        assert set(layout.BUDGET) == {
            "summary",
            "bullet",
            "project_what",
            "project_how",
            "hobbies",
        }

    def test_experience_bullets_get_three_lines(self) -> None:
        """The system-design diagram says 3; the docx note says 2. 3 wins,
        and the page budget still leaves roughly eight lines of slack."""
        assert layout.BUDGET["bullet"] == 3
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd core && uv run pytest tests/test_layout.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'lazyapply_core.compose'`

- [ ] **Step 3: Write minimal implementation**

Create `core/src/lazyapply_core/compose/__init__.py`:

```python
"""Phase 2: turning a GENERATE verdict into a one-page PDF CV.

The rule here mirrors Phase 1's. Phase 1: retrieval decides candidacy, the
model decides sufficiency, code owns the verdict. Phase 2: the model writes
prose, code owns the facts and the layout.
"""
```

Create `core/src/lazyapply_core/compose/layout.py`:

```python
"""Layout constants, transcribed from the CV template.

Source of truth: ``docs/cv-template/cv_template.docx``. No code reads that
file — WeasyPrint cannot — so its measurements are transcribed here once and
the stylesheet is rendered from these values.

Python owns the numbers rather than the CSS because the trim loop has to
reason about line heights *before* a render happens. Two copies would drift,
and the drift would be invisible: a CV that fits on screen and overflows in
the PDF.
"""

from __future__ import annotations

# --- Transcribed from the document XML (w:sz is half-points) ---------------
FONT_STACK = "Arial, Helvetica, sans-serif"   # docDefaults/rPrDefault
BODY_PT = 11.0                                 # w:sz=22
NAME_PT = 25.0                                 # w:sz=50
CONTACT_PT = 12.0                              # w:sz=24
SECTION_PT = 13.0                              # w:sz=26
LINE_HEIGHT = 1.15                             # w:line=276 auto -> 276/240

PAGE = "A4"                                    # pgSz 11909 x 16834 twips
MARGIN_IN = 1.0                                # pgMar=1440 twips
PAGE_WIDTH_IN = 8.27                           # pgSz w=11909 twips (A4)
PAGE_HEIGHT_IN = 11.69                         # pgSz h=16834 twips (A4)

_POINTS_PER_INCH = 72.0

# --- Derived ---------------------------------------------------------------
LINE_PT = BODY_PT * LINE_HEIGHT
"""Height of one body line: 12.65pt."""

USABLE_PT = (PAGE_HEIGHT_IN - 2 * MARGIN_IN) * _POINTS_PER_INCH
"""Printable height once both margins are removed: 697.7pt."""

MAX_LINES = int(USABLE_PT // LINE_PT)
"""Body lines that fit on one page: 55."""

BUDGET: dict[str, int] = {
    "summary": 5,
    "bullet": 3,
    "project_what": 2,
    "project_how": 3,
    "hobbies": 1,
}
"""Per-element line budgets declared by the template itself.

``bullet`` is 3 rather than the docx's "no more than 2" note, matching the
system-design diagram. Three employers and one project then spend roughly 47
of the 55 available lines, so the trim loop is a safety net rather than the
primary mechanism.
"""


def lines_for(height_pt: float) -> int:
    """Convert a rendered box height into whole body lines.

    Rounds rather than truncates: a renderer returning 2.96 lines' worth of
    height has laid out three lines, and truncating would silently pass a
    budget the page has already broken.

    Raises:
        ValueError: on a negative height, which means the caller measured the
            wrong box rather than that the element is small.
    """
    if height_pt < 0:
        raise ValueError(f"negative box height: {height_pt}")
    return round(height_pt / LINE_PT)
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd core && uv run pytest tests/test_layout.py -v && uv run mypy`
Expected: PASS, 13 tests

- [ ] **Step 5: Commit**

```bash
git add core/src/lazyapply_core/compose/ core/tests/test_layout.py
git commit -m "feat: layout constants transcribed from the CV template

Python owns the numbers because the trim loop reasons about line
heights before a render exists. The stylesheet is rendered from these
values so the two cannot disagree."
```

### Task 6: The `CvContent` view-model

The renderer must not know about `FitReport` — that is what lets the PDF exist
two slices before the composer does.

**Files:**
- Create: `core/src/lazyapply_core/domain/cv.py`
- Modify: `core/src/lazyapply_core/domain/__init__.py`
- Test: `core/tests/test_domain_cv.py`

**Interfaces:**
- Consumes: `Link` from Task 1
- Produces:
  - `CvBullet(text: str, rank: int)`
  - `CvEntry(label, url, period, detail, links, bullets)`
  - `CvContent(summary, experience, projects, hobbies)`
  - `CvContent.all_bullets` → `tuple[CvBullet, ...]`

- [ ] **Step 1: Write the failing test**

Create `core/tests/test_domain_cv.py`:

```python
"""The renderer's input contract.

CvContent deliberately knows nothing about FitReport or Requirement. The
renderer takes a view-model; whoever builds that view-model owns the
tailoring decisions.
"""

import pytest

from lazyapply_core.domain import CvBullet, CvContent, CvEntry, Link


def entry(label: str, *bullets: tuple[str, int]) -> CvEntry:
    return CvEntry(
        label=label,
        url=None,
        period="2022–present",
        detail="Senior Full-Stack Engineer",
        links=(),
        bullets=tuple(CvBullet(text=text, rank=rank) for text, rank in bullets),
    )


class TestCvBullet:
    def test_rank_zero_is_the_most_important(self) -> None:
        assert CvBullet(text="Shipped it.", rank=0).rank == 0

    def test_negative_rank_is_rejected(self) -> None:
        with pytest.raises(ValueError):
            CvBullet(text="Shipped it.", rank=-1)


class TestCvEntry:
    def test_a_project_entry_carries_links(self) -> None:
        project = CvEntry(
            label="Lazy Apply",
            url=None,
            period="2026",
            detail="",
            links=(Link(label="Code", url="https://example.com/repo"),),
            bullets=(CvBullet(text="Built a RAG pipeline.", rank=0),),
        )
        assert project.links[0].label == "Code"


class TestAllBullets:
    def test_collects_across_experience_and_projects(self) -> None:
        content = CvContent(
            summary="A summary.",
            experience=(entry("Northwind", ("a", 0), ("b", 2)),),
            projects=(entry("Lazy Apply", ("c", 1)),),
            hobbies=None,
        )
        assert [b.text for b in content.all_bullets] == ["a", "b", "c"]

    def test_is_empty_when_there_are_no_entries(self) -> None:
        content = CvContent(summary="A summary.", experience=(), projects=(), hobbies=None)
        assert content.all_bullets == ()
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd core && uv run pytest tests/test_domain_cv.py -v`
Expected: FAIL with `ImportError: cannot import name 'CvBullet'`

- [ ] **Step 3: Write minimal implementation**

Create `core/src/lazyapply_core/domain/cv.py`:

```python
"""What the renderer is handed.

This is a view-model, not a decision. It carries no Requirement, no
FitReport and no evidence ids — only text, labels and a rank. Whoever builds
a CvContent owns the tailoring; the renderer only lays it out.

That separation is what lets the PDF exist before the composer does: slice 2
builds a CvContent from placeholder text and renders a real page.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, HttpUrl

from lazyapply_core.domain.links import Link


class CvBullet(BaseModel):
    """One line of tailored prose, with its importance."""

    model_config = ConfigDict(frozen=True)

    text: str
    rank: int = Field(ge=0)
    """0 is the most important. The trim loop drops the highest rank first,
    so ranking is how a one-page budget is enforced without asking the model
    to be shorter."""


class CvEntry(BaseModel):
    """One employer or one project, with the bullets written for it."""

    model_config = ConfigDict(frozen=True)

    label: str
    """Employer or project name. Verbatim from profile.json."""

    url: HttpUrl | None = None
    """Hyperlink on the label, where the template asks for one."""

    period: str
    """Pre-formatted, e.g. "2022–present". Formatted by code from the
    profile's dates, never written by a model."""

    detail: str
    """Job title for employment; empty for a project, whose links carry it."""

    links: tuple[Link, ...] = ()
    bullets: tuple[CvBullet, ...] = ()


class CvContent(BaseModel):
    """Everything on the page that is not a fixed header or footer."""

    model_config = ConfigDict(frozen=True)

    summary: str
    experience: tuple[CvEntry, ...] = ()
    projects: tuple[CvEntry, ...] = ()
    hobbies: str | None = None

    @property
    def all_bullets(self) -> tuple[CvBullet, ...]:
        """Every bullet on the page, in document order.

        The trim loop needs one flat ranked list; the renderer needs them
        grouped. Both views come from the same data.
        """
        entries = (*self.experience, *self.projects)
        return tuple(bullet for entry in entries for bullet in entry.bullets)
```

Export `CvBullet`, `CvContent` and `CvEntry` from `domain/__init__.py`,
adding them to both the import list and `__all__`, alphabetised.

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd core && uv run pytest tests/test_domain_cv.py -v && uv run mypy`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add core/src/lazyapply_core/domain/ core/tests/test_domain_cv.py
git commit -m "feat: CvContent, the renderer's input contract

Knows nothing about FitReport, which is what lets a real PDF exist two
slices before the composer does."
```

### Task 7: Jinja templates and the HTML assembler

**Files:**
- Create: `core/src/lazyapply_core/templates/cv.html.j2`
- Create: `core/src/lazyapply_core/templates/cv.css.j2`
- Create: `core/src/lazyapply_core/compose/render/__init__.py`
- Create: `core/src/lazyapply_core/compose/render/assemble.py`
- Modify: `core/pyproject.toml` (add `jinja2`, and package the templates)
- Test: `core/tests/test_assemble.py`

**Interfaces:**
- Consumes: `layout` from Task 5, `CvContent` from Task 6, `Profile`
- Produces: `assemble(profile: Profile, content: CvContent) -> str` returning
  a complete HTML document with an embedded stylesheet

- [ ] **Step 1: Write the failing test**

Create `core/tests/test_assemble.py`:

```python
"""Profile + CvContent -> HTML.

Hard facts must appear byte-identically. The assembler is the last place they
can be corrupted before the PDF, so these tests assert on exact strings.
"""

import pytest

from lazyapply_core.compose.render.assemble import assemble
from lazyapply_core.domain import (
    CvBullet,
    CvContent,
    CvEntry,
    Education,
    Link,
    Position,
    Profile,
)


@pytest.fixture
def profile() -> Profile:
    return Profile(
        name="Jane Doe",
        headline="Full-Stack Engineer",
        location="Tel Aviv",
        email="jane@example.com",
        phone="052-5555555",
        links=(Link(label="Github", url="https://github.com/janedoe"),),
        education=(
            Education(
                degree="B.Sc, Computer Science",
                institution="Technion",
                graduated="2018-06",
                url=None,
            ),
        ),
        positions=(
            Position(
                company="Northwind Trading",
                title="Senior Full-Stack Engineer",
                start="2022-03",
                end="present",
                url=None,
            ),
        ),
        stack=("python", "react"),
    )


@pytest.fixture
def content() -> CvContent:
    return CvContent(
        summary="Engineer who ships grounded AI systems.",
        experience=(
            CvEntry(
                label="Northwind Trading",
                url=None,
                period="2022–present",
                detail="Senior Full-Stack Engineer",
                bullets=(CvBullet(text="Rebuilt the trading dashboard.", rank=0),),
            ),
        ),
        projects=(),
        hobbies="Bouldering, long-distance cycling.",
    )


class TestHardFacts:
    def test_name_appears_verbatim(self, profile, content) -> None:
        assert "Jane Doe" in assemble(profile, content)

    def test_phone_and_email_appear_verbatim(self, profile, content) -> None:
        html = assemble(profile, content)
        assert "052-5555555" in html
        assert "jane@example.com" in html

    def test_education_is_rendered_from_the_profile_not_the_content(
        self, profile, content
    ) -> None:
        """Nothing in CvContent describes education. It can only come from
        profile.json, which is exactly the guarantee."""
        assert "B.Sc, Computer Science" in assemble(profile, content)
        assert "Technion" in assemble(profile, content)


class TestTailoredContent:
    def test_summary_is_rendered(self, profile, content) -> None:
        assert "Engineer who ships grounded AI systems." in assemble(profile, content)

    def test_bullets_are_rendered(self, profile, content) -> None:
        assert "Rebuilt the trading dashboard." in assemble(profile, content)

    def test_hobbies_section_is_omitted_when_absent(self, profile, content) -> None:
        without = content.model_copy(update={"hobbies": None})
        assert "Hobbies" not in assemble(profile, without)


class TestStylesheet:
    def test_layout_constants_are_injected(self, profile, content) -> None:
        """The stylesheet is rendered from layout.py, never hand-written."""
        html = assemble(profile, content)
        assert "11.0pt" in html
        assert "Arial" in html

    def test_output_is_a_complete_document(self, profile, content) -> None:
        html = assemble(profile, content)
        assert html.lstrip().startswith("<!doctype html>")
        assert "</html>" in html


class TestEscaping:
    def test_angle_brackets_in_prose_are_escaped(self, profile, content) -> None:
        """A bullet is model output. It must never be able to inject markup."""
        hostile = content.model_copy(
            update={
                "experience": (
                    content.experience[0].model_copy(
                        update={"bullets": (CvBullet(text="Shipped <script>x</script>", rank=0),)}
                    ),
                )
            }
        )
        html = assemble(profile, hostile)
        assert "<script>" not in html
        assert "&lt;script&gt;" in html
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd core && uv run pytest tests/test_assemble.py -v`
Expected: FAIL — `ModuleNotFoundError` for the assembler, and `Profile` has no
`phone`. The `Profile` / `Position` / `Education` field additions happen in
Step 3.

- [ ] **Step 3: Write minimal implementation**

First add the three profile fields the template needs. In
`core/src/lazyapply_core/domain/profile.py`:

```python
class Education(BaseModel):
    model_config = ConfigDict(frozen=True)

    degree: str
    institution: str
    graduated: YearMonth
    url: HttpUrl | None = None


class Position(BaseModel):
    model_config = ConfigDict(frozen=True)

    company: str
    title: str
    start: YearMonth
    end: EndDate
    url: HttpUrl | None = None


class Profile(BaseModel):
    """Verbatim facts about the candidate. Hand-maintained in profile.json."""

    model_config = ConfigDict(frozen=True)

    name: str
    headline: str
    location: str
    email: EmailStr
    phone: str = ""
    links: tuple[Link, ...] = ()
    education: tuple[Education, ...] = ()
    positions: tuple[Position, ...] = ()
    stack: tuple[str, ...] = ()
```

Add `jinja2>=3.1` to `dependencies` in `core/pyproject.toml`, and make
hatchling ship the templates by adding:

```toml
[tool.hatch.build.targets.wheel.force-include]
"src/lazyapply_core/templates" = "lazyapply_core/templates"
```

Then `cd core && uv sync`.

Create `core/src/lazyapply_core/templates/cv.css.j2`:

```css
@page {
  size: {{ page }};
  margin: {{ margin_in }}in;
}

body {
  font-family: {{ font_stack }};
  font-size: {{ body_pt }}pt;
  line-height: {{ line_height }};
  color: #000;
  margin: 0;
}

.name {
  font-size: {{ name_pt }}pt;
  font-weight: bold;
  margin: 0;
}

.contact {
  font-size: {{ contact_pt }}pt;
  font-weight: bold;
  margin: 0 0 {{ line_pt }}pt 0;
}

h2 {
  font-size: {{ section_pt }}pt;
  font-weight: bold;
  margin: {{ line_pt }}pt 0 0 0;
}

ul { margin: 0; padding-left: 1.2em; }
li { margin: 0; }
a { color: #000; text-decoration: none; }

.entry-head { font-weight: bold; margin: 0; }
.summary, .hobbies { margin: 0; }
```

Create `core/src/lazyapply_core/templates/cv.html.j2`:

```html
<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>{{ profile.name }}</title>
<style>{{ stylesheet }}</style>
</head>
<body>

<p class="name">{{ profile.name }}</p>
<p class="contact">
  {{ profile.phone }}
  {%- for link in profile.links %} | <a href="{{ link.url }}">{{ link.label }}</a>{% endfor %}
  | {{ profile.email }}
</p>

<h2>Summary</h2>
<p class="summary" data-budget="summary">{{ content.summary }}</p>

{% if content.experience %}
<h2>Experience</h2>
{% for entry in content.experience %}
<p class="entry-head">
  {% if entry.url %}<a href="{{ entry.url }}">{{ entry.label }}</a>{% else %}{{ entry.label }}{% endif %}
  | {{ entry.period }} | {{ entry.detail }}
</p>
<ul>
  {% for bullet in entry.bullets %}<li data-budget="bullet">{{ bullet.text }}</li>{% endfor %}
</ul>
{% endfor %}
{% endif %}

{% if profile.education %}
<h2>Education</h2>
{% for item in profile.education %}
<p class="entry-head">
  {% if item.url %}<a href="{{ item.url }}">{{ item.institution }}</a>{% else %}{{ item.institution }}{% endif %}
  | {{ item.graduated }} | {{ item.degree }}
</p>
{% endfor %}
{% endif %}

{% if content.projects %}
<h2>Projects</h2>
{% for entry in content.projects %}
<p class="entry-head">
  {{ entry.label }} | {{ entry.period }}
  {%- for link in entry.links %} | <a href="{{ link.url }}">{{ link.label }}</a>{% endfor %}
</p>
<ul>
  {% for bullet in entry.bullets %}<li data-budget="bullet">{{ bullet.text }}</li>{% endfor %}
</ul>
{% endfor %}
{% endif %}

{% if content.hobbies %}
<h2>Hobbies</h2>
<p class="hobbies" data-budget="hobbies">{{ content.hobbies }}</p>
{% endif %}

</body>
</html>
```

Create `core/src/lazyapply_core/compose/render/__init__.py`:

```python
"""Turning a CvContent into a PDF, and measuring the result."""
```

Create `core/src/lazyapply_core/compose/render/assemble.py`:

```python
"""Profile + CvContent -> a complete HTML document.

Two rules hold here, and both exist because the next step is a PDF someone
sends to an employer:

- Autoescaping is on. A bullet is model output, and model output must never
  be able to inject markup into the document.
- Hard facts are read from ``profile`` and nothing else. ``CvContent`` has no
  field for a name, a date or a degree, so the template cannot render a
  generated one even by mistake.
"""

from __future__ import annotations

from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

from lazyapply_core.compose import layout
from lazyapply_core.domain import CvContent, Profile

TEMPLATE_DIR = Path(__file__).resolve().parents[2] / "templates"

_env = Environment(
    loader=FileSystemLoader(TEMPLATE_DIR),
    autoescape=select_autoescape(default=True, default_for_string=True),
    trim_blocks=True,
    lstrip_blocks=True,
)


def _stylesheet() -> str:
    """Render the print stylesheet from the layout constants.

    The CSS never hard-codes a size. Every number comes from ``layout``, so a
    change to the template measurements moves the stylesheet and the trim
    loop's arithmetic together.
    """
    return _env.get_template("cv.css.j2").render(
        page=layout.PAGE,
        margin_in=layout.MARGIN_IN,
        font_stack=layout.FONT_STACK,
        body_pt=layout.BODY_PT,
        name_pt=layout.NAME_PT,
        contact_pt=layout.CONTACT_PT,
        section_pt=layout.SECTION_PT,
        line_height=layout.LINE_HEIGHT,
        line_pt=round(layout.LINE_PT, 2),
    )


def assemble(profile: Profile, content: CvContent) -> str:
    """Build the complete HTML document for one CV."""
    return _env.get_template("cv.html.j2").render(
        profile=profile,
        content=content,
        stylesheet=_stylesheet(),
    )
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd core && uv run pytest tests/test_assemble.py -v && uv run pytest -q && uv run mypy`
Expected: PASS. Existing profile tests still pass — all three new fields have
defaults.

- [ ] **Step 5: Commit**

```bash
git add core/src/lazyapply_core/templates/ core/src/lazyapply_core/compose/render/ core/src/lazyapply_core/domain/profile.py core/pyproject.toml core/uv.lock core/tests/test_assemble.py
git commit -m "feat: assemble the CV as HTML from profile and CvContent

Autoescaping is on because a bullet is model output. Hard facts are read
from profile only -- CvContent has no field for a name, a date or a
degree, so the template cannot render a generated one."
```

### Task 8: Render to PDF and add `lazyapply cv --preview`

**Files:**
- Create: `core/src/lazyapply_core/compose/render/weasy.py`
- Create: `core/src/lazyapply_core/compose/preview.py`
- Create: `core/src/lazyapply_core/cli/cv.py`
- Modify: `core/src/lazyapply_core/cli/__init__.py`
- Modify: `core/pyproject.toml` (add `weasyprint`)
- Test: `core/tests/test_weasy.py`, `core/tests/test_cli_cv.py`

**Interfaces:**
- Consumes: `assemble` from Task 7
- Produces:
  - `render_pdf(html: str) -> RenderedCv`
  - `RenderedCv(pdf: bytes, page_count: int, boxes: tuple[MeasuredBox, ...])`
  - `MeasuredBox(budget: str, height_pt: float)`
  - `assert_fonts_available() -> None`
  - `placeholder_content(profile: Profile) -> CvContent`

- [ ] **Step 1: Write the failing test**

Create `core/tests/test_weasy.py`:

```python
"""Rendering HTML to a PDF, and measuring what came out.

These tests run offline -- WeasyPrint is a pure-Python renderer, no browser.
"""

from lazyapply_core.compose.render.weasy import assert_fonts_available, render_pdf

MINIMAL = """<!doctype html><html><head><style>
@page { size: A4; margin: 1in; }
body { font-family: Arial, sans-serif; font-size: 11pt; line-height: 1.15; }
</style></head><body>
<p data-budget="summary">One short line.</p>
<a href="https://example.com/repo">Code</a>
</body></html>"""


class TestRender:
    def test_produces_pdf_bytes(self) -> None:
        assert render_pdf(MINIMAL).pdf.startswith(b"%PDF-")

    def test_a_short_document_is_one_page(self) -> None:
        assert render_pdf(MINIMAL).page_count == 1

    def test_a_long_document_is_more_than_one_page(self) -> None:
        html = MINIMAL.replace(
            "<p data-budget=\"summary\">One short line.</p>",
            "<p>Filler line.</p>" * 200,
        )
        assert render_pdf(html).page_count > 1


class TestMeasurement:
    def test_budgeted_boxes_are_measured(self) -> None:
        boxes = render_pdf(MINIMAL).boxes
        assert [box.budget for box in boxes] == ["summary"]

    def test_a_single_line_measures_about_one_line_high(self) -> None:
        from lazyapply_core.compose import layout

        box = render_pdf(MINIMAL).boxes[0]
        assert layout.lines_for(box.height_pt) == 1

    def test_unmarked_elements_are_not_measured(self) -> None:
        html = MINIMAL.replace(' data-budget="summary"', "")
        assert render_pdf(html).boxes == ()


class TestFonts:
    def test_the_configured_font_resolves(self) -> None:
        """If Arial is absent, WeasyPrint substitutes silently and every
        line-height calculation in this package is wrong while the PDF still
        looks plausible. Fail loudly instead."""
        assert_fonts_available()
```

Create `core/tests/test_cli_cv.py`:

```python
"""`lazyapply cv --preview` -- a real PDF from profile.json, no model."""

from pathlib import Path

from typer.testing import CliRunner

from lazyapply_core.cli import app
from lazyapply_core.config import REPO_ROOT

runner = CliRunner()
EXAMPLE = REPO_ROOT / "data/example"


def test_preview_writes_a_one_page_pdf(tmp_path: Path) -> None:
    out = tmp_path / "cv.pdf"
    result = runner.invoke(
        app, ["cv", "--preview", "--data-dir", str(EXAMPLE), "--out", str(out)]
    )

    assert result.exit_code == 0, result.stdout
    assert out.read_bytes().startswith(b"%PDF-")
    assert "1 page" in result.stdout


def test_preview_needs_no_api_key(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")
    monkeypatch.setenv("VOYAGE_API_KEY", "")
    out = tmp_path / "cv.pdf"
    result = runner.invoke(
        app, ["cv", "--preview", "--data-dir", str(EXAMPLE), "--out", str(out)]
    )
    assert result.exit_code == 0, result.stdout
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd core && uv run pytest tests/test_weasy.py tests/test_cli_cv.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'weasyprint'`

- [ ] **Step 3: Write minimal implementation**

Add `weasyprint>=63` to `dependencies` in `core/pyproject.toml`, then
`cd core && uv sync`.

> **Platform note.** WeasyPrint needs Pango and friends. On macOS:
> `brew install pango gdk-pixbuf libffi`. If `import weasyprint` raises an
> `OSError` about `libgobject`, that is the missing piece, not a code bug.

Create `core/src/lazyapply_core/compose/render/weasy.py`:

```python
"""HTML -> PDF, plus the measurements the trim loop needs.

WeasyPrint is a pure-Python renderer: no browser, no node, no 300MB download,
and page count is a function call rather than a screenshot. That is what makes
the trim loop cheap enough to run in a cycle and the test suite cheap enough
to stay offline.

Box measurement walks ``page._page_box``. That attribute is private API. It is
used deliberately, because the alternative -- estimating line counts from
character counts -- is wrong for a proportional font like Arial, and a wrong
budget check is worse than a brittle one. ``test_weasy.py`` covers the walk, so
a WeasyPrint upgrade that changes the box tree fails the suite loudly instead
of silently mis-measuring a CV.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from weasyprint import HTML
from weasyprint.text.fonts import FontConfiguration

from lazyapply_core.compose import layout

_BUDGET_ATTRIBUTE = "data-budget"


class FontUnavailableError(RuntimeError):
    """The configured font is not installed on this machine."""


@dataclass(frozen=True)
class MeasuredBox:
    """One laid-out element that declared a line budget."""

    budget: str
    height_pt: float


@dataclass(frozen=True)
class RenderedCv:
    pdf: bytes
    page_count: int
    boxes: tuple[MeasuredBox, ...]


def render_pdf(html: str) -> RenderedCv:
    """Lay out and render one HTML document.

    Returns the PDF bytes, the page count, and the height of every element
    carrying a ``data-budget`` attribute.
    """
    document = HTML(string=html).render(font_config=FontConfiguration())
    boxes = tuple(
        box
        for page in document.pages
        for box in _measure(page)
    )
    return RenderedCv(
        pdf=document.write_pdf() or b"",
        page_count=len(document.pages),
        boxes=boxes,
    )


def _measure(page: Any) -> list[MeasuredBox]:
    """Collect every budgeted box on one laid-out page."""
    found: list[MeasuredBox] = []
    for box in _walk(page._page_box):
        element = getattr(box, "element", None)
        if element is None:
            continue
        budget = element.get(_BUDGET_ATTRIBUTE)
        if budget is not None:
            found.append(MeasuredBox(budget=budget, height_pt=float(box.height)))
    return found


def _walk(box: Any) -> list[Any]:
    """Flatten the box tree. WeasyPrint nests block boxes arbitrarily deep."""
    boxes = [box]
    for child in getattr(box, "children", ()):
        boxes.extend(_walk(child))
    return boxes


def assert_fonts_available() -> None:
    """Fail if the configured font family is not installed.

    A missing Arial does not raise -- WeasyPrint substitutes silently, the PDF
    still looks plausible, and every line-height calculation in this package
    is quietly wrong. Checking once at startup turns that into an error with a
    name.
    """
    family = layout.FONT_STACK.split(",")[0].strip()
    probe = (
        f'<html><body><span style="font-family: {family}">'
        "MMMMMMMMMM</span></body></html>"
    )
    fallback = '<html><body><span style="font-family: __no_such_font__">MMMMMMMMMM</span></body></html>'

    if _text_width(probe) == _text_width(fallback):
        raise FontUnavailableError(
            f"font {family!r} is not installed; WeasyPrint would substitute it "
            f"silently and every layout measurement in compose.layout would be wrong"
        )


def _text_width(html: str) -> float:
    page = HTML(string=html).render(font_config=FontConfiguration()).pages[0]
    widths = [float(box.width) for box in _walk(page._page_box) if getattr(box, "text", None)]
    return widths[0] if widths else 0.0
```

Create `core/src/lazyapply_core/compose/preview.py`:

```python
"""Placeholder content, so the template can be judged before it costs anything.

Everything here is obviously fake. The point of ``lazyapply cv --preview`` is
to look at the layout -- margins, fonts, section spacing, whether it fits on
one page -- using the real profile's hard facts and stand-in prose. No model,
no network, no spend.
"""

from __future__ import annotations

from lazyapply_core.domain import CvBullet, CvContent, CvEntry, Position, Profile

_PLACEHOLDER_BULLET = "Placeholder bullet showing how a tailored line occupies the page."


def _period(position: Position) -> str:
    """Format a position's dates the way the template expects: "2022–present"."""
    return f"{position.start[:4]}–{'present' if position.end == 'present' else position.end[:4]}"


def placeholder_content(profile: Profile) -> CvContent:
    """A CvContent built from the profile's real positions and fake prose."""
    experience = tuple(
        CvEntry(
            label=position.company,
            url=position.url,
            period=_period(position),
            detail=position.title,
            bullets=(
                CvBullet(text=_PLACEHOLDER_BULLET, rank=0),
                CvBullet(text=_PLACEHOLDER_BULLET, rank=1),
            ),
        )
        for position in profile.positions
    )
    return CvContent(
        summary=(
            "Placeholder summary standing in for the tailored opening. It runs to "
            "roughly the length the template allows so the page budget can be "
            "judged by eye before any model is called."
        ),
        experience=experience,
        projects=(),
        hobbies="Placeholder hobbies line.",
    )
```

Create `core/src/lazyapply_core/cli/cv.py`:

```python
"""`lazyapply cv` -- render the CV.

``--preview`` is the whole command until the composer exists: it renders the
template with the profile's real hard facts and placeholder prose, so the
layout can be judged before a single token is spent.
"""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer

from lazyapply_core.cli._shared import DataDir, abort, settings_for
from lazyapply_core.compose.preview import placeholder_content
from lazyapply_core.compose.render.assemble import assemble
from lazyapply_core.compose.render.weasy import FontUnavailableError, assert_fonts_available, render_pdf
from lazyapply_core.ingest.profile import load_profile

Out = Annotated[Path, typer.Option("--out", help="Where to write the PDF.")]
Preview = Annotated[
    bool,
    typer.Option("--preview", help="Render placeholder prose instead of calling a model."),
]


def cv(
    out: Out = Path("cv.pdf"),
    preview: Preview = False,
    data_dir: DataDir = None,
) -> None:
    """Render a CV to PDF."""
    if not preview:
        raise abort("only --preview is implemented so far (the composer arrives in slice 6)")

    settings = settings_for(data_dir)
    profile = load_profile(settings.profile_path)

    try:
        assert_fonts_available()
    except FontUnavailableError as exc:
        raise abort(str(exc)) from exc

    rendered = render_pdf(assemble(profile, placeholder_content(profile)))
    out.write_bytes(rendered.pdf)

    pages = rendered.page_count
    typer.echo(f"wrote {out}  ({pages} page{'s' if pages != 1 else ''})")
```

Wire it in `core/src/lazyapply_core/cli/__init__.py`:

```python
from lazyapply_core.cli import cv as cv_cmd
...
app.command("cv")(cv_cmd.cv)
```

Check the exact name `load_profile` against `ingest/profile.py` before running —
use whatever that module actually exports.

- [ ] **Step 4: Run the tests, then look at the PDF**

Run: `cd core && uv run pytest tests/test_weasy.py tests/test_cli_cv.py -v`
Expected: PASS

Run: `cd core && uv run lazyapply cv --preview --data-dir ../data/example --out /tmp/preview.pdf && open /tmp/preview.pdf`
Expected: one A4 page, Arial, 1-inch margins, the example profile's real name
and employers, placeholder prose in the bullets.

- [ ] **Step 5: Commit**

```bash
git add core/src/lazyapply_core/compose/ core/src/lazyapply_core/cli/ core/pyproject.toml core/uv.lock core/tests/test_weasy.py core/tests/test_cli_cv.py
git commit -m "feat: render the CV template to PDF, with no model

lazyapply cv --preview puts a real one-page PDF on disk from
profile.json and placeholder prose, so the layout is judged before
anything costs money.

Box measurement walks page._page_box, which is private API. Used
deliberately: estimating lines from character counts is wrong for a
proportional font, and test_weasy.py makes a WeasyPrint upgrade that
changes the box tree fail loudly rather than mis-measure silently."
```

> **REVIEW GATE — Slice 2.** Stop. Show the user the rendered PDF side by
> side with `docs/cv-template/cv_template.pdf`. Walk through why `CvContent`
> has no `FitReport`, why the stylesheet is generated rather than written,
> why autoescaping matters when a bullet is model output, and the honest
> trade-off in using `page._page_box`. Do not start Slice 3 until the layout
> is right — everything after this is built on it.

---

# Slice 3 — Verify the layout, and trim to fit

### Task 9: Layout verification

**Files:**
- Create: `core/src/lazyapply_core/compose/verify/__init__.py`
- Create: `core/src/lazyapply_core/compose/verify/layout.py`
- Create: `core/src/lazyapply_core/domain/violation.py`
- Modify: `core/src/lazyapply_core/domain/__init__.py`
- Test: `core/tests/test_verify_layout.py`

**Interfaces:**
- Consumes: `RenderedCv`, `MeasuredBox` from Task 8; `layout.BUDGET`
- Produces:
  - `ViolationKind` with members `PAGE_COUNT`, `LINE_BUDGET`, `LINK_MISMATCH`
  - `Violation(kind: ViolationKind, detail: str)`
  - `verify_layout(rendered: RenderedCv, expected_urls: frozenset[str]) -> tuple[Violation, ...]`

- [ ] **Step 1: Write the failing test**

Create `core/tests/test_verify_layout.py`:

```python
"""Layout verification: page count, line budgets, link fidelity.

Pure functions over a RenderedCv. No renderer is called here -- the inputs are
constructed directly, which is what keeps these tests instant.
"""

import pytest

from lazyapply_core.compose import layout
from lazyapply_core.compose.render.weasy import MeasuredBox, RenderedCv
from lazyapply_core.compose.verify.layout import verify_layout
from lazyapply_core.domain import ViolationKind

URLS = frozenset({"https://github.com/janedoe"})


def rendered(*, pages: int = 1, boxes: tuple[MeasuredBox, ...] = ()) -> RenderedCv:
    return RenderedCv(pdf=b"%PDF-1.7", page_count=pages, boxes=boxes)


def box(budget: str, lines: float) -> MeasuredBox:
    return MeasuredBox(budget=budget, height_pt=layout.LINE_PT * lines)


class TestPageCount:
    def test_one_page_is_clean(self) -> None:
        assert verify_layout(rendered(), URLS, found_urls=URLS) == ()

    def test_two_pages_is_a_violation(self) -> None:
        violations = verify_layout(rendered(pages=2), URLS, found_urls=URLS)
        assert [v.kind for v in violations] == [ViolationKind.PAGE_COUNT]
        assert "2 pages" in violations[0].detail


class TestLineBudgets:
    def test_a_summary_within_budget_is_clean(self) -> None:
        boxes = (box("summary", layout.BUDGET["summary"]),)
        assert verify_layout(rendered(boxes=boxes), URLS, found_urls=URLS) == ()

    def test_a_summary_over_budget_is_a_violation(self) -> None:
        boxes = (box("summary", layout.BUDGET["summary"] + 1),)
        violations = verify_layout(rendered(boxes=boxes), URLS, found_urls=URLS)
        assert [v.kind for v in violations] == [ViolationKind.LINE_BUDGET]
        assert "summary" in violations[0].detail

    def test_every_over_budget_box_is_reported(self) -> None:
        """Reporting only the first would make the trim loop iterate once per
        violation instead of fixing them together."""
        boxes = (box("bullet", 5), box("bullet", 6))
        violations = verify_layout(rendered(boxes=boxes), URLS, found_urls=URLS)
        assert len(violations) == 2

    def test_an_unknown_budget_name_is_rejected(self) -> None:
        """A typo in a template's data-budget attribute must not silently
        disable a check."""
        with pytest.raises(KeyError):
            verify_layout(rendered(boxes=(box("sumary", 1),)), URLS, found_urls=URLS)


class TestLinks:
    def test_a_missing_url_is_a_violation(self) -> None:
        violations = verify_layout(rendered(), URLS, found_urls=frozenset())
        assert [v.kind for v in violations] == [ViolationKind.LINK_MISMATCH]
        assert "github.com/janedoe" in violations[0].detail

    def test_an_unexpected_url_is_a_violation(self) -> None:
        extra = frozenset({*URLS, "https://evil.example.com"})
        violations = verify_layout(rendered(), URLS, found_urls=extra)
        assert [v.kind for v in violations] == [ViolationKind.LINK_MISMATCH]
        assert "evil.example.com" in violations[0].detail
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd core && uv run pytest tests/test_verify_layout.py -v`
Expected: FAIL with `ImportError: cannot import name 'ViolationKind'`

- [ ] **Step 3: Write minimal implementation**

Create `core/src/lazyapply_core/domain/violation.py`:

```python
"""What a verifier found wrong.

Violations are data, not exceptions, because the graph reacts to them
differently depending on kind: a line budget feeds the trim loop, a citation
failure feeds the repair retry. Raising would collapse that distinction.
"""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, ConfigDict


class ViolationKind(StrEnum):
    PAGE_COUNT = "page_count"
    LINE_BUDGET = "line_budget"
    LINK_MISMATCH = "link_mismatch"


class Violation(BaseModel):
    model_config = ConfigDict(frozen=True)

    kind: ViolationKind
    detail: str
    """One sentence, shown to the user. Names what was wrong and by how much."""
```

Export `Violation` and `ViolationKind` from `domain/__init__.py`.

Create `core/src/lazyapply_core/compose/verify/__init__.py`:

```python
"""Checks that run between composition and a finished PDF.

Every check in this package is pure code. The model is never asked whether its
own output is correct.
"""
```

Create `core/src/lazyapply_core/compose/verify/layout.py`:

```python
"""Layout checks, run after rendering.

These need real boxes. Arial is proportional, so a character count says
nothing about how many lines an element occupies -- only the renderer knows,
and it is asked.

Over-budget is reported rather than raised, because the trim loop acts on it.
A violation here is usually a request to drop a bullet, not a failure.
"""

from __future__ import annotations

from lazyapply_core.compose import layout
from lazyapply_core.compose.render.weasy import RenderedCv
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
        expected_urls: every URL in ``profile.json`` that the template should
            have emitted.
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
    return (
        Violation(kind=ViolationKind.LINK_MISMATCH, detail=f"PDF links: {'; '.join(parts)}"),
    )
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd core && uv run pytest tests/test_verify_layout.py -v && uv run mypy`
Expected: PASS, 9 tests

- [ ] **Step 5: Commit**

```bash
git add core/src/lazyapply_core/compose/verify/ core/src/lazyapply_core/domain/ core/tests/test_verify_layout.py
git commit -m "feat: verify page count, line budgets and link fidelity

Violations are returned as data rather than raised, because the graph
reacts to them differently: a line budget feeds the trim loop, a
citation failure feeds the repair retry."
```

### Task 10: The trim loop

**Files:**
- Create: `core/src/lazyapply_core/compose/render/trim.py`
- Test: `core/tests/test_trim.py`

**Interfaces:**
- Consumes: `CvContent`, `CvBullet`, `CvEntry` from Task 6
- Produces:
  - `trim_once(content: CvContent) -> CvContent | None` — drops the single
    highest-ranked bullet, or `None` when nothing is left to drop
  - `TRIM_LIMIT: int = 5`

- [ ] **Step 1: Write the failing test**

Create `core/tests/test_trim.py`:

```python
"""Dropping ranked content until a CV fits.

The model is never asked to be shorter. It writes more than will fit, each
bullet carries the rank its requirement earned in the FitReport, and code
removes from the bottom. Deterministic, free, and it keeps exactly the
content that justifies the verdict.
"""

from lazyapply_core.compose.render.trim import TRIM_LIMIT, trim_once
from lazyapply_core.domain import CvBullet, CvContent, CvEntry


def entry(label: str, *ranks: int) -> CvEntry:
    return CvEntry(
        label=label,
        period="2022–present",
        detail="Engineer",
        bullets=tuple(CvBullet(text=f"{label} bullet {r}", rank=r) for r in ranks),
    )


def content(*entries: CvEntry) -> CvContent:
    return CvContent(summary="A summary.", experience=entries, projects=())


class TestDropOrder:
    def test_drops_the_highest_rank_first(self) -> None:
        trimmed = trim_once(content(entry("Northwind", 0, 2, 1)))
        assert [b.rank for b in trimmed.all_bullets] == [0, 1]

    def test_drops_across_entries_not_only_the_last(self) -> None:
        """Rank is global. The weakest bullet goes, wherever it lives."""
        trimmed = trim_once(content(entry("Northwind", 0, 3), entry("Orchid", 1)))
        assert [b.text for b in trimmed.all_bullets] == [
            "Northwind bullet 0",
            "Orchid bullet 1",
        ]

    def test_a_tie_drops_the_later_bullet(self) -> None:
        """Ties are broken by document order so trimming is deterministic."""
        trimmed = trim_once(content(entry("Northwind", 1), entry("Orchid", 1)))
        assert [b.text for b in trimmed.all_bullets] == ["Northwind bullet 1"]


class TestEmptying:
    def test_an_entry_with_no_bullets_left_is_removed(self) -> None:
        """An employer with no bullets is a dangling heading, not a CV entry."""
        trimmed = trim_once(content(entry("Northwind", 0), entry("Orchid", 1)))
        assert [e.label for e in trimmed.experience] == ["Northwind"]

    def test_returns_none_when_nothing_is_left_to_drop(self) -> None:
        assert trim_once(content()) is None

    def test_summary_is_never_trimmed(self) -> None:
        """The summary is the role-specific part. Losing it defeats the point."""
        trimmed = trim_once(content(entry("Northwind", 0)))
        assert trimmed is not None
        assert trimmed.summary == "A summary."


class TestLimit:
    def test_the_loop_is_bounded(self) -> None:
        """An unbounded trim loop would silently return a one-bullet CV."""
        assert TRIM_LIMIT == 5
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd core && uv run pytest tests/test_trim.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'lazyapply_core.compose.render.trim'`

- [ ] **Step 3: Write minimal implementation**

Create `core/src/lazyapply_core/compose/render/trim.py`:

```python
"""Making a CV fit one page by removing content, not by rewriting it.

The obvious approach -- tell the model to be more concise and render again --
is a loop with no convergence guarantee that spends tokens on every pass. This
one spends nothing and always terminates.

The model emits more bullets than will fit. Each carries the rank its
requirement earned in the FitReport:

    must-have + STRONG      rank 0   kept longest
    must-have + PARTIAL     rank 1
    nice-to-have + STRONG   rank 2
    nice-to-have + PARTIAL  rank 3   dropped first

Code drops from the bottom. What survives is exactly the evidence that
justifies the verdict.
"""

from __future__ import annotations

from lazyapply_core.domain import CvBullet, CvContent, CvEntry

TRIM_LIMIT = 5
"""How many bullets may be dropped before the attempt is abandoned.

A bound rather than a retry budget. Needing six drops means the content was
far too long to begin with, and silently returning a one-bullet CV would hide
that.
"""


def trim_once(content: CvContent) -> CvContent | None:
    """Remove the single least important bullet.

    Returns:
        The content with one bullet gone, or ``None`` when there are no
        bullets left to drop.
    """
    victim = _weakest(content)
    if victim is None:
        return None

    return content.model_copy(
        update={
            "experience": _without(content.experience, victim),
            "projects": _without(content.projects, victim),
        }
    )


def _weakest(content: CvContent) -> CvBullet | None:
    """The highest-ranked bullet, ties broken by document order.

    ``max`` keeps the first maximum it sees, so reversing makes it keep the
    last -- the later of two equally weak bullets. Deterministic either way;
    this way a tie drops from the bottom of the page, which reads better.
    """
    bullets = content.all_bullets
    if not bullets:
        return None
    return max(reversed(bullets), key=lambda bullet: bullet.rank)


def _without(entries: tuple[CvEntry, ...], victim: CvBullet) -> tuple[CvEntry, ...]:
    """Drop ``victim`` and any entry it leaves empty.

    An employer heading with no bullets under it is a formatting bug, not a
    CV entry, so the entry goes with its last bullet.
    """
    kept: list[CvEntry] = []
    for entry in entries:
        bullets = tuple(bullet for bullet in entry.bullets if bullet is not victim)
        if bullets:
            kept.append(entry.model_copy(update={"bullets": bullets}))
    return tuple(kept)
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd core && uv run pytest tests/test_trim.py -v && uv run mypy`
Expected: PASS, 7 tests

- [ ] **Step 5: Commit**

```bash
git add core/src/lazyapply_core/compose/render/trim.py core/tests/test_trim.py
git commit -m "feat: trim a CV to one page by dropping ranked bullets

The model is never asked to be shorter. It writes more than fits, each
bullet carries the rank its requirement earned, and code removes from
the bottom -- so what survives is the evidence that justifies the
verdict. Costs nothing and always terminates."
```

### Task 11: Prove the loop end to end on an overstuffed fixture

**Files:**
- Create: `core/src/lazyapply_core/compose/render/loop.py`
- Test: `core/tests/test_render_loop.py`

**Interfaces:**
- Consumes: `assemble`, `render_pdf`, `verify_layout`, `trim_once`, `TRIM_LIMIT`
- Produces:
  - `FitResult(rendered: RenderedCv, content: CvContent, trims: int, violations: tuple[Violation, ...])`
  - `render_to_fit(profile: Profile, content: CvContent) -> FitResult`

- [ ] **Step 1: Write the failing test**

Create `core/tests/test_render_loop.py`:

```python
"""The render/measure/trim cycle, against a real renderer.

This is the first test in the project that exercises WeasyPrint end to end.
It is still offline and still needs no API key.
"""

import pytest

from lazyapply_core.compose.render.loop import render_to_fit
from lazyapply_core.domain import CvBullet, CvContent, CvEntry, Profile

LONG = (
    "A deliberately long placeholder bullet written to consume several lines "
    "of the page so that the trim loop has something real to remove, repeated "
    "until the document cannot possibly fit on a single A4 page. "
) * 3


@pytest.fixture
def profile() -> Profile:
    return Profile(
        name="Jane Doe",
        headline="Full-Stack Engineer",
        location="Tel Aviv",
        email="jane@example.com",
        phone="052-5555555",
    )


def overstuffed(n: int) -> CvContent:
    return CvContent(
        summary="A summary.",
        experience=(
            CvEntry(
                label="Northwind Trading",
                period="2022–present",
                detail="Senior Full-Stack Engineer",
                bullets=tuple(CvBullet(text=LONG, rank=i) for i in range(n)),
            ),
        ),
    )


class TestFits:
    def test_content_that_already_fits_is_not_trimmed(self, profile) -> None:
        content = CvContent(
            summary="A summary.",
            experience=(
                CvEntry(
                    label="Northwind Trading",
                    period="2022–present",
                    detail="Senior Full-Stack Engineer",
                    bullets=(CvBullet(text="Shipped the dashboard.", rank=0),),
                ),
            ),
        )
        result = render_to_fit(profile, content)
        assert result.trims == 0
        assert result.rendered.page_count == 1


class TestTrims:
    def test_an_overstuffed_cv_is_trimmed_down_to_one_page(self, profile) -> None:
        result = render_to_fit(profile, overstuffed(6))
        assert result.rendered.page_count == 1
        assert result.trims > 0

    def test_the_lowest_ranked_bullets_are_the_ones_removed(self, profile) -> None:
        result = render_to_fit(profile, overstuffed(6))
        ranks = [b.rank for b in result.content.all_bullets]
        assert ranks == sorted(ranks)
        assert ranks[0] == 0

    def test_giving_up_reports_the_violation_rather_than_a_bad_pdf(self, profile) -> None:
        """Beyond the trim limit the result carries violations, so the caller
        fails loudly instead of shipping a two-page CV."""
        result = render_to_fit(profile, overstuffed(40))
        assert result.violations != ()
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd core && uv run pytest tests/test_render_loop.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'lazyapply_core.compose.render.loop'`

- [ ] **Step 3: Write minimal implementation**

Create `core/src/lazyapply_core/compose/render/loop.py`:

```python
"""Render, measure, trim, repeat.

This is one of the two cycles that make the composer a graph rather than a
chain. It lives here as a plain function so it can be tested without
LangGraph; slice 5 wires the same steps as nodes.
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

    Bounded by ``TRIM_LIMIT``. Exhausting it returns the last attempt together
    with its violations rather than raising, so the caller can report what was
    still wrong.
    """
    urls = _profile_urls(profile)

    for trims in range(TRIM_LIMIT + 1):
        rendered = render_pdf(assemble(profile, content))
        violations = verify_layout(rendered, urls, found_urls=_pdf_urls(rendered))
        if not violations:
            return FitResult(rendered, content, trims, ())

        smaller = trim_once(content)
        if smaller is None:
            return FitResult(rendered, content, trims, violations)
        content = smaller

    return FitResult(rendered, content, TRIM_LIMIT, violations)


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
```

This needs `RenderedCv` to carry the links it found. Extend
`compose/render/weasy.py`:

```python
@dataclass(frozen=True)
class RenderedCv:
    pdf: bytes
    page_count: int
    boxes: tuple[MeasuredBox, ...]
    links: frozenset[str] = frozenset()
```

and populate it in `render_pdf` by collecting anchors from the box tree:

```python
def render_pdf(html: str) -> RenderedCv:
    document = HTML(string=html).render(font_config=FontConfiguration())
    boxes: list[MeasuredBox] = []
    links: set[str] = set()
    for page in document.pages:
        for box in _walk(page._page_box):
            element = getattr(box, "element", None)
            if element is None:
                continue
            budget = element.get(_BUDGET_ATTRIBUTE)
            if budget is not None:
                boxes.append(MeasuredBox(budget=budget, height_pt=float(box.height)))
            href = element.get("href")
            if href:
                links.add(href)

    return RenderedCv(
        pdf=document.write_pdf() or b"",
        page_count=len(document.pages),
        boxes=tuple(boxes),
        links=frozenset(links),
    )
```

Delete the now-unused `_measure` helper, and update the existing
`test_weasy.py` construction sites if any pass positional arguments.

- [ ] **Step 4: Run the full suite**

Run: `cd core && uv run pytest -q && uv run ruff check . && uv run ruff format --check . && uv run mypy`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add core/src/lazyapply_core/compose/render/ core/tests/test_render_loop.py core/tests/test_weasy.py
git commit -m "feat: the render/measure/trim cycle, proven end to end

An overstuffed fixture trims down to one page, and the bullets that
survive are the highest-ranked ones. Beyond the limit the result carries
its violations rather than silently shipping a two-page PDF.

Written as a plain function so it is testable without LangGraph; slice 5
wires the same steps as graph nodes."
```

> **REVIEW GATE — Slice 3.** Stop. Walk the user through why violations are
> data rather than exceptions, why the trim loop drops instead of asking the
> model to shorten, why ties break toward the bottom of the page, and why
> `TRIM_LIMIT` is a bound rather than a retry budget.

---

# Slice 4 — The selection plan

Everything the composer will need, computed without a model: which evidence
serves which requirement, grouped by position, ranked for trimming, and
hashed so an identical plan can be recognised.

### Task 12: Plan domain types

**Files:**
- Create: `core/src/lazyapply_core/domain/plan.py`
- Modify: `core/src/lazyapply_core/domain/__init__.py`
- Test: `core/tests/test_domain_plan.py`

**Interfaces:**
- Consumes: `EvidenceId`, `EvidenceKind`, `Link`
- Produces:
  - `PlanEntry(requirement_id: str, evidence_ids: tuple[EvidenceId, ...], rank: int)`
  - `PositionPlan(position_id, label, kind, detail, period, url, links, entries)`
  - `SelectionPlan(role_id, profile_version, positions)`
  - `SelectionPlan.entries` → every `PlanEntry` flattened

- [ ] **Step 1: Write the failing test**

Create `core/tests/test_domain_plan.py`:

```python
"""The selection plan: what the composer will be asked to write about."""

import pytest

from lazyapply_core.domain import EvidenceKind, PlanEntry, PositionPlan, SelectionPlan


def position(position_id: str, *entries: PlanEntry) -> PositionPlan:
    return PositionPlan(
        position_id=position_id,
        label=position_id.title(),
        kind=EvidenceKind.EMPLOYMENT,
        detail="Engineer",
        period="2022–present",
        entries=entries,
    )


def plan_entry(requirement_id: str, rank: int = 0) -> PlanEntry:
    return PlanEntry(
        requirement_id=requirement_id,
        evidence_ids=("ev_northwind__real-time-trading-dashboard",),
        rank=rank,
    )


class TestPlanEntry:
    def test_requires_at_least_one_evidence_id(self) -> None:
        """A plan entry with no evidence has nothing for the model to work
        from, and would produce an uncitable bullet."""
        with pytest.raises(ValueError):
            PlanEntry(requirement_id="react", evidence_ids=(), rank=0)


class TestSelectionPlan:
    def test_entries_are_flattened_in_position_order(self) -> None:
        plan = SelectionPlan(
            role_id="207aace0a6157aff",
            profile_version="f9bf16560de73b1e",
            positions=(
                position("northwind", plan_entry("react"), plan_entry("websockets", 1)),
                position("orchid", plan_entry("python")),
            ),
        )
        assert [e.requirement_id for e in plan.entries] == ["react", "websockets", "python"]

    def test_an_empty_plan_has_no_entries(self) -> None:
        plan = SelectionPlan(role_id="r", profile_version="p", positions=())
        assert plan.entries == ()
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd core && uv run pytest tests/test_domain_plan.py -v`
Expected: FAIL with `ImportError: cannot import name 'PlanEntry'`

- [ ] **Step 3: Write minimal implementation**

Create `core/src/lazyapply_core/domain/plan.py`:

```python
"""The selection plan: what the composer is asked to write, before it writes.

Produced by pure code from a FitReport and an EvidencePack. Everything the
model needs is decided here -- which evidence serves which requirement, which
position it belongs under, and how important it is -- so the model's only job
is prose.

The plan is also what makes dedup cheap. Two job postings that produce the
same plan produce the same CV by construction, and the plan is computed before
a single token is spent.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, HttpUrl

from lazyapply_core.domain.evidence import EvidenceId, EvidenceKind
from lazyapply_core.domain.links import Link


class PlanEntry(BaseModel):
    """One requirement, and the evidence chosen to answer it."""

    model_config = ConfigDict(frozen=True)

    requirement_id: str
    evidence_ids: tuple[EvidenceId, ...] = Field(min_length=1)
    """At least one. An entry with no evidence would produce a bullet with
    nothing to cite, which the content verifier would reject anyway."""

    rank: int = Field(ge=0)
    """0 is most important. Derived from the requirement's kind and the
    model's match status in the FitReport:

        must-have + STRONG      0
        must-have + PARTIAL     1
        nice-to-have + STRONG   2
        nice-to-have + PARTIAL  3
    """


class PositionPlan(BaseModel):
    """One employer or project, and everything to be written about it."""

    model_config = ConfigDict(frozen=True)

    position_id: str
    label: str
    kind: EvidenceKind
    detail: str
    """Job title for employment; empty for a project."""

    period: str
    url: HttpUrl | None = None
    links: tuple[Link, ...] = ()
    entries: tuple[PlanEntry, ...] = ()


class SelectionPlan(BaseModel):
    model_config = ConfigDict(frozen=True)

    role_id: str
    profile_version: str
    positions: tuple[PositionPlan, ...] = ()

    @property
    def entries(self) -> tuple[PlanEntry, ...]:
        """Every entry, in position order."""
        return tuple(entry for position in self.positions for entry in position.entries)
```

Export `PlanEntry`, `PositionPlan` and `SelectionPlan` from
`domain/__init__.py`.

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd core && uv run pytest tests/test_domain_plan.py -v && uv run mypy`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add core/src/lazyapply_core/domain/ core/tests/test_domain_plan.py
git commit -m "feat: SelectionPlan -- what the composer will be asked to write

Everything the model needs is decided by pure code before it is called,
so its only job is prose. The plan is also what makes dedup cheap: the
same plan produces the same CV by construction."
```

### Task 13: Build the plan from a FitReport

**Files:**
- Create: `core/src/lazyapply_core/compose/plan.py`
- Test: `core/tests/test_compose_plan.py`

**Interfaces:**
- Consumes: `FitReport`, `Role`, `Profile`, `Evidence`, `SelectionPlan`
- Produces:
  - `rank_for(kind: RequirementKind, status: MatchStatus) -> int`
  - `build_plan(*, report, role, profile, evidence) -> SelectionPlan`

- [ ] **Step 1: Write the failing test**

Create `core/tests/test_compose_plan.py`:

```python
"""Turning a FitReport into a SelectionPlan.

Pure code. No model, no network. This is where the CV's shape is decided.
"""

import pytest

from lazyapply_core.compose.plan import build_plan, rank_for
from lazyapply_core.domain import MatchStatus, RequirementKind


class TestRanking:
    def test_must_have_strong_outranks_everything(self) -> None:
        assert rank_for(RequirementKind.MUST_HAVE, MatchStatus.STRONG) == 0

    def test_ranks_are_ordered_as_documented(self) -> None:
        ranks = [
            rank_for(RequirementKind.MUST_HAVE, MatchStatus.STRONG),
            rank_for(RequirementKind.MUST_HAVE, MatchStatus.PARTIAL),
            rank_for(RequirementKind.NICE_TO_HAVE, MatchStatus.STRONG),
            rank_for(RequirementKind.NICE_TO_HAVE, MatchStatus.PARTIAL),
        ]
        assert ranks == sorted(ranks)
        assert len(set(ranks)) == 4


class TestBuildPlan:
    def test_unmatched_requirements_are_excluded(self, fit_fixtures) -> None:
        """A requirement the model scored NONE has no evidence to cite, so
        there is nothing honest to write about it."""
        plan = build_plan(**fit_fixtures)
        assert all(e.requirement_id != "medical_regulatory" for e in plan.entries)

    def test_entries_are_grouped_under_their_position(self, fit_fixtures) -> None:
        plan = build_plan(**fit_fixtures)
        assert {p.position_id for p in plan.positions} <= {"northwind-trading", "orchid-labs", "lazy-apply"}

    def test_a_position_with_no_matched_evidence_is_dropped(self, fit_fixtures) -> None:
        """An employer heading with nothing under it is a dangling heading."""
        plan = build_plan(**fit_fixtures)
        assert all(p.entries for p in plan.positions)

    def test_projects_keep_their_links(self, fit_fixtures) -> None:
        plan = build_plan(**fit_fixtures)
        projects = [p for p in plan.positions if p.links]
        assert all(link.label in {"Code", "App"} for p in projects for link in p.links)

    def test_role_and_profile_versions_are_recorded(self, fit_fixtures) -> None:
        """Both key the cache. A plan that cannot say which profile it came
        from cannot be safely reused."""
        plan = build_plan(**fit_fixtures)
        assert plan.role_id
        assert plan.profile_version
```

Add a `fit_fixtures` fixture to `core/tests/conftest.py` that returns a dict of
`report`, `role`, `profile` and `evidence` built from
`data/example`, using the committed extraction in `data/example/cache/roles/`
and the offline `FakeEvaluator` already used by `tests/test_evaluate_engine.py`.
Follow the construction already in that test file rather than inventing a new
path.

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd core && uv run pytest tests/test_compose_plan.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'lazyapply_core.compose.plan'`

- [ ] **Step 3: Write minimal implementation**

Create `core/src/lazyapply_core/compose/plan.py`:

```python
"""FitReport -> SelectionPlan.

The CV's entire shape is decided here, by pure code, before the composer runs.
Three rules:

- A requirement the model scored NONE is excluded. There is no evidence behind
  it, so there is nothing honest to write.
- Entries are grouped by the position their evidence belongs to, because a CV
  is organised by employer, not by requirement.
- Every entry carries a rank, so the trim loop can drop the weakest content
  without asking anything to be rewritten.
"""

from __future__ import annotations

from lazyapply_core.domain import (
    Evidence,
    FitReport,
    MatchStatus,
    PlanEntry,
    PositionPlan,
    Profile,
    RequirementKind,
    Role,
    SelectionPlan,
)

_RANK = {
    (RequirementKind.MUST_HAVE, MatchStatus.STRONG): 0,
    (RequirementKind.MUST_HAVE, MatchStatus.PARTIAL): 1,
    (RequirementKind.NICE_TO_HAVE, MatchStatus.STRONG): 2,
    (RequirementKind.NICE_TO_HAVE, MatchStatus.PARTIAL): 3,
}


def rank_for(kind: RequirementKind, status: MatchStatus) -> int:
    """How important a bullet for this requirement is, 0 being most.

    Raises:
        KeyError: on MatchStatus.NONE, which has no rank because it is never
            written about. Callers filter it out first.
    """
    return _RANK[(kind, status)]


def build_plan(
    *,
    report: FitReport,
    role: Role,
    profile: Profile,
    evidence: tuple[Evidence, ...],
) -> SelectionPlan:
    """Decide what the composer will be asked to write."""
    by_id = {ev.evidence_id: ev for ev in evidence}
    requirements = {req.id: req for req in role.requirements}

    grouped: dict[str, list[PlanEntry]] = {}
    for match in report.matches:
        if match.status is MatchStatus.NONE or not match.evidence_ids:
            continue

        requirement = requirements[match.requirement_id]
        for position_id, ids in _by_position(match.evidence_ids, by_id).items():
            grouped.setdefault(position_id, []).append(
                PlanEntry(
                    requirement_id=match.requirement_id,
                    evidence_ids=ids,
                    rank=rank_for(requirement.kind, match.status),
                )
            )

    positions = tuple(
        _position_plan(position_id, entries, by_id=by_id, profile=profile)
        for position_id, entries in grouped.items()
    )

    return SelectionPlan(
        role_id=report.role_id,
        profile_version=report.profile_version,
        positions=positions,
    )


def _by_position(
    evidence_ids: tuple[str, ...], by_id: dict[str, Evidence]
) -> dict[str, tuple[str, ...]]:
    """Split one match's citations by the position each belongs to.

    A single requirement can be answered by evidence from two employers. On a
    CV that is two bullets under two headings, not one bullet that spans them.
    """
    split: dict[str, list[str]] = {}
    for evidence_id in evidence_ids:
        split.setdefault(by_id[evidence_id].position_id, []).append(evidence_id)
    return {position_id: tuple(ids) for position_id, ids in split.items()}


def _position_plan(
    position_id: str,
    entries: list[PlanEntry],
    *,
    by_id: dict[str, Evidence],
    profile: Profile,
) -> PositionPlan:
    sample = next(ev for ev in by_id.values() if ev.position_id == position_id)
    position = next(
        (p for p in profile.positions if p.company == sample.company),
        None,
    )

    return PositionPlan(
        position_id=position_id,
        label=sample.context or position_id,
        kind=sample.kind,
        detail=position.title if position else (sample.role or ""),
        period=_period(sample.start, sample.end),
        url=position.url if position else None,
        links=sample.links,
        entries=tuple(sorted(entries, key=lambda entry: entry.rank)),
    )


def _period(start: str | None, end: str | None) -> str:
    """Format a date range the way the template expects: "2022–present"."""
    if start is None:
        return ""
    finish = "present" if end in (None, "present") else str(end)[:4]
    return f"{start[:4]}–{finish}"

```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd core && uv run pytest tests/test_compose_plan.py -v && uv run ruff check . && uv run mypy`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add core/src/lazyapply_core/compose/plan.py core/tests/test_compose_plan.py core/tests/conftest.py
git commit -m "feat: build the selection plan from a FitReport

Requirements the model scored NONE are excluded -- no evidence means
nothing honest to write. Evidence is grouped by position because a CV is
organised by employer, and one requirement answered from two employers
is two bullets, not one."
```

### Task 14: Cache keys, and `lazyapply plan`

**Files:**
- Create: `core/src/lazyapply_core/compose/keys.py`
- Modify: `core/src/lazyapply_core/cli/cv.py`
- Modify: `core/src/lazyapply_core/cli/__init__.py`
- Test: `core/tests/test_compose_keys.py`, `core/tests/test_cli_cv.py`

**Interfaces:**
- Consumes: `SelectionPlan`, `PositionPlan`, `Evidence`
- Produces:
  - `normalize_requirement(text: str) -> str`
  - `position_key(position, *, by_id, model_id, prompt_version) -> str`
  - `plan_key(plan, *, by_id, model_id, prompt_version, template_version) -> str`
  - `PROMPT_VERSION: int`, `TEMPLATE_VERSION: int`

- [ ] **Step 1: Write the failing test**

Create `core/tests/test_compose_keys.py`:

```python
"""Cache keys. Exact hashes, never a similarity threshold.

A false reuse means sending a CV aimed at a different job -- far worse than
spending a fraction of a cent. So reuse is decided by equality, and similarity
is demoted to a display hint the user confirms.
"""

from lazyapply_core.compose.keys import normalize_requirement, plan_key, position_key


class TestNormalization:
    def test_wording_differences_collapse(self) -> None:
        a = normalize_requirement("5+ years React")
        b = normalize_requirement("5 years of experience with React")
        assert a == b

    def test_genuinely_different_requirements_do_not_collapse(self) -> None:
        assert normalize_requirement("5 years React") != normalize_requirement("5 years Vue")

    def test_case_and_punctuation_are_ignored(self) -> None:
        assert normalize_requirement("React.js!") == normalize_requirement("react js")


class TestPositionKey:
    def test_is_stable_across_runs(self, plan_fixtures) -> None:
        first = position_key(plan_fixtures["position"], **plan_fixtures["key_args"])
        second = position_key(plan_fixtures["position"], **plan_fixtures["key_args"])
        assert first == second

    def test_changes_when_the_evidence_text_changes(self, plan_fixtures) -> None:
        """content_hash is in the key, so rewording a block repays for it."""
        before = position_key(plan_fixtures["position"], **plan_fixtures["key_args"])
        args = {**plan_fixtures["key_args"]}
        args["by_id"] = plan_fixtures["reworded_by_id"]
        assert position_key(plan_fixtures["position"], **args) != before

    def test_changes_when_the_model_changes(self, plan_fixtures) -> None:
        before = position_key(plan_fixtures["position"], **plan_fixtures["key_args"])
        args = {**plan_fixtures["key_args"], "model_id": "claude-opus-5"}
        assert position_key(plan_fixtures["position"], **args) != before


class TestPlanKey:
    def test_changes_when_the_profile_changes(self, plan_fixtures) -> None:
        plan = plan_fixtures["plan"]
        before = plan_key(plan, **plan_fixtures["plan_key_args"])
        moved = plan.model_copy(update={"profile_version": "0000000000000000"})
        assert plan_key(moved, **plan_fixtures["plan_key_args"]) != before

    def test_changes_when_the_template_version_changes(self, plan_fixtures) -> None:
        """Editing the template must invalidate every stored CV."""
        before = plan_key(plan_fixtures["plan"], **plan_fixtures["plan_key_args"])
        args = {**plan_fixtures["plan_key_args"], "template_version": 99}
        assert plan_key(plan_fixtures["plan"], **args) != before

    def test_position_order_does_not_change_the_key(self, plan_fixtures) -> None:
        """The same set of positions is the same CV, whatever order they were
        grouped in."""
        plan = plan_fixtures["plan"]
        reversed_plan = plan.model_copy(update={"positions": tuple(reversed(plan.positions))})
        assert plan_key(reversed_plan, **plan_fixtures["plan_key_args"]) == plan_key(
            plan, **plan_fixtures["plan_key_args"]
        )
```

Add a `plan_fixtures` fixture to `core/tests/conftest.py` building on
`fit_fixtures` from Task 13: a `SelectionPlan` via `build_plan`, its first
`PositionPlan`, an `by_id` mapping of evidence, a `reworded_by_id` copy where
one `Evidence` has a different `content_hash`, and the two kwargs dicts.

Append to `core/tests/test_cli_cv.py`:

```python
def test_plan_prints_positions_and_a_key(seeded_cache) -> None:
    result = runner.invoke(
        app,
        [
            "plan",
            str(EXAMPLE / "roles/strong-match.txt"),
            "--data-dir", str(EXAMPLE),
            "--cache-dir", str(seeded_cache),
            "--fake",
            "--in-memory",
        ],
    )
    assert result.exit_code == 0, result.stdout
    assert "plan_key" in result.stdout
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd core && uv run pytest tests/test_compose_keys.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'lazyapply_core.compose.keys'`

- [ ] **Step 3: Write minimal implementation**

Create `core/src/lazyapply_core/compose/keys.py`:

```python
"""Cache keys for composed bullets and whole CVs.

Reuse is decided by exact equality, never by a similarity threshold. Three
reasons, all from Phase 1's own measurements:

- Cosine in this system is not calibrated. A correct match scored 0.353 and a
  nonsensical one 0.333 -- 0.020 apart. A figure like "85% similar" assumes a
  range the metric does not have.
- Job postings are mostly boilerplate, so two genuinely different roles
  already score high against each other.
- The failure is asymmetric. A false reuse means sending a CV aimed at a
  different job, which costs far more than the fraction of a cent it saves.

Similarity still has a job -- telling the user "this looks like the CV you made
for Meridian" -- but a human confirms it. See docs/phase-2-design.md.
"""

from __future__ import annotations

import re

from lazyapply_core.domain import Evidence, PositionPlan, SelectionPlan
from lazyapply_core.hashing import content_hash

PROMPT_VERSION = 1
"""Bumped whenever a compose prompt changes. In the key because the same
inputs through a different prompt are different output."""

TEMPLATE_VERSION = 1
"""Bumped whenever the CV template changes. In the plan key so editing the
template correctly invalidates every stored CV."""

_STOPWORDS = frozenset(
    {"a", "an", "and", "at", "experience", "for", "in", "of", "or", "the", "to", "with", "years"}
)
_NOT_ALLOWED = re.compile(r"[^a-z0-9]+")


def normalize_requirement(text: str) -> str:
    """Reduce requirement wording to its content tokens, sorted.

    "5+ years React" and "5 years of experience with React" are the same
    requirement written twice, and should share a cache entry. Normalisation
    stops here deliberately: chasing true semantic equivalence would buy a
    tunable threshold to save a Haiku call worth fractions of a cent.
    """
    tokens = (token for token in _NOT_ALLOWED.split(text.lower()) if token)
    return " ".join(sorted(token for token in tokens if token not in _STOPWORDS))


def position_key(
    position: PositionPlan,
    *,
    by_id: dict[str, Evidence],
    model_id: str,
    prompt_version: int = PROMPT_VERSION,
) -> str:
    """Identify one position's composed bullets.

    Includes each cited block's ``content_hash``, so rewording a piece of
    evidence correctly repays for the bullets that cite it.
    """
    parts = [position.position_id]
    for entry in sorted(position.entries, key=lambda e: e.requirement_id):
        parts.append(normalize_requirement(entry.requirement_id))
        parts.extend(
            sorted(f"{eid}:{by_id[eid].content_hash}" for eid in entry.evidence_ids)
        )
    parts.extend([model_id, str(prompt_version)])
    return content_hash("|".join(parts))


def plan_key(
    plan: SelectionPlan,
    *,
    by_id: dict[str, Evidence],
    model_id: str,
    prompt_version: int = PROMPT_VERSION,
    template_version: int = TEMPLATE_VERSION,
) -> str:
    """Identify a whole CV.

    Position order does not affect the key: the same set of positions is the
    same CV however it was grouped.
    """
    keys = sorted(
        position_key(p, by_id=by_id, model_id=model_id, prompt_version=prompt_version)
        for p in plan.positions
    )
    parts = [*keys, plan.profile_version, str(template_version)]
    return content_hash("|".join(parts))
```

Add the `plan` command to `core/src/lazyapply_core/cli/cv.py`. It needs the
same pipeline `cli/fit.py` runs, plus the parsed evidence, so write it out
rather than importing `fit._pipeline` — that helper returns only `(role,
report)` and widening its return type to serve a second caller would make
`fit` harder to read.

Add to the imports at the top of `cli/cv.py`:

```python
from lazyapply_core.cli._shared import CacheDir, Fake, InMemory, NoTelemetry, run_for
from lazyapply_core.compose.keys import plan_key
from lazyapply_core.compose.plan import build_plan
from lazyapply_core.config import Settings
from lazyapply_core.domain import Evidence, FitReport, Profile, Role
from lazyapply_core.embed import build_embedder
from lazyapply_core.embed.base import EmbeddingError
from lazyapply_core.evaluate import CitationError, EvaluationError, build_evaluator, evaluate_fit
from lazyapply_core.ingest.loader import load_evidence_dir
from lazyapply_core.ingest.parser import ParseError
from lazyapply_core.ingest.pipeline import ingest as run_ingest
from lazyapply_core.ingest.profile import load_profile, profile_version
from lazyapply_core.retrieve import ExtractionError, build_extractor, extract_role
from lazyapply_core.retrieve.retriever import build_pack
from lazyapply_core.store import build_store
from lazyapply_core.telemetry import Run

RoleFile = Annotated[Path, typer.Argument(help="Plain-text job posting.")]
TopK = Annotated[int, typer.Option("--top-k", help="Candidates retrieved per requirement.")]
```

Then the command and its pipeline:

```python
def plan(
    role_file: RoleFile,
    top_k: TopK = 3,
    data_dir: DataDir = None,
    cache_dir: CacheDir = None,
    fake: Fake = False,
    in_memory: InMemory = False,
    no_telemetry: NoTelemetry = False,
) -> None:
    """Show what the composer would be asked to write, and the cache key.

    Costs nothing beyond the fit check it runs. Useful on its own: two
    postings that print the same plan_key will produce the same CV, which is
    visible here before any composing happens.
    """
    settings = settings_for(data_dir, cache_dir)
    run = run_for("plan", settings, no_telemetry=no_telemetry)

    if not role_file.is_file():
        raise abort(f"role file not found: {role_file}")

    try:
        role, report, profile, evidence = _plan_inputs(
            role_file, settings, top_k=top_k, fake=fake, in_memory=in_memory, run=run
        )
    except (
        ParseError,
        ExtractionError,
        EmbeddingError,
        EvaluationError,
        CitationError,
        ValueError,
    ) as exc:
        raise abort(str(exc)) from exc

    selection = build_plan(report=report, role=role, profile=profile, evidence=evidence)
    by_id = {ev.evidence_id: ev for ev in evidence}

    typer.echo(f"{role.title}\nverdict   {report.verdict.value.upper()}")

    for position in selection.positions:
        typer.echo(f"\n{position.label}  ({position.period})")
        for entry in position.entries:
            ids = ", ".join(entry.evidence_ids)
            typer.echo(f"  rank {entry.rank}  {entry.requirement_id:<28}  {ids}")

    key = plan_key(selection, by_id=by_id, model_id=settings.judgment_model)
    typer.echo(f"\nplan_key  {key}")


def _plan_inputs(
    role_file: Path,
    settings: Settings,
    *,
    top_k: int,
    fake: bool,
    in_memory: bool,
    run: Run,
) -> tuple[Role, FitReport, Profile, tuple[Evidence, ...]]:
    """Everything build_plan needs: the role, the report, the hard facts and
    the evidence the citations point at."""
    profile = load_profile(settings.profile_path)
    embedder = build_embedder(settings, fake=fake, run=run)
    store = build_store(settings, in_memory=in_memory)
    if in_memory and store.count() == 0:
        run_ingest(settings, embedder=embedder, store=store)

    role = extract_role(
        role_file.read_text(),
        extractor=build_extractor(settings, fake=fake, run=run),
        cache_dir=settings.roles_cache,
    )
    pack = build_pack(role, embedder=embedder, store=store, top_k=top_k)

    report = evaluate_fit(
        role,
        pack,
        profile,
        evaluator=build_evaluator(settings, fake=fake, run=run),
        thresholds=settings.thresholds,
        profile_version=profile_version(profile),
    )
    return role, report, profile, load_evidence_dir(settings.evidence_dir)
```

Register it in `cli/__init__.py`:

```python
app.command("plan")(cv_cmd.plan)
```

- [ ] **Step 4: Run the full suite and the command**

Run: `cd core && uv run pytest -q && uv run ruff check . && uv run ruff format --check . && uv run mypy`
Expected: PASS

Run: `cd core && uv run lazyapply plan ../data/example/roles/strong-match.txt --data-dir ../data/example --fake --in-memory`
Expected: positions, ranked entries, and a `plan_key`. Run it twice — the key
must be identical.

- [ ] **Step 5: Commit**

```bash
git add core/src/lazyapply_core/compose/keys.py core/src/lazyapply_core/cli/ core/tests/test_compose_keys.py core/tests/test_cli_cv.py core/tests/conftest.py
git commit -m "feat: cache keys for positions and plans, and lazyapply plan

Reuse is exact-hash, never a similarity threshold. Phase 1 measured
matching and non-matching scores 0.020 apart, so a figure like 85%
assumes a range the metric does not have -- and a false reuse means
sending a CV aimed at a different job.

Requirement wording is normalised so '5+ years React' and '5 years of
experience with React' share an entry. Normalisation stops there."
```

> **REVIEW GATE — Slice 4.** Stop. Walk the user through the rank table, why
> one requirement answered from two employers becomes two bullets, what is in
> each cache key and why, and why `plan_key` is order-independent. This closes
> the foundation: a real PDF, a trim loop, and a plan — all for $0.

---

## After this plan

Slices 5–9 get their own plan, written once this one ships:

| Slice | Content |
|---|---|
| 5 | `Composer` protocol, offline fake, structured-output schema, LangGraph wiring |
| 6 | `ClaudeComposer` — the first model call, `lazyapply cv role.txt` |
| 7 | `verify/content.py` — citations, numbers, terms, durations, facts, coverage; the repair cycle |
| 8 | `.cache/bullets/` and `.cache/cvs/` with manifests; reuse |
| 9 | Eval extension, README, the architecture diagram |
