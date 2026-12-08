# Years of experience in the CV summary — design

## Intent

A candidate with real depth in a field should open the summary with it:
"Full-Stack & AI Engineer with 7+ years of experience building …".

## What was tried and dropped

Code first computed the years from employment dates, counting each job a met must-have cited.
On a real career it counted a job from an unrelated field, because it partly matched one soft
must-have, and left out relevant jobs that no must-have happened to cite. Which work belongs to
which field is something the candidate knows and the dates do not say.

## The rule

- `profile.json` gets an optional list, trusted as written like the other hard facts:

  ```json
  "looking_for": [
    { "title": "Full-Stack & AI Engineer", "years": 7 },
    { "title": "QA Engineer", "years": 3 }
  ]
  ```

- For each posting a small model call picks the one entry that fits, or none. Titles that mean
  the same work ("backend developer", "software engineer") are its job; there is no synonym
  list. When two fit, it picks the closest.
- If the picked entry has 3 or more years, the summary opens
  `<title> with <years>+ years of experience`. Title and number are copied from the entry.
- Otherwise, and when the list is missing or nothing fits, the summary is written as today.

| Case | Result |
|---|---|
| The posting asks for more years than declared | The CV is still written, with the declared number |
| The fitting entry is under 3 years | No opening. A longer, unrelated entry is not used instead |
| No entry has 3 or more years | No call is made |

## Approaches

- **A. A call of its own (chosen).** One job, testable, cached, and `lazyapply plan` shows the
  pick before a CV is written. Costs one small call per new posting.
- B. Inside the summary call. Free, but one prompt does two jobs and the pick is not visible
  beforehand.
- C. Inside the fit check. No extra call, but editing the list would re-judge postings.

## How

- The call uses the composition model. It is shown the posting's title, its requirements and the
  entry titles with their positions in the list, not the years. It returns a position or none; a
  position outside the list is none.
- All entries are offered, including short ones, so a QA posting is not pushed onto another
  field. Code applies the 3-year rule to the answer.
- It has a protocol, a real client, an offline fake, its prompt in `prompts.py`, telemetry, and
  a cache under `.cache/` keyed by posting, entry titles, model and prompt version.
- It runs only for a GENERATE verdict, before the spend estimate. A provider failure fails the
  run like any other composing call.
- The opening goes on `SelectionPlan` and into `plan_key`.
- The model that writes the summary is shown the opening and writes only what follows, starting
  lowercase, within the summary's word cap less the opening's words. Code joins the two; a
  capitalised continuation becomes its own sentence. (Built, not yet committed.)
- The summary may not state a duration that no written bullet states.
- The list is not shown to the fit check.
- The date computation committed on this branch is removed.
- The example profile gets a list, so the sample run shows the opening.

## Non-goals

- The list affecting the verdict: skipping fields, or comparing a posting's "5+ years" with the
  declared number. A possible later step, as a warning and never a block.
- Computing or checking the declared years. They do not grow by themselves.
- Years per skill, and durations in bullets.
- Projects in `profile.json`. They stay evidence files, which are searched and cited.

## Left to the builder

Module placement, names, and the wording of the picking prompt.
