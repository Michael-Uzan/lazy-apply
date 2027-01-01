# Claude models on the Settings tab: design

Date: 2026-12-31 · Size: small to medium · Roadmap step 5½, second part · Status: approved by the owner, 2026-12-31

Points marked **(call)** were proposed by the author and approved with this document.

## Intent

Four settings already say which Claude model does which job, but only a hand-edited `.env` reaches them. The
Settings tab should offer them, with the same choice whether Claude is reached through `claude -p` or an API key.
And when a model is retired, the app must say so and offer a way on, not fail one posting after another.

The owner has not said what prompts the change (better text, speed, or less usage). So this step changes no
default by itself: new defaults come only from the comparison in slice 3.

## What is true today

Checked on 2026-12-31 against `main` (PR #65 merged).

- `extraction_model` and `polish_model` are `claude-opus-5`; `judgment_model` and `composition_model` are
  `claude-haiku-4-5`. Revisions use `composition_model` too.
- A settings change does not rebuild the clients. `tui/session.py` `retuned` swaps only the thresholds and the
  limits, so a new model would show on the screen and change nothing until a restart.
- The cache of read postings is named by the posting alone, so another reading model is ignored for a posting
  already read. Judgments, bullets, titles and revisions do have the model in their keys.
- A model with no price in `telemetry/pricing.py` raises. Only Opus 5, Sonnet 5 and Haiku 4.5 are priced.
- `eval` ignores `settings.json`, so a personal choice cannot change the measured results.

Measured through `claude -p` 2.1.358:

| Tried | Result |
|---|---|
| Haiku 4.5, Haiku 5.5, Sonnet 5.6, Opus 5.6 with a JSON schema | all answered |
| A model that does not exist | `is_error`, `api_error_status` 404, `api_error_type` `not_found_error` |
| Thinking switched off, as the app does it | ignored by Opus 5.6 and Haiku 5.5: 227 and 458 thinking tokens on one puzzle. Sonnet 5.6 and Haiku 4.5: 0 |
| `--effort low` | accepted by all four; one run each, too few to say what it saves |
| Input tokens reported | `input_tokens` was 2, with 628 to 653 more under `cache_creation_input_tokens`, which the app does not read |

The last row means `lazyapply cost` counts too little input for `claude -p` calls whose prompt was cached. The
log agrees: four Opus calls average 3 input tokens.

The API path was **not** tried. The published docs say Opus 5.6 and Sonnet 5.6 cannot turn thinking off, and
thinking counts toward `max_tokens`, which is 2,000 for CV text.

## Goals

- Pick a model for each of the four jobs, in force from the next posting, move or polish, with no restart.
- The same choice works on both backends.
- A retired model gives one clear sentence and a paused queue, not a row of failed postings.
- An app update can move to a newer version without touching anyone's saved choice.

## Non-goals

- Choosing the backend on the screen. `MODEL_BACKEND` stays in `.env`.
- A model for each move, or one apart for editing. Writing and editing share a model, so a CV keeps one voice.
- Fable, other providers, and the embedding model.
- A list of models fetched from the API.

## Anti-goals

- A choice that looks changed and is not in force.
- Another model used without the owner choosing it. It could change verdicts and CV text.

## Approaches

1. **Four rows, each `haiku`, `sonnet` or `opus`; the app maps the word to a version. Picked by the owner.** An
   update changes one table. The cost: a new version waits for an app update, or a line in `.env`.
2. **One model for everything.** Simpler, but puts Opus on every small call or Haiku on polish.
3. **A list from the API.** Always current, but it needs an API key, which a subscription user does not have, and
   it would offer models whose thinking, token caps and price nobody has checked.

Handing the bare word to `claude`, which knows `opus` as "the latest", was dropped too: the version would change
unannounced, and cached answers and prices could not say which model they came from.

## The design

### The screen

Four new rows, in a group of their own after "Revisions per CV" **(call)**:

```
  Read a posting                opus
  Judge the fit                 haiku
▸ Write and edit the CV         sonnet                     changed
  Polish a story                opus

  Writes the bullets and summary, and makes the changes you ask for on Review.
  Haiku, sonnet or opus, default haiku. Now: claude-sonnet-5.
  Common: haiku light on usage · sonnet in between · opus the strongest, heaviest on usage
  The next CV for a posting may be written again, which uses your Claude subscription.
```

- `enter` steps to the next word, as it already does for deep and quick. `d` goes back to the default.
- The help names the exact version in use.
- An exact name from `.env` is shown as it is. `enter` on it moves to `haiku`; `d` brings it back.
- The help of "Judge the fit" says that verdicts may change. "Read a posting" says that a posting read again may
  get other requirements, and so another verdict.
- With an API key, the line about usage says "is billed to your API key" instead of naming the subscription.

### Words and versions

A new module holds the one table from word to version, and one function that every reader goes through. A setting
accepts a word or a name that starts with `claude-`; anything else is refused in one sentence, wherever it came from.

The order of places does not change: the environment, `settings.json`, `.env`, the default. So an exact name in
`.env` is used only while that row is not changed on the screen, and one in the environment locks the row.

### Taking effect

`retuned` builds the four clients again when a model changed. A posting, move or polish already running keeps the
model it started with. Evidence is not embedded again.

### Postings already read

The cache name gains the word, and `opus` keeps today's plain name **(call)**. Every stored reading and the two
committed ones in `data/example` therefore stay valid, and going back to an earlier choice costs nothing. It is the
word and not the version, so an app update does not read every posting again. Stored CVs are not affected: Review
works from what is stored with each CV.

### When a model is gone

Both backends turn "model not found" into one error type:

> Claude does not offer claude-opus-5 to you: it may be retired, or not in your plan. Choose another model for
> "Read a posting" on Settings (1), or update the app.

In the queue the posting goes back to waiting and the queue pauses with that sentence, as it does for the usage
limit **(call)**: every other posting would fail the same way. Choosing another model starts it again, so `r` is not
needed. The CLI prints the sentence and stops. Polish and Review show it where they show errors now.

### Thinking, token caps and cost

- Versions that always think are asked for low effort on both backends **(call)**. Each job is one short structured
  answer, and the two backends should behave alike. Haiku 4.5 is sent no effort: the API refuses it there.
- The caps on output are raised for those versions, so thinking cannot cut an answer short. The size is measured in
  slice 3 and lives in one constant.
- Prices for the current versions are added, read from the pricing page on the day. An exact name with no price
  shows as "no price" in `lazyapply cost`, and no longer breaks a command **(call)**.
- Input tokens written to or read from the prompt cache are counted, so the cost comparison is honest **(call)**.

## Slices, each a gate

1. **The words and the plumbing.** Table, validation, rebuilt clients, the reading cache, and the error with the
   paused queue. The table points at today's versions, so nothing changes for anyone.
2. **The four rows** on the Settings tab, with the README text and pictures.
3. **Newer versions.** Prices, effort, caps, then `lazyapply eval` and `eval --cv` on `data/example`, old against
   new. The owner sees the numbers and the CVs side by side and decides the table and the defaults.

Slice 3 uses the subscription, and Voyage for the searches. A check on the API path costs real money and needs the
owner's key, so it is asked for at that gate. Until it has run, the README does not claim the API path is tested.

## Measured

On 2027-01-01, on `data/example`, through `claude -p` on a subscription. Dollars are list price for the tokens used;
a subscription pays nothing per call. The newer versions (5.6, and Haiku 5.5) were asked for low effort.

| Job | Model | Finished | Output tokens in one call | Seconds a call | List price |
|---|---|---|---|---|---|
| Read a posting | Opus 5 | 2 of 2 | 679-734 | 8.5-9.1 | $0.03 |
| | Opus 5.6 | 2 of 2 | 630-678 | 6.2-9.5 | $0.02-0.04 |
| | Sonnet 5.6 | 2 of 2 | 542-639 | 4.8-5.1 | $0.01-0.02 |
| Judge the evidence | Haiku 4.5 | 8 of 12 | up to 3,107 | up to 33.8 | $0.03 |
| | Haiku 5.5 | 7 of 12 | up to 2,128 | up to 8.3 | $0.001 |
| | Sonnet 5 | 6 of 8 | 779-1,638 | 7.0-13.8 | not taken |
| | Sonnet 5.6 | 12 of 12 | up to 1,349 | up to 8.4 | $0.02 |
| Write the CV | Haiku 4.5 | 3 of 5 | up to 1,137 | up to 15.0 | $0.02 a CV |
| | Haiku 5.5 | 3 of 5 | up to 3,855 | up to 16.1 | $0.003-0.005 a CV |
| | Sonnet 5 | 2 of 2 | up to 537 | up to 5.9 | $0.06 a CV |
| | Sonnet 5.6 | 5 of 5 | up to 631 | up to 6.9 | $0.05 a CV |
| Polish a story | Opus 5 | 2 of 2 | 556-583 | 7.9-9.4 | $0.03 |
| | Opus 5.6 | 2 of 2 | 506-518 | 5.7-6.5 | $0.02 |
| | Sonnet 5.6 | 2 of 2 | 463-476 | 4.3 | $0.01 |

- **Judging** is counted in single asks, half on the posting that fits and half on the one that does not. Haiku 4.5,
  the default today, gave no usable answer in 4 of 6 asks on the posting that does not fit. Haiku 5.5 called a
  requirement strong and cited nothing in 5 of 6 asks on the one that fits; at medium effort, in 4 of 6. The app asks
  once more after that mistake, and not after a missing answer.
- **`lazyapply eval`**, twice each: Sonnet 5.6 finished both, agreeing with 11 of 11 and 9 of 10 labels, both verdicts
  right. Haiku 5.5 finished one, with the same scores. Haiku 4.5 finished neither, so it has no score.
- **Writing** was judged by Sonnet 5.6 throughout, so only the writer changed. The Haiku runs that failed had no
  answer, or a claim the evidence does not make ("at scale", "production"), which the checks refused.
- **Room for thinking** is 6,000 tokens: the longest answer, 3,855, is under half of the smallest cap with it.
- **Time**: no newer version took over 17 seconds. Haiku 4.5 took 33.8 once, against a timeout of 60.

**The API path** ran once with a key and the new defaults: the fitting posting read, judged and written to a one-page
CV, and one story polished. Every call was accepted, none took over 6 seconds, and it cost $0.09. `--max-spend` put
the worst case for the writing alone at $0.33.

Not measured: real postings and real evidence, effort above low for anything but Haiku 5.5 judging, and
Opus for judging or writing. The runs are few, so they show what fails often and not small differences.

## Tests

Offline, with the existing fakes. The ones that matter most:

- a changed model reaches the next posting in the TUI (fails if `retuned` keeps the old clients);
- a posting read by `opus` is not returned for `sonnet`, and the committed example readings are still found;
- "model not found" pauses the queue and leaves the posting waiting, on both backends;
- an exact name from `.env` survives a visit to the screen;
- every word in the table has a price.

## Left to the builder

Names of modules and functions, the final wording of the help lines, and where the effort is passed in each client.
