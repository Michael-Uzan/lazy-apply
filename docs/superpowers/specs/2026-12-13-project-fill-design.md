# Project fill: use spare page room for projects

## Intent

A CV for the mechanical-profile GenAI role rendered one project and left ~1/5 of the page empty,
while Hlid and Lazy Apply, both strong fits, stayed off. Today a project appears only if a
requirement matched its evidence, and nothing refills room afterwards. The owner's stance: adding
projects is never bad. Even one at the bottom helps. Every CV should show at least one or two.

## Goals

- Spare room is spent on projects, best fit for *this role* first.
- A CV always shows projects: a floor of two full entries where the profile has them.
- Beyond room for full entries, one compact line lists the remaining projects with their links.

## Non-goals / anti-goals

- No `featured` flag, no new front-matter field, no counting of `##` blocks as a proxy for size.
- The model never writes a name, URL or date on the line. Code owns every fact.
- Never push the CV onto a second page, and never drop experience bullets to make room for
  *extra* projects (the floor of two is the only exception: see Floor).

## Approaches

1. **Fill after the trim loop (chosen).** Measures real room by rendering. Costs local
   WeasyPrint renders and one composer call per added project.
2. Fill before the quota from an estimate: no re-renders, but it is the guessing the quota
   docstring already says it cannot do. Rejected.
3. Raise the cap on matched projects only: does not help when nothing matched. Rejected.

## Design

**1. Judge fit (one cached model call).** Given the role and every profile project not already
in the plan (name plus a short digest of its evidence), the model returns the project ids
ordered by fit to *this* role, each with a one-line reason. It weighs what the role asks for:
end-to-end beats vanilla frontend, RAG/AI beats a small app for an AI role, a routed app with
state, tests and lint beats a one-screen demo, a recent project beats an old one. Recency comes
from `start:` where the owner gave it, otherwise the model reads dates in the prose and says it
does not know. Schema: a list constrained to the offered ids, so no project can be invented.
Cached per exact prompt, like judgments (one question, one answer). Lives in `compose/`, with
its prompt in `prompts.py`, layout in its own module, per the rules.

**2. Fill in code, in tiers, after the page fits.**
- *Floor:* if fewer than two projects are planned, promote the top-ranked unplanned ones to full
  entries (two bullets each, composed like any project) until there are two. If the page does
  not fit, the trim loop trims as usual; the floor may cost the weakest experience bullets, once,
  by design.
- *Room:* then, one project at a time in rank order, add a full entry, re-render, and keep it
  only if the page still fits and nothing else changed for the worse. First miss stops the
  fill. Bounded by a config cap on added projects.
- *Link line:* every remaining project, in rank order, is listed on one line at the end of the
  Projects section, `Name (Code) (App) | Name | ...`, built by code from evidence front matter.
  A project promoted to a full entry leaves the line. The line is capped (config) and must fit
  on one rendered line; names that overflow are dropped from the tail, lowest fit first.
  Page-count check runs on the finished page like any other.

**3. Verification.** The link line is a new fact surface. The existing link check must see its
URLs as expected, and a test must show the line carries only evidence-sourced names and URLs.
Added projects go through the normal compose, verify and render path unchanged.

## Constraints

- Offline tests with fakes only (`FakeComposer`, a fake project ranker). The ranker is a new
  Protocol in its package `base.py` with a real and a fake implementation.
- Every number (added-project cap, line cap, floor of 2) in `config.py`.
- Telemetry logs counts and cost only, never prompt text.
- Plan and `cv` cache keys must change when the ranking changes the CV: bump the key version.
- `plan` command shows the fill it would do, as it shows quota and cuts now.

## Left to the builder

Exact layout budget key for the link line; where in the graph the fill node sits (after
`render`, looping back through `compose`/`render`); the digest format sent to the ranker; test
layout. Reproducing needs a throwaway `--cache-dir` and API key; unit tests need neither.

## Deliverable shape

One branch (`fix/project-underfill`), small slices with a stop after each: ranker, link line,
fill loop, CLI/plan display, README/rules check.
