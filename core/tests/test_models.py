"""The words a user picks a model by, and the exact names they stand for."""

from __future__ import annotations

from pathlib import Path

import pytest

from lazyapply_core.config import BadSettings, Settings, load_settings
from lazyapply_core.models import LOW_EFFORT, VERSIONS, ModelJob, accepted, output_cap, resolve
from lazyapply_core.telemetry.pricing import price_for
from stage_fixtures import RaisingClient, ask_stage

REFUSAL = "use haiku, sonnet or opus, or a full name that starts with claude-"


@pytest.fixture(autouse=True)
def _clean_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    """The developer's own choice of models must not decide these."""
    for job in ModelJob:
        monkeypatch.delenv(job.value.upper(), raising=False)


@pytest.mark.parametrize("text", ["sonnet", " Sonnet ", "SONNET\n"])
def test_a_word_is_read_whatever_its_case_and_spaces(text: str) -> None:
    """Catches an exact comparison, which refuses a word typed by hand into a file."""
    assert accepted(text) == "sonnet"


@pytest.mark.parametrize("text", ["", "gpt-5", "claude", "claude-", "claude-opus-5 --tools x"])
def test_anything_else_is_refused_without_being_repeated(text: str) -> None:
    """Catches a check for the prefix alone, which passes a second argument on to ``claude``,
    and a message that quotes what may be a key pasted into the wrong line."""
    with pytest.raises(ValueError) as refused:
        accepted(text)

    assert str(refused.value) == REFUSAL


def test_thinking_gets_its_own_room() -> None:
    """Catches the cap of an answer left as it was for a version that always thinks: the
    thinking counts toward it, and the answer would be cut short or never begin."""
    assert output_cap("claude-opus-5-6", 2000) == 8000
    assert output_cap("claude-haiku-4-5", 2000) == 2000


def test_low_effort_names_have_prices() -> None:
    """Catches a version made ready to use and not priced, so ``--max-spend`` refuses it."""
    for version in LOW_EFFORT:
        assert price_for(version).output_per_million > 0


def test_an_exact_name_is_kept() -> None:
    """Catches a table lookup that fails on a version the app does not know yet, which is the
    one reason to write an exact name."""
    assert accepted("claude-opus-9") == "claude-opus-9"
    assert resolve("claude-opus-9") == "claude-opus-9"


def test_the_defaults_are_the_ones_measured() -> None:
    """Catches a default or a version changed without running the comparison again. What a user
    who chose nothing is answered by was picked from it: both Haikus failed too often to judge
    or write. The numbers are in the model settings design, under "Measured"."""
    settings = Settings()

    assert [resolve(getattr(settings, job.value)) for job in ModelJob] == [
        "claude-opus-5-6",
        "claude-sonnet-5-6",
        "claude-sonnet-5-6",
        "claude-opus-5-6",
    ]


def test_every_version_has_a_price() -> None:
    """Catches a version added to the table and not to the prices, so that the app's own
    choice shows as "no price" in the cost report."""
    for version in VERSIONS.values():
        assert price_for(version).output_per_million > 0


@pytest.mark.parametrize("job", ModelJob)
def test_each_builder_sends_the_exact_name(job: ModelJob) -> None:
    """Catches a builder that hands on the word. The API refuses it, and ``claude`` takes it as
    "the latest", which no price and no cache key could name."""
    client = RaisingClient(RuntimeError("stop here"))
    settings = Settings(**{each.value: "sonnet" for each in ModelJob})

    with pytest.raises(Exception, match="stop here"):
        ask_stage(job, client, settings)

    assert client.calls[0]["model"] == "claude-sonnet-5-6"


def test_a_bad_model_in_settings_json_names_the_setting_and_not_the_value() -> None:
    """Catches a check made only on the screen, and pydantic's own message, which quotes."""
    with pytest.raises(BadSettings) as refused:
        load_settings(saved={"polish_model": "gpt-5"})

    assert str(refused.value).startswith(f"polish_model: {REFUSAL} (check ")
    assert "settings.json" in str(refused.value)
    assert "gpt-5" not in str(refused.value)


def test_a_word_in_the_env_file_is_cleaned(_own_home: Path) -> None:
    """Catches cleaning done for ``settings.json`` alone."""
    _own_home.mkdir()
    (_own_home / ".env").write_text('JUDGMENT_MODEL=" Sonnet "\n')

    assert load_settings().judgment_model == "sonnet"
