# Years of Experience in the CV Summary — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Open the CV summary with "`<title>` with N+ years of experience …", from the entry of `profile.looking_for` that fits the posting.

**Architecture:** The model picks an entry's number; code copies its title and years, applies the 3-year rule and puts the opening on `SelectionPlan`. The summary model writes only what follows. The pick is one more method on `Composer`, so it reuses that client's retry, telemetry and fake.

**Tech Stack:** Python 3.12, pydantic v2, LangGraph, pytest, ruff, mypy strict.

**Spec:** `docs/superpowers/specs/2026-12-08-summary-years-design.md`

## Global Constraints

- Opening, exactly: `{title} with {years}+ years of experience`. Shown only when `years >= 3`.
- The pick is shown titles, never years. The list is never shown to the fit check (`render_facts` is unchanged).
- `PROMPT_VERSION` is 3. `TEMPLATE_VERSION` is unchanged.
- Prompt text only in `compose/prompts.py`; layout in `compose/brief.py`.
- Every test docstring names the wrong implementation it catches. No network in tests.
- No real career data in any committed file.
- Check before each gate, from `core/`: `uv run pytest && uv run ruff check . && uv run ruff format --check . && uv run mypy`.
- **Each task ends at a gate:** show the result, wait for the owner's yes, then commit, staging file by file. Never merge.

## Review Focus

1. The model answers a number outside the list, or 0 — no opening, no crash.
2. The fitting entry is under 3 years while another is longer — no opening.
3. The owner edits a title or a number — the next run does not serve the old CV.
4. An existing `profile.json` with no `looking_for` — loads, no pick call, summary as before.
5. A non-GENERATE verdict in `lazyapply plan` — no pick call.

---

### Task 1: Remove the date counting, keep the sentence machinery

**Files:** `compose/experience.py`, `compose/plan.py`, `tests/test_compose_experience.py`, `tests/test_compose_plan.py`, `tests/test_compose_graph.py`

**Interfaces — Produces:** `experience.summary_opening(title: str, years: int) -> str`, `experience.join_summary(opening, rest) -> str`, `build_plan(..., opening: str = "")`.

- [ ] **Step 1:** `git reset --soft e87fe45`. The one local commit was never pushed, so the history never shows the dropped version. All work stays in the tree.
- [ ] **Step 2: Change the tests.** Delete `TestWhichJobsCount`, `TestMonthArithmetic`, their helpers, `test_no_years_means_no_opening` and the graph's `TestSummaryOpening`. Replace the plan's `TestSummaryOpening` with:

```python
plan = build_plan(**fit_fixtures_strong, opening="X with 8+ years of experience")
assert plan.summary_opening == "X with 8+ years of experience"
assert build_plan(**fit_fixtures_strong).summary_opening == ""
```

- [ ] **Step 3:** `uv run pytest tests/test_compose_plan.py` — fails: unexpected argument `opening`.
- [ ] **Step 4: Implement.** Delete `years_of_experience`, `MIN_MONTHS` and the month helpers; `build_plan` takes `opening` instead of `today`. Rewrite the module docstring: why the years are declared and not computed (see the spec's "What was tried and dropped").
- [ ] **Step 5:** full check passes. **Gate**, then commit `feat(compose): let code write the start of the summary`, with spec and plan.

---

### Task 2: Pick the entry that fits the posting

**Files:**
- Modify: `domain/profile.py`, `domain/__init__.py`, `config.py`, `compose/{schema,prompts,brief,base,claude,fake,cache,keys,experience,pipeline}.py`, `cli/cv.py`, `evals/cv.py`, `data/example/profile.json`
- Test: `tests/test_compose_experience.py`, `test_compose_brief.py`, `test_claude_composer.py`, `test_compose_graph.py`, `test_profile.py`

**Interfaces — Produces:**
- `TargetRole(title: str, years: int)` (frozen, `years >= 0`); `Profile.looking_for: tuple[TargetRole, ...] = ()`
- `PickedTitle(entry: int | None)` in `schema.py`; entries are numbered from 1
- `Composer.pick_title(role: Role, titles: tuple[str, ...]) -> PickedTitle`
- `render_pick(role: Role, titles: tuple[str, ...]) -> str`
- `keys.pick_key(role_id: str, titles: tuple[str, ...], *, model_id: str) -> str`
- `cache.TitleCache(directory).get(key) -> PickedTitle | None`, `.put(key, picked)`; `Settings.titles_cache` = `cache_dir / "titles"`
- `experience.MIN_YEARS = 3`; `experience.opening_for(role, profile, *, composer, cache: TitleCache | None = None) -> str`
- `plan_for(..., opening: str = "")`; `compose_cv(..., titles: TitleCache | None = None)`
- `FakeComposer.picks: int`

- [ ] **Step 1: Write the failing tests.** `ENTRIES = (("Full-Stack & AI Engineer", 8), ("QA Engineer", 1))`; a `Picks(FakeComposer)` returns a fixed `entry` and counts calls.

| Test | Setup | Expected |
|---|---|---|
| the picked entry is copied | `entry=1` | `"Full-Stack & AI Engineer with 8+ years of experience"` |
| three years is enough | one entry of 3 | opening with `3+` |
| a short entry gets nothing | `entry=2` | `""` |
| none picked | `entry=None` | `""` |
| number outside the list | `entry=0`, then `entry=3` | `""` both |
| no list | `looking_for=()` | `""`, `picks == 0` |
| no entry long enough | only the 1-year entry | `""`, `picks == 0` |
| the pick is cached | two calls, `TitleCache(tmp_path)` | `picks == 1`, same opening |
| an edited number needs no new pick | cached, then years 8 → 9 | `picks == 1`, `9+` |
| an edited title picks again | cached, then a title changed | `picks == 2` |

Brief: `render_pick` contains `"1. Full-Stack & AI Engineer"`, `"2. QA Engineer"`, the role title and each requirement text.

Claude composer (injected client, as the neighbouring tests do): `pick_title` sends `PICK_SYSTEM`, `output_format=PickedTitle`, and the user message contains no `"8"` from the entry's years.

Profile: a JSON without `looking_for` loads with `()`; `"years": -1` is rejected.

Graph, with the example profile:

```python
result = compose_cv(composer=FakeComposer(), **inputs(fit_fixtures_strong))
assert result.plan.summary_opening == "Full-Stack & AI Engineer with 8+ years of experience"
assert result.summary.startswith(result.plan.summary_opening)
assert result.summary.count(result.plan.summary_opening) == 1
```

- [ ] **Step 2:** run those files — fail on missing names.
- [ ] **Step 3: Implement.** `opening_for` returns early when no entry reaches `MIN_YEARS`. `FakeComposer.pick_title` returns the title sharing the most words with `role.title`, or none when no word is shared. `compose_cv` calls `opening_for` after the verdict gate; `cli cv` passes `TitleCache(settings.titles_cache)`; `cli plan` calls it only for GENERATE; `evals/cv.py` passes the same opening to `plan_for`. Prompt:

```
You are given a job posting and a numbered list of titles a candidate works under. Answer with the number of the one title that is the same line of work as the posting, or no number if none is. Different names for the same work count as the same: a software developer, a software engineer and a backend developer can describe one job. A different discipline does not count, however senior. When two fit, answer the closer one.
```

Example profile:

```json
"looking_for": [
  { "title": "Full-Stack & AI Engineer", "years": 8 },
  { "title": "QA Engineer", "years": 1 }
]
```

- [ ] **Step 4:** full check passes. Then
`uv run lazyapply cv ../data/example/roles/strong-match.txt --fake --in-memory --top-k 5 --data-dir ../data/example --out <scratchpad>/check.pdf`
Expected: one page, summary opens "Full-Stack & AI Engineer with 8+ years of experience". With the owner's `looking_for` in their own profile, run the real NVIDIA posting and show it.
- [ ] **Step 5: Gate**, then commit `feat(compose): open the summary with declared years of experience`.

---

### Task 3: No invented duration in the summary

**Files:** `compose/verify/prose.py`, `compose/verify/content.py`, `compose/nodes.py` (`verify`); tests `tests/test_verify_prose.py`, `tests/test_compose_repair.py`

**Interfaces — Produces:** `prose.SUMMARY_ID = "summary"`; `prose.verify_summary(text: str, bullets: Mapping[str, PositionBullets]) -> tuple[Violation, ...]`; `verify_content(..., summary: str | None = None)`, which checks `summary.removeprefix(plan.summary_opening)`.

`SUMMARY_ID` as the violation's `position_id` is the whole routing: `after_verify` sees it as repairable, `repair` clears no bullets, `summarize` runs again. `graph.py` does not change.

- [ ] **Step 1: Write the failing tests.**
  - `"building APIs for four years."`, no such bullet → one `DURATION` violation with `position_id == SUMMARY_ID`
  - `"mentoring over two years."` when a bullet says `"over two years"` → `()`
  - `verify_content` with opening `O` and `summary=f"{O} building APIs."` → no `DURATION`
  - first summary says `"across nine years."`, the second is clean → `repairs == 1`, `summaries == 2`, `positions == len(result.plan.positions)`
  - every summary says it → `CompositionError` matching `"duration"`
- [ ] **Step 2:** run both files — fail on the missing function.
- [ ] **Step 3: Implement**, reusing `_DURATION` and the substring rule of `_durations`. Update the `prose.py` docstring.
- [ ] **Step 4:** full check, the render command above, and `uv run lazyapply eval --cv --fake --in-memory --data-dir ../data/example`. Grep `README.md`, `docs/how-it-works.md` and `CLAUDE.md` for claims this made wrong, and document `looking_for` where the profile is described.
- [ ] **Step 5: Gate**, then commit `feat(compose): check the summary for invented durations`, push, open the PR (`.claude:` line, `Verified:` line).
