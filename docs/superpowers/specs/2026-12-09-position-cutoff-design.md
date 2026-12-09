# Recency cutoff for employment positions — design

## Intent

A candidate with about 13 jobs gets every one of them on the CV. `compose/history.py` gives each
unmatched job a line, and `compose/quota.py` never empties a position, so a junior role from 20
years ago is still printed and the page runs to two. The quota was only measured up to 7
positions on one page. Past that point nothing keeps the page to one.

Code decides which jobs go on the page, and that decision happens before anything is written.

## The rule

An **employment** position is dropped if either of these is true:

- **(a)** it is not among the newest `MAX_POSITIONS` (7) employment positions on the plan, or
- **(b)** it ended more than `MAX_YEARS_BACK` (15) years before `now`.

Also:

- A strong match does not save a job. If an old job matched a must-have, it is still dropped.
- A current job (`"present"`) never ages out. The newest position is always kept.
- Jobs are only cut from the oldest end, so a cut can never leave a gap in the middle.
- Projects are not touched.
- The summary's years of experience are unchanged, because they are declared in
  `profile.json`.

| Case | Result |
|---|---|
| Ended exactly 15 years before `now` (same month) | Kept |
| Ended 15 years and 1 month before `now` | Dropped |
| 9 jobs, all recent | The 2 oldest are dropped |
| A job in `profile.json` with no evidence | Never reached the plan, so it uses no slot |
| Every job ended more than 15 years ago | The newest one is kept |

## Approaches

- **A. A separate stage between `build_plan` and `apply_quota` (chosen).** This follows the
  split `select` already makes: grouping is one job, and what fits on the page is another. Both
  callers that apply the quota (`pipeline.plan_for` and `nodes.select`) gain the stage in one
  line.
- B. Inside `build_plan`. That gives one place, but grouping tests would then depend on a page
  rule and on the clock. `plan.py`'s docstring keeps these apart deliberately.
- C. Filter `profile.positions` before `build_plan`. This breaks, because `_position_for` raises
  on employment evidence for a job that is not in the profile, and a dropped job's evidence is
  still in the pack.

## How

- New `compose/cutoff.py`, a pure function. It takes the plan's positions, the profile, `now`
  (year and month), `max_positions` and `max_years_back`. It returns the kept positions in their
  original order, plus a record of each cut position with its reason (too many, or too old).
- Dates are read from `profile.json` (joined on the slug, as `_position_for` does), not parsed
  from `PositionPlan.period`.
- "Newest" means latest end date, where `present` is the latest of all, with later start date
  as the tie-break. Rule (a) cuts a run from the old end of that order. Rule (b) also cuts a
  run from that end, because it reads the same end dates. Two runs from the same end give one
  run from that end, so there is no gap by construction, and a test proves it.
- `MAX_POSITIONS` and `MAX_YEARS_BACK` go in `config.py`, each with a docstring giving the
  reason for its value. 7 is the largest position count the quota measured on one page.
- The clock is read once, at the edge, and passed in as `now`. The pure function never reads
  it, which keeps it reproducible.
- **Order:** `build_plan` → cutoff → `apply_quota`, in both `plan_for` and `select`.
- **`lazyapply plan`** switches from bare `build_plan` to `plan_for`. This fixes an existing
  bug: today it skips `apply_quota`, so the plan and `plan_key` it prints are not the ones `cv`
  uses. It also prints each cut position and its reason (`cut  Acme (2004 - 2009): ended over
  15 years ago`).
- **A must-have that loses its only evidence** when a job is cut is printed as a note by
  `plan`. It is not a violation and does not change the verdict. The verdict is about fit, and
  the candidate really did the work. `_coverage` reads the plan, so it already treats a
  code-dropped requirement as a decision, the same way it treats the quota.
- **Cache keys:** no version bump. `plan_key` is built from the positions that survive, so a cut
  changes the key by itself. When nothing is cut, the plan is identical and reuse is correct.
  Bullets are cached per position, so a job that survives still reuses its bullets.
- Docstrings that become wrong get updated: `quota.py` ("Above seven positions…"), and the
  docstrings of `history.py` and `nodes.select`.

## Tests

The cutoff logic is written test-first. Fixtures are built through the real `build_plan` and
`history_entries`, not hand-typed `PositionPlan`s. Cases:

- Each rule on its own, and both together.
- The boundary month.
- `present` never ages out.
- At least one position is always kept.
- Projects pass through untouched.
- The original order is kept.
- No gap is left.
- An old job with a strong must-have match is still cut.

Each test docstring names the wrong implementation it catches. Plus one test showing that
`plan_for` cuts before the quota.

## Non-goals

- Changing the verdict, or failing a CV because a must-have was covered only by a cut job.
- Per-user overrides, such as pinning an old job onto the page.
- Retuning the quota numbers.
- Cutting projects.

## Verification

- The full suite: pytest, ruff, ruff format and mypy.
- `data/example` has 2 recent jobs, so its rendered CV must be unchanged. This shows the change
  doesn't break anything when nothing is cut.
- To see a cut in action: a copy of `data/example` in the scratchpad with old fictional jobs
  added, run through `plan --fake`. The repo's example data is not changed.

## Left to the builder

The names of the result type and the reason values, and the exact wording of the `plan` output.
