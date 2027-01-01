# How it works — the deep dive

The [README](../README.md) is the short version. This is the long one: every design decision,
why it was made, and the numbers that settled it.

## The diagrams


Two stages. The first runs once, when you change what you've written. The
second runs every time you check a role.

Everything inside the dashed box is a metered third-party call; everything
outside it is code in this repository.

Retrieval decides *candidacy* — what evidence exists at all. The model decides
*sufficiency* — whether that evidence satisfies the requirement. Code owns the
verdict.

Note where `profile.json` enters the second diagram: on the far right, past
the whole retrieval pipeline, straight into the judgement. Hard facts are
never embedded and never searched.

<sub>Diagrams are generated — edit `docs/diagrams/{setup,check,compose}.svg` and
run `python docs/diagrams/build.py` to rebuild both themes.</sub>

## Stack: why each choice

| Concern | Choice | Why |
|---|---|---|
| Vector store | In memory; Qdrant optional | A profile is a few dozen blocks, so there is nothing to run or install |
| Embeddings | Voyage `voyage-4-lite` (1024-dim) | ~$0.02/1M tokens; no heavyweight local dependency |
| Extraction | `claude-opus-5-6` | Highest-leverage call; runs once per role and is cached |
| Judgment | `claude-sonnet-5-6` | Runs for every posting; the lighter Haiku often gave no usable answer |
| Core | Hand-written, no RAG framework | The mechanics are the point |
| Composition | `claude-sonnet-5-6` | Short prose from chosen evidence, checked by code |
| Composer graph | LangGraph | The repair step is a cycle |
| PDF | WeasyPrint | Gives back real boxes, so layout is measured |

## Running the CV tests on macOS

CV rendering uses WeasyPrint, which needs Pango/GLib/gdk-pixbuf installed via
the system package manager — on macOS, `brew install pango gdk-pixbuf
libffi`. On Apple Silicon, Homebrew puts those libraries in `/opt/homebrew/lib`,
which the dynamic loader does not search by default; `lazyapply cv` and
`uv run pytest` both detect that and relaunch themselves once with
`DYLD_FALLBACK_LIBRARY_PATH` set, so no manual `export` is needed. If that
relaunch still fails (Homebrew not installed, or installed somewhere else),
the error names the `brew install` command and the `export` to run by hand.
The relaunch is arranged in `core/pyproject.toml`'s pytest config rather than
shipped as a plugin entry point, so installing `lazyapply-core` never touches
anyone else's pytest process.

**The CV layout tests currently require macOS with Arial installed.** Two
things pin them to this machine: `assert_fonts_available` rejects the
metric-identical substitutes a Linux box would supply for Arial, and
`test_weasy.py`'s wrap width — like `test_render_loop.py`'s "bullets that fit
one page" count — is a real measurement taken here, not arithmetic. Everything
else in the suite is platform-independent.

## The example data

Your own career evidence lives in `~/LazyApply` and never reaches this repository.
`data/example/` exists so anyone can clone this and run it — including
`data/example/cache/`, which holds the two real Opus extractions so
`lazyapply eval` runs against the requirement ids the labels refer to without
an API key.

## Evidence format

One `##` block is one retrievable, citable unit. Blocks are hand-authored and
never split mid-story — that is what makes retrieval work well here.

```markdown
---
company: Northwind Trading
role: Senior Full-Stack Engineer
start: 2022-03
end: present
---

## Real-time trading dashboard
tags: [react, typescript, websockets, performance]

Rebuilt the dashboard as a React + TypeScript application fed by a WebSocket
gateway. Time-to-interactive went from 4.2s to 900ms.
```

Becomes `ev_northwind__real-time-trading-dashboard` — readable, so citations in
a fit report can be checked by eye.

## Profile: the hard facts

`profile.json` holds what must never be generated — dates, degrees,
titles, links. It is injected verbatim into every prompt and never passes
through retrieval, so it cannot be hallucinated. Validated strictly on load.

One field is not shown to the fit check: `looking_for`, a list of
`{ "title", "years" }`. The composer picks the entry that fits a posting, or
none, and code opens the summary with it when the entry has 3 or more years.
The years are declared because computing them from employment dates was tried
and was wrong: it counted a job from an unrelated field that partly matched one
must-have, and left out relevant jobs that nothing cited.

```json
{
  "name": "Dana Levi",
  "headline": "Full-Stack & AI Engineer",
  "location": "Tel Aviv, Israel",
  "email": "dana.levi@example.com",
  "links":     [{ "label": "GitHub", "url": "https://github.com/example-dana" }],
  "education": [{ "degree": "B.Sc. Computer Science", "institution": "Technion",
                  "graduated": "2018-06" }],
  "positions": [{ "company": "Northwind Trading", "title": "Senior Full-Stack Engineer",
                  "start": "2022-03", "end": "present" }],
  "stack": ["TypeScript", "React", "Node.js", "Python"]
}
```

`lazyapply profile show` prints it with a `version` — a hash of the facts that
invalidates cached fit reports when a fact changes, but not when the file is
merely reformatted.

## The home folder

Everything the user owns is in `~/LazyApply`, or wherever `LAZYAPPLY_HOME` points. An
installed tool lives in uv's own folder, where an upgrade may delete it, so
nothing is kept beside the code.

```
~/LazyApply/
  .env                 the Voyage key, and optional settings
  settings.json        what was changed on the settings screen, and nothing else
  default-profile      the profile used when none is named
  profiles/<name>/     profile.json, evidence/*.md
  jobs/                the TUI queue; each job names its profile
  out/<name>/          one folder per application
  .cache/              extractions, vectors, judgments, stored CVs, the usage log
```

A profile is one way of presenting the same person, so one home holds several.
The name of the folder must equal the `profile_id` inside it: a copied folder
that kept its old id would share a queue and a cache with the original.
Commands take `--profile <name>`, or `--data-dir <folder>` for a profile that
lives elsewhere, such as `data/example` in a clone.

## Which value wins

The TUI's Settings tab (`1`) changes thirteen settings shared by every profile: the
output folder, the mode new postings open in, years back, max jobs, minimum
projects, revisions per CV, the Claude model for each of four jobs and the three
fit thresholds. They are saved in
`settings.json`, and every command reads them, so the TUI and the CLI agree.

A value can come from five places, and the first that has it wins: a command
option, an environment variable, `settings.json`, `.env`, the default. The file
is above `.env` so a change on the screen takes effect even where an older value
was once written by hand. A row set by an environment variable is locked on the
screen, because saving it would change nothing. `eval` ignores the file, so its
numbers stay comparable.

The app never writes `.env`, which holds the key. A setting that is out of range,
or a key in `settings.json` that is not a setting, stops every command with one
sentence that names the setting and its file, and never its value.

A model is a word, `haiku`, `sonnet` or `opus`, and one table in the app
(`models.py`) says which version each means, so an app update moves everyone at
once. An exact name such as `claude-opus-5-6` works in `.env` or the environment.
When Claude no longer offers a model, the queue pauses and names the row to
change; the app never picks another model by itself.

A change counts from the next posting: the one running finishes with the values
it started with. A posting that did not fit can be tried again with `r`, against
the thresholds in force now. Its judgments come from the cache unless the evidence or
the judging model changed, so usually only a CV, if it now fits, costs a model call.

Each `enter` on a model row saves the next model, so the queue waits two seconds
after the last change before it starts a posting.

## Where evidence is searched

In memory, by default. Each command fills a store from the evidence files and
the embedding cache, so unchanged evidence costs no request, and an edit counts
on the next run with no `ingest` to forget.

Qdrant's local mode was the first plan. It keeps its data without a server, but
one process locks the folder: with the TUI open, `lazyapply cv` in a second
terminal failed.

A Qdrant server is optional. Run `docker compose up -d` in a clone, set
`QDRANT_URL=http://localhost:6333` in `~/LazyApply/.env`, and run `lazyapply
ingest` after each edit. `--fake` runs never touch the server, because their
vectors are hashes and would replace the real ones.

## What lands in Qdrant

This applies only when `QDRANT_URL` is set. One evidence block becomes one
point. Collection `evidence_v3`, 1024-dim, cosine, reached through the alias
`evidence`.

```json
{
  "id": "81f1cd44-29a4-5b17-853e-5efa02c19978",
  "vector": [-0.017, 0.0026, 0.0607, 0.0104, "... 1020 more"],
  "payload": {
    "evidence_id":   "ev_orchid__python-etl-for-clinical-data",
    "title":         "Python ETL for clinical data",
    "body":          "Built the ingestion pipeline that normalized ...",
    "composed_text": "Orchid Labs — Python ETL for clinical data\ntags: python, etl, ...",
    "content_hash":  "e595f2d120bb4f66",
    "company": "Orchid Labs", "role": "Software Engineer",
    "start": "2018-09", "end": "2022-02",
    "tags": ["python", "etl", "postgresql", "data-engineering"],
    "source_file": "orchid.md",
    "profile_id": "dana-levi"
  }
}
```

Three choices worth noting:

- **The id is `uuid5(fixed_namespace, "profile_id/evidence_id")`.** Qdrant takes
  UUIDs or integers, not slugs. Deriving it deterministically means re-running ingest
  replaces the point instead of adding a duplicate.
- **The whole Evidence is the payload.** Search returns usable objects, not
  ids needing a second lookup against the markdown.
- **`body` and `composed_text` are both stored.** Only `composed_text` was
  embedded; `body` is what a human reads. Keeping both makes "why did this
  match?" answerable.

`profile_id`, `tags`, `company` and `source_file` carry keyword indexes, so a
filtered search does not scan the collection. Every search filters on
`profile_id`: one collection holds every profile.

## Reading a job posting

A posting is prose; the fit engine needs checkable claims. One `claude-opus-5-6`
call turns one into the other, cached forever by a hash of the posting text.

```
$ lazyapply requirements data/example/roles/strong-match.txt

Senior Full-Stack Engineer — Fintech Platform — Meridian Systems
role_id   207aace0a6157aff

must-have (8)
  react_production         [skill]       Built production web applications using React
  typescript               [skill]       Wrote production application code in TypeScript
  api_design               [skill]       Designed and evolved APIs over time, using GraphQL or REST
  nodejs_services          [skill]       Built and ran Node.js backend services in production
  postgres_data_modelling  [skill]       Worked with PostgreSQL and designed data models
  realtime_browser         [skill]       Delivered real-time data to the browser using WebSockets
  performance_work         [experience]  Improved application performance with measurable results
  architecture_ownership   [experience]  Made architectural decisions and owned a major part of a product

nice-to-have (3)
  fintech_domain       [domain]      Worked on fintech products or trading systems
  event_driven         [skill]       Worked with event-driven architectures and message queues
  mentoring_tech_lead  [experience]  Mentored other engineers or acted as a tech lead
```

Real output, not illustrative. Three things it got right: compound
requirements were split (the posting's "React and TypeScript" became two),
durations were stripped from every query, and `architecture_ownership` was
pulled from the posting's prose — "expected to make architectural calls, not
just implement tickets" — rather than only from the bullet list.

**Why two different models.** The pipeline makes two LLM calls, and they are
not the same kind of work.

| Step | Input | Output | Model | How often | Cost |
|---|---|---|---|---|---|
| **Extraction** (this step) | job posting | requirements | Opus 5.6 | once per posting, cached | ~$0.03 |
| **Matching** (slice 8) | requirement + retrieved evidence | STRONG / PARTIAL / NONE | Sonnet 5.6 | every check | ~$0.02 |

Extraction reads prose and makes two calls nothing downstream can repair: the
must-have split (coverage counts must-haves only — reading "fintech a plus" as
required rejects a good candidate) and restating each requirement as a search
query ("5+ years with React" → "Built production web applications with React").
The years are dropped, and nothing compares them with yours: they never block a
verdict.

Matching is bounded — evidence already found, schema fixed, three possible
labels — and runs far more often, so it gets a lighter model. Not the lightest:
compared on the two example postings, Haiku 4.5 and Haiku 5.5 failed to give a
usable answer in 4 and 5 of 12 tries, and Sonnet 5.6 in none. Whether the judge
agrees with a human is measured by `lazyapply eval`, not assumed.

**Neither model produces the verdict.** Code turns those labels into coverage
and a GENERATE / BORDERLINE / SKIP decision.

Validation rejects an extraction with no requirements, duplicate ids, or no
must-have — coverage divides by that count.

## Retrieving evidence, per requirement

Each requirement gets its own search, not one search for the whole posting.
That is what makes a gap identifiable: a requirement with nothing near it has
no candidate evidence.

```
Role (11 requirements)
  └─ embed_queries([...])          1 batched request → 11 vectors
       └─ search(v, top_k=2)       11 searches → 22 hits
            └─ EvidencePack        11 items, each with its own hits
                 └─ unique_evidence()  6 blocks sent to the model
```

Batching matters: 11 separate requests on a 3 RPM free tier is four minutes.
Deduplication matters too — the same block is retrieved for several
requirements, so the prompt carries it once and refers to it by id.

### What the scores actually look like

Every requirement retrieves a best match with a score. Collecting those
across both example postings:

| Posting | Requirements | Weakest match | Average | Strongest match |
|---|---|---|---|---|
| Full-stack (Dana's field) | 11 | 0.438 | 0.519 | 0.594 |
| Embedded firmware (not her field) | 9 | 0.138 | 0.256 | 0.351 |

Read the first row as: of 11 requirements, even the worst-retrieving one found
evidence at 0.438. Read the second as: of 9 firmware requirements, even the
best one only reached 0.351. (The tenth asks for a degree, and is not searched
for; see below.)

So the two ranges do not overlap — **by 0.087**. With `voyage-3-lite`,
used until 2026-12-28, the gap was 0.017.

**Is 0.438 a good score?** On its own it means nothing. These are cosine
similarities, not percentages, and the scale is specific to `voyage-4-lite` —
another model would score the same pair differently and be equally right. Only
reading the pair tells you:

| Score | Requirement | Retrieved block | Correct? |
|---|---|---|---|
| 0.438 | "Built and ran Node.js backend services in production" | GraphQL federation | yes — the hand labels name this block |
| 0.351 | "Developed software under medical device regulation such as IEC 62304" | Python ETL for clinical data | no — clinical data, but nothing about regulation |

Less than a tenth apart; one right, one wrong. Which is why the numbers
below are labelled by hand before any threshold is chosen.

That small margin is the most useful result here, and it argues for the
architecture rather than against it. A score threshold alone would be
fragile: 0.40 separates these two postings perfectly, but two postings cannot
show that it would hold on a third, and changing the model moves every score.

Retrieval always returns *something* — asked for firmware evidence it returns
the least-irrelevant block it has. So distance narrows the candidates; whether
they actually prove the requirement is the model's call. Distance was never
meant to render the verdict, and these numbers are why.

One requirement shows the limit of retrieval entirely:

```
ee_ce_degree  [must-have]  Earned a bachelor's degree in electrical engineering
    0.231  ev_orchid__python-etl-for-clinical-data
```

No impact story says "I have a degree". Searching for one returns the
least-irrelevant block in the collection, and the model then has to reason
over something unrelated.

So education requirements skip retrieval entirely and are judged against
`profile.json`. One property on the domain type does it:

```python
@property
def is_hard_fact(self) -> bool:
    return self.category is RequirementCategory.EDUCATION
```

The requirement still appears in the pack, is still judged, still counts
toward coverage — it just arrives with no hits, because none were asked for.
Its query is never embedded either, so a posting full of hard facts costs
less rather than more.

## The verdict: a model judges, code decides

The model answers one question per requirement. Code answers the only
question the user asked.

```
EvidencePack + profile.json
  └─ judge     claude-sonnet-5-6, one request for the whole role
     │           → STRONG | PARTIAL | NONE, cited ids, one sentence each
     └─ verify  every cited id must be in the pack we sent
        │         → a bad citation is a hard failure, not a warning
        └─ decide    pure function: no model, no network
                     → coverage, score, verdict, gaps
```

The order is the point: an ungrounded judgment never reaches step 3, because
step 3's output is what the user acts on.

### Statuses become numbers

| Status | Points | Meaning |
|---|---|---|
| STRONG | 1.0 | The evidence directly shows it |
| PARTIAL | 0.5 | Adjacent, smaller, or older than asked |
| NONE | 0.0 | Nothing given supports it |

Half for PARTIAL because both alternatives are worse. Zero rejects people who
could defend the point in an interview; one sends them in unprepared.

```
coverage = points over must-haves ÷ number of must-haves in the role
score    = 100 × (0.8 × must-have ratio + 0.2 × nice-to-have ratio)
```

Two numbers because there are two questions. **Coverage: may I apply at all?**
Nice-to-haves are invisible to it — a "Kubernetes a plus" you lack must never
block an application. **Score: how good is this application?** Must-haves are
80% of it, so meeting every nice-to-have and no must-have scores 20 and
rescues nobody.

The denominator is every must-have *in the role*, not every one the model
answered. Otherwise a model that skipped four of eight requirements would
score 100%.

| coverage | score | Verdict | What happens in Phase 2 |
|---|---|---|---|
| < 0.60 | — | **SKIP** | No CV. The gap list is returned instead |
| ≥ 0.80 | ≥ 70 | **GENERATE** | The CV agent runs |
| anything else | | **BORDERLINE** | Shown to the user to decide |

The score check on GENERATE catches a coverage met entirely by PARTIALs —
technically covered, but thinly. All three numbers live in `config.py` and get
swept against the golden set in slice 9. A number inside a prompt cannot be
swept.

### It works on both example postings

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

Every STRONG and PARTIAL carries the ids it was based on, so any claim can be
looked up. `ee_ce_degree` cites nothing because nothing was retrieved for it —
that answer came from the facts block.

### Why the verdict is not the model's to make

Running the firmware posting twice, Haiku changed its mind on exactly one
requirement — whether clinical-trial ETL work counts as medical-device
software under IEC 62304. A genuinely arguable call.

| Run | `medical_regulatory` | coverage | Verdict |
|---|---|---|---|
| 1 | NONE | 0% | SKIP |
| 2 | PARTIAL | 6% | SKIP |

The judgment moved. The decision did not. A model flipping one call in ten
cannot flip the outcome, because the outcome is arithmetic over ten calls
rather than an eleventh opinion. Had the model been asked for the verdict
directly, there would be nothing to say about this.

## Measuring it: `lazyapply eval`

A unit test asks *is this right?* An eval asks *how right?* — because
retrieval is never exactly right. It returns three blocks, some useful, and
you need a number for how useful.

That number needs something to compare against: `core/evals/golden.yaml`,
21 requirements labelled by hand. It is the only file here that is not
derived from something else.

```yaml
- id: react_production
  relevant: [ev_northwind__real-time-trading-dashboard]   # what SHOULD be found
  status: strong                                          # what a person answers
  note: the only React block in the collection
```

Both labels were written by reading the six evidence blocks — **before**
running the system. The other order scores the system against itself and
always says 1.000.

```
golden.yaml                      the system
  relevant: [dashboard]   ←──?──→  retrieved: dashboard, graphql, etl
  status:   strong        ←──?──→  Haiku said: strong
      │                                 │
      └───── recall@k, MRR ─────────────┘   did retrieval find it, and how high?
      └───── agreement ─────────────────┘   did the model judge it like a person?
```

### `relevant: []` is a label, not a blank

All ten firmware requirements carry it. No block in the collection is
relevant to any of them.

This matters because **retrieval always returns something** — ask the store for
firmware evidence and it hands back the three least-irrelevant blocks it
owns. Scoring those as misses would read as recall 11/21 and blame retrieval
for a question nobody asked it.

| Requirements | Measured by | Question |
|---|---|---|
| 11 with a correct answer | recall@k, MRR | did it find the right block? |
| 10 with none | agreement | did it correctly say there isn't one? |

### What each number asks

| | Question | Blind to |
|---|---|---|
| **recall@k** | Is the right block in the top k? | where in the top k |
| **MRR** | How far down is the first right block? | the second right block |
| **agreement** | Did the model judge like a person? | nothing — it has direction |

Recall and MRR look alike until you see where they split:

```
retrieved: [right, wrong, wrong]     recall@3 = 1.00    MRR = 1.00
retrieved: [wrong, wrong, right]     recall@3 = 1.00    MRR = 0.33
```

Recall says *it's in the pile*. MRR says *it's on top*.

Worked example — `fintech_domain`, where two blocks are labelled relevant:

```
relevant   = {dashboard, order-pipeline}
retrieved  = [dashboard, graphql, python-etl]   (top 3)

recall@3   = 1 of 2 found            → 0.50
MRR        = right block at rank 1   → 1.00
```

Agreement is reported with **direction**, because the two errors are not
equally bad:

| Direction | Model said | A person said | Cost |
|---|---|---|---|
| generous | strong | none | credibility — you walk into an interview you cannot defend, and you cannot tell from the report |
| harsh | none | partial | an application you probably would not have won |

### Two guards worth knowing about

**An undefined metric prints `—`, never `0.000`.** Those are different
claims: one says the system failed, the other says nothing was measured.

**Stale labels are an error, not a skip.** Reword a posting and its hash
changes, Opus re-extracts, and a requirement can come back renamed. If `eval`
quietly dropped labels that no longer match, the measured set would shrink
from 21 to 12 — and recall would go **up**, because the dropped ones are the
hard ones. An eval that improves when its labels rot is worse than no eval.

```
$ lazyapply eval --sweep
```

### Retrieval

| k | recall@k | MRR |
|---|---|---|
| 1 | 0.818 | 1.000 |
| 2 | 0.864 | 1.000 |
| **3** | **1.000** | **1.000** |
| 4 | 1.000 | 1.000 |
| 5 | 1.000 | 1.000 |

Over the 11 requirements with a correct answer.

**MRR is 1.000 at every cutoff**, which is the more interesting number: the
first relevant block is always ranked first. Recall climbs with k only
because four requirements have two relevant blocks each, and a narrow window
can only return one.

So **`top_k` stays at 3**: the smallest cutoff with full recall. A wider one
finds nothing more here, and every check pays the extra tokens. With
`voyage-3-lite`, k=3 found 0.955 and full recall needed k=4.

The sweep costs one embedding request, not five: a retrieved vector does not
depend on k, so one pack is scored at every cutoff. On a 3 RPM free tier that
is the difference between working and waiting.

### Does the model agree with a person?

| Posting | Agreement | Verdict |
|---|---|---|
| Full-stack | 11 / 11 | generate — as labelled |
| Embedded firmware | 9 / 10 | skip — as labelled |

**20 of 21, and the single disagreement is in the safe direction.** The
posting asks for an electrical or computer engineering degree; Dana holds a
B.Sc. in Computer Science. I labelled that `partial` — neither degree exactly,
but adjacent enough that most firmware teams would accept it. Haiku said
`none`.

Direction matters more than the count. The model was **harsh**, not generous:
it claimed less than a person would. A harsh model costs opportunities; a
generous one costs credibility, and an inflated match is undetectable by
reading the report.

**It does not hold every run.** The same eval on 2026-12-08 agreed on 18 of 21:
two harsh, and one generous (a firmware requirement labelled `none`, judged
`partial`). Both verdicts were unchanged. One run of 21 is a sample, not a
guarantee.

### The thresholds are still guesses

| Posting | coverage | verdict | distance to nearest boundary |
|---|---|---|---|
| Full-stack | 1.000 | generate | 0.200 |
| Embedded firmware | 0.062 | skip | 0.537 |

`lazyapply eval` reports this and says so itself: no posting lands within 0.1
of a boundary, so this set **cannot tell whether 0.60 / 0.80 / 70 are the
right cutoffs**. Both postings are easy cases. Tuning needs a genuinely
borderline posting — a role Dana half-fits — and the honest answer is that
two examples cannot do it.

Measuring that the measurement is under-powered beats publishing a swept
number from two data points.

### What it costs

Telemetry here answers one question — *what does this cost?* — which decides
everything about its shape. The numbers must be real, so they come from the
provider's own token count. And the measurement must never break what it
measures.

```
a provider call happens
   │
   ├─ Usage(tokens, latency, model, command, run) ──→ .cache/usage.jsonl
   │                                                    one line, appended
   └─ the command carries on regardless                 cost baked in
                                                             │
                                                      lazyapply cost
```

One line per call, append-only, never rewritten. You can `tail -f` it while a
command runs. (Recorded with the models of the time: Opus 5, Haiku 4.5 and
`voyage-3-lite`.)

```json
{"command": "fit", "model": "voyage-3-lite",    "input_tokens": 100,  "output_tokens": 0,   "latency_ms": 459,  "cost_usd": 0.000002, "run": "9a0c470f6ff7"}
{"command": "fit", "model": "claude-haiku-4-5", "input_tokens": 2583, "output_tokens": 825, "latency_ms": 8890, "cost_usd": 0.006708, "run": "9a0c470f6ff7"}
```

Same `run` on both lines — that is what makes the report answer "what does a
fit check cost" rather than "what does an API call cost".

```
$ lazyapply cost

$0.0308 total
3 call(s), 4,381 in / 1,449 out

by command
command           runs     total   per run   median run
requirements         1   $0.0241   $0.0241      7,510ms
fit                  1   $0.0067   $0.0067      9,349ms

by model
model             runs     total   per run  median call
claude-opus-5        1   $0.0241   $0.0241      7,510ms
claude-haiku-4-5     1   $0.0067   $0.0067      8,890ms
voyage-3-lite        1   $0.0000   $0.0000        459ms
```

| | Cost | How often |
|---|---|---|
| Extract requirements (Opus 5) | **$0.0241** | once per posting, cached forever |
| Check fit (Haiku 4.5 + Voyage) | **$0.0067** | once per posting and evidence, then cached |

The stronger model ran **3.6× dearer** and ran **once**. With today's defaults,
Opus 5.6 and Sonnet 5.6, the two cost about $0.03 and $0.02. Matching runs again only when the
evidence, the facts or its own prompt change.

The judgment cache was added for correctness more than cost. Asked four times
about one posting, the model cited four different sets of evidence, and each
produced a different CV plan. Delete `.cache/judgments/` to ask again.

Phase 1 cost **about $0.13 to build**, across ten slices.

### Four decisions behind the numbers

**Latency means different things in the two tables.**

```
by command   459ms embedding  +  8,890ms judgment  =  9,349ms   ← the check
by model     459ms embedding  |  8,890ms judgment              ← one call each
```

The first version took a median across both calls and printed **4,674ms** — a
number describing neither. A command's time is its calls summed; a model's
stays per call. Median rather than mean in both, so one rate-limited retry
cannot define what a command normally feels like.

**Cache hits are logged, priced at what they would have cost.** Two prices for
the same event: `cost_usd` is 0 because no request was made, and list price is
what it would have been. The difference is the cache's value, and this log is
the only place it is visible — a report of money spent otherwise says nothing
about money *not* spent.

A hit has no provider token count, so the saved figure is estimated from the
text that would have been sent, and printed as "about". It runs low: one warm
run reported $0.0264 against $0.0350 actually spent cold. Spend is never
estimated.

**A refusal is still recorded.**

| What happened | Logged? | Why |
|---|---|---|
| Provider raised | no | no response, so no tokens to read — inventing them is phantom spend |
| Model declined the schema | **yes** | the request succeeded and the tokens were spent |

The record sits after the `try/except` and before the schema check. A refusal
loop is exactly what someone would open this report to find.

**Telemetry observes; it never participates.**

```python
except OSError:
    # a full disk must not take the command down with it
    return None
```

Losing a cost line is a nuisance. Failing the fit check the user asked for is
not acceptable. For the same reason the recorder is a protocol with a real
no-op default (`NullTelemetry`) rather than an `Optional` — four provider call
sites, none of which can forget a `None` check that does not exist.

### Prices are the one thing that cannot be wrong quietly

```python
CHECKED = "2027-01-01"          # every entry carries the date it was verified

PRICES = {
    "claude-opus-5-6":   Price(4.0, 20.0, CHECKED),  # $4 in / $20 out per MTok
    "claude-sonnet-5-6": Price(2.0, 10.0, CHECKED),
    "voyage-4-lite":     Price(0.02, 0.0, "2026-12-28"),
}
```

A wrong price is undetectable — every figure downstream still looks plausible.
So two rules:

```python
raise UnknownModelError(f"no published price for {model!r}")
```

Asking the price of an unrecognised model **raises**. The tempting alternative, `PRICES.get(model,
Price(0, 0))`, never crashes and is always wrong: change `judgment_model` in
`config.py` and the report would say $0.00 forever. A cost report that
silently under-reports is worse than one that refuses to guess. A model named
exactly in `.env` may have no price here: its calls are logged with no cost, and
the report says "no price" and how many calls its total leaves out.

And the cost is **written into each line, not derived on read**. A report of
what last month cost must not change when a provider changes a price.

### Extraction is not reproducible, so it is pinned

Pricing that Opus call meant deleting a cached extraction and re-running it on
the same posting. Same text, same content hash — and one requirement came back
renamed:

```
- lab_instrumentation   [must-have]  Debugged hardware using an oscilloscope…
+ lab_debug_tools       [must-have]  Debugged hardware using an oscilloscope…
```

Same meaning, different slug. The golden set labels **by id**, so that one
rename would have silently unlabelled a requirement.

`lazyapply eval` caught it as label drift and refused to score — which is what
that guard is for. And it is why `data/example/cache/roles/` is committed:
the labels refer to one specific extraction, so that extraction is pinned
rather than regenerated.

A nice-to-have became a requirement here: an LLM is not a pure function of its
input, so anything downstream that keys on its output has to pin it.

## Phase 2: the CV

```bash
lazyapply cv role.txt    # a tailored one-page PDF, on a GENERATE verdict only
```

BORDERLINE and SKIP write nothing and cost no composition call.

**The model writes prose; code owns the facts and the layout.** The model
returns bullets and a summary, each bullet citing evidence ids. Employer,
title, dates, degree and links are read from `profile.json`, and the schema has
no field the model could put them in.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="diagrams/compose-dark.svg">
  <img alt="compose_cv refuses any verdict but GENERATE, builds the plan, returns a stored PDF on a plan_key hit and checks the spend cap. The graph then runs select, compose, summarize, assemble and verify, repairs failed positions at most once, renders with a trim loop, rechecks coverage and persists only a clean page. Only compose and summarize call a model." src="diagrams/compose-light.svg">
</picture>

Drawn from the code, which differs from the
[design](phase-2-design.md): the gate and the reuse lookup sit outside the
graph, the trim cycle lives inside the `render` node, and `repair` calls no
model itself (it forgets the failed positions so `compose` writes them again).

### What is checked

| Before rendering | Rule |
|---|---|
| citations | every bullet cites at least one block, and every cited block exists |
| numbers | every numeral appears in the cited evidence |
| terms | every technology named is one somebody has claimed |
| durations | a span of time appears only if the cited block states it; in the summary, only if a bullet does |
| hard facts | headings match the plan, and the plan matches `profile.json` |
| coverage | every must-have in the plan has a line citing its evidence |

| After rendering | Rule | If it fails |
|---|---|---|
| page count | exactly one page | drop the weakest bullet, up to 5 times |
| line budgets | measured box heights, per element | the run fails |
| links | the PDF's link annotations equal the expected URLs | the run fails |

### Measured

One cold run and one warm run of the example posting, on 2026-12-08, starting
from an empty cache:

| | Cold | Warm |
|---|---|---|
| wall time | 28.5s | 3.2s |
| total cost | $0.0351 | $0.000002 |
| Claude calls | 5 | 0 |
| of which composition | 3 calls, $0.0051 | none |

The cold cost is mostly reading the posting: $0.0230 for extraction, $0.0070
for the fit judgment, $0.0051 to write the CV. The warm run embeds the queries
again and nothing else, and its PDF is byte-identical to the cold one.

**Reuse is an exact hash match, never a similarity score.** Retrieval above
separates a right match from a wrong one by 0.087, and sending a CV aimed at a
different job costs far more than the half a cent it saves.

`lazyapply eval --cv --real` on the same posting:

| Assertion | Result |
|---|---|
| fact violations | 0 |
| met must-haves represented | 8 / 8 |
| pages | 1 |
| bullet cache hits, second run | 2 / 2 positions |

Only 4 of those 8 own a bullet. One line about the dashboard answers React,
TypeScript and real-time work at once, so "represented" means the page cites
the evidence the verdict rests on.

The suite behind this is over 2,700 tests, offline, with no API key.

### Not built, on purpose

| Design item | Why not |
|---|---|
| "94% similar to a past role. Reuse?" prompt, and the stored requirement vector it reads | It needs a threshold tuned on labelled role pairs, which the golden set does not have. Exact reuse is the gate either way |
| LLM-judge score for prose quality | The one non-deterministic metric. It needs a rubric the design does not give, and would cost money on every eval |

