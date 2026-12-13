# Before the API: scoping, a service layer, and CV revision

## Intent

Phases 1 and 2 work from a terminal for one owner. The API (Phase 3) and web app (Phase 4) serve
many users, through a thin layer, and let a user steer the finished CV. Three things in the
core would make that painful if left until the API exists:

- **Evidence is not scoped to a person.** Every profile writes to the one `evidence` collection,
  and ingest never deletes. Two real profiles already leaked into each other, and stale points
  made `cv` fail with an unknown-employer error. `VectorStore.search` takes no filter.
- **The pipeline lives inside the CLI.** `cli/cv.py` (341 lines) runs the fit check, the plan
  and the compose call. A FastAPI route would copy that or import a command.
- **A finished CV cannot be changed.** `CvStore` keeps `cv.pdf`, `cv.html` and `manifest.json`,
  not the `CvContent` they were rendered from, so nothing can revise or re-render it.

The owner also wants the user able to ask for changes after seeing the CV, without ever
prompting a model freely.

## Goals

- Evidence, requirements caches and CVs are scoped to one profile. One profile cannot see or
  disturb another.
- One service module exposes the pipeline as plain functions. The CLI and the future API are
  both thin callers.
- A stored CV keeps its `CvContent`, so it can be revised and re-rendered.
- A user steers a finished CV through a **closed menu of moves**. Facts stay verified.
- `--max-spend` covers everything that spends money. Failures read clearly to a non-owner.

## Non-goals / anti-goals

- **No direct editing in v1.** A typed edit could change a number the evidence does not
  support, and verify could only warn. That ends "every claim is cited". Deferred, not
  forbidden: with `revise` and `render` on saved content it is a thin layer later. If users
  need it, the first answer is a `.docx` export marked "edits after download are not verified".
- **No free text to any model.** No prompt box, no "describe the change". A later classifier
  that maps text onto a move is possible, but is not built now.
- No FastAPI, auth, accounts, rate limiting or UI. Those are Phases 3 and 4.
- No `.docx` renderer, no new templates, no cover letter.

## Approaches

**Scoping**

1. **One collection, a `profile_id` payload filter (chosen).** Qdrant is built for filtered
   search on one collection and many collections is the pattern it discourages. The filter
   goes on every `search`, and ingest replaces a profile's points.
2. A collection per profile: hard isolation, but many collections cost memory, and the alias
   and versioning scheme in `config.py` multiplies.
3. Keep one shared collection and filter by `id` prefix in code: no schema change, but it is
   the checking-afterwards habit the project avoids. Rejected.

**Revision**

1. **Closed menu of typed moves (chosen).** The user picks a target and a move. The model sees
   a fixed system prompt, the current text, its cited evidence and the move as an enum.
2. Free text through a classifier onto the moves: friendlier, one more model call and a
   failure mode ("I don't like it"). Later, if the menu proves too stiff.
3. Free text to the composer: the model decides what to change. Rejected: inconsistent, and a
   user could ask for a skill the evidence does not support.

## Design

### 1. Profile scope

- `Evidence` carries a `profile_id`, taken from `profile.json` (a slug field, required).
- `VectorStore.search(vector, *, limit, profile_id)`; the Qdrant store sends a payload filter
  with an index on the field, the in-memory store filters in Python. The protocol parameter is
  required, so a caller cannot forget it.
- `ingest` deletes the profile's existing points before upserting, so renamed or merged
  evidence cannot linger.
- Caches under `.cache/` (`roles`, `judgments`, `bullets`, `cvs`, `titles`, `project-ranks`)
  gain the profile id in their key where the content depends on the profile.
  The role cache does not, because a role's requirements are the same for everyone.
- `collection_version` is bumped: the payload shape changes, so v2 is built beside v1 and the
  alias repointed, as `config.py` already prescribes.

### 2. Service layer

New package `lazyapply_core/service/`: `check_fit`, `plan_cv`, `generate_cv`, `revise_cv`,
`render_cv`. Each takes a profile id and injected dependencies and returns domain types, never
a path or a printed string. `cli/cv.py` and `cli/fit.py` shrink to option tables plus a call.
Behaviour does not change. The proof is the existing suite passing untouched.

### 3. Stored CV keeps its content

`CvStore.put` also writes `content.json` (the `CvContent`). The "any of the three files
missing is a miss" rule becomes four. Each revision writes a new version under the same
`plan_key`, so undo is a pointer move and costs nothing. `TEMPLATE_VERSION` is not bumped: the
page is unchanged.

### 4. Revision

A revision is a frozen pydantic model:

```
Revision
  target: summary | bullet(position, index) | job(position) | project(id)
  move:   SHORTER | EMPHASIZE(term) | DIFFERENT_EXAMPLE | REGENERATE | DROP | SWAP_PROJECT
```

Allowed moves per target:

- summary: SHORTER, EMPHASIZE, REGENERATE
- bullet: SHORTER, EMPHASIZE, DIFFERENT_EXAMPLE, REGENERATE, DROP
- job: EMPHASIZE, REGENERATE
- project: DROP, SWAP_PROJECT

A pair outside this table cannot be constructed (a validator on `Revision`).

**The model never sees user words.** `compose/revise_prompts.py` holds one system prompt per
move, with numbers formatted in from constants. The input is the current text, the cited
evidence blocks and the move. The output uses the existing composer schema and goes through the
existing verifiers (citation, numbers, terms, coverage).

**Closed term list.** `EMPHASIZE(term)` takes a term from `emphasis_terms(position)`: the tags
and vocabulary of that position's evidence, plus the role's requirements those blocks cover.
A term with no evidence behind it is not in the list, and the UI shows it greyed with the
reason. The check is impossible by construction, not verified afterwards.

**Suggestions are computed by code**, never by a model: the longest bullet suggests SHORTER,
and a covered requirement the CV does not mention suggests EMPHASIZE. The same function builds
the greyed list, so the two cannot disagree.

**Cache key.** `(position_key, move, term)` in `compose/keys.py`. A new `REVISE_PROMPT_VERSION`
beside `PROMPT_VERSION`. Repeating a move is free.

**Page limit.** A move that overflows the page goes through the existing trim loop. If the
trim cannot make room, the revision is refused with a plain message and the stored version is
unchanged.

**Cap.** `MAX_REVISIONS_PER_CV` in `config.py` (starting value 20, a docstring saying why).
Undo does not count. Per-user rate limiting is Phase 3's.

**CLI to prove it.** The CLI is the first caller of the service layer and the API is the
second, so a move that works here works from a button later. There is no UI before Phase 4:

```
uv run lazyapply cv     <role.txt>                 # as today; now also prints the plan_key
uv run lazyapply moves  <plan_key>                 # allowed moves, suggestions, greyed terms
uv run lazyapply revise <plan_key> --target bullet:northwind:2 --move shorter
uv run lazyapply revise <plan_key> --target bullet:northwind:2 --move emphasize --term graphql
uv run lazyapply revise <plan_key> --undo
```

Each `revise` verifies, re-renders and writes the new PDF to open. Today `cv` prints only
`wrote <path> (1 page)`; `plan` is the command that prints the `plan_key`. `cv` gains a
`plan_key  <hash>` line so the key can be copied into `revise`. The `--target` syntax above is
a sketch and is left to the builder.

### 5. Robustness and cost

- `estimate_cv_cost` includes the project-fill composer calls, so `--max-spend` stops
  under-counting. Revisions are estimated the same way.
- The fake composer stops overflowing the mechanical profile to two pages.
- Judge nondeterminism is **measured first**: run `fit` N times on the golden roles, report how
  often a verdict flips. If it does, the fix is chosen from the numbers at that gate.
- Errors a non-owner can hit (unknown employer, missing profile, over the spend cap, page
  cannot fit) get a typed exception and a one-line message.

### 6. Output quality

Not scoped. The owner named it without a specific complaint. At the gate, render the example
and the real profiles, look at them together, and decide what is worth changing. Moves may
already cover part of it.

## Order and gates

Each slice is its own branch and PR, stopping at the gate for the owner's word:

1. Profile scope (largest risk, so first).
2. Service layer, behaviour-preserving.
3. Stored content and versions.
4. Revisions and their CLI.
5. Robustness and cost.
6. Output quality, scoped at its own gate.

## Left to the builder

- The exact `profile_id` field name and slug rules.
- Where `emphasis_terms` reads vocabulary from, reusing `compose/vocab.py` where it fits.
- Wording of the six move prompts, tuned against the example profile.
- Whether `service/` returns one `CvResult` or several smaller types.
- The `--target` syntax for `revise`.
