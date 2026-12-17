# TUI: dashboard, queue and review — design

Roadmap step 2. Decided with the owner on 2026-12-16, after a throwaway Textual spike on
`data/example` with `--fake` (screenshots and code were scratch, not committed).

## Intent

The owner uses Lazy Apply daily: copy a posting from LinkedIn, paste it, and get a one-page CV
when it fits. Today that is a command per posting (`cv`, then `moves`, `revise`, `undo` by plan
key), and each run blocks the terminal for about a minute on the Claude Code backend. The TUI
replaces that with three screens: a **dashboard** that holds a queue of pasted postings and
works through them while the owner does something else, a **review** screen for steering a CV
line by line, and a **fit result** screen for postings that do not fit.

It is also a portfolio piece, so it has to look good. The owner chose the colours.

## Goals

- Paste a posting and go back to other work; the queue runs it.
- Several postings waiting at once, run **one at a time**, in paste order.
- The queue lives on disk: quit with postings waiting, and they continue next time.
- See the stage a running job is in (reading the posting, judging, writing bullets, fitting the
  page), not just a spinner.
- Two flows per posting, differing only in when the PDF is written:
  - **quick**: generate and export the PDF straight away; revising later stays possible;
  - **deep** (default): generate, review and revise on screen, export when happy. Nothing is
    written to `out/` before export.
- Review screen: the CV as the PDF lays it out, the selected line's provenance, the moves the
  service offers, emphasis terms, code-made suggestions, undo and **redo**.
- Open the exported PDF, its folder, and the links on the page.

## Non-goals

- Running jobs in parallel. The worker count is one value; raising it is a later change (below).
- A background runner that keeps going after the TUI closes. On-disk jobs leave the door open.
- Evidence and `profile.json` editing (roadmap step 5), the `inbox/` folder (step 4), the
  `~/LazyApply` home folder (step 3).
- A version-history list. Redo is one key.
- "Generate anyway" for a borderline verdict.
- Theme switching. One theme.
- Windows. macOS first, Linux where it costs nothing.

## Anti-goals — it fails if

- A screen decides anything the service already decides. The TUI shows `available_moves`; it
  never works out on its own whether a move is allowed.
- A key appears to revise something and nothing changed (the spike's fake moves were fine for a
  spike, never here).
- Deep mode writes anything under `out/` before export, or the file in `out/` silently differs
  from what the screen says it holds.
- A pasted posting is lost because the TUI was closed or crashed.
- Hitting the subscription usage limit fails every waiting job.
- Any posting text, prompt or response lands in telemetry (data-privacy rule, unchanged).

## Constraints

- Every rule in `CLAUDE.md` and `.claude/rules/` applies: `service/` takes loaded objects and
  prints nothing, every knob in `config.py`, prompt text only in `prompts.py`, pydantic models
  frozen, mypy strict, offline tests with fakes, files ≤ ~200 lines of logic.
- The one-page check needs a real render, so every version has a PDF in
  `.cache/cvs/<key>/vN/cv.pdf` whatever the flow. "No PDF before export" means none in `out/`.
- Model calls go through `claude -p` subprocesses (step 1). They are slow; the work is waiting.
- Subscription use is the budget. Parallel runs would save wall time, not usage.

## Approaches considered

**A — queue logic in core, TUI runs it in-process (chosen).** A `jobs` package in core owns the
job folders, the state machine, and one function that runs a job through `check_fit` and
`generate_cv`. The TUI is a thin caller like `cli/`; one Textual worker drains the queue. Fewest
moving parts, everything testable offline, and step 4's inbox is just another way to add a job.
Cost: the queue only runs while the TUI is open — which is what the owner asked for.

**B — the TUI shells out to `lazyapply cv` per job.** Process isolation for free, but the CLI's
printed output becomes an interface to parse, progress has to travel as text, and deep mode needs
a "don't export" flag. It turns the CLI into an API, the thing the project just removed.

**C — a background runner process, the TUI only views.** Keeps running after the TUI closes, but
needs process lifecycle, locks and a rule for two runners. Too much for step 2. Because A keeps
jobs on disk, A grows into C by moving the worker out, with nothing rebuilt.

Within A: the TUI lives at `lazyapply_core/tui/` beside `cli/`, not in a separate workspace
member, because step 3 wants one `uv tool install`. `textual` is a new dependency of core.

## Design

### Jobs on disk

```
jobs/<YYYY-MM-DD-HHMM>-<short id>/
  posting.txt     the pasted text, as pasted
  job.json        the job record
```

`job.json` (a frozen pydantic model) holds: id, `profile_id`, mode (`quick` | `deep`), state,
created / started / finished timestamps, the error text of a failure, the `plan_key` once a CV
exists, the exported version and the `out/` path once exported, the fit verdict and gaps once
known. Role title and company, once extracted, so the dashboard can name a job without rereading
the role cache.

States:

```
queued ─▶ running ─┬▶ doesnt_fit      (verdict SKIP or BORDERLINE; gaps kept)
                   ├▶ ready           (deep: CV exists, not exported)
                   ├▶ exported        (quick goes here straight from running)
                   └▶ failed          (error kept; retry puts it back to queued)
ready ─▶ exported  (export)
exported ─▶ exported  (re-export after a revision moves the exported version)
```

- The stage of a running job (reading the posting, judging, writing bullets, fitting the page)
  is shown live and **not** persisted.
- On start-up, a job found in `running` goes back to `queued`. Re-running from the top is cheap:
  the requirements and the judgment come back from `.cache/` with no model call once made. Bullets
  are cached only once the page fits, by design (`compose/nodes.py`), so writing restarts whole.
- Writes are atomic (temp file, then `os.replace`), as `compose/store.py` already does for
  `current`.
- `jobs/` sits beside `out/`, path in `config.py` as `jobs_dir`, gitignored. The dashboard shows
  jobs whose `profile_id` matches the loaded profile, newest first.
- The same posting pasted twice makes two jobs. The second reuses the stored CV (same plan key,
  no model call) and exports to the same `out/` folder, because folders are found by `role_id`.
  (My call: no de-duplication at paste time.)
- A `ready` or `exported` job whose CV is gone from `.cache/` opens to the service's refusal and
  offers retry, which re-queues it. (My call.)

### Running a job

One function in `jobs`, roughly `run_job(job, posting, *, profile, evidence, deps, progress)`,
calls `check_fit`, then `generate_cv` when the verdict is GENERATE, then exports when the mode is
quick. It returns the next job record; the caller writes it. It takes loaded objects and prints
nothing, like `service/`.

**Progress.** The service gains an optional progress callback, default a no-op so the CLI is
unchanged. It reports a stage: extracting requirements, retrieving evidence, judging, planning,
writing bullets, verifying, fitting the page, saving, exporting. There are no counts: judging is
one model call for the whole posting (`evaluate_fit`), not one per requirement. The compose
stages come from the graph: `build_graph` announces each node's stage before running it, so the
nodes themselves are untouched. Stage names are an enum in `domain/`, so the TUI's wording is one
table.

**Usage limit.** A `claude -p` usage-limit response becomes its own exception (today it is
treated as transient and retried). The worker catches it, puts the job back to `queued`, and
**pauses the queue** with a banner saying so; the owner resumes with a key. Other errors fail
only the job they happened in.

**Export.** The disk half of the application folder (`claim_folder`, `write_application`,
`find_application`, `save_application`) moves out of `cli/_application.py` into a module both
`cli/` and `jobs/` import, unchanged in behaviour. Export writes the **live** version's PDF from
the store into the application folder, with `posting.txt` and `role.json` as today. It builds the
record from the stored CV's manifest, which carries the role, because a deep-mode export can
happen in a later session with no fit check in memory.

### Redo

`service/` gains `redo_cv(plan_key, *, deps)`: make live the newest version whose parent is the
live one; refuse when there is none. This matches a redo stack — after v1 → v2, undo, revise to
v3, undo, redo goes to v3, not to the abandoned v2 — and it survives restarts because it is read
from the manifests, not held in memory. No model call, like undo.

### Screens

Dark, one theme: the spike's "aurora" palette, values in one module.

| role | colour | role | colour |
|---|---|---|---|
| background | `#0c0f13` | headings, accent | `#4fd6e8` |
| side panel | `#10141a` | company | `#a6e05a` |
| bars | `#1a2029` | job title / role | `#b28dff` |
| text | `#dfe7ef` | dates | `#ffb454` |
| muted | `#5f6b7a` | bullet marks | `#ff6ac1` |
| selection | `#1d2a38` | links | `#6cb6ff` |
| fit / exported | `#a6e05a` | warning | `#ffb454` |

Moves each have a colour: shorter `#4fd6e8`, emphasize `#ffb454`, different example `#a6e05a`,
regenerate `#b28dff`, drop `#ff5c7a`. Emphasis term chips cycle through the palette.

**Dashboard** (first screen)

```
 lazy apply · Dana Levi                                      queue: running 1 · waiting 2
 ────────────────────────────────────────────────────────────────────────────────────────
 Senior Full-Stack Engineer   Meridian Systems   ● ready to review          deep  20:53
 Backend Engineer             Acme               ◐ judging                  deep  20:55
 (reading the posting…)                          ○ queued                   quick 20:56
 Staff Engineer               Initech            ✕ doesn't fit · 3 gaps     deep  20:41
 AI Engineer                  Hooli              ✓ exported                 quick 20:30
 ────────────────────────────────────────────────────────────────────────────────────────
 n paste a posting   enter open   r retry   D remove   p pause/resume   q quit
```

- `n` opens the paste dialog: a text area, and the mode (deep by default, a key toggles quick).
  Submitting writes the job folder and returns to the dashboard at once.
- `enter` opens a job: review screen when it has a CV, fit result when it does not fit, the error
  when it failed. A queued or running job has nothing to open yet.
- `D` removes a job that is not running, after a confirm. It deletes the job folder only, never
  anything in `out/` or `.cache/`.
- A paused queue shows a banner with the reason.

**Review** (one CV) — as settled in the spike.

```
 Senior Full-Stack Engineer at Meridian Systems   ● you fit this role     v2 revised from v1
 ● v2 not exported   out/meridian-systems-senior-full-stack-engineer/Dana Levi.pdf holds v1
 ┌ CV, in PDF order ──────────────────────────┐┌ selected line ───────────────────────┐
 │ name · contact line with links             ││ kind badge · target                  │
 │ ▍SUMMARY                                   ││ full text                            │
 │ ▍EXPERIENCE  company · title · dates       ││ answers · cites · rank               │
 │   • bullets, wrapped lines hang            ││ ▍LINKS (1-9 open)                    │
 │ ▍EDUCATION   ▍PROJECTS   ▍HOBBIES          ││ ▍MOVES  s e d r x, offered or struck │
 │                                            ││ ▍EMPHASIZE WITH  chips               │
 │                                            ││ can't use — reason: terms            │
 │                                            ││ ★ SUGGESTED  move + term + reason    │
 └────────────────────────────────────────────┘└──────────────────────────────────────┘
 s shorter  e emphasize  d other example  r regenerate  x drop  u undo  U redo
 p export  o open PDF  f open folder  esc back
```

- The CV pane mirrors the PDF's order: name, contact line, summary, experience, education,
  projects, more projects, hobbies. Rows from `profile.json` (contact, education, hobbies) are
  selectable, show "from your profile — edit profile.json", and offer no moves.
- Links are clickable, and `1`–`9` open the selected row's links.
- Spacing: no blank line between bullets, wrapped lines indent under the text; headings have no
  rule; one blank line between entries.
- Top bar line one: role, company, "you fit this role", and the version on the right (`v1
  original`, `v3 revised from v2`). No plan key on screen. Line two: export state and the `out/`
  path — "not exported yet", "exported", or "vN not exported · … holds vM".
- `e` with more than one allowed term asks which term (a picker over the allowed chips).
- A move runs `revise_cv` in a worker; the pane shows it is working and keys that start another
  model call wait. Undo and redo are instant.
- A refusal from the service is shown as the service's own sentence.
- `o` opens the exported PDF when the live version is the exported one, otherwise the live
  version's PDF from the store (a preview). `f` reveals the PDF in Finder (`xdg-open` on the
  folder on Linux); before the first export it says there is no folder yet.
- The suggestion badge names the term for an emphasize suggestion, not just the move.

**Fit result** (doesn't fit): the verdict (skip or borderline), the gaps, and each requirement's
match with its citations, read-only. Borderline is labelled as borderline, not as "doesn't fit",
because the verdict says the gaps are arguable; generating anyway is a later decision.

### Entry point

`uv run lazyapply tui`, taking the same `--data-dir`, `--cache-dir`, `--fake`, `--in-memory`
options as the other commands and building `Deps` once per session.

## Testing

- The jobs state machine, the job store (including atomic writes and the running → queued reset),
  `run_job` over the fakes, `redo_cv`, the progress callback, and the usage-limit pause: plain
  unit tests, test-first.
- Screens: Textual's `run_test` pilot, offline, on `data/example` with the fakes — paste a
  posting, watch it reach `ready`, open it, apply a move, undo, redo, export to a temp `out/`.
- README: a TUI section with a screenshot taken on `data/example`.

## Left to the builder

- Module split inside `jobs/` and `tui/` (screens, widgets, theme), within the size rule.
- Exactly where the progress calls sit in `check_fit` and the compose graph.
- How the usage-limit response is recognised in `claude -p` output.
- The short id in a job folder name.
- Where the moved application-folder module lives.

### A revision while the queue runs

Decided by the owner: allowed. A revise started while the queue is running a job means two
pipelines at once in one process, so WeasyPrint is guarded by one process-wide lock and the
remaining cache writes become atomic (`compose/cache.py`, `evaluate/cache.py`) — also the first
thing parallel jobs would need. Rejected: revisions waiting for the running job, simpler but up
to a minute's wait in the middle of a review.
