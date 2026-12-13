"""`generate_cv`: the compose call `lazyapply cv` made, as a function."""

import subprocess
import sys
from pathlib import Path

import pytest

from lazyapply_core.cli._shared import current_month
from lazyapply_core.compose.base import CompositionError
from lazyapply_core.service import generate_cv, plan_cv
from service_fixtures import EXAMPLE, fit_for


def test_generate_cv_over_the_spend_cap_makes_no_prose_call(seeded_cache: Path) -> None:
    """Catches a cap checked after the first position is written, which would
    spend part of the money it was set to protect. The composer prices as a
    real model, because the fake is free and could never exceed a cap."""
    check, deps, counting = fit_for(
        EXAMPLE, seeded_cache, "strong-match.txt", model_id="claude-haiku-4-5"
    )

    with pytest.raises(CompositionError, match="max-spend"):
        generate_cv(check, deps=deps, now=current_month(), max_spend=0.0000001)

    assert counting.writes == 0


def test_a_second_run_is_reused_with_a_zero_estimate(seeded_cache: Path) -> None:
    """Catches pricing a run that makes no calls, which would let a spend cap
    refuse a CV that is already stored and costs nothing."""
    check, deps, counting = fit_for(EXAMPLE, seeded_cache, "strong-match.txt")
    first = generate_cv(check, deps=deps, now=current_month())
    writes_after_first = counting.writes

    second = generate_cv(check, deps=deps, now=current_month(), max_spend=0.0)

    assert first.reused is False
    assert second.reused is True
    assert second.estimate.worst_case_usd == 0.0
    assert counting.writes == writes_after_first
    assert second.rendered.pdf == first.rendered.pdf


def test_a_refused_posting_raises_composition_error(seeded_cache: Path) -> None:
    """Catches a service that composes against a verdict the system already
    refused, spending tokens on a CV nobody should send."""
    check, deps, counting = fit_for(EXAMPLE, seeded_cache, "bad-match.txt")

    with pytest.raises(CompositionError, match="no CV to write"):
        generate_cv(check, deps=deps, now=current_month())

    assert counting.calls == 0


def test_generate_and_plan_agree_on_the_key(seeded_cache: Path) -> None:
    """Catches the plan command and the cv command drifting onto different
    keys, so a printed key no stored CV answers to."""
    check, deps, _ = fit_for(EXAMPLE, seeded_cache, "strong-match.txt")
    model_id = deps.composer.model_id

    planned = plan_cv(check, deps=deps, now=current_month(), model_id=model_id)
    generated = generate_cv(check, deps=deps, now=current_month())

    assert generated.plan_key == planned.plan_key


def test_importing_the_service_does_not_import_weasyprint(tmp_path: Path) -> None:
    """Catches a module-level render import in ``service/``. WeasyPrint's
    native libraries are off the loader path on Apple Silicon, so importing
    it prints a banner and relaunches the process, and ``fit`` would pay for
    it. A subprocess, because this session has already imported it."""
    probe = tmp_path / "probe.py"
    probe.write_text(
        "import sys\nimport lazyapply_core.service  # noqa: F401\n"
        'print("weasyprint" in sys.modules)\n'
    )
    result = subprocess.run(
        [sys.executable, str(probe)], capture_output=True, text=True, check=True
    )

    assert result.stdout.strip() == "False", result.stderr
