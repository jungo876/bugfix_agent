"""A scripted stand-in for the Claude API, so the agent loop can be tested offline."""

from __future__ import annotations

import itertools
from types import SimpleNamespace

_ids = itertools.count(1)


def text(t: str):
    return SimpleNamespace(type="text", text=t)


def tool(name: str, **inputs):
    return SimpleNamespace(type="tool_use", id=f"toolu_{next(_ids)}", name=name, input=inputs)


def reply(*blocks, stop_reason: str | None = None, input_tokens=1000, output_tokens=200, cache_read=0):
    if stop_reason is None:
        stop_reason = "tool_use" if any(b.type == "tool_use" for b in blocks) else "end_turn"
    usage = SimpleNamespace(input_tokens=input_tokens, output_tokens=output_tokens,
                            cache_read_input_tokens=cache_read, cache_creation_input_tokens=0)
    return SimpleNamespace(content=list(blocks), stop_reason=stop_reason, usage=usage,
                           model="claude-opus-5-5", stop_details=None)


class ScriptedLLM:
    """Returns pre-baked replies in order and records every request it received."""

    model = "claude-opus-5-5"

    def __init__(self, replies):
        self.replies = list(replies)
        self.requests: list[list[dict]] = []

    def create(self, *, system, tools, messages):
        self.requests.append([dict(m) for m in messages])
        if not self.replies:
            raise AssertionError("ScriptedLLM ran out of replies")
        return self.replies.pop(0)
