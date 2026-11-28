"""Per-model token prices (USD per 1M tokens).

Claude prices are Anthropic first-party API list prices as of Nov 2026.
Models that are not in this table are recorded in the ledger with cost = None,
and the dashboard shows "—" instead of guessing.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Price:
    input_per_m: float
    output_per_m: float


CLAUDE_PRICES: dict[str, Price] = {
    "claude-fable-5-2": Price(8.00, 40.00),
    "claude-opus-5-5": Price(4.00, 20.00),
    "claude-sonnet-5-5": Price(2.00, 10.00),
    "claude-haiku-5-5": Price(0.10, 0.50),
}

# Claude web search server tool: $10 per 1,000 searches.
WEB_SEARCH_PER_CALL = 10.00 / 1000

# The fake LLM is free; it is listed so tests exercise the priced path.
FAKE_PRICE = Price(0.0, 0.0)


def lookup(model: str, extra: dict[str, Price] | None = None) -> Price | None:
    if model.startswith("fake"):
        return FAKE_PRICE
    if extra and model in extra:
        return extra[model]
    return CLAUDE_PRICES.get(model)


def cost_usd(
    model: str,
    input_tokens: int,
    output_tokens: int,
    web_searches: int = 0,
    extra: dict[str, Price] | None = None,
) -> float | None:
    if model.startswith("fake"):
        return 0.0
    price = lookup(model, extra)
    if price is None:
        return None
    return (
        input_tokens * price.input_per_m / 1_000_000
        + output_tokens * price.output_per_m / 1_000_000
        + web_searches * WEB_SEARCH_PER_CALL
    )
