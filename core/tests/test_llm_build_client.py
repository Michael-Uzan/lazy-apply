"""``build_client``: the one place the model backend is chosen.

Replaces three identical ``_build_client`` functions, one per Claude module.
The API-path tests here are the ones ``test_provider_clients.py`` ran three
times over; they run once now because the code exists once.
"""

from __future__ import annotations

import re
from typing import Any

import anthropic
import pytest

from lazyapply_core.config import Settings
from lazyapply_core.llm import build_client
from lazyapply_core.llm.claude_code import ClaudeCodeClient


class Spy:
    """Stands in for the SDK constructor and records how it was called."""

    def __init__(self) -> None:
        self.kwargs: dict[str, Any] = {}

    def __call__(self, **kwargs: Any) -> object:
        self.kwargs = kwargs
        return object()


@pytest.fixture
def clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Settings built here must not read the developer's own backend choice."""
    monkeypatch.delenv("MODEL_BACKEND", raising=False)


def _settings(**values: Any) -> Settings:
    return Settings(_env_file=None, **values)  # type: ignore[call-arg]


@pytest.mark.usefixtures("clean_env")
class TestClaudeCode:
    def test_claude_code_is_the_default_backend(self) -> None:
        """Catches a default of ``api``: a first-time user with Claude Code
        and no key would be told to go and buy one."""
        assert _settings().model_backend == "claude-code"

    def test_claude_code_backend_needs_no_api_key(self) -> None:
        """Catches the old key check left in front of both backends."""
        client = build_client(_settings(anthropic_api_key=""))

        assert isinstance(client, ClaudeCodeClient)

    def test_retries_and_timeout_reach_the_claude_code_client(self) -> None:
        """Catches the CLI path quietly running with no retry bound and no
        timeout, which ``test_provider_clients`` exists to forbid on the SDK
        path."""
        client = build_client(_settings(max_retries=7, request_timeout_s=11.0))

        assert isinstance(client, ClaudeCodeClient)
        assert client.max_retries == 7
        assert client.timeout_s == 11.0


@pytest.mark.usefixtures("clean_env")
class TestApi:
    def test_api_backend_is_built_with_retries_and_a_timeout(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Catches a builder that passes only the key, leaving the SDK's own
        retry default in force, unchosen and unrecorded."""
        spy = Spy()
        monkeypatch.setattr(anthropic, "Anthropic", spy)

        build_client(
            _settings(
                model_backend="api",
                anthropic_api_key="sk-test",
                max_retries=7,
                request_timeout_s=11.0,
            )
        )

        assert spy.kwargs == {"api_key": "sk-test", "max_retries": 7, "timeout": 11.0}

    def test_api_backend_without_a_key_names_both_ways_out(self) -> None:
        """Catches a bare SDK auth error, and a message that sends a user to
        buy a key without saying Claude Code would do."""
        settings = _settings(model_backend="api", anthropic_api_key="")

        with pytest.raises(ValueError, match=re.escape("ANTHROPIC_API_KEY")) as caught:
            build_client(settings)
        assert "claude-code" in str(caught.value)

    def test_an_unknown_backend_is_refused_by_the_settings(self) -> None:
        """Catches a typo in ``.env`` silently falling back to one backend."""
        with pytest.raises(ValueError, match="model_backend"):
            _settings(model_backend="claude")
