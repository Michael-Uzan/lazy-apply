# Lazy Apply

Register your career evidence once, then check yourself against any job posting: the system
decides whether you genuinely fit, explains why with citations, and writes a tailored one-page
CV when you do.

A grounded RAG pipeline. Retrieval decides candidacy, the model decides sufficiency, and
**code owns the verdict** — a pure function aggregates the matches, so the decision is
reproducible, unit-testable with zero API calls, and explainable to the user. The same stance
runs through CV composition: **the model writes prose, code owns every fact and the whole
layout.**

Phase 1 (fit engine) and Phase 2 (CV composer) are built. The project is local-first: it runs on
the user's own Claude Code subscription, from the CLI or the TUI, and keeps everything the user owns
in `~/LazyApply`. There is no API and no web app.

## Stack

Python 3.12 · uv workspace · pydantic v2 + pydantic-settings · LangGraph · typer ·
In-memory vector search, Qdrant server optional · Voyage `voyage-4-lite` (embeddings) · Claude (by default `opus` reads postings
and polishes, `sonnet` judges and writes), called through `claude -p` by default or the
Anthropic SDK with `MODEL_BACKEND=api` · WeasyPrint (PDF) · Textual (TUI) · pytest · ruff · mypy (strict)

## Structure

```
core/src/lazyapply_core/
  home.py         where ~/LazyApply is (LAZYAPPLY_HOME moves it), and which profile is chosen
  scaffold.py     the files `init` creates, each once, never overwritten; evidence_guide.md is one
  checks.py       what `init` reports: renderer, claude, keys. No model call, never shows a key
  config.py       settings, thresholds, model ids — every knob lives here. Values come from an
                  option, the environment, settings.json, .env, the default, first one wins
  settings_file.py  settings.json: read, write in one step, and the thirteen names it may hold
  models.py       the four Claude jobs, and the version each word (haiku, sonnet, opus) means. A new
                  version is one line here
  preferences.py  change or reset one setting: reread, alter, load the whole, then write
  profile_file.py  writes profile.json: refuses if the file changed since it was read
                  (fingerprint), one atomic step, keeps top-level keys the model does not know
                  and the file's key order
  hashing.py      the two hashes: evidence content, and role identity
  domain/         pure types. Imports no sibling package, touches no network
  ingest/         evidence markdown -> blocks -> Evidence, profile loading, open_store (a store ready
                  to search). front_matter.py, blocks.py, errors.py read a file by what they see;
                  words.py is the `your words` block, a story's raw answers search never reads
  stories/        write one story: file.py (read, save, add, delete, fingerprint), templates.py and
                  story_templates/ (High-impact work, Side project), sync.py (positions <-> evidence
                  front matter kept in step), polished.py (whose words a paragraph is: the owner's,
                  an accepted draft, or a draft an answer has outdated)
  polish/         a story's plain answers -> a draft, by a model. request.py is both ways of the
                  call, check.py and measures.py refuse in pure code any number, tool, scope or
                  level the owner did not say, tags.py builds the tags. Questions come once, with
                  the first draft
  llm/            who answers a model call: build_client picks claude -p (ClaudeCodeClient,
                  isolated from the user's Claude Code settings, thinking off) or the SDK. asking.py is the
                  one call every stage makes, and turns a retired model into one sentence. refusing.py stands
                  in when the TUI starts with no Anthropic key: it refuses when called
  embed/          Embedder protocol, Voyage client, content-hash cache, refusing.py for a TUI start with
                  no Voyage key (every other command stops with an error line)
  store/          VectorStore protocol: in memory by default, Qdrant when QDRANT_URL is set, never
                  with --fake. Every call is scoped to one profile_id
  retrieve/       role -> Requirement[] (cached), per-requirement search -> EvidencePack
  evaluate/       judge, verify grounding, compute the verdict in pure code. Judgments
                  cache per exact prompt, so one question gets one answer
  compose/        the CV: plan -> cutoff -> quota -> project floor -> reuse? -> compose -> verify
                  -> render -> trim -> project fill + link line -> persist. Bullets cache per
                  position, whole CVs per plan_key, both under .cache/ and both inspectable by hand
    verify/       content checks, split by what they read
    render/       layout, measurement, the trim loop, WeasyPrint
    revise/       steering a stored CV: closed menu of moves, term lists, page surgery, one move
                  applied and checked. Each revision is a new version; undo moves a pointer
  evals/          golden set, recall@k, MRR
  service/        the pipeline as plain functions: check_fit, plan_cv, generate_cv, revise_cv, undo_cv,
                  available_moves. Takes text and loaded objects, returns domain types, prints
                  nothing. The CLI and the TUI are callers
  applications.py the out/ folder of one application: claim, write, find, export a stored CV
  atomic.py       write-then-replace, for the caches, job.json and profile.json: two threads may
                  write at once
  jobs/           pasted postings on disk (jobs/<id>/posting.txt + job.json), the state table, and
                  run_job: one posting through fit, CV and export. No screen, prints nothing.
                  A failed posting and one that did not fit may go back to queued (`r`)
  tui/            Textual, six tabs on 0-5, each a Textual mode with its own screens, so a switch
                  closes nothing. app.py carries news to every tab, the ones not showing too
                  (`screens`, never `screen_stack`). start.py builds the session, and lets a missing
                  key or a silent provider through
    tabs/         names.py (order = key), steps.py (which steps are finished: the one answer the
                  bar, the dashboard, the first tab and the queue all read), needs.py (what the
                  running clients lack), bar_look.py and bar.py, unready.py (the dashboard's message
                  until all is finished), unsaved.py (what a quit asks about)
    info/         `0`: words.py is the text and the sample CV, no widgets; screen.py lays it out.
                  A page names only keys that work on that page
    key_panel.py  over the settings while a key or `claude` is missing. key_steps and guide_link
                  are shared with Info. It never shows, asks for or writes a key
    settings      `1`: settings_screen.py; settings_menu.py holds its words and parsing, no widgets;
                  folder_picker.py is Finder's window for the output folder, macOS only
    profile/      `2` Facts (facts_*.py) and `3` Evidence (evidence_*.py): *_screen.py is keys,
                  *_pane.py owns the form, the file and the save, *_menu.py the words and parsing
                  with no widgets, tab_screen.py what both share. open_story.py makes a facts save
                  wait for a story being written. polish_*.py (`p` and `u`: polish_flow.py joins the
                  form, the polish screen and the file), story_targets.py, template_picker.py,
                  field_flags.py marks a bad field: a red box and the message under it
    the rest      `4` dashboard.py, with paste, fit result and failed; `5` review/, whose links.py
                  opens a line's link. A saved setting is SettingsChanged to the app, which hands a
                  retuned session (nothing reloaded) to the queue, the reviser and the tabs, from the
                  next posting on. queue.py runs the jobs and holds while a key, `claude` or evidence
                  is missing; reviser.py runs the moves; both on background.py's threads, which a quit
                  drops. reload.py swaps in the reloaded profile and evidence after a save. Screens
                  decide nothing the service or the state table decides. Text from a posting or a
                  model reaches a widget through theme.styled or markup=False, never as markup
  telemetry/      JSONL usage log, published prices, cost report
  cli/            typer commands
core/tests/       offline unit tests, fakes for every external service
core/evals/       golden.yaml
data/example/     the committed, runnable sample; the wheel carries it for `init`. The rest of data/ is
                  gitignored, and real career data belongs in ~/LazyApply
docs/             phase designs, superpowers/specs, superpowers/plans
```

## Commands

All from `core/`, through uv. Users install the tool instead; a clone and an install share
`~/LazyApply`, so set `LAZYAPPLY_HOME` to a scratch folder when trying things out.

```
uv run pytest                     the suite — offline, no key, about a minute
uv run ruff check .               lint
uv run ruff format --check .      formatting
uv run mypy                       strict, src only
```

```
uv run lazyapply init             create ~/LazyApply and a profile, check what is missing; safe to rerun
uv run lazyapply profile list     the profiles, * on the default; `profile use <name>` changes it
uv run lazyapply ingest           parse and embed evidence; upsert it when QDRANT_URL is set
uv run lazyapply search "react"   semantic search over stored evidence
uv run lazyapply fit <role.txt>   the verdict, with citations and gaps
uv run lazyapply plan <role.txt>  what the composer would be asked to write, and the cache key
uv run lazyapply cv <role.txt>    render the tailored CV to out/<profile>/<company>-<title>/<name>.pdf
                                  in the home folder, with the posting and a role.json beside it
                                  (--out FILE bypasses)
uv run lazyapply moves <key>      what may be changed on a stored CV (key is printed by cv)
uv run lazyapply revise <key> --target bullet:<position>:<i> --move shorter   or --undo
uv run lazyapply tui              paste postings into a queue, then review, revise and export
uv run lazyapply eval             recall@k and MRR over the golden set
uv run lazyapply eval --cv        the CV assertions: facts, coverage, pages, cache hits, and every
                                  offered revision move accepted
uv run lazyapply cost             spend, from the telemetry log
```

Add `--fake` to any command that would call a model. Commands use the default profile, or
`--profile <name>`, or `--data-dir ../data/example` for the committed sample.

`uv run pytest && uv run ruff check . && uv run ruff format --check . && uv run mypy` must pass
before every commit.

## Rules

- [Data privacy](.claude/rules/data-privacy.md) — read this one first
- [Workflow](.claude/rules/workflow.md)
- [Code style](.claude/rules/code-style.md)
- [Naming & structure](.claude/rules/naming-structure.md)
- [Testing](.claude/rules/testing.md)
- [README](.claude/rules/readme.md)

## Roadmap

Local-first, decided 2026-12-16: the owner uses it daily on a personal Claude Code subscription,
and anyone who clones it does the same. A hosted API and web app were dropped. Each step gets its
own spec and gates:

1. Claude Code backend — built (`llm/`)
2. TUI — built (`jobs/`, `tui/`): paste queue, review, revise, undo/redo, export
3. Home folder — built (`home.py`, `scaffold.py`): `~/LazyApply`, several profiles, `lazyapply init`,
   in-memory search with no Docker, `uv tool install` from GitHub
3½. Settings screen — built (`settings_file.py`, `preferences.py`, `tui/settings_*`): thirteen values
   shared by every profile in `~/LazyApply/settings.json`, used from the next posting on
4. Dropped, 2026-12-27: an `inbox/` batch run. The paste queue already runs a round of 10-15
   postings unattended, and a drop folder would only be a second way to add jobs
5. Profile screen, slice 1 — built (`profile_file.py`, `tui/profile/`): every hard fact in
   `profile.json` edited from the TUI with no model. Slice 2 — built (`stories/`, `ingest/words.py`,
   `tui/profile/evidence_*`, `tui/reload.py`): the evidence tab writes, changes and deletes stories
   from templates, keeps positions in step, reloads live. Slice 3 — built (`polish/`,
   `stories/polished.py`, `tui/profile/polish_*`): `p` turns a story's answers into checked prose,
   `u` goes back. Later: more templates
5½. Tabs — built (`tui/tabs/`, `tui/info/`, `tui/key_panel.py`): six tabs, the steps in order, an Info
   page, and a start without a Voyage key, which stays required (`docs/voyage-key.md`).
   The Claude models on the Settings tab — built (`models.py`, `llm/asking.py`)
6. Later: local embeddings (no Voyage key), onboarding (CV upload → evidence, interview-style)
