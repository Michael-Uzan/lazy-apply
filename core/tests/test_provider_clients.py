"""Every provider client is built with a retry bound and a timeout we chose.

Without them the Anthropic SDK's own default of two retries applies. That
default is not wrong -- inheriting it without knowing is: a rate-limited run
and a slow run then look identical in the cost report, and nothing in the repo
says what the policy is. ``telemetry/report.py`` already notes one
rate-limited retry skewing median latency, which is that gap having already
cost something.

The SDKs keep owning the backoff. Both do exponential backoff with jitter and
honour ``Retry-After``; reimplementing that here would be more code doing the
same job slightly worse.
"""

from __future__ import annotations

import importlib
import re
from typing import Any

import pytest

from lazyapply_core.compose import claude as compose_claude
from lazyapply_core.config import Settings
from lazyapply_core.embed import voyage
from lazyapply_core.evaluate import claude as evaluate_claude
from lazyapply_core.retrieve import claude as retrieve_claude


class Spy:
    """Stands in for an SDK constructor and records how it was called."""

    def __init__(self) -> None:
        self.kwargs: dict[str, Any] = {}

    def __call__(self, **kwargs: Any) -> object:
        self.kwargs = kwargs
        return object()


@pytest.mark.parametrize(
    ("module", "sdk_module", "sdk_attr"),
    [
        (compose_claude, "anthropic", "Anthropic"),
        (evaluate_claude, "anthropic", "Anthropic"),
        (retrieve_claude, "anthropic", "Anthropic"),
        (voyage, "voyageai", "Client"),
    ],
    ids=["compose", "evaluate", "retrieve", "embed"],
)
def test_the_client_is_built_with_retries_and_a_timeout(
    module: Any, sdk_module: str, sdk_attr: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Catches a _build_client that passes only the API key -- which is how
    all four of these were written. The SDK's default of two retries would
    stay in force, unchosen and unrecorded, and a hung connection would hang
    the command with no timeout at all."""
    sdk = importlib.import_module(sdk_module)
    spy = Spy()
    monkeypatch.setattr(sdk, sdk_attr, spy)

    module._build_client("test-key", max_retries=7, request_timeout_s=11.0)

    assert spy.kwargs["max_retries"] == 7
    assert spy.kwargs["timeout"] == 11.0


@pytest.mark.parametrize(
    "module",
    [compose_claude, evaluate_claude, retrieve_claude, voyage],
    ids=["compose", "evaluate", "retrieve", "embed"],
)
def test_a_missing_key_still_fails_before_the_sdk_is_touched(module: Any) -> None:
    """The new parameters must not reorder the key check. Catches a
    _build_client that constructs the client first and so raises an SDK
    import or auth error instead of the one sentence telling the user to put
    a key in .env."""
    with pytest.raises(Exception, match=re.escape("is not set; add it to .env")):
        module._build_client("", max_retries=1, request_timeout_s=1.0)


def test_the_settings_carry_both_values() -> None:
    """Catches values hard-coded at the call sites. A retry bound that cannot
    be changed without editing four files is not configuration, and the whole
    reason config.py exists is that a knob nobody can turn is a knob nobody
    can sweep."""
    settings = Settings()

    assert settings.max_retries >= 1
    assert settings.request_timeout_s > 0
