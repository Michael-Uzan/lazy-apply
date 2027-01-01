"""``llm.ask``: the one call all four stages make, and what it says when a model is gone."""

from __future__ import annotations

import pytest

from claude_code_fixtures import FakeRunner, model_missing
from lazyapply_core.config import Settings
from lazyapply_core.llm.base import ModelUnavailable
from lazyapply_core.llm.claude_code import ClaudeCodeClient
from lazyapply_core.models import LABELS, LOW_EFFORT, ModelJob
from lazyapply_core.service import USER_ERRORS
from stage_fixtures import RaisingClient, ask_stage


class SdkNotFound(Exception):
    """Shaped like ``anthropic.NotFoundError``: the status is all ``ask`` may rely on."""

    status_code = 404


def _settings() -> Settings:
    return Settings(**{job.value: "claude-opus-5" for job in ModelJob})


def _sentence(job: ModelJob) -> str:
    return (
        "Claude does not offer claude-opus-5 to you: it may be retired, or not in your plan. "
        f'Choose another model for "{LABELS[job]}" on Settings (1), or update the app.'
    )


@pytest.mark.parametrize("job", ModelJob)
def test_every_stage_names_its_own_setting(job: ModelJob) -> None:
    """Catches a stage that passes another job's name, which sends the user to the wrong row,
    and one that puts the model in front of a sentence that already has it."""
    client = ClaudeCodeClient(max_retries=0, timeout_s=1.0, runner=FakeRunner([model_missing()]))

    with pytest.raises(USER_ERRORS) as caught:
        ask_stage(job, client, _settings())

    assert str(caught.value) == _sentence(job)
    assert isinstance(caught.value.__cause__, ModelUnavailable)


@pytest.mark.parametrize("job", ModelJob)
def test_the_sdks_not_found_says_the_same(job: ModelJob) -> None:
    """Catches a check that knows only ``claude -p``: with an API key the user would read the
    SDK's JSON, and the queue would not know to pause."""
    with pytest.raises(USER_ERRORS) as caught:
        ask_stage(job, RaisingClient(SdkNotFound("Error code: 404 - {...}")), _settings())

    assert str(caught.value) == _sentence(job)


@pytest.mark.parametrize("job", ModelJob)
def test_other_failures_keep_the_model_in_front(job: ModelJob) -> None:
    """Catches a wrapper that swallows or rewords every failure, not only the one it is for."""
    with pytest.raises(USER_ERRORS) as caught:
        ask_stage(job, RaisingClient(RuntimeError("usage limit reached")), _settings())

    assert str(caught.value) == "claude-opus-5: usage limit reached"


@pytest.mark.parametrize("job", ModelJob)
@pytest.mark.parametrize("model", sorted(LOW_EFFORT))
def test_a_version_that_always_thinks_is_asked_for_low_effort(model: str, job: ModelJob) -> None:
    """Catches effort sent on one backend only, where the same choice would think at length on
    the other, and a stage that keeps its old cap and has its answer cut short."""
    settings = Settings(**{each.value: model for each in ModelJob})
    runner = FakeRunner([model_missing()])
    sdk = RaisingClient(RuntimeError("stop here"))
    plain = RaisingClient(RuntimeError("stop here"))

    for client, used in (
        (ClaudeCodeClient(max_retries=0, timeout_s=1.0, runner=runner), settings),
        (sdk, settings),
        (plain, _settings()),
    ):
        with pytest.raises(USER_ERRORS):
            ask_stage(job, client, used)

    argv = runner.calls[0].argv
    assert argv[argv.index("--effort") + 1] == "low"
    assert sdk.calls[0]["output_config"] == {"effort": "low"}
    assert sdk.calls[0]["max_tokens"] > plain.calls[0]["max_tokens"]


def test_haiku_4_5_is_sent_no_effort() -> None:
    """Catches effort sent to every model: the API refuses it there, so every judgment made
    with a key would fail."""
    settings = Settings(judgment_model="claude-haiku-4-5")
    runner = FakeRunner([model_missing()])
    sdk = RaisingClient(RuntimeError("stop here"))

    for client in (ClaudeCodeClient(max_retries=0, timeout_s=1.0, runner=runner), sdk):
        with pytest.raises(USER_ERRORS):
            ask_stage(ModelJob.JUDGE, client, settings)

    assert "--effort" not in runner.calls[0].argv
    assert "output_config" not in sdk.calls[0]
