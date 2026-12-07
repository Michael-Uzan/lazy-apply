"""Reading what an eval run cost, from the telemetry log.

The log is the one place spend is recorded, so the eval reads it rather than
keeping a second tally that could disagree with ``lazyapply cost``. Matching is
by run id: the cold and the warm run each get their own, which is what lets
the two costs be told apart in a log that other commands also write to.
"""

from __future__ import annotations

from pathlib import Path

from lazyapply_core.telemetry import read_usage


def run_cost(usage_log: Path, run_id: str) -> float:
    """USD spent by the calls recorded under ``run_id``.

    Zero when none were, which is the right answer for a fake composer and for
    ``--no-telemetry`` alike.
    """
    return sum(event.cost_usd for event in read_usage(usage_log) if event.run == run_id)
