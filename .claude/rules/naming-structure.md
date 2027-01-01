# Naming & structure

## Package boundaries

- `domain/` imports nothing from a sibling package and touches no network. Types only.
- `embed/`, `store/`, `retrieve/`, `evaluate/`, `compose/` each own one stage. A stage holds its
  own `base.py` protocol, its real client, its fake, its `prompts.py` and its `schema.py`.
- `config.py` holds every knob: thresholds, model ids, paths, limits.
- Only `home.py` knows where the home folder is. Nothing the user owns hangs off `REPO_ROOT`, which
  installed is inside uv's tool folder.
- `service/` imports nothing from `cli/`, prints nothing, and never imports WeasyPrint at module
  scope. It takes text and loaded objects and returns domain types, so the CLI and the TUI are
  both thin callers. A command is option declarations, one service call and printing.
- `jobs/` follows the same rule: no import from `cli/` or `tui/`, and it prints nothing. `tui/` is
  a caller like `cli/`. Changing a queued or running job goes through `QueueRunner`'s
  lock, because the worker saves the same `job.json`.
- Anything that renders loads WeasyPrint before it starts work or takes the terminal: on Apple
  Silicon the first import relaunches the process.
- `telemetry/` is write-only from the rest of the system. Nothing reads it to make a decision,
  which is what lets it be deleted without changing any behaviour.

## Splitting a module

- Split by **what the code reads**, not by severity and not by layer. `compose/verify/` has
  `content.py` (reads ids), `prose.py` (reads text), `facts.py` (reads the plan and the profile)
  and `layout.py` (reads the rendered page).
- A graph or pipeline module holds wiring only. Nodes stay thin and delegate to functions that
  are already unit-tested without the graph, so the suite never needs a graph to test the work.

## Where a value lives

- A user might tune it → `config.py`.
- Only one module cares → a module constant beside it, with a docstring.
- It is a published price → `telemetry/pricing.py`, with the date it was checked. A model with no
  price is reported as such, never as free.
- It is a Claude version → `models.py`. Settings hold the word, and the code sends `resolve(word)`.
- It identifies a cached artefact → `compose/keys.py`. Prompt text is hashed into the keys by
  `compose/fingerprints.py`, so a new prompt constant goes in one of its groups (a test fails
  until it does). Bump by hand only what cannot be hashed: `BRIEF_VERSION` /
  `REVISE_BRIEF_VERSION` when a brief's layout changes, `TEMPLATE_VERSION` when the template or
  the trim does.
- Never inside a prompt string.

## Schemas vs domain types

- `schema.py` in a stage is the shape asked of a model. It carries only what the model decides —
  no ranks, no budgets, no employer, nothing code already knows.
- `domain/` is the shape the system reasons about. The bridge between them is explicit and
  tested (`compose/content.py`), because that bridge is where a model's output stops being
  untrusted.
