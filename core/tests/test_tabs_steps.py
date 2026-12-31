"""The rules for finished steps, without a terminal: what each tab says, where the app
opens and what holds the queue."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

from lazyapply_core.checks import Check
from lazyapply_core.config import load_settings
from lazyapply_core.domain import Job, JobState, Mode
from lazyapply_core.tui.session import Session
from lazyapply_core.tui.tabs import needs as needs_module
from lazyapply_core.tui.tabs.names import STEPS, Tab
from lazyapply_core.tui.tabs.needs import Needs, needs_of, rechecked
from lazyapply_core.tui.tabs.steps import (
    Step,
    dashboard_text,
    hold_reason,
    opening_tab,
    ready,
    steps,
)
from service_fixtures import EXAMPLE
from tui_fixtures import RecordingOpener, make_session

NO_KEY = Needs(voyage_key=False)
OFFLINE = "voyage: offline"


@pytest.fixture
def session(tmp_path: Path) -> Session:
    """The example over the fakes: every step finished."""
    return make_session(tmp_path, opener=RecordingOpener())


def without_facts(session: Session) -> Session:
    return replace(
        session, profile=session.profile.model_copy(update={"positions": (), "education": ()})
    )


def without_stories(session: Session, *, saved: int = 0, waiting: str = "") -> Session:
    return replace(session, evidence={}, saved_stories=saved, waiting=waiting)


def step(session: Session, tab: Tab) -> Step:
    return next(each for each in steps(session) if each.tab is tab)


def jobs_in(*states: JobState) -> list[Job]:
    return [
        Job(
            job_id=f"job-{index}",
            profile_id="dana-levi",
            mode=Mode.DEEP,
            state=state,
            created_at="2026-12-28T10:00:00",
        )
        for index, state in enumerate(states)
    ]


def test_the_numbers_are_the_keys_of_the_spec() -> None:
    """Catches a tab added or moved so that the number shown is not the key that opens it."""
    assert [(tab.number, tab.label) for tab in Tab] == [
        (0, "Info"),
        (1, "Settings"),
        (2, "Facts"),
        (3, "Evidence"),
        (4, "Dashboard"),
        (5, "Review"),
    ]


def test_a_finished_profile_has_every_step_done(session: Session) -> None:
    """Catches a rule that leaves a cross, or a "what to do", on a step that is finished."""
    found = steps(session)

    assert tuple(each.tab for each in found) == STEPS
    assert [each.text for each in found] == [
        "all set",
        "2 jobs, 1 degree",
        f"{len(session.evidence)} stories",
    ]
    assert all(each.done and each.todo == "" for each in found)
    assert ready(session)


def test_a_degree_alone_finishes_facts(session: Session) -> None:
    """Catches facts that ask for a job: a student with only projects would be locked out."""
    student = replace(session, profile=session.profile.model_copy(update={"positions": ()}))

    assert step(student, Tab.FACTS) == Step(Tab.FACTS, True, "1 degree", "")


def test_a_job_alone_does_not_count_the_degrees(session: Session) -> None:
    """Catches "1 jobs, 0 degrees": a zero reads like something missing."""
    profile = session.profile
    one = profile.model_copy(update={"positions": profile.positions[:1], "education": ()})

    assert step(replace(session, profile=one), Tab.FACTS).text == "1 job"


def test_a_profile_with_neither_is_not_finished(session: Session) -> None:
    """Catches "the file loads" taken as finished: ``init`` writes a file that loads."""
    facts = step(without_facts(session), Tab.FACTS)

    assert facts == Step(Tab.FACTS, False, "add a job or degree", "add a job or degree")


@pytest.mark.parametrize(
    ("needs", "text", "todo"),
    [
        (NO_KEY, "no Voyage key", "add your Voyage key"),
        (Needs(claude=False), "no claude", "install Claude Code"),
        (Needs(uses_api=True, anthropic_key=False), "no Anthropic key", "add your Anthropic key"),
        (Needs(voyage_key=False, claude=False), "no Voyage key", "add your Voyage key"),
    ],
)
def test_settings_names_the_first_thing_missing(
    session: Session, needs: Needs, text: str, todo: str
) -> None:
    """Catches a tick while a client would refuse, or the wrong thing named as missing."""
    found = step(replace(session, needs=needs), Tab.SETTINGS)

    assert found == Step(Tab.SETTINGS, False, text, todo)


@pytest.mark.parametrize("needs", [Needs(uses_api=True, claude=False), Needs(anthropic_key=False)])
def test_settings_asks_only_for_the_backend_in_use(session: Session, needs: Needs) -> None:
    """Catches ``claude`` asked of a user on the paid API, or an Anthropic key asked of a
    user on the subscription."""
    assert step(replace(session, needs=needs), Tab.SETTINGS).done


def test_no_story_is_a_cross(session: Session) -> None:
    """Catches an empty evidence folder shown as a story that failed to load."""
    found = step(without_stories(session), Tab.EVIDENCE)

    assert found == Step(Tab.EVIDENCE, False, "no story yet", "write one story")


def test_a_story_saved_without_a_key_counts(session: Session) -> None:
    """Catches one missing key shown as two crosses: the user did write the story."""
    waiting = replace(without_stories(session, saved=2), needs=NO_KEY)

    assert step(waiting, Tab.EVIDENCE) == Step(Tab.EVIDENCE, True, "2 stories", "")
    assert not step(waiting, Tab.SETTINGS).done


def test_a_story_that_could_not_be_loaded_says_why(session: Session) -> None:
    """Catches "write one story" said to a user who wrote one and is only offline."""
    found = step(without_stories(session, saved=2, waiting=OFFLINE), Tab.EVIDENCE)

    assert found == Step(Tab.EVIDENCE, False, "saved, not in use yet", OFFLINE)


def test_stories_not_loaded_are_never_a_tick_when_there_is_a_key(session: Session) -> None:
    """Catches the "no key" row read as "no reason": the queue would then run with no
    evidence and call every requirement a gap."""
    unloaded = without_stories(session, saved=2)

    assert not step(unloaded, Tab.EVIDENCE).done
    assert hold_reason(unloaded) is not None


def test_stories_in_use_keep_their_tick_whatever_waits(session: Session) -> None:
    """Catches a failed reload taking the tick from stories that still work, or the count
    on disk shown instead of the count in use."""
    found = step(replace(session, saved_stories=99, waiting=OFFLINE), Tab.EVIDENCE)

    assert (found.done, found.text) == (True, f"{len(session.evidence)} stories")


def test_one_story_is_not_plural(session: Session) -> None:
    """Catches "1 stories"."""
    first = dict(list(session.evidence.items())[:1])

    assert step(replace(session, evidence=first), Tab.EVIDENCE).text == "1 story"


# -- what the clients lack -----------------------------------------------------------


def test_needs_read_the_settings(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Catches a blank key counted as a key, or ``claude`` never looked for."""
    monkeypatch.setattr("shutil.which", lambda name: None)
    settings = load_settings(EXAMPLE, tmp_path).model_copy(
        update={"voyage_api_key": " ", "anthropic_api_key": "", "model_backend": "api"}
    )

    assert needs_of(settings, fake=False) == Needs(
        voyage_key=False, anthropic_key=False, claude=False, uses_api=True
    )


def test_nothing_is_lacking_with_the_fakes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Catches ``--fake`` asking for a key that nothing would use."""
    monkeypatch.setattr("shutil.which", lambda name: None)
    settings = load_settings(EXAMPLE, tmp_path).model_copy(update={"voyage_api_key": ""})

    assert needs_of(settings, fake=True) == Needs()


def test_a_recheck_looks_for_claude_and_never_for_a_key(monkeypatch: pytest.MonkeyPatch) -> None:
    """Catches a key marked found while the running clients were built without it."""
    monkeypatch.setattr(needs_module, "claude_check", lambda: Check(True, "found"))
    lacking = Needs(voyage_key=False, anthropic_key=False, claude=False)

    assert rechecked(lacking) == Needs(voyage_key=False, anthropic_key=False, claude=True)


# -- where the app opens ---------------------------------------------------------------


def test_a_new_user_opens_on_info(session: Session) -> None:
    """Catches a new user sent to a form before anything says what the tool is, with the
    key there or not."""
    new = without_facts(without_stories(session))

    assert opening_tab(new) is Tab.INFO
    assert opening_tab(replace(new, needs=NO_KEY)) is Tab.INFO


def test_a_started_profile_opens_on_the_step_that_is_missing(session: Session) -> None:
    """Catches a user who has begun shown Info again, or a later step before an earlier."""
    assert opening_tab(without_stories(session)) is Tab.EVIDENCE
    assert opening_tab(without_facts(session)) is Tab.FACTS
    assert opening_tab(replace(session, needs=NO_KEY)) is Tab.SETTINGS
    assert opening_tab(replace(without_stories(session), needs=NO_KEY)) is Tab.SETTINGS


def test_a_finished_profile_opens_on_the_dashboard(session: Session) -> None:
    """Catches a daily user sent anywhere but to the postings."""
    assert opening_tab(session) is Tab.DASHBOARD


# -- what holds the queue --------------------------------------------------------------


def test_nothing_holds_a_finished_profile_and_facts_never_do(session: Session) -> None:
    """Catches postings already queued held by missing facts, which stop only new ones."""
    assert hold_reason(session) is None
    assert hold_reason(without_facts(session)) is None


def test_the_hold_names_the_step_and_its_key(session: Session) -> None:
    """Catches a posting run with a client that refuses, and so marked failed; and a
    sentence naming a key that is gone."""
    no_story = without_stories(session)

    assert hold_reason(no_story) == "write one story first: press 3"
    assert (
        hold_reason(replace(without_stories(session, saved=2), needs=NO_KEY))
        == "add your Voyage key first: press 1"
    )
    assert hold_reason(replace(no_story, needs=NO_KEY)) == "add your Voyage key first: press 1"
    assert (
        hold_reason(without_stories(session, saved=2, waiting=OFFLINE))
        == "your stories are saved, not in use yet: press 3"
    )


# -- the dashboard's line --------------------------------------------------------------


def test_the_dashboard_line_names_the_first_unfinished_step(session: Session) -> None:
    """Catches a count shown on a tab that is still closed, or a later step named first."""
    jobs = jobs_in(JobState.READY)
    neither = without_facts(without_stories(session))

    assert dashboard_text(neither, jobs, paused=True) == "finish step 2"
    assert dashboard_text(without_stories(session), jobs, paused=False) == "finish step 3"


def test_the_dashboard_line_counts_what_runs_and_what_waits_for_a_review(
    session: Session,
) -> None:
    """Catches a zero printed, a queued posting called ready, or a pause hidden by counts."""
    busy = jobs_in(JobState.RUNNING, JobState.READY, JobState.READY, JobState.QUEUED)

    assert dashboard_text(session, busy, paused=False) == "1 running, 2 ready"
    assert dashboard_text(session, busy[1:], paused=False) == "2 ready"
    assert dashboard_text(session, busy[:1], paused=False) == "1 running"
    assert dashboard_text(session, busy, paused=True) == "paused"
    assert dashboard_text(session, [], paused=False) == "no postings yet"
    exported = jobs_in(JobState.EXPORTED)
    assert dashboard_text(session, exported, paused=False) == "nothing waiting"
