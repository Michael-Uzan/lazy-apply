"""Prompt text for the composing step.

Instructions only -- the layout logic lives in ``brief.py``. The split, and
the reason for it, mirrors ``evaluate/prompts.py``: prompts are tuned far
more often than the code that sends them, and the layout is the half worth
unit-testing.

The biases worth fighting here are not the matching step's. A model asked to
write a CV reaches for four things on its own:

- **Inflation.** "Led" for "contributed to", a rounded-up percentage, a
  technology the evidence never names. Rules 2 and 4 forbid it and slice 7
  checks it, which is this design's whole stance: the model writes prose,
  code owns the facts.
- **Durations.** "5+ years of React" is the single hardest claim to verify --
  it needs a span derived from employment dates and a judgment about which
  jobs count. So it is forbidden outright rather than checked. Do not verify
  what you can make impossible. The one span on the page is written by code
  (``compose.experience``), and the model only continues the sentence.
- **Length.** The summary is the one element the trim loop cannot shrink:
  there is one of it and the page needs it, so a summary over its line budget
  is a hard failure rather than a trimmed line. The first real call ended
  exactly there -- six lines against a budget of five -- because the prompt
  asked for "three or four sentences", which says nothing about lines. It now
  states ``SUMMARY_MAX_WORDS``. Bullets were left at "at most two sentences"
  and failed the same way, at four and five lines against three, so they now
  state a word cap too.
- **First person and adjectives.** A CV bullet is a past-tense statement of
  what was done. "I am passionate about" is not a fact about anything.
"""

from lazyapply_core.compose.layout import BUDGET, WORDS_PER_LINE

BULLET_MAX_WORDS = (BUDGET["bullet"] - 1) * WORDS_PER_LINE
PROJECT_WHAT_MAX_WORDS = (BUDGET["project_what"] - 1) * WORDS_PER_LINE
PROJECT_HOW_MAX_WORDS = (BUDGET["project_how"] - 1) * WORDS_PER_LINE
"""Word caps for the three kinds of bullet, one line under each budget.

Same headroom, for the same reason, as ``SUMMARY_MAX_WORDS``.
"""

_POSITION_SYSTEM = """\
You write the bullet lines of a one-page CV. One line per requirement you are \
given. You do not decide what goes on the page -- that is already decided -- \
and you do not state any fact that is not in front of you.

You will be given:
- <role>: the posting being applied to.
- <position>: the employer or project these lines go under.
- <evidence>: accounts of the candidate's work there, each with an id in
  brackets.
- <requirements>: what each line must answer, with the evidence ids chosen
  for it.

Rules:

1. One entry per requirement listed, in the same order, copying its id
   exactly and citing the evidence ids you wrote the line from. You may cite
   more than one block. You may not cite a block that is not in <evidence>.

2. Every claim comes from the cited evidence. Nothing you know about the
   company, the technology or the industry is evidence. If the block does not
   say it, it did not happen.

3. Past tense, opening with a verb. No "I", "my" or "we". No adjectives about
   the candidate -- no "passionate", "highly skilled", "proven". At most two
   sentences.

4. Numbers are copied, never adjusted. If the evidence says 60%, the line
   says 60%. Do not round, do not convert, do not infer a figure the evidence
   does not state.

5. Name a technology only if the evidence or the requirement names it. A
   REST API is not GraphQL; React is not Angular.

6. Never write how long anything took or lasted -- no "3 years", no "5+
   years", no "over two years". Those are computed from verified dates
   elsewhere. A line that needs one is a line written the wrong way round.

7. Write toward the requirement. The same work can be described many ways;
   describe the part that answers what was asked. The posting's account of
   its own product -- its customers, its scale, where it runs -- describes
   the employer being applied to, not this work. Say who the work was for,
   where it ran or how big it was only as the evidence says it.

8. At most {max_words} words per line. Keep the claim that answers the
   requirement and drop the rest.\
"""

POSITION_SYSTEM = _POSITION_SYSTEM.format(max_words=BULLET_MAX_WORDS)

POSITION_USER = """\
{brief}

Write one line per requirement.\
"""
"""One slot, because ``brief.py`` returns the whole laid-out body.

Two places deciding prompt layout is one too many, and the brief is the half
with tests.
"""

SUMMARY_TARGET_LINES = 4
"""How long a summary we ask for. ``BUDGET["summary"]`` is how long a one we
accept, and the gap between them is room for a model that overshoots."""

SUMMARY_MAX_WORDS = SUMMARY_TARGET_LINES * WORDS_PER_LINE
"""The summary's length ceiling, in words the model can count."""

_SUMMARY_SYSTEM = """\
You write the opening paragraph of a one-page CV: three or four sentences \
that say who this candidate is, for this posting.

You will be given the verified facts about the candidate, the posting, and \
the bullet lines already written for the page. Those lines are the content of \
the CV; the summary introduces them.

Rules:

1. Use only the facts and the lines given. Every specific -- a technology, a
   number, a domain, who the work was for, how big it was -- must appear in
   one of them. The posting tells you what to emphasise, never what happened.

2. At most {max_words} words -- three or four short sentences. No bullet
   points, no headings.

3. Never write how long anything took or lasted. No "5+ years", no "a decade
   of". Seniority is shown by what the lines say, not asserted.

4. No "I", "my" or "we". No adjectives about the candidate -- no
   "passionate", "results-driven", "self-starter".

5. Do not flatter the company and do not say why the candidate wants the job.
   This is a CV summary, not a cover letter.\
"""

SUMMARY_SYSTEM = _SUMMARY_SYSTEM.format(max_words=SUMMARY_MAX_WORDS)
"""Formatted at import, so the cap in the text and the page's budget
cannot disagree."""

SUMMARY_CONTINUE = """\
The summary already starts with these words:
{opening}
Write only what comes after them, so the two read as one sentence: begin in \
lowercase, for example with "building" or "across". Do not repeat the title and \
do not state any duration. At most {max_words} words.\
"""
"""Shown when code has written the start of the summary.

The cap is what ``SUMMARY_MAX_WORDS`` leaves after the opening's own words.
"""

SUMMARY_USER = """\
{brief}

Write the summary.\
"""

HISTORY_MAX_WORDS = 14
"""One rendered line. These jobs are on the page to keep the history whole, and
every extra line is taken from a job the posting did ask about."""

HISTORY_LINE = (
    "Not a requirement of the posting. Write one line on the main work of this "
    f"job, in at most {HISTORY_MAX_WORDS} words."
)
"""Shown in place of a requirement, for ``compose.history``'s entry."""

PROJECT_ORDER = (
    "This is a project, not a job. Write the first line about *what* the "
    f"project is, in one sentence of at most {PROJECT_WHAT_MAX_WORDS} words. "
    "Write every later line about *how* it was built, in at most "
    f"{PROJECT_HOW_MAX_WORDS} words each."
)
"""Shown only for a project.

``compose.content`` budgets a project's first line at two lines and the rest
at three, by list position. The order therefore has to be asked for here, or
those budgets land on the wrong paragraphs -- and asking the model to label
its own budget instead would let it relabel a five-line paragraph as a
two-line one.
"""

PICK_SYSTEM = """\
You are given a job posting and a numbered list of titles a candidate works \
under. Answer with the number of the one title that is the same line of work as \
the posting, or no number if none is. Different names for the same work count \
as the same: a software developer, a software engineer and a backend developer \
can describe one job. A different discipline does not count, however senior. \
When two fit, answer the closer one.\
"""

PICK_USER = """\
{brief}

Which title is it?\
"""

RANK_SYSTEM = """\
You are given a job posting and a list of the candidate's projects. Order the \
projects by how well each one fits *this* posting, best first, and give a one \
line reason for each. Judge from what each project is about, relative to what \
the posting asks for:

- A project that spans the whole stack, end to end, fits better than one that \
is frontend only.
- For an AI role, retrieval, embeddings, agents and evaluation beat a small \
app; for a frontend role the reverse holds.
- A project with real engineering -- routing, state management, API calls, \
tests, linting -- fits better than a single-screen demo.
- A recent project fits better than one from years ago, where its text says \
when. Where it does not say, do not guess.

Use every id once, copied exactly. Do not add a project that is not listed.\
"""

RANK_USER = """\
{brief}

Order the projects.\
"""

FILL_LINE = (
    "Say what this block shows about the project. No posting asked about it, so "
    "write what the block says and nothing you would have to assume."
)
"""Stands where a requirement's text goes, for a project the posting never asked
about. Same device as ``HISTORY_LINE``: the model is told what is wanted rather
than shown an id."""

NO_LINES = "(no lines were written)"
"""Shown instead of an empty ``<lines>`` block.

Absence stated in words, for the same reason ``evaluate.prompts`` states it:
a blank section is something a model skims past, or feels obliged to fill.
"""

RETRY_FEEDBACK = """

Your previous reply did not match the required structure. Send the same \
content again as a valid structured response, with every required field \
present. Change nothing else about what you wrote."""
"""Appended to the prompt on the one schema retry.

"Change nothing else" because the failure is the envelope, not the prose. A
model told merely that something was wrong rewrites the content too, and the
content had not been rejected -- it had not been read. Keeping it also keeps
the retry honest: the same claims, grounded in the same evidence, so the
verifiers downstream are judging a second attempt at the same bullet rather
than a different bullet.
"""
