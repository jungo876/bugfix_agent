"""Command-line entry point.

  bugfix-agent fix --repo ./myproject --issue "Crash when ..."
  bugfix-agent fix --github-issue owner/repo#42 --open-pr
  bugfix-agent eval --tasks evals/tasks
"""

from __future__ import annotations

import argparse
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path

from . import config
from .agent import BugFixAgent, RunResult

try:
    from rich.console import Console
    console = Console(highlight=False)
    def say(msg: str, style: str = "") -> None: console.print(msg, style=style, markup=False)
except ImportError:  # pragma: no cover
    def say(msg: str, style: str = "") -> None: print(msg)


def add_common_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("--model", default=config.DEFAULT_MODEL)
    p.add_argument("--effort", default=config.DEFAULT_EFFORT, choices=["low", "medium", "high", "xhigh", "max"])
    p.add_argument("--max-steps", type=int, default=config.DEFAULT_MAX_STEPS)
    p.add_argument("--max-cost", type=float, default=config.DEFAULT_MAX_COST_USD, help="USD limit per run")
    p.add_argument("--sandbox", default="auto", choices=["auto", "docker", "local"])
    p.add_argument("--runs-dir", default="runs", help="where trajectories and patches are saved")
    p.add_argument("--no-fallbacks", action="store_true", help="disable server-side refusal fallbacks")
    p.add_argument("-q", "--quiet", action="store_true")


def print_event(kind: str, data: dict) -> None:
    if kind == "step":
        say(f"\n── step {data['step']}  (${data['cost']:.3f})", "bold cyan")
        for t in data["text"]:
            say(t.strip()[:800], "white")
    elif kind == "tool":
        arg = data["input"].get("command") or data["input"].get("path") or data["input"].get("pattern") or ""
        say(f"  → {data['name']}({str(arg)[:120]})", "red" if data["is_error"] else "green")
        if data["name"] == "bash" or data["is_error"]:
            lines = data["output"].strip().splitlines()
            for line in lines[-8:]:
                say(f"    {line[:160]}", "dim")


def print_result(r: RunResult, run_dir: Path) -> None:
    style = "bold green" if r.success else "bold red"
    say(f"\nStatus: {r.status}", style)
    if r.summary:
        say(f"Summary: {r.summary}")
    if r.error:
        say(f"Error: {r.error}", "red")
    u = r.usage
    say(f"Steps: {r.steps}   Time: {r.duration_s}s   Cost: ${u.cost_usd:.3f}   "
        f"Tokens in/out/cache-read: {u.input_tokens}/{u.output_tokens}/{u.cache_read_tokens}")
    say(f"Trajectory and patch: {run_dir}")


def cmd_fix(args: argparse.Namespace) -> int:
    from .llm import ClaudeLLM
    from .sandbox import SandboxUnavailable, make_sandbox
    from .trace import Tracer
    from .workspace import Workspace

    issue_obj = None
    if args.github_issue:
        from .github import clone, fetch_issue
        issue_obj = fetch_issue(args.github_issue)
        issue_text = issue_obj.as_text()
        if not args.repo:
            args.repo = str(clone(issue_obj.slug, Path(tempfile.mkdtemp(prefix="bugfix-src-")) / issue_obj.repo))
    elif args.issue_file:
        issue_text = Path(args.issue_file).read_text(encoding="utf-8")
    elif args.issue:
        issue_text = args.issue
    else:
        sys.exit("provide --issue, --issue-file or --github-issue")
    if not args.repo:
        sys.exit("--repo is required unless --github-issue is used")

    run_id = datetime.now().strftime("%Y%m%d-%H%M%S")
    run_dir = Path(args.runs_dir) / run_id
    tracer = Tracer(run_dir)
    tracer.write_meta({"repo": args.repo, "issue": issue_text, "model": args.model, "effort": args.effort,
                       "test_cmd": args.test_cmd, "sandbox": args.sandbox})

    ws = Workspace.create(Path(args.repo))
    say(f"Workspace: {ws.path}", "dim")
    try:
        with make_sandbox(args.sandbox, ws.path, untrusted=bool(args.github_issue)) as sandbox:
            say(f"Sandbox: {sandbox.name}   Model: {args.model} ({args.effort})", "dim")
            agent = BugFixAgent(
                ClaudeLLM(args.model, args.effort, fallbacks=not args.no_fallbacks),
                ws, sandbox, test_cmd=args.test_cmd, max_steps=args.max_steps,
                max_cost_usd=args.max_cost, tracer=tracer,
                on_event=None if args.quiet else print_event,
            )
            result = agent.run(issue_text)
    except SandboxUnavailable as e:
        say(f"Refusing to run: {e}", "bold red")
        return 2
    finally:
        if not args.keep_workspace:
            ws.cleanup()

    print_result(result, run_dir)

    if result.success and result.diff:
        if args.apply:
            subprocess.run(["git", "apply", "--whitespace=nowarn", "-"], cwd=args.repo,
                           input=result.diff.encode("utf-8"), check=True)
            say(f"Applied patch to {args.repo}", "green")
        if args.open_pr:
            if not issue_obj:
                say("--open-pr needs --github-issue", "red")
            else:
                from .github import open_pull_request
                url = open_pull_request(Path(args.repo), issue_obj, result.diff, result.summary)
                say(f"Opened PR: {url}", "bold green")
    return 0 if result.success else 1


def cmd_eval(args: argparse.Namespace) -> int:
    from .evaluate import run_benchmark
    return run_benchmark(args)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="bugfix-agent", description="An LLM agent that fixes bugs from issue reports.")
    sub = parser.add_subparsers(dest="cmd", required=True)

    fix = sub.add_parser("fix", help="fix one issue in a repo")
    fix.add_argument("--repo", help="path to the repository")
    src = fix.add_mutually_exclusive_group()
    src.add_argument("--issue", help="issue text")
    src.add_argument("--issue-file", help="file containing the issue text")
    src.add_argument("--github-issue", help="owner/repo#123 or an issue URL (clones the repo if --repo is omitted)")
    fix.add_argument("--test-cmd", default=config.DEFAULT_TEST_CMD,
                     help=f"command that must pass for the fix to count (default: '{config.DEFAULT_TEST_CMD}'; "
                          "pass '' to skip verification)")
    fix.add_argument("--apply", action="store_true", help="apply the verified patch to --repo")
    fix.add_argument("--open-pr", action="store_true", help="push a branch and open a PR (needs gh)")
    fix.add_argument("--keep-workspace", action="store_true")
    add_common_args(fix)
    fix.set_defaults(func=cmd_fix)

    ev = sub.add_parser("eval", help="run the benchmark")
    ev.add_argument("--tasks", default="evals/tasks")
    ev.add_argument("--only", nargs="*", help="task ids to run")
    ev.add_argument("--out", default="evals/results")
    add_common_args(ev)
    ev.set_defaults(func=cmd_eval)

    args = parser.parse_args(argv)
    if getattr(args, "test_cmd", None) == "":
        args.test_cmd = None
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
