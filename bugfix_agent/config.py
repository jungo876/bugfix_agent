"""Defaults and the price table used for per-run cost tracking."""

from __future__ import annotations

from dataclasses import dataclass

DEFAULT_MODEL = "claude-opus-5-5"
DEFAULT_EFFORT = "high"          # low | medium | high | xhigh | max
DEFAULT_MAX_STEPS = 40           # model calls per run
DEFAULT_MAX_COST_USD = 2.00      # hard stop per run
DEFAULT_TEST_CMD = "python -m pytest -q"
MAX_OUTPUT_TOKENS = 16000
TOOL_OUTPUT_CHAR_LIMIT = 12000   # tool results are truncated (head + tail) past this
COMMAND_TIMEOUT_S = 120
SANDBOX_IMAGE = "bugfix-agent-sandbox:latest"

# Models that accept the server-side refusal fallback (`fallbacks: "default"`).
FALLBACK_BETA = "server-side-fallback-2026-07-01"
FALLBACK_MODELS = {"claude-opus-5-5", "claude-opus-5", "claude-fable-5-2", "claude-fable-5-1", "claude-sonnet-5-5"}


@dataclass(frozen=True)
class Price:
    """USD per 1M tokens."""
    input: float
    output: float
    cache_read: float

    @property
    def cache_write(self) -> float:  # 5-minute cache writes bill at 1.25x input
        return self.input * 1.25


# Approximate list prices (USD / 1M tokens). Check the pricing page before quoting numbers.
PRICES: dict[str, Price] = {
    "claude-fable-5-2": Price(8.00, 40.00, 0.20),
    "claude-opus-5-5": Price(4.00, 20.00, 0.20),
    "claude-opus-5": Price(5.00, 25.00, 0.50),
    "claude-sonnet-5-5": Price(2.00, 10.00, 0.10),
    "claude-sonnet-5": Price(2.00, 10.00, 0.20),
    "claude-haiku-5-5": Price(0.10, 0.50, 0.01),
}


def price_for(model: str) -> Price:
    return PRICES.get(model, PRICES[DEFAULT_MODEL])
