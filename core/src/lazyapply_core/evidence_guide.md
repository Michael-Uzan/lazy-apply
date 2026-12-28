# Writing evidence

Lazy Apply checks you against a job posting using only what you write here. It
cites your words, and it never adds to them. What is missing from your evidence
is missing from your CV.

Evidence goes in `profiles/<your profile>/evidence/`, in as many `.md` files as
you like. Use one file per job and one per project. The sample in
`profiles/dana-levi/` shows a finished set.

## A job

```markdown
---
company: Northwind Trading
role: Senior Full-Stack Engineer
start: 2022-03
end: present
---

## Real-time trading dashboard
tags: [react, typescript, websockets, performance]

Rebuilt the trading dashboard as a React and TypeScript application fed by a
WebSocket gateway. Time-to-interactive went from 4.2s to 900ms.

## Order pipeline
tags: [nodejs, queues, postgresql]

Replaced a nightly batch job with an event-driven pipeline on a message queue.
```

- The part between the `---` lines says where the work happened. Dates are
  `YYYY-MM`, and `end` may be `present`.
- Each `##` heading starts one story. Keep a story to one piece of work, told in
  a few sentences that make sense without the others.
- `tags` is one line of skills in square brackets. Use the words a posting would
  use.

## A project

```markdown
---
kind: project
name: Lazy Apply
year: 2026
tagline: grounded RAG fit engine
links:
  Code: https://github.com/example/lazy-apply
---

## Offline-testable design
tags: [python, pytest, testing]

Put an interface in front of every external service, each with an offline fake,
so the whole test suite runs with no key and no database.
```

`kind: project` and `name` are required. `year`, `tagline` and `links` are
optional.

## Stories written in the TUI

On the evidence tab (`v`), `a` writes a story from a template: you answer a few
questions and the story is the paragraph they make. The file keeps your answers
in a comment under the story:

```
<!-- your words
template: high-impact-work
...
polished: 3f2a9c1b7d5e8046
-->
```

`p` polishes a story: a model turns your notes into clear sentences, and code
refuses a draft that says something you did not. The accepted text becomes the
story, your notes stay in the comment, and `u` goes back to them. The `polished:`
line is there only after you accept one. Leave it and `written:` as they are.

Search never reads that comment, so your notes are never cited. Edit the file by
hand whenever you like: it is kept as you left it. A story whose paragraph you
changed by hand opens as one box, not as the template's fields. If you then polish
it, your edited text takes the place of the old answers.

## Add your jobs to profile.json

Job titles and dates on the CV come from `profile.json`, never from a model. Every
`company` in your evidence needs a position there with the same company name:

```json
"positions": [
  {
    "company": "Northwind Trading",
    "title": "Senior Full-Stack Engineer",
    "start": "2022-03",
    "end": "present"
  }
]
```

`education`, `links`, `phone` and `stack` go there too. Copy their shape from
`profiles/dana-levi/profile.json`.

## What makes evidence work

- Write real numbers, and only real ones. A number reaches your CV only if it is
  in your evidence.
- Say what you did, with what, and what changed because of it.
- Include the ordinary work as well. A posting may ask for exactly that.

## Check it

```
lazyapply evidence list
lazyapply profile show
lazyapply search "react"
```

The first two need no key. Edits count from the next command you run. A save in
the TUI counts from the next posting. After editing a file by hand, press
`ctrl+r` on the profile screen to reload it.
