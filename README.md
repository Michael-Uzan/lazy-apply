# Lazy Apply

**Register your career evidence once. Check yourself against any job posting.** Lazy Apply
tells you whether you genuinely fit, shows why with citations to your own evidence, and writes
a tailored one-page CV when you do. When you don't, it says so instead.

- **Facts are never generated.** Dates, titles, degrees and links come from `profile.json`,
  verbatim. The model has no field to invent them in.
- **Every claim is cited.** A citation to evidence that was not retrieved is a hard failure.
- **Code owns the verdict.** The model judges each requirement. A pure function decides, so
  the verdict is reproducible, testable offline, and explainable.

> **Status:** the fit engine (Phase 1) and the CV composer (Phase 2) are built. The API and web
> app are next.

## How it works

### ① Setup: store your evidence, once

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/diagrams/setup-dark.svg">
  <img alt="Evidence markdown files are parsed into blocks, composed into text, sent to the Voyage API which returns a 512-float vector, and stored in Qdrant. Separately, profile.json is validated and kept verbatim on disk, never embedded." src="docs/diagrams/setup-light.svg">
</picture>

Each `##` block in your evidence files is embedded and stored. `profile.json` is never
embedded: it is read verbatim when needed.

### ② Check: does this posting fit?

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/diagrams/check-dark.svg">
  <img alt="role.txt goes to Claude Opus 5 which returns a requirement list. Each requirement is embedded by Voyage and searched against Qdrant to build an EvidencePack. The pack plus profile.json go to Claude Haiku 4.5, which returns a status per requirement. Our own code then verifies the citations and computes the verdict, producing a FitReport." src="docs/diagrams/check-light.svg">
</picture>

Retrieval decides what evidence exists. The model decides whether it is enough. Code decides
the verdict.

### ③ Compose: write the CV

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/diagrams/compose-dark.svg">
  <img alt="compose_cv refuses any verdict but GENERATE, builds the plan, returns a stored PDF on a plan_key hit and checks the spend cap. The graph then runs select, compose, summarize, assemble and verify, repairs failed positions at most once, renders with a trim loop, rechecks coverage and persists only a clean page. Only compose and summarize call a model." src="docs/diagrams/compose-light.svg">
</picture>

Only on a GENERATE verdict. The model writes bullets; code checks every one, lays out the
page, and trims it to exactly one.

## Stack

| | Tool | Job |
|---|---|---|
| 🐍 | Python 3.12 · uv · pydantic v2 | the engine, typed end to end |
| 🧭 | Qdrant | vector store for evidence blocks |
| 🔢 | Voyage `voyage-3-lite` | embeddings, 512-dim |
| 🧠 | Claude `claude-opus-5` | reads the posting into requirements, once per role, cached |
| ⚖️ | Claude `claude-haiku-4-5` | judges each requirement, writes CV prose |
| 🔁 | LangGraph | the CV pipeline, with its one repair loop |
| 📄 | WeasyPrint | PDF rendering, with real measured layout |
| ✅ | pytest · ruff · mypy strict | 800+ offline tests, no API key |

## Run it

Needs [uv](https://docs.astral.sh/uv/) and Docker. On macOS, also `brew install pango gdk-pixbuf libffi` for the PDF renderer.

```bash
cp .env.example .env      # add ANTHROPIC_API_KEY and VOYAGE_API_KEY
docker compose up -d      # Qdrant on http://localhost:6333/dashboard
uv sync
cd core
```

Run it on the committed sample, a fictional candidate and two job postings:

```bash
uv run lazyapply ingest --data-dir ../data/example
uv run lazyapply fit    --data-dir ../data/example ../data/example/roles/strong-match.txt
uv run lazyapply fit    --data-dir ../data/example ../data/example/roles/bad-match.txt
uv run lazyapply cv     --data-dir ../data/example ../data/example/roles/strong-match.txt
uv run lazyapply eval   --data-dir ../data/example --sweep   # retrieval quality, threshold sweep
uv run lazyapply cost   # what it all cost
```

**No keys? No Docker?** Add `--fake --in-memory` to `ingest`, `fit` or `cv`. Fake models run
the whole pipeline offline and free, but their judgments are wiring only: the fake gives
strong-match a BORDERLINE, so `cv` writes nothing unless you also pass `--top-k 5`.

```bash
uv run pytest             # the suite: offline, about thirty seconds
```

## Example

Recorded with real models:

```
$ lazyapply fit data/example/roles/strong-match.txt
verdict   GENERATE          coverage 100%    score 100/100
strong    api_design  [must-have]
          Designed and shipped a federated GraphQL layer unifying multiple services.
          → ev_northwind__graphql-federation-across-four-services

$ lazyapply fit data/example/roles/bad-match.txt
verdict   SKIP              coverage 0%      score 0/100
none      ee_ce_degree  [must-have]
          The candidate holds a B.Sc. in Computer Science, not a degree in
          electrical engineering or computer engineering.
```

Every `strong` and `partial` points to the evidence it rests on (`→ ev_…`), so any claim can be
looked up.

## The verdict

Each requirement gets a status, and each status is worth points:

| Status | Points | Meaning |
|---|---|---|
| STRONG | 1.0 | The evidence directly shows it |
| PARTIAL | 0.5 | Adjacent, smaller, or older than asked |
| NONE | 0.0 | Nothing supports it |

**Coverage** counts must-haves only. **Score** is 80% must-haves, 20% nice-to-haves.

| Coverage | Score | Verdict | What happens |
|---|---|---|---|
| < 60% | — | **SKIP** | No CV. You get the gap list |
| ≥ 80% | ≥ 70 | **GENERATE** | The CV is written |
| anything else | | **BORDERLINE** | You decide |

The thresholds live in `config.py`, never inside a prompt.

## The CV

Every line is checked before the PDF is kept:

| Check | Rule |
|---|---|
| Citations | every bullet cites real, retrieved evidence |
| Numbers | every number appears in the cited evidence |
| Terms | every technology named appears in your evidence, profile or the posting |
| Hard facts | employer, title and dates match `profile.json` |
| Coverage | every must-have the verdict counted is on the page |
| Pages | exactly one. The weakest bullet is dropped, up to 5 times |
| Links | the PDF's links equal your profile's URLs |

A second run of the same posting reuses the cache:

| | First run | Second run |
|---|---|---|
| Time | 28.5s | 3.2s |
| Cost | $0.035 | ~$0 |
| Claude calls | 5 | 0 |

## Layout

```
core/        the engine: ingest, embed, retrieve, evaluate, compose, evals, CLI
data/        your real evidence, gitignored
  example/   the committed, fictional sample
docs/        designs, diagrams, and the deep dive
```

**Want the details?** [docs/how-it-works.md](docs/how-it-works.md) covers the evidence format,
retrieval scores, evals, cost, and every design decision.

## License

MIT
