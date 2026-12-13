"""Benchmark runner.

Each task in evals/tasks/<id>/ has:
  repo/           the buggy project the agent sees
  issue.md        the bug report the agent gets
  hidden_tests/   tests the agent never sees; used only for grading
  reference/      a known-good fix (used by tests/test_benchmark.py to validate the task)

A task counts as RESOLVED only if, after the agent finishes, the hidden tests
AND the repo's original test suite both pass. That's the same idea as
SWE-bench's FAIL_TO_PASS + PASS_TO_PASS.
"""

from __future__ import annotations

import json
import shutil
import statistics
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from .config import DEFAULT_TEST_CMD
from .sandbox import Sandbox, make_sandbox
from .trace import Tracer
from .workspace import Workspace, is_test_path


@dataclass
class Task:
    id: str
    dir: Path
    meta: dict
    issue: str

    @property
    def repo(self) -> Path:
        return self.dir / "repo"


def load_tasks(tasks_dir: Path, only: list[str] | None = None) -> list[Task]:
    tasks = []
    for d in sorted(Path(tasks_dir).iterdir()):
        if not (d / "task.json").exists():
            continue
        if only and not any(d.name.startswith(o) for o in only):
            continue
        meta = json.loads((d / "task.json").read_text(encoding="utf-8"))
        tasks.append(Task(d.name, d, meta, (d / "issue.md").read_text(encoding="utf-8")))
    return tasks


def grade(task: Task, workspace_dir: Path, sandbox: Sandbox) -> tuple[bool, str]:
    """Drop the hidden tests into the workspace and run the whole suite."""
    dest = Path(workspace_dir) / "tests"
    dest.mkdir(exist_ok=True)
    for f in (task.dir / "hidden_tests").iterdir():
        shutil.copy2(f, dest / f.name)
    run = sandbox.run(DEFAULT_TEST_CMD, timeout=300)
    return run.exit_code == 0, run.output


def _diff_stats(diff: str) -> tuple[int, int]:
    added = sum(1 for line in diff.splitlines() if line.startswith("+") and not line.startswith("+++"))
    removed = sum(1 for line in diff.splitlines() if line.startswith("-") and not line.startswith("---"))
    return added, removed


def run_benchmark(args) -> int:
    from .agent import BugFixAgent
    from .cli import print_event, say
    from .llm import ClaudeLLM

    tasks = load_tasks(Path(args.tasks), args.only)
    if not tasks:
        say(f"no tasks found in {args.tasks}")
        return 1

    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    label = f"{args.model}-{args.effort}-{stamp}"
    out_dir = Path(args.out) / label
    out_dir.mkdir(parents=True, exist_ok=True)
    llm = ClaudeLLM(args.model, args.effort, fallbacks=not args.no_fallbacks)
    rows = []

    for i, task in enumerate(tasks, 1):
        say(f"\n[{i}/{len(tasks)}] {task.id}: {task.meta.get('title', '')}", "bold")
        ws = Workspace.create(task.repo)
        try:
            with make_sandbox(args.sandbox, ws.path) as sandbox:
                agent = BugFixAgent(
                    llm, ws, sandbox, test_cmd=DEFAULT_TEST_CMD, max_steps=args.max_steps,
                    max_cost_usd=args.max_cost, tracer=Tracer(out_dir / "runs" / task.id),
                    on_event=None if args.quiet else print_event,
                )
                result = agent.run(task.issue)
                changed = ws.changed_files()
                resolved, grade_out = grade(task, ws.path, sandbox)
        finally:
            ws.cleanup()

        added, removed = _diff_stats(result.diff)
        row = {
            "task": task.id,
            "category": task.meta.get("category"),
            "difficulty": task.meta.get("difficulty"),
            "resolved": resolved,
            "agent_status": result.status,
            "wrote_regression_test": any(is_test_path(f) for f in changed),
            "files_changed": len(changed),
            "lines_added": added,
            "lines_removed": removed,
            "steps": result.steps,
            "tool_calls": sum(result.tool_calls.values()),
            "cost_usd": round(result.usage.cost_usd, 4),
            "input_tokens": result.usage.input_tokens,
            "cache_read_tokens": result.usage.cache_read_tokens,
            "output_tokens": result.usage.output_tokens,
            "duration_s": result.duration_s,
        }
        rows.append(row)
        (out_dir / "runs" / task.id / "grade.txt").write_text(grade_out, encoding="utf-8")
        say(f"  {'RESOLVED' if resolved else 'FAILED'}  (agent: {result.status}, "
            f"{result.steps} steps, ${result.usage.cost_usd:.3f})", "bold green" if resolved else "bold red")

    summary = summarize(rows, args)
    (out_dir / "results.json").write_text(json.dumps({"summary": summary, "tasks": rows}, indent=2), encoding="utf-8")
    report = render_markdown(summary, rows)
    (out_dir / "report.md").write_text(report, encoding="utf-8")
    say("\n" + report)
    say(f"Saved to {out_dir}", "dim")
    return 0


def summarize(rows: list[dict], args) -> dict:
    n = len(rows)
    resolved = sum(r["resolved"] for r in rows)
    costs = [r["cost_usd"] for r in rows]
    total_in = sum(r["input_tokens"] + r["cache_read_tokens"] for r in rows)
    return {
        "model": args.model,
        "effort": args.effort,
        "tasks": n,
        "resolved": resolved,
        "resolve_rate": round(resolved / n, 3) if n else 0,
        "regression_test_rate": round(sum(r["wrote_regression_test"] for r in rows) / n, 3) if n else 0,
        "total_cost_usd": round(sum(costs), 4),
        "mean_cost_usd": round(statistics.mean(costs), 4) if costs else 0,
        "median_steps": statistics.median([r["steps"] for r in rows]) if rows else 0,
        "mean_duration_s": round(statistics.mean([r["duration_s"] for r in rows]), 1) if rows else 0,
        "cache_hit_rate": round(sum(r["cache_read_tokens"] for r in rows) / total_in, 3) if total_in else 0,
    }


def render_markdown(s: dict, rows: list[dict]) -> str:
    lines = [
        f"## Results: {s['model']} (effort={s['effort']})",
        "",
        f"**Resolved {s['resolved']}/{s['tasks']} ({s['resolve_rate']:.0%})**, "
        f"regression test written in {s['regression_test_rate']:.0%} of runs, "
        f"mean cost ${s['mean_cost_usd']:.3f}/task, median {s['median_steps']} steps, "
        f"prompt-cache hit rate {s['cache_hit_rate']:.0%}.",
        "",
        "| Task | Category | Resolved | Agent status | Test added | +/- lines | Steps | Cost | Time |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for r in rows:
        lines.append(
            f"| {r['task']} | {r['category']} | {'✅' if r['resolved'] else '❌'} | {r['agent_status']} | "
            f"{'yes' if r['wrote_regression_test'] else 'no'} | +{r['lines_added']}/-{r['lines_removed']} | "
            f"{r['steps']} | ${r['cost_usd']:.3f} | {r['duration_s']}s |")
    return "\n".join(lines) + "\n"
