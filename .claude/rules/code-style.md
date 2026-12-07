# Code style

## Size

- Source files ≤ ~200 lines **of logic**. Split by responsibility before they sprawl.
  `compose/verify/` is the pattern: one module per thing that is checked, not one module called
  `checks.py`.
- The ceiling measures how much reasoning a file holds, not how many lines it has. A flat
  collection of thin, independent pieces — a CLI's option table, a graph's node functions,
  prompt text — is fine past it, because nothing in it interacts: you read one piece without
  holding the others. A file with nested control flow, shared mutable state, or one long
  function is not, and 150 lines of that is already too many.
- **Not enforced by a linter** — ruff has no file-length rule, unlike ESLint's `max-lines`. It
  is a review item, which is why it needs saying out loud when a file crosses, and why the
  judgement above has to be written down rather than left to whoever is reviewing.
- Over the ceiling and genuinely owing a split: `ingest/parser.py` (216), `compose/quota.py`
  (213), `evals/runner.py` (205). Dense logic in all three — stateful parsing, the rank taper,
  the eval loop — so length really does track difficulty. Don't add to these without splitting.
- Over the ceiling and fine, by the rule above: `cli/cv.py` (typer option declarations plus
  wiring, and splitting `plan` out would force `_plan_inputs` into a third module and separate
  two commands that share the fit-check pipeline) and `compose/nodes.py` (nine thin node
  functions, no shared state beyond `ComposeState`, each delegating to something unit-tested
  elsewhere; splitting means nine 25-line modules behind a barrel, or an arbitrary cut).
- Measure the logic, not the file, before deciding: `nodes.py` is ~380 lines and ~160 of them
  are logic, the rest docstrings. Count it the way the rule is written rather than reaching for
  `wc -l`, which here overstates the load by more than double.

## Docstrings and comments

- **The module docstring carries the design argument** — why this module exists, what the
  alternative was, and what went wrong that made it necessary. This is the house style and the
  first thing a reviewer reads. Keep it honest: where a decision was wrong once, say so, because
  that is the sentence that stops it being made again.
- Comments are sparse and short, and explain a non-obvious *why*. Never restate the code.
- A function docstring says what the function guarantees, not how it loops.

## Formatting

- `from __future__ import annotations` first in every module.
- One blank line before `return`, unless it opens the block.
- No logic inline in a `return`. Name the intermediate value.
- ruff owns the rest. Never hand-format; `uv run ruff format .` is the authority.

## Types

- pydantic v2 models are frozen (`ConfigDict(frozen=True)`) — every model in `domain/` is.
  Change them with `model_copy(update={...})`.
- Every external service is a `Protocol` in its package's `base.py`, with one real
  implementation and one fake.
- mypy runs strict over `src`. A `type: ignore` needs a comment saying why the *seam* is wrong,
  not that the code is — see `embed/voyage.py`, where the SDK has no `__all__`.

## Names

- Meaningful names. No single-letter identifiers outside `i`/`j` (indexes) and `x`/`y`
  (coordinates).
- A private helper is `_prefixed`. A module-level constant is `SCREAMING_SNAKE_CASE` and gets a
  docstring saying what it is and why that value.

## Prompts

- Prompt text lives only in a `prompts.py`. Nowhere else — grep for it.
- Prompt *layout* lives in its own module beside it (`compose/brief.py`), because layout is the
  half worth unit-testing and prompt wording is tuned far more often than the code that sends it.
- Values a prompt needs are formatted in from a constant (`SUMMARY_MAX_WORDS`), at import, so the
  cap in the text and the budget in the code cannot disagree.
