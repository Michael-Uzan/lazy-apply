# Lazy Apply

<img src="docs/images/hero.png" alt="Three pictures of the sample candidate Dana Levi: the terminal UI's Facts tab, the dashboard of pasted postings with their verdicts, and the one-page CV it writes, with her contact line and links, a summary and cited experience bullets." width="100%">

**Register your career evidence once. Check yourself against any job posting.** Lazy Apply
tells you whether you genuinely fit, shows why with citations to your own evidence, and writes
a tailored one-page CV when you do. When you don't, it says so instead. It runs on your Claude
Code subscription, from the command line or the terminal UI.

- **Facts are never generated.** Dates, titles, degrees and links come from `profile.json`,
  verbatim. The model has no field to invent them in.
- **Every claim is cited.** A citation to evidence that was not retrieved is a hard failure.
- **Code owns the verdict.** The model judges each requirement. A pure function decides, so
  the verdict is reproducible, testable offline, and explainable.

## How it works

### ① Setup: store your evidence, once

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/diagrams/setup-dark.svg">
  <img alt="Evidence markdown files are parsed into blocks, composed into text, sent to the Voyage API which returns a 1024-float vector, and stored in the vector store. Separately, profile.json is validated and kept verbatim on disk, never embedded." src="docs/diagrams/setup-light.svg">
</picture>

### ② Check: does this posting fit?

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/diagrams/check-dark.svg">
  <img alt="role.txt goes to Claude Opus 5.6 which returns a requirement list. Each requirement is embedded by Voyage and searched in the vector store to build an EvidencePack. The pack plus profile.json go to Claude Sonnet 5.6, which returns a status per requirement. Our own code then verifies the citations and computes the verdict, producing a FitReport." src="docs/diagrams/check-light.svg">
</picture>

Retrieval decides what evidence exists. The model decides whether it is enough. Code decides
the verdict.

### ③ Compose: write the CV

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/diagrams/compose-dark.svg">
  <img alt="compose_cv refuses any verdict but GENERATE, builds the plan, returns a stored PDF on a plan_key hit and checks the spend cap. The graph then runs select, compose, summarize, assemble and verify, repairs failed positions at most once, renders with a trim loop, rechecks coverage and persists only a clean page. Only compose and summarize call a model." src="docs/diagrams/compose-light.svg">
</picture>

Only on a GENERATE verdict. The model writes bullets; code checks each and trims the page to one.

## Stack

| | Tool | Job |
|---|---|---|
| 🐍 | Python 3.12 · uv · pydantic v2 | the engine, typed end to end |
| 🧭 | in memory, or [Qdrant](docs/how-it-works.md#where-evidence-is-searched) | vector store for evidence blocks |
| 🔢 | Voyage `voyage-4-lite` | embeddings, 1024-dim |
| 🧠 | Claude `claude-opus-5-6` | reads the posting into requirements, once per role, cached; polishes a story when you ask |
| ⚖️ | Claude `claude-sonnet-5-6` | judges each requirement, writes CV prose |
| 🔁 | LangGraph | the CV pipeline, with its one repair loop |
| 📄 | WeasyPrint | PDF rendering, with real measured layout |
| ✅ | pytest · ruff · mypy strict | 2,800+ offline tests, no API key |

## Run it

Needs [uv](https://docs.astral.sh/uv/) and [Claude Code](https://claude.com/claude-code) logged in: every model call runs through `claude -p` on your subscription. On macOS, also `brew install pango gdk-pixbuf libffi` for the PDF renderer.

```bash
uv tool install "git+https://github.com/Michael-Uzan/lazy-apply#subdirectory=core"
lazyapply init                                       # creates ~/LazyApply, says what is missing
lazyapply tui --profile dana-levi --fake --top-k 5   # try the fictional sample, offline and free
```

Fake models only wire the pipeline. For real ones, put a Voyage key in `~/LazyApply/.env`
([how to get one, with pictures](docs/voyage-key.md)), write evidence as
`~/LazyApply/EVIDENCE.md` describes, and run `lazyapply tui`. Upgrade: `uv tool upgrade lazyapply-core`.

Every step is a command too. On the sample and its two job postings:

```bash
cd ~/LazyApply/profiles/dana-levi/roles
lazyapply fit strong-match.txt --profile dana-levi   # the verdict, with citations
lazyapply cv  strong-match.txt --profile dana-levi   # the PDF, in ~/LazyApply/out/
lazyapply cost                                       # what it all cost
```

**From a clone:** `uv sync`, `cd core`, then `uv run lazyapply … --data-dir ../data/example`. `uv run
pytest` runs the suite: offline, about a minute.

## The terminal UI

<img src="docs/images/tui-dashboard.png" alt="The Dashboard tab, under the bar with all six: a list of pasted postings with title, company and status: exported, ready to review, borderline with 1 gap, doesn't fit with 5 gaps, and failed." width="760">

Six tabs, one key each, in the order of the work. The bar marks the steps you finished, and a new
user is led to the one that is missing. Switching a tab never loses what you typed.

**`4` Dashboard.** Paste postings with `n` and keep working: they run one at a time, and the queue
survives a quit. `enter` opens the result; a posting that does not fit shows its gaps. **Deep** mode
waits for your review before writing to `out/`, **quick** exports at once.
**`5` Review** changes the CV line by line, with undo, redo and export. **`1` Settings** are shared
by every profile: the output folder, the limits, and which Claude model (`haiku`, `sonnet` or `opus`)
does each job. They show how to get the Voyage key while it is missing.

<img src="docs/images/tui-hard-facts.png" alt="The Facts tab for Dana Levi: a section list on the left, the contact and position fields in the middle, and help on the right. A banner reads: no AI on this tab." width="760">

**`2` Facts** has no model: what a CV prints from here is what you typed, checked as you leave a field.

<img src="docs/images/tui-evidence.png" alt="The Evidence tab for Dana Levi: the sample's positions and stories in a list on the left, one story's fields in the middle, and help on the right." width="760">

**`3` Evidence** holds your stories: `a` writes one from a template, `D` deletes one, `ctrl+s` saves,
`o` opens the file. A save is used from the next posting; a hand edit is kept, `ctrl+r` reloads it.

<img src="docs/images/tui-polish.png" alt="The polish screen: a story's draft at the top, one question with an answer box under it, and on the right a code check saying the draft holds nothing the owner's words don't say." width="760">

`p` polishes a story: Claude turns your notes into clear sentences and asks at most three questions.
Code refuses a draft with a number, tool or level you never gave. `u` goes back to your words.

<img src="docs/images/tui-info.png" alt="The Info tab: how the tool works, what each of the five steps is for, and how the verdict is decided, with a link to the guide to the Voyage key." width="760">

**`0` Info** explains the steps, the verdict and the [Voyage key](docs/voyage-key.md).

## Example

Everything here is the committed, fictional sample in `data/example/`, run with real models.

`profile.json` holds the hard facts, which are copied as written and never generated:

```json
{
  "profile_id": "dana-levi",
  "name": "Dana Levi",
  "positions": [
    { "company": "Northwind Trading", "title": "Senior Full-Stack Engineer", "start": "2022-03", "end": "present" },
    { "company": "Orchid Labs", "title": "Software Engineer", "start": "2018-09", "end": "2022-02" }
  ],
  "education": [{ "degree": "B.Sc. Computer Science", "institution": "Technion" }],
  "looking_for": [{ "title": "Full-Stack & AI Engineer", "years": 8 }]
}
```

`looking_for` is optional: the jobs you want, with your years. The one that fits opens the summary.

`evidence/*.md` holds the stories. Each `##` block is one searchable, citable unit:

```markdown
## Real-time trading dashboard
tags: [react, typescript, websockets, performance]

Rebuilt the firm's trading dashboard as a React + TypeScript application fed by
a WebSocket gateway … brought time-to-interactive down from 4.2s to 900ms …
```

### ✅ A fit: Senior Full-Stack Engineer, fintech

```
Requirements
- 5+ years building production web applications with React and TypeScript
- Strong experience designing and evolving APIs (GraphQL or REST)
…

$ lazyapply fit strong-match.txt
verdict   GENERATE          coverage 100%    score 100/100
strong    api_design  [must-have]
          Designed and shipped a federated GraphQL layer unifying multiple services.
          → ev_northwind__graphql-federation-across-four-services
```

`lazyapply cv` writes the page to `out/dana-levi/<company>-<title>/Dana Levi.pdf`, beside the posting and a `role.json`. The top of it:

<img src="docs/images/cv-example-top.png" alt="Top of the generated one-page CV for Dana Levi: contact line, a summary, and Experience bullets for Northwind Trading and Orchid Labs, such as reducing time-to-interactive from 4.2s to 900ms." width="640">

Every number on it (4.2s → 900ms, 3,000 lines, nine requests → two) comes from the cited
evidence. Employer, title and dates come from `profile.json`.

### ❌ Not a fit: Embedded Firmware Engineer, medical devices

```
$ lazyapply fit bad-match.txt
verdict   SKIP              coverage 0%      score 0/100
none      ee_ce_degree  [must-have]
          The candidate holds a B.Sc. in Computer Science, not a degree in
          electrical engineering or computer engineering.
```

`lazyapply cv` refuses this one: no model is asked to write it, and you get the gap list.

## The verdict

Each requirement gets a status: **STRONG** (1 point) when the evidence directly shows it, **PARTIAL**
(0.5) when it is adjacent, smaller or older than asked, **NONE** (0) when nothing supports it.
**Coverage** counts must-haves only. **Score** is 80% must-haves, 20% nice-to-haves.
The limits below are the defaults; Settings changes them. For an exact Claude version, put a line such
as `COMPOSITION_MODEL=claude-opus-5-6` in `~/LazyApply/.env`; a model picked on Settings wins over it.

| Coverage | Score | Verdict | What happens |
|---|---|---|---|
| < 60% | — | **SKIP** | No CV. You get the gap list |
| ≥ 80% | ≥ 70 | **GENERATE** | The CV is written |
| anything else | | **BORDERLINE** | You decide |

## The CV

Every line is checked before the PDF is kept:

| Check | Rule |
|---|---|
| Citations | every bullet cites real, retrieved evidence |
| Numbers | every number appears in the cited evidence |
| Terms | every technology named appears in your evidence, profile or the posting |
| Durations | no span of time is invented, in a bullet or in the summary |
| Hard facts | employer, title and dates match `profile.json` |
| Coverage | every must-have the verdict counted is on the page |
| Jobs | every job with evidence appears, with at least one line |
| Pages | exactly one. Hobbies go first, then up to 5 weakest bullets |
| Links | the PDF's links equal your profile's URLs |

A second run of the same posting reuses the cache: 28.5s and $0.035 become 3.2s and ~$0, with
5 Claude calls becoming 0.

## Revising a CV

Shorten, rewrite or drop a line, push a term your evidence backs, swap the example, promote a
project, or omit a summary phrase. Each revision is a new version that passes the same checks,
and no free text reaches a model. Use the terminal UI, or `revise`.

## Where things are

Everything of yours is in `~/LazyApply`, readable only by you: `profiles/<name>/` with your facts
and evidence, `out/<name>/` with the CVs, `jobs/` with pasted postings, and `.env` with your key.
One profile per kind of role: `init --profile <name>` adds one, `profile use <name>` sets the
default. In this repository: the engine in `core/`, the sample in `data/example/`.
**Want the details?** [docs/how-it-works.md](docs/how-it-works.md) covers the evidence format,
retrieval scores, evals, cost, and every design decision.

## License

MIT
