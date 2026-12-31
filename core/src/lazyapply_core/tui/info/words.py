"""What the Info page says, and the CV it shows.

No widget here, so each sentence is tested without a terminal. The text comes in pieces, a name
and what is said about it, and the screen puts them side by side: written as one block with its
line breaks, it would fit one width and break in every other.

What could go wrong without anyone noticing is read, not typed: the limits in force, the folder
the data is in, the numbers of the tabs, the steps for the key and the changes Review offers.

It names only keys that work on this page. "Press n" stood here once, for the Dashboard: pressed
here it did nothing, and looked like a bug.

The sample CV is a drawing. Making it with the renderer would need a finished CV, which a new
user does not have. So a test compares its sections with the template and its facts with a real
page made from ``data/example``. The person in it is fictional, and never the user: a page with
their own name on it would look like a CV that is ready to send.
"""

from __future__ import annotations

from collections.abc import Iterable

from rich.markup import escape

from lazyapply_core.config import Thresholds
from lazyapply_core.domain import Move
from lazyapply_core.home import home_dir, shown
from lazyapply_core.tui.key_panel import guide_link, key_steps
from lazyapply_core.tui.review.detail import MOVE_COLOURS, MOVE_KEYS, move_label
from lazyapply_core.tui.settings_menu import shown_value
from lazyapply_core.tui.tabs.names import Tab
from lazyapply_core.tui.theme import PALETTE

HOW: tuple[tuple[str, str], ...] = (
    ("Write your career once", "Your jobs, your degrees, and short stories about your work."),
    ("Paste a job posting", "As many as you like. They are checked one after another."),
    ("It checks if you fit", "It compares the posting with your stories, and shows you why."),
    ("You fit", "It writes a one-page CV for that posting."),
    ("You don't fit", "It shows what is missing. No CV is written."),
    ("Review and save", "Change a line if you want, then save the PDF. Or let it save at once."),
)
"""The way from a career to a CV. No numbers: on this page a number is a tab, and its key."""

ARROW = "→"
"""Between a part of that way and what happens there."""

SAMPLE_IS = "An example. Dana Levi is not a real person."

SAMPLE_FROM = (
    "Name, links, jobs and dates come from Facts. The summary and the lines under each job are "
    "written for the posting, from your Evidence. A section with nothing in it is left out."
)

_SAMPLE_WIDTH = 66
"""The columns between the box's margins. With the box and the page's own frame, it is the most
that shows whole in a terminal of 80 columns, and the contact line needs every one."""

_CENTRED = (
    "Dana Levi",
    "dana.levi@example.com | 054-555-0137 | LinkedIn | GitHub | Website",
)

_BODY = (
    "",
    "Summary",
    "Full-Stack & AI Engineer with 8+ years of experience…",
    "",
    "Experience",
    "Northwind Trading | 2022 - present | Senior Full-Stack Engineer",
    " • Rebuilt the trading dashboard in React and TypeScript…",
    "Orchid Labs | 2018 - 2022 | Software Engineer",
    " • Onboarded four junior engineers over two years…",
    "",
    "Education",
    " • Technion | 2018 | B.Sc. Computer Science",
    "",
    "Projects",
    "Lazy Apply | Code | App | 2026 | grounded RAG fit engine (LLM app)",
    " • Built a retrieval pipeline that decides if a candidate fits…",
    "",
    "Hobbies",
    "Bouldering, long-distance cycling, and restoring film cameras.",
)


def _boxed() -> tuple[str, ...]:
    edge = "─" * (_SAMPLE_WIDTH + 2)
    lines = [line.center(_SAMPLE_WIDTH) for line in _CENTRED]
    lines += [line.ljust(_SAMPLE_WIDTH) for line in _BODY]

    return (f"┌{edge}┐", *(f"│ {line} │" for line in lines), f"└{edge}┘")


SAMPLE: tuple[str, ...] = _boxed()
"""The boxed CV, line by line, all of one width."""


def steps() -> tuple[tuple[str, str], ...]:
    """Each tab that is part of the work, and what to do there."""
    said = {
        Tab.SETTINGS: (
            "Where CVs are saved and how strict the check is. The defaults are fine to start.\n"
            "[b]You must have a Voyage key[/]: without it no posting can be checked.\n"
            f"{guide_link('guide')}"
        ),
        Tab.FACTS: "Name, contact, jobs, degrees. Copied to the CV as written.",
        Tab.EVIDENCE: (
            "Short stories about work you did. One is enough to start; more give better matches."
        ),
        Tab.DASHBOARD: (
            "Paste a posting there. It is checked in the background.\n"
            "Closed until you finish Settings (the key), Facts (one job or degree) and Evidence "
            "(one story), because postings are checked against them."
        ),
        Tab.REVIEW: "Read the CV, change a line if you want, and export the PDF.",
    }

    return tuple((_key(f"{tab.number} {tab.label}"), text) for tab, text in said.items())


def voyage() -> tuple[tuple[str, str], ...]:
    """The one thing a new user has to get from somebody else. What it costs and what Voyage may
    do with the text were read on its own pages; ``docs/voyage-key.md`` has the links and the
    date, and must say the same."""
    return (
        (
            "What it is",
            "Voyage is a service that searches by meaning, not by words. A posting asks for "
            '"mentoring", and it finds your story about helping new engineers.',
        ),
        (
            "Why you need it",
            "Voyage finds the stories that match each requirement. Claude then judges them. "
            "There is no way to run without it.",
        ),
        (
            "How to get it",
            f"{_numbered(key_steps())}\n"
            "That file holds your keys. Its name starts with a dot, so Finder hides it: "
            "cmd+shift+. shows it. You do this once.",
        ),
        ("What it costs", "The first 200 million tokens are free for every account."),
        (
            "What it is sent",
            "Your stories, and what each posting asks for. Voyage may train on them unless you "
            "opt out; the guide says how.",
        ),
    )


def deciding(thresholds: Thresholds) -> str:
    """How a verdict is reached, with the limits in force."""
    must_haves = shown_value("thresholds.generate_at", thresholds.generate_at)

    return (
        "Claude lists what the posting asks for and compares it with your stories. Then fixed "
        f"rules, not Claude, count the matches: you need [b]{must_haves}[/] of the must-haves and "
        f"a score of [b]{thresholds.min_score}[/]. You can change both in Settings."
    )


CHANGING = (
    "Review shows the CV line by line. Choose a line, and the panel beside it lists what you can "
    "do with it, and the key for each:"
)

CHANGED = (
    "You pick a change; you do not type the new text. Each new version is checked against your "
    "stories like the first one, and can be undone. Names, jobs and dates are changed in Facts."
)


def changes() -> tuple[tuple[str, str], ...]:
    """What Review can do to a line, in the order and the colours of its own panel."""
    said = {
        Move.SHORTER: "Say the same in fewer words.",
        Move.EMPHASIZE: "Bring forward a skill the posting asks for and your stories show.",
        Move.DIFFERENT_EXAMPLE: "Use another of your stories for the same requirement.",
        Move.REGENERATE: "Write the line again.",
        Move.DROP: "Take the line, or a whole project, off the CV.",
        Move.PROMOTE: "Give a project that is only a link its own lines.",
        Move.OMIT: "Leave a phrase out of the summary.",
    }

    return tuple(
        (f"[{MOVE_COLOURS[move]}]{move_label(move).capitalize()}[/]", said[move])
        for move in MOVE_KEYS
    )


def questions() -> tuple[tuple[str, str], ...]:
    return (
        (
            "Can it invent something?",
            "Jobs, dates and degrees come only from Facts. The lines are checked against your "
            "stories.",
        ),
        (
            "It says I don't fit, but I do.",
            "Look at the gaps. If you have done it, add a story on Evidence, then "
            "retry the posting on the Dashboard.",
        ),
        (
            "How do I write a good story?",
            "Say what you did, with what, and what changed. Evidence can then polish the wording "
            "with Claude.",
        ),
        (
            "Deep or quick?",
            "Deep waits for your review. Quick writes the PDF at once.",
        ),
        (
            "Where is my data?",
            f"In {escape(shown(home_dir()))} on this computer. Text a step needs goes to Claude, "
            "and to Voyage for search.",
        ),
        (
            "What does it cost?",
            "It uses your Claude subscription, unless you set it to use the paid API. "
            "Voyage is free to start with, as said above.",
        ),
    )


def _numbered(lines: Iterable[str]) -> str:
    return "\n".join(f"{number}. {escape(line)}" for number, line in enumerate(lines, start=1))


def _key(text: str) -> str:
    return f"[b {PALETTE['accent']}]{text}[/]"
