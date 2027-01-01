"""Published token prices, and the cost arithmetic over them.

The risk in this module is not the multiplication -- it is a stale or invented
number. So every entry records the date it was checked against Anthropic's and
Voyage's own pricing pages, and an unrecognised model raises here instead of
costing nothing: a report that quietly under-reports is worse than one that
refuses to guess.

The raise used to reach the user, on purpose. That was wrong once a model could
be named in ``.env``: the answer had arrived, and the command died on recording
it. So a caller asks ``has_price`` first and says "no price", which is no guess
either.

Output tokens cost five times input on every Claude model here. That ratio is
why the extraction prompt asks for 5-12 requirements rather than an
exhaustive list, and why the matching prompt asks for one sentence.
"""

from __future__ import annotations

from dataclasses import dataclass

CHECKED = "2027-01-01"
"""When the Claude prices were last read from the pricing page."""

FREE_MODELS = frozenset({"fake"})
"""The offline fakes. They make no request, so they must not show up as spend."""


class UnknownModelError(Exception):
    """No published price for this model."""


@dataclass(frozen=True)
class Price:
    """USD per million tokens."""

    input_per_million: float
    output_per_million: float
    checked: str
    """Date this was verified. A price with no date cannot be audited."""


PRICES: dict[str, Price] = {
    # platform.claude.com/docs/en/about-claude/pricing
    "claude-opus-5": Price(5.0, 25.0, CHECKED),
    "claude-sonnet-5": Price(2.0, 10.0, CHECKED),
    "claude-haiku-4-5": Price(1.0, 5.0, CHECKED),
    "claude-opus-5-6": Price(4.0, 20.0, CHECKED),
    "claude-sonnet-5-6": Price(2.0, 10.0, CHECKED),
    # For a prompt up to 100,000 tokens. Past that it is five times as much, and no prompt here
    # comes near: a posting and the evidence found for it are a few thousand.
    "claude-haiku-5-5": Price(0.10, 0.50, CHECKED),
    # docs.voyageai.com/docs/pricing -- embeddings produce no output tokens,
    # so the output price is zero rather than absent, keeping the arithmetic
    # uniform across providers.
    "voyage-4-lite": Price(0.02, 0.0, "2026-12-28"),
    # No longer called. Kept because the usage log still holds its lines, and the
    # report prices every line it reads.
    "voyage-3-lite": Price(0.02, 0.0, "2026-11-19"),
}


def has_price(model: str) -> bool:
    """Whether a call to ``model`` can be priced. The fakes can: they are free."""
    return model in FREE_MODELS or model in PRICES


def price_for(model: str) -> Price:
    """Look up a model's published price.

    Raises:
        UnknownModelError: if the model is not in the table. Ask ``has_price``
            first where that may happen.
    """
    try:
        return PRICES[model]
    except KeyError as exc:
        known = ", ".join(sorted(PRICES))
        raise UnknownModelError(f"no published price for {model!r}; known: {known}") from exc


def cost_usd(model: str, *, input_tokens: int, output_tokens: int) -> float:
    """What one call cost, in USD."""
    if model in FREE_MODELS:
        return 0.0

    price = price_for(model)
    return (
        input_tokens * price.input_per_million + output_tokens * price.output_per_million
    ) / 1_000_000
