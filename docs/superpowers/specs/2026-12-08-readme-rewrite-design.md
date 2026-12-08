# README rewrite — design

## Intent

The README has grown to 849 lines. Every slice added its reasoning and measured numbers to it,
so the first screen no longer tells a visitor what the project is, how to run it, or what it
produces. It is a portfolio piece. A reader should understand it in two minutes and be able to
run it in five.

## Goals

- A short, human README of ~120–150 lines: pitch, flow, stack, run, example, verdict, CV.
- Keep all three diagrams (`setup`, `check`, `compose`), in their light and dark `<picture>`
  pairs.
- Use clean tables wherever the content is a table.
- Keep the deep content: it moves to `docs/how-it-works.md`, linked from the README.

## Non-goals and anti-goals

- No code, config or diagram changes.
- No new claims. Every number and output in the new README already exists in the old one.
- Anti-goal: a short README that is wrong. Commands and paths must match the CLI as it is today.

## Approaches

- **A. Move the deep content to `docs/how-it-works.md` (chosen).** Nothing is lost, and the
  README stays short.
- B. Delete it. Cleaner, but the measured numbers and the design arguments would only survive
  in the phase designs, and some not even there.

## README outline

1. **Lazy Apply**: a one-line pitch and three "why it's different" bullets (facts are never
   generated, every claim is cited, code owns the verdict).
2. **How it works**: the three diagrams, one or two sentences each.
3. **Stack**: a table with the tool and its job.
4. **Run it**: prerequisites (uv, Docker, Pango on macOS in one line), `.env`, Qdrant,
   `uv sync`, then ingest / fit / cv against `data/example`, plus `--fake --in-memory` for a
   keyless run.
5. **Example**: the real `fit` output for strong-match (GENERATE) and bad-match (SKIP).
6. **The verdict**: a STRONG/PARTIAL/NONE points table and a SKIP/BORDERLINE/GENERATE table.
7. **The CV**: one combined table of what is checked, and the cold vs. warm cost table.
8. **Layout**, a link to the deep dive, and **License**.

## `docs/how-it-works.md`

This file is the old README minus what the new one now covers: evidence format, profile, what
lands in Qdrant, reading a posting, retrieval scores, the verdict rationale, eval, cost, the
pricing decisions, extraction pinning, the CV measurements, and "not built, on purpose". The
text moves as it is, with headings promoted and the image paths fixed for the new location.
The Arial / macOS test caveat and the WeasyPrint relaunch detail move here too.

## Left to the builder

- Exact wording and section order inside `how-it-works.md`.
- Verify that each command in "Run it" runs (`--fake --in-memory` at minimum) before handing it
  over.
