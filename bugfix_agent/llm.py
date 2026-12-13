"""Thin wrapper around the Claude Messages API, so the agent loop can be tested
with a scripted fake (see tests/fakes.py) without network or API spend."""

from __future__ import annotations

from typing import Any, Protocol

from .config import FALLBACK_BETA, FALLBACK_MODELS, MAX_OUTPUT_TOKENS


class LLM(Protocol):
    model: str

    def create(self, *, system: str, tools: list[dict], messages: list[dict]) -> Any:
        """Return a Message-like object: .content, .stop_reason, .usage, .model."""
        ...


class ClaudeLLM:
    def __init__(self, model: str, effort: str = "high", fallbacks: bool = True, client=None):
        import anthropic  # imported lazily so tests don't need credentials

        self.client = client or anthropic.Anthropic(max_retries=4)
        self.model = model
        self.effort = effort
        # On a safety-classifier decline, the API re-runs the turn on a fallback model
        # inside the same call instead of stopping the run.
        self.fallbacks = fallbacks and model in FALLBACK_MODELS

    def create(self, *, system: str, tools: list[dict], messages: list[dict]) -> Any:
        kwargs: dict[str, Any] = dict(
            model=self.model,
            max_tokens=MAX_OUTPUT_TOKENS,
            system=system,
            tools=tools,
            messages=messages,
            output_config={"effort": self.effort},
            # Automatic prompt caching: each step re-sends the whole growing transcript,
            # so caching the prefix cuts input cost on long runs by a large factor.
            cache_control={"type": "ephemeral"},
        )
        if self.fallbacks:
            return self.client.beta.messages.create(betas=[FALLBACK_BETA], fallbacks="default", **kwargs)
        return self.client.messages.create(**kwargs)
