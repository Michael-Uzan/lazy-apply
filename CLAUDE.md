# Lazy Apply

Register your career evidence once, then check yourself against any job posting: the system
decides whether you genuinely fit, explains why with citations, and writes a tailored one-page
CV when you do.

A grounded RAG pipeline. Retrieval decides candidacy, the model decides sufficiency, and
**code owns the verdict** — a pure function aggregates the matches, so the decision is
reproducible, unit-testable with zero API calls, and explainable to the user. The same stance
runs through CV composition: **the model writes prose, code owns every fact and the whole
layout.**

Phase 1 (fit engine) and Phase 2 (CV composer) are built. `api/` is Phase 3, `web/` is Phase 4.

## Stack

Python 3.12 · uv workspace · pydantic v2 + pydantic-settings · LangGraph · typer ·
Qdrant (vectors) · Voyage `voyage-3-lite` (embeddings) · Claude (`claude-opus-5` extraction,
`claude-haiku-4-5` judgment and composition) · WeasyPrint (PDF) · pytest · ruff · mypy (strict)

## Structure

```
core/src/lazyapply_core/
  config.py       settings, thresholds, model ids — every knob lives here
  hashing.py      the two hashes: evidence content, and role identity
  domain/         pure types. Imports no sibling package, touches no network
  ingest/         evidence markdown -> blocks -> Evidence, profile loading
  embed/          Embedder protocol, Voyage client, content-hash cache
  store/          VectorStore protocol, Qdrant, in-memory. Every call is scoped to one profile_id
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
                  nothing. The CLI is a caller
  telemetry/      JSONL usage log, published prices, cost report
  cli/            typer commands
core/tests/       offline unit tests, fakes for every external service
core/evals/       golden.yaml
data/             GITIGNORED real career data. data/example/ is committed and runnable
docs/             phase designs, superpowers/specs, superpowers/plans
```

## Commands

All from `core/`. There is no installed `lazyapply` binary — it runs through uv.

```
uv run pytest                     the suite — offline, no key, about thirty seconds
uv run ruff check .               lint
uv run ruff format --check .      formatting
uv run mypy                       strict, src only
```

```
uv run lazyapply ingest           parse, embed and upsert evidence
uv run lazyapply search "react"   semantic search over stored evidence
uv run lazyapply fit <role.txt>   the verdict, with citations and gaps
uv run lazyapply plan <role.txt>  what the composer would be asked to write, and the cache key
uv run lazyapply cv <role.txt>    render the tailored CV to out/<company>-<title>/<name>.pdf, with the
                                  posting and a role.json beside it (gitignored; --out FILE bypasses)
uv run lazyapply moves <key>      what may be changed on a stored CV (key is printed by cv)
uv run lazyapply revise <key> --target bullet:<position>:<i> --move shorter   or --undo
uv run lazyapply eval             recall@k and MRR over the golden set
uv run lazyapply eval --cv        the CV assertions: facts, coverage, pages, cache hits, and every
                                  offered revision move accepted
uv run lazyapply cost             spend, from the telemetry log
```

Add `--fake` to any command that would call a model, `--in-memory` to skip Qdrant, and
`--data-dir ../data/example` to run against the committed sample.

`uv run pytest && uv run ruff check . && uv run ruff format --check . && uv run mypy` must pass
before every commit.

## Rules

- [Data privacy](.claude/rules/data-privacy.md) — read this one first
- [Workflow](.claude/rules/workflow.md)
- [Code style](.claude/rules/code-style.md)
- [Naming & structure](.claude/rules/naming-structure.md)
- [Testing](.claude/rules/testing.md)
- [README](.claude/rules/readme.md)

## api/ — Phase 3

Not scaffolded yet; it appears when its phase does. It joins the uv workspace as a sibling of
`core/` and declares `core` as a dependency, so nothing in Phase 1-2 moves. FastAPI conventions
go here when it lands.

## web/ — Phase 4

Not scaffolded yet. The frontend conventions in `../portfolio/.claude/rules/` — `react-ui.md`,
and the `src/consts/` + `src/types/` + file-suffix layout in its `naming-structure.md` — port
across almost unchanged, and should be, so the two repos read the same way.
