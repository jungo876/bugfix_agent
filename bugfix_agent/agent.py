"""The agent loop.

Each step: send the transcript -> the model replies with text and/or tool calls ->
we execute the tools -> append the results -> repeat. The loop ends when the
model calls `finish` and the harness's own test run passes, or a limit is hit.

Design notes (things worth talking about in an interview):
- Verification is done by the harness, not trusted from the model: `finish` only
  succeeds if the test command exits 0 in the sandbox.
- Hard limits on steps and dollars; every step's tokens and cost are tracked.
- The transcript is append-only: the assistant content is sent back unchanged
  (thinking blocks included), which keeps prompt caching effective.
- Every tool_use gets a tool_result, even when the turn was cut off, so the
  transcript is always valid.
"""

from __future__ import annotations

import time
from dataclasses import asdict, dataclass, field
from typing import Any, Callable

from .config import DEFAULT_MAX_COST_USD, DEFAULT_MAX_STEPS, price_for
from .prompts import SYSTEM_PROMPT, task_prompt
from .sandbox import Sandbox
from .tools import TOOL_SCHEMAS, ToolExecutor, truncate
from .trace import Tracer
from .workspace import Workspace

NUDGE = ("You stopped without calling a tool. Continue working on the fix with the tools; "
         "call `finish` once the tests pass.")
MAX_NUDGES = 2


@dataclass
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0
    cost_usd: float = 0.0

    def add(self, usage: Any, model: str) -> float:
        p = price_for(model)
        inp = getattr(usage, "input_tokens", 0) or 0
        out = getattr(usage, "output_tokens", 0) or 0
        cr = getattr(usage, "cache_read_input_tokens", 0) or 0
        cw = getattr(usage, "cache_creation_input_tokens", 0) or 0
        cost = (inp * p.input + out * p.output + cr * p.cache_read + cw * p.cache_write) / 1e6
        self.input_tokens += inp
        self.output_tokens += out
        self.cache_read_tokens += cr
        self.cache_write_tokens += cw
        self.cost_usd += cost
        return cost


@dataclass
class RunResult:
    status: str            # resolved | unverified | tests_failing | max_steps | budget | refusal | gave_up | error
    summary: str = ""
    regression_test: str = ""
    steps: int = 0
    tool_calls: dict[str, int] = field(default_factory=dict)
    usage: Usage = field(default_factory=Usage)
    duration_s: float = 0.0
    verification_output: str = ""
    diff: str = ""
    error: str = ""

    @property
    def success(self) -> bool:
        return self.status in ("resolved", "unverified")

    def to_dict(self) -> dict:
        d = asdict(self)
        d.pop("diff")
        return d


class BugFixAgent:
    def __init__(
        self,
        llm,
        workspace: Workspace,
        sandbox: Sandbox,
        test_cmd: str | None = None,
        max_steps: int = DEFAULT_MAX_STEPS,
        max_cost_usd: float = DEFAULT_MAX_COST_USD,
        verify_retries: int = 3,
        tracer: Tracer | None = None,
        on_event: Callable[[str, dict], None] | None = None,
    ):
        self.llm = llm
        self.workspace = workspace
        self.sandbox = sandbox
        self.tools = ToolExecutor(workspace.path, sandbox)
        self.test_cmd = test_cmd
        self.max_steps = max_steps
        self.max_cost_usd = max_cost_usd
        self.verify_retries = verify_retries
        self.tracer = tracer or Tracer(None)
        self.on_event = on_event or (lambda kind, data: None)

    # ------------------------------------------------------------------
    def run(self, issue: str) -> RunResult:
        start = time.monotonic()
        result = RunResult(status="max_steps")
        messages: list[dict] = [{"role": "user", "content": task_prompt(issue, self.test_cmd)}]
        nudges = 0
        failed_verifications = 0

        try:
            for step in range(1, self.max_steps + 1):
                result.steps = step
                response = self.llm.create(system=SYSTEM_PROMPT, tools=TOOL_SCHEMAS, messages=messages)
                step_cost = result.usage.add(response.usage, getattr(response, "model", None) or self.llm.model)
                messages.append({"role": "assistant", "content": response.content})

                texts = [b.text for b in response.content if b.type == "text" and b.text.strip()]
                tool_uses = [b for b in response.content if b.type == "tool_use"]
                self.on_event("step", {"step": step, "text": texts, "cost": result.usage.cost_usd})
                trace = {"step": step, "stop_reason": response.stop_reason, "text": texts,
                         "step_cost_usd": round(step_cost, 5), "total_cost_usd": round(result.usage.cost_usd, 5),
                         "tools": []}

                if response.stop_reason == "refusal":
                    result.status = "refusal"
                    details = getattr(response, "stop_details", None)
                    result.error = getattr(details, "explanation", "") or "model declined the request"
                    self.tracer.log(trace)
                    break

                truncated = response.stop_reason == "max_tokens"
                tool_results: list[dict] = []
                finished = False

                for tu in tool_uses:
                    name = tu.name
                    result.tool_calls[name] = result.tool_calls.get(name, 0) + 1
                    if truncated:
                        text, is_err = ("Your response hit the output limit, so this tool call's input may be "
                                        "incomplete and was not run. Retry with a smaller step "
                                        "(e.g. edit_file instead of rewriting a whole file)."), True
                    elif name == "finish":
                        text, is_err, finished = self._handle_finish(tu.input, result, failed_verifications)
                        if is_err and result.status == "tests_failing":
                            failed_verifications += 1
                    else:
                        r = self.tools.execute(name, tu.input)
                        text, is_err = r.text, r.is_error
                    self.on_event("tool", {"name": name, "input": tu.input, "is_error": is_err, "output": text})
                    trace["tools"].append({"name": name, "input": tu.input, "is_error": is_err,
                                           "output": truncate(text, 3000)})
                    tool_results.append({"type": "tool_result", "tool_use_id": tu.id,
                                         "content": text, "is_error": is_err})

                self.tracer.log(trace)

                if finished:
                    break
                if result.status == "tests_failing" and failed_verifications > self.verify_retries:
                    break
                if result.usage.cost_usd >= self.max_cost_usd:
                    result.status = "budget"
                    break

                if tool_results:
                    messages.append({"role": "user", "content": tool_results})
                elif truncated:
                    messages.append({"role": "user", "content": "You were cut off. Continue, in smaller steps."})
                elif response.stop_reason == "pause_turn":
                    continue  # resume a paused turn by re-sending as-is
                else:
                    nudges += 1
                    if nudges > MAX_NUDGES:
                        result.status = "gave_up"
                        result.summary = "\n".join(texts)
                        break
                    messages.append({"role": "user", "content": NUDGE})
        except Exception as e:  # noqa: BLE001 - record API/infra failures in the result
            result.status = "error"
            result.error = f"{type(e).__name__}: {e}"

        result.duration_s = round(time.monotonic() - start, 1)
        try:
            result.diff = self.workspace.diff()
        except Exception as e:  # noqa: BLE001
            result.error = result.error or f"diff failed: {e}"
        self.tracer.finish(result)
        return result

    # ------------------------------------------------------------------
    def _handle_finish(self, args: dict, result: RunResult, failures: int) -> tuple[str, bool, bool]:
        """Returns (tool_result_text, is_error, run_is_finished)."""
        args = args if isinstance(args, dict) else {}
        result.summary = str(args.get("summary", ""))
        result.regression_test = str(args.get("regression_test", ""))

        if not self.workspace.changed_files():
            return "No files have been changed yet. Fix the bug before calling finish.", True, False

        if not self.test_cmd:
            result.status = "unverified"
            return "Recorded (no test command configured, so the harness did not verify).", False, True

        run = self.sandbox.run(self.test_cmd, timeout=600)
        result.verification_output = truncate(run.render(), 6000)
        if run.exit_code == 0:
            result.status = "resolved"
            return "Verified: the test suite passes. Done.", False, True

        result.status = "tests_failing"
        remaining = self.verify_retries - failures
        if remaining <= 0:
            return "Verification failed and no retries remain.\n" + truncate(run.render(), 6000), True, True
        return (f"Verification FAILED: `{self.test_cmd}` did not pass. Fix the failures and call finish "
                f"again ({remaining} attempt(s) left).\n\n{truncate(run.render(), 8000)}"), True, False
