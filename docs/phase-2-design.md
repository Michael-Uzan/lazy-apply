# Lazy Apply — Phase 2: CV Composer

**Status:** implemented, with two items deferred (marked below)
**Date:** 2026-11-21
**Depends on:** Phase 1 (`docs/phase-1-design.md`), complete

## Goal

`lazyapply cv <role.txt>` turns a `GENERATE` verdict into a professional
one-page PDF CV, tailored to the role, where every tailored sentence is
traceable to a piece of evidence and every hard fact comes verbatim from
`profile.json`.

Phase 2 is complete when that command produces a PDF that passes every
verification in this document, and a second run against a near-identical role
costs nothing.

## The load-bearing idea

Phase 1: *retrieval decides candidacy, the model decides sufficiency, code owns
the verdict.*

Phase 2: **the model writes prose. Code owns the facts and the layout.**

Consequences that shape every decision below:

- The model never emits a document. It emits **slot content** — bullets keyed
  to a position, each citing `evidence_ids`. Code assembles the template.
- Name, phone, email, links, employers, titles, dates, degrees: interpolated
  from `profile.json`. Never generated.
- Page length is enforced by measurement and by dropping ranked content, never
  by asking the model to be shorter.

## Why LangGraph, honestly

Most of this pipeline is a straight line, and a straight line does not need a
graph framework. LangGraph earns its place because of **two cycles**:

- `verify_content` → `repair` → `verify_content` (at most once)
- `measure` → `trim` → `assemble` → `render` → `measure` (at most five times)

A cycle with accumulating state is the one thing a plain chain cannot express.
That is the honest reason, and it is also the whole teaching surface — nodes,
conditional edges, state reducers, loop bounds.

**What this is not:** an agent swarm. "Verify one page" is `len(doc.pages) == 1`.
"Add links" is template interpolation. "Make PDF" is a library call. Wrapping
those as agents buys nondeterminism and latency for work that `len()` does
exactly. Only composition needs a model.

## Architecture

```
FitReport ──> gate ──(verdict != GENERATE)──> gap list, no CV
               │
             select          pure    evidence → requirement, grouped by
               │                     position, ranked for trimming
             reuse?          pure    plan_key hit in .cache/cvs/
               │                       → return the stored PDF, $0, END
               │
             compose         MODEL   one call per position
               │                     (each cached by position_key)
             summarize       MODEL   one call, sees the chosen bullets
               │
             verify_content  pure    citations · numbers · terms · durations
               │                     · hard facts · coverage
               └── fail ──> repair   MODEL, max 1, failing positions only
               │              └──────┘
             assemble        pure    jinja2 + profile.json verbatim
             render          pure    WeasyPrint → PDF + box geometry
             measure         pure    page count · line budgets · link annotations
               └── over ──> trim     pure, drop lowest-ranked bullet
               │              └──> assemble ↺  (max 5)
               │
             persist         pure    cv.pdf + manifest.json
```

Twelve nodes. Three call a model (`compose`, `summarize`, `repair`); the other
nine are pure functions, unit-testable with no API key.

**Content verification runs before render.** A CV that fails fact-checking
should not cost a render, and an early repair is cheaper than a late one.

### State

```python
class ComposeState(TypedDict):
    report: FitReport
    pack: EvidencePack
    profile: Profile
    plan: SelectionPlan
    bullets: dict[str, tuple[Bullet, ...]]   # keyed by position_id
    summary: str
    html: str
    pdf: bytes
    violations: tuple[Violation, ...]
    repairs: int    # bounded at 1
    trims: int      # bounded at 5
```

Both counters are bounds, not retries-until-success. Exhausting either is a
hard failure with a readable reason, not a silently worse CV.

### Composition granularity

One model call **per position**, plus one for the summary.

| Granularity | Cache hit on a similar role | Prose quality |
|---|---|---|
| per bullet | best (1 of ~7 calls repaid) | bullets repeat phrasing — each call is blind to the others |
| **per position** | **good (1 of ~4 calls repaid)** | **bullets within a job are written together** |
| whole CV | none — any change repays everything | best, but defeats the dedup design |

Per position is the balance. The summary call runs last so it can see the
bullets that were actually chosen.

## The template is the specification

`docs/cv-template/cv_template.docx` is the design source of truth. **No code
reads it.** WeasyPrint cannot read `.docx`; the renderer's input is an HTML +
print-CSS template authored to match the measurements below.

Values extracted from the document XML (`w:sz` is half-points):

| Property | Value | Source |
|---|---|---|
| font | Arial | `docDefaults/rPrDefault` (not the theme's Calibri) |
| body | 11 pt | `w:sz=22` |
| name | 25 pt bold | `w:sz=50` |
| contact line | 12 pt bold | `w:sz=24` |
| section heading | 13 pt bold | `w:sz=26` |
| line spacing | 1.15 | `w:line=276 auto` |
| page | A4 | `pgSz 11909 × 16834` twips |
| margins | 1.0 in, all sides | `pgMar 1440` |
| bullet glyphs | ● ○ ■ | `numbering.xml` |

### Page budget, derived

```
usable height  (11.69 − 2 × 1.0) in × 72        = 697.7 pt
body line      11 pt × 1.15                     =  12.65 pt
                                                  ───────────
                                                    55 lines
```

Spending that budget on three employers and one project, in body-line units:

| Section | 3-line bullets | 2-line bullets |
|---|---|---|
| name + contact | 3.4 | 3.4 |
| Summary (heading + 5) | 6.2 | 6.2 |
| Experience (heading + 3 × [1 + 2 bullets]) | 22.2 | 16.2 |
| Education (heading + 2) | 3.2 | 3.2 |
| Projects (heading + 1 + 2 + 3) | 7.2 | 7.2 |
| Hobbies (heading + 1) | 2.2 | 2.2 |
| section gaps (~0.5 × 6) | 3.0 | 3.0 |
| **total of 55** | **47.3** | **41.3** |

Both fit. Three-line bullets leave ~8 lines of slack, two-line leave ~14.
**Decision: 3 lines**, matching the system-design diagram rather than the
docx's "no more than 2 lines" note. The trim loop is therefore a safety net,
not the primary mechanism — which is the point.

### Which sections are tailored

| Section | Verbatim from `profile.json` | Written by the model |
|---|---|---|
| name, contact line | all | — |
| Summary | — | all (≤ 7 lines, asked for 4) |
| Experience | company, title, dates, URL | bullets (≤ 3 lines each) |
| Education | all | — |
| Projects | name, dates, Code/App URLs | *what* (≤ 2), *how* (≤ 3) |
| Hobbies | all (`Profile.hobbies`) | — |

### Layout constants live in Python

The stylesheet is **generated** from these values, and `verify.layout` checks
measured boxes against `BUDGET` in the same units, so Python must own the
numbers. If the stylesheet owned a second copy they would drift, and the drift
would be invisible — a budget check passing against a stylesheet that says
something else.

The page-capacity arithmetic below is design-time reasoning, not code: the
trim loop renders first and asks the renderer for real boxes, because a
character count says nothing about line count in a proportional font. `USABLE_PT`
and `MAX_LINES` were briefly shipped as constants and nothing ever read them.

This is the pattern already proven in `docs/diagrams/build.py`: values in
Python, stylesheet authored with `var(--token)`, resolved at build time,
`KeyError` on an unknown token.

```python
# compose/layout.py — transcribed from docs/cv-template/cv_template.docx
FONT_STACK  = "Arial, Helvetica, sans-serif"
BODY_PT     = 11.0
NAME_PT     = 25.0
CONTACT_PT  = 12.0
SECTION_PT  = 13.0
LINE_HEIGHT = 1.15
MARGIN_IN   = 1.0
PAGE        = "A4"

LINE_PT     = BODY_PT * LINE_HEIGHT            # 12.65

# derivation, kept as prose on BUDGET rather than as code:
#   (11.69 - 2 * MARGIN_IN) in * 72 = 697.7pt usable
#   697.7 // 12.65                  = 55 body lines

BUDGET = {"summary": 7, "bullet": 3, "project_what": 2,
          "project_how": 3, "hobbies": 1}
```

## Domain changes

| Type | Change | Driven by |
|---|---|---|
| `Evidence` | `+ kind: EvidenceKind`, `+ links: tuple[Link, ...]` | Projects section |
| `Profile` | `+ phone: str`, `+ hobbies: str` | contact line, Hobbies section |
| `Position` | `+ url: HttpUrl \| None` | company hyperlink |
| `Education` | `+ url: HttpUrl \| None` | school hyperlink |
| new | `Bullet`, `SelectionPlan`, `Violation`, `CvManifest` | — |

`position_id` is the slug of the employer or project name (`northwind`,
`lazy-apply`), derived by the existing `ingest/slug.py`. It keys the bullet
cache and groups evidence in the plan, so it must be stable across runs for
the same reason evidence ids are readable and stable.

### Project evidence shape

Evidence is currently company-scoped — every block belongs to an employer.
Projects need a name, a year range and two links. Rather than a second
storage path, evidence frontmatter gains an optional `kind`:

```markdown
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
tags: [rag, qdrant, voyage, langgraph, evals]

Built a citation-verified retrieval pipeline that …
```

Projects then flow through the same ingest → retrieve → match → compose path
as employment evidence, which means **Lazy Apply can be cited as evidence
against an LLM/RAG requirement**.

Cache safety: `parser.py:121` computes `content_hash(composed)` — the hash
covers the *composed* text, not the raw body. Changing composition for
projects therefore re-embeds correctly rather than serving a stale vector.

## Verification

Every check below is pure code. The only model call in the verification path
is the single bounded `repair`.

### Content stage — before render

| Check | Rule | Failure |
|---|---|---|
| citations | every `evidence_id` in a bullet exists in the pack | hard |
| numbers | every numeral in a bullet appears in its cited evidence | hard |
| terms | every technology named appears in the known vocabulary — see below | hard |
| durations | every span in a bullet appears in the evidence that bullet cites — see below | hard |
| hard facts (page) | employer, title and dates on the page are byte-identical to the selection plan | hard |
| hard facts (plan) | every employment heading in the plan is byte-identical to `profile.json` | hard |
| coverage | every must-have **the plan asked for** has ≥ 1 bullet citing the same evidence | hard |

The citation verifier from slice 8 runs here unchanged.

Both links of the hard-fact chain are checked. Checking only the first would
pass a plan whose own heading had drifted from the profile — which is not
hypothetical: the plan builder once read these fields off evidence front
matter. Projects are checked against the plan only, because a project has no
`Profile.position` by design.

Coverage is measured against the plan rather than the report, because
`compose.quota` drops planned entries on purpose to fit the page. A
report-driven check would fail every quota'd CV — a verifier failing the
design rather than the document.

**Known vocabulary** is the union of every `tags:` entry across all evidence,
the prose of the evidence itself, `profile.stack`, and the tokens of the role's
own requirement text. The evidence prose is in the union because a block that
names Kafka in a sentence without tagging it has still claimed Kafka, and
leaving it out would flag a correctly grounded bullet. A bullet
may name a technology only if it appears in that union. This is a closed set
computed at plan time, so the check is a set membership test with no judgment
in it. A term outside the union means the model introduced a technology
nobody has claimed — which is exactly the failure worth catching.

**Number verification is the highest-value check in this document.** Evidence
reads "cut manual triage 60%", the CV reads "65%" — a reader cannot detect it,
and it is the failure that makes the whole system untrustworthy. It is also a
regex and a set membership test.

### Durations: never derived

A claim like *"6 years with React and TypeScript"* would have to be verified by
deriving a span from employment dates and deciding which jobs count as React
work — judgment, in a check that has none. So a span is never derived: it is
allowed only where a block the bullet cites already states it, and code injects
any span the page needs from `profile.positions`.

> Do not verify what you can make impossible.

This is the same move Phase 1 makes with dates and degrees. The first
implementation forbade spans outright, which read as the stricter rule and was
in fact the weaker one: the example evidence says *"Onboarded four junior
engineers over two years"*, so a composer quoting its own evidence verbatim
failed. A check that fires on correct content is a check that gets switched
off, and grounding the span in the cited block keeps the guarantee that
mattered.

### Layout stage — after render

| Check | Rule |
|---|---|
| page count | `len(document.pages) == 1` |
| line budgets | `box.height / LINE_PT <= BUDGET[section]`, measured from real boxes |
| link annotations | the PDF carries real link annotations, not blue text |
| URL fidelity | the set of URLs in the PDF equals the set in `profile.json` |

Line budgets are measured from WeasyPrint's laid-out boxes. Arial is
proportional, so counting characters would be meaningless.

Over-budget does not fail immediately — it feeds `trim`, which drops the
lowest-ranked bullet by the FitReport ordering:

```
must-have + STRONG   →  keep longest
must-have + PARTIAL
nice-to-have + STRONG
nice-to-have + PARTIAL  →  drop first
```

Trimming keeps exactly the content that justifies the verdict. Failure is
reported only when five trims cannot reach one page.

### Deliberately not verified at runtime

| Not a runtime check | Why | Where instead |
|---|---|---|
| font, size, format | code **controls** these; the check can never fire | PDF snapshot test in `pytest` |
| URLs return HTTP 200 | network-dependent, flaky, breaks offline tests and reproducibility | separate `lazyapply doctor` |

One genuine runtime risk remains: if Arial is absent on the host, WeasyPrint
substitutes silently and every layout calculation is wrong while the PDF still
looks plausible. A single startup assertion that the family resolves covers it.

## Caching and reuse

`settings.cache_dir` is already authoritative. Nothing new to decide — two
directories are added beside the two that exist:

```
.cache/
  roles/<role_hash>.json          exists   extracted requirements
  usage.jsonl                     exists   telemetry
  bullets/<position_key>.json     NEW      composed bullets for one position
  cvs/<plan_key>/v<N>/            NEW      cv.pdf · cv.html · content.json · manifest.json
```

Filesystem with content-hash keys, not SQLite. Phase 1's character is
artifacts you can `cat`: a hash-keyed directory is inspectable, git-diffable,
testable with `tmp_path`, and needs no migrations. Phase 3 can swap it behind
a Protocol seam, the way `VectorStore` already is.

### Keys

```python
position_key = sha256(
    position_id,
    sorted (evidence_id, content_hash) for the selected evidence,
    sorted normalized requirement keys,
    model_id,
    prompt_version,
)

plan_key = sha256(
    sorted position_keys,
    profile_version,
    template_version,
)
```

Requirement keys are normalized — lowercased, punctuation stripped, stopwords
dropped, tokens sorted — so *"5+ years React"* and *"5 years of experience with
React"* collide. Normalization stops there; chasing semantic equivalence would
buy a tunable threshold to save a Haiku call worth fractions of a cent.

### Manifest

A stored PDF alone cannot be safely reused, because nothing records why it was
built.

```json
{
  "plan_key": "…",
  "role_id": "207aace0a6157aff",
  "role_title": "Senior Full-Stack Engineer",
  "company": "Meridian Systems",
  "profile_version": "f9bf16560de73b1e",
  "template_version": 1,
  "created_at": "2026-11-21T20:04:00Z",
  "bullets": [
    {"requirement_id": "…", "evidence_id": "…", "position_key": "…"}
  ],
  "requirement_vector": [0.013, -0.21, "…"]
}
```

`profile_version` and `template_version` correctly invalidate every stored CV
when the profile or the template changes.

> **Deferred.** `requirement_vector` is not stored, and the similarity prompt
> described under *Reuse is exact* is not built. The prompt is the vector's only
> reader, and its threshold needs labelled role pairs the golden set does not
> carry. See [the plan](superpowers/plans/2026-11-23-cv-composer-model-and-cache.md).

### Reuse is exact, never a threshold

A similarity cutoff was considered and rejected as the reuse gate.

- **Cosine in this system is not calibrated.** Phase 1 measured matching and
  non-matching retrieval scores separated by 0.020 — a correct match at 0.353,
  a nonsensical one at 0.333. A number like "0.85" assumes a range the metric
  does not have.
- **Job postings are mostly boilerplate.** Any two engineering postings share
  "5+ years", "cross-functional", "fast-paced". Document-to-document cosine
  between genuinely different roles already sits high.
- **The failure is asymmetric.** False reuse means sending a CV aimed at a
  different job. That costs far more than the fraction of a cent it saves.

So:

| Signal | Computed by | Action |
|---|---|---|
| `plan_key` equal | exact hash | auto-reuse the stored PDF, $0, no prompt |
| `position_key` equal | exact hash | auto-reuse those bullets, $0 |
| cosine over requirement sets | embedding | **display only** — `94% similar to Meridian Systems (Nov 3). Reuse? [y/N]` |

The similarity threshold survives only as the cutoff for *whether to mention* a
past CV, where being wrong wastes a line of output. It is tuned from labelled
role pairs in the golden set, the way `top_k=3` was — not guessed.

Reuse also fixes a quality problem, not only a cost one: the model is not a
pure function of its input (Phase 1 saw Opus rename a slug on byte-identical
text). Without a cache, two near-identical roles yield two differently-worded
CVs. With one, the cache is the source of truth.

## Module layout

Every file targets ~200 lines.

```
core/src/lazyapply_core/compose/
  layout.py            constants transcribed from the docx
  plan.py              select · rank · plan_key              pure
  prompts.py
  schema.py            structured-output models
  base.py              Composer protocol
  fake.py              offline composer
  claude.py            ClaudeComposer (claude-haiku-4-5)
  cache.py             bullets/ and cvs/
  graph.py             LangGraph wiring — small, nodes live elsewhere
  verify/
    content.py         citations · numbers · terms · durations · facts · coverage
    layout.py          pages · line budgets · link annotations
  render/
    assemble.py        jinja2
    weasy.py           WeasyPrint
    trim.py            ranked dropping
core/src/lazyapply_core/templates/
  cv.html.j2
  cv.css.j2
```

New dependencies: `langgraph`, `weasyprint`, `jinja2`. All OSS, all free.

## Build order

Nine slices, each ending in something runnable. Five cost nothing.

| # | Slice | Runnable result | Cost |
|---|---|---|---|
| 1 | project evidence shape, parser, domain fields | `lazyapply evidence list` shows projects | $0 |
| 2 | `layout.py`, templates, `assemble`, `render` against **hardcoded placeholder bullets** | `lazyapply cv --preview` → a real PDF from `profile.json` | $0 |
| 3 | `verify/layout.py` + `trim` | an overstuffed fixture trims to one page | $0 |
| 4 | `plan.py` — select, rank, `plan_key` | `lazyapply plan role.txt` | $0 |
| 5 | Composer protocol + offline fake + schema + graph wiring | the whole graph runs end to end, offline | $0 |
| 6 | `ClaudeComposer` | `lazyapply cv role.txt` | ~$0.01 |
| 7 | `verify/content.py` + `repair` | corrupting a number is a hard failure | small |
| 8 | `bullets/` + `cvs/` + manifest | a second run costs nothing | — |
| 9 | eval extension + README | `lazyapply eval --cv` | small |

**Slice 2 is the important one.** The template renders as a real PDF, judged by
eye, before a single token is spent. Everything expensive comes after the
layout is known to be right.

Pure logic is written test-first: `plan.py`, `trim.py`, both verifiers,
`layout.py` arithmetic, the cache keys.

## Evaluation

`core/evals/golden.yaml` gains CV cases. As in Phase 1, most metrics are
assertions rather than judgments.

| Metric | Target |
|---|---|
| fact violations | **0** — non-zero is a bug, not a score |
| must-have coverage in the CV | 100% of met must-haves represented |
| page count | exactly 1 |
| line budgets | within template |
| cache hit rate on a second run | 100% |
| cost per CV, cold and warm | reported, not targeted |
| prose quality | LLM judge over a small sample — the only non-deterministic metric |

> **Deferred.** The prose-quality judge is not built. It needs a rubric and a
> sample design this document does not give, and would spend money on every eval
> run. See [the plan](superpowers/plans/2026-11-23-cv-composer-model-and-cache.md).

## Decisions carried from Phase 1

- A CV is produced **only** on `GENERATE`. `BORDERLINE` and `SKIP` return the
  gap list, as `domain/fit.py` already documents.
- Real career data stays gitignored; `data/example/` gains a project evidence
  file so the repo remains clonable and runnable.
- Telemetry records every model call, so `lazyapply cost` reports CV spend
  beside fit spend with no new machinery.

## Out of scope for Phase 2

Cover letters; multiple CV templates; a review UI for editing bullets before
render; `.docx` output; HTTP liveness checking of links; any backend, frontend
or multi-user concern; the architecture diagram, which is drawn at the end of
the phase from shipped code and measured numbers.
