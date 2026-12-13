"""Tool definitions the model sees, and the code that executes them.

File tools operate on the host copy of the workspace (with path-escape checks);
`bash` runs inside the sandbox. Every tool returns (text, is_error) and never
raises, so one bad call can't crash the run: the model sees the error and adapts.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .config import COMMAND_TIMEOUT_S, TOOL_OUTPUT_CHAR_LIMIT
from .sandbox import Sandbox

READ_MAX_LINES = 400
SEARCH_MAX_MATCHES = 80
SKIP_DIRS = {".git", "__pycache__", ".pytest_cache", "node_modules", ".venv", "venv", ".mypy_cache"}

TOOL_SCHEMAS: list[dict[str, Any]] = [
    {
        "name": "list_files",
        "description": "List files under a directory of the repo (recursive, skips .git and caches). "
                       "Use this first to get oriented.",
        "input_schema": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Directory relative to the repo root. Default '.'."},
                "max_depth": {"type": "integer", "description": "Recursion depth, default 3."},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "search_code",
        "description": "Regex search across repo files. Returns 'path:line: text' matches. "
                       "Use it to find definitions, call sites and error messages.",
        "input_schema": {
            "type": "object",
            "properties": {
                "pattern": {"type": "string", "description": "Python regular expression."},
                "path": {"type": "string", "description": "Directory or file to search, default '.'."},
                "file_glob": {"type": "string", "description": "Only search files matching this glob, e.g. '*.py'."},
            },
            "required": ["pattern"],
            "additionalProperties": False,
        },
    },
    {
        "name": "read_file",
        "description": f"Read a file with line numbers. At most {READ_MAX_LINES} lines per call; "
                       "use start_line/end_line (1-indexed, inclusive) for large files.",
        "input_schema": {
            "type": "object",
            "properties": {
                "path": {"type": "string"},
                "start_line": {"type": "integer"},
                "end_line": {"type": "integer"},
            },
            "required": ["path"],
            "additionalProperties": False,
        },
    },
    {
        "name": "edit_file",
        "description": "Replace an exact snippet in a file. `old_str` must match exactly once "
                       "(including whitespace); include surrounding lines to make it unique. "
                       "Prefer this over write_file for changing existing files.",
        "input_schema": {
            "type": "object",
            "properties": {
                "path": {"type": "string"},
                "old_str": {"type": "string"},
                "new_str": {"type": "string"},
            },
            "required": ["path", "old_str", "new_str"],
            "additionalProperties": False,
        },
    },
    {
        "name": "write_file",
        "description": "Create a new file (or fully overwrite one). Parent directories are created.",
        "input_schema": {
            "type": "object",
            "properties": {"path": {"type": "string"}, "content": {"type": "string"}},
            "required": ["path", "content"],
            "additionalProperties": False,
        },
    },
    {
        "name": "bash",
        "description": "Run a shell command in the sandboxed repo root (no network). Use it to run "
                       "tests (e.g. `python -m pytest -q tests/test_x.py`), reproduce bugs, or inspect "
                       f"git state. Default timeout {COMMAND_TIMEOUT_S}s. Output is truncated if long.",
        "input_schema": {
            "type": "object",
            "properties": {
                "command": {"type": "string"},
                "timeout": {"type": "integer", "description": f"Seconds, max {COMMAND_TIMEOUT_S * 3}."},
            },
            "required": ["command"],
            "additionalProperties": False,
        },
    },
    {
        "name": "finish",
        "description": "Call when the fix is complete and tests pass. The harness re-runs the test "
                       "suite to verify; if it fails you'll get the output and can keep working.",
        "input_schema": {
            "type": "object",
            "properties": {
                "summary": {"type": "string", "description": "Root cause and what you changed, 2-5 sentences."},
                "regression_test": {"type": "string",
                                    "description": "Path of the test that fails before your fix and passes after."},
            },
            "required": ["summary", "regression_test"],
            "additionalProperties": False,
        },
    },
]


def truncate(text: str, limit: int = TOOL_OUTPUT_CHAR_LIMIT) -> str:
    """Keep the head and tail: test failures put the useful part at the end."""
    if len(text) <= limit:
        return text
    head, tail = limit * 2 // 5, limit * 3 // 5
    omitted = len(text) - head - tail
    return f"{text[:head]}\n\n... [{omitted} characters truncated] ...\n\n{text[-tail:]}"


class ToolError(Exception):
    pass


@dataclass
class ToolResult:
    text: str
    is_error: bool = False


class ToolExecutor:
    def __init__(self, root: Path, sandbox: Sandbox):
        self.root = Path(root).resolve()
        self.sandbox = sandbox

    # -- helpers -----------------------------------------------------------
    def _resolve(self, rel: str | None) -> Path:
        rel = (rel or ".").strip()
        if rel.startswith("/workspace"):  # model may echo container paths
            rel = rel[len("/workspace"):].lstrip("/") or "."
        p = (self.root / rel).resolve()
        if p != self.root and self.root not in p.parents:
            raise ToolError(f"path '{rel}' is outside the repository")
        return p

    def _rel(self, p: Path) -> str:
        return p.relative_to(self.root).as_posix() or "."

    def _iter_files(self, base: Path, glob: str | None = None):
        if base.is_file():
            yield base
            return
        for p in sorted(base.rglob(glob or "*")):
            if p.is_file() and not any(part in SKIP_DIRS for part in p.relative_to(self.root).parts):
                yield p

    # -- dispatch ----------------------------------------------------------
    def execute(self, name: str, args: dict[str, Any]) -> ToolResult:
        handler = getattr(self, f"_tool_{name}", None)
        if handler is None or name == "finish":
            return ToolResult(f"unknown tool: {name}", True)
        if not isinstance(args, dict):
            return ToolResult("tool input must be a JSON object", True)
        try:
            return ToolResult(truncate(handler(**args)))
        except ToolError as e:
            return ToolResult(f"Error: {e}", True)
        except TypeError as e:  # wrong / missing arguments
            return ToolResult(f"Error: bad arguments for {name}: {e}", True)
        except Exception as e:  # noqa: BLE001 - surface anything else to the model
            return ToolResult(f"Error: {type(e).__name__}: {e}", True)

    # -- tools -------------------------------------------------------------
    def _tool_list_files(self, path: str = ".", max_depth: int = 3) -> str:
        base = self._resolve(path)
        if not base.is_dir():
            raise ToolError(f"not a directory: {path}")
        lines = []
        for p in self._iter_files(base):
            depth = len(p.relative_to(base).parts)
            if depth <= max_depth:
                lines.append(self._rel(p))
        if len(lines) > 500:
            lines = lines[:500] + [f"... ({len(lines) - 500} more; narrow the path)"]
        return "\n".join(lines) or "(no files)"

    def _tool_search_code(self, pattern: str, path: str = ".", file_glob: str | None = None) -> str:
        try:
            rx = re.compile(pattern)
        except re.error as e:
            raise ToolError(f"invalid regex: {e}") from e
        base = self._resolve(path)
        matches: list[str] = []
        for f in self._iter_files(base, file_glob):
            try:
                text = f.read_text(encoding="utf-8")
            except (UnicodeDecodeError, OSError):
                continue
            for i, line in enumerate(text.splitlines(), 1):
                if rx.search(line):
                    matches.append(f"{self._rel(f)}:{i}: {line.strip()[:200]}")
                    if len(matches) >= SEARCH_MAX_MATCHES:
                        return "\n".join(matches) + f"\n... (stopped at {SEARCH_MAX_MATCHES} matches)"
        return "\n".join(matches) or "no matches"

    def _tool_read_file(self, path: str, start_line: int | None = None, end_line: int | None = None) -> str:
        p = self._resolve(path)
        if not p.is_file():
            raise ToolError(f"file not found: {path}")
        lines = p.read_text(encoding="utf-8", errors="replace").splitlines()
        start = max(1, start_line or 1)
        end = min(len(lines), end_line or start + READ_MAX_LINES - 1, start + READ_MAX_LINES - 1)
        body = "\n".join(f"{i:>5}  {lines[i - 1]}" for i in range(start, end + 1))
        footer = f"\n[lines {start}-{end} of {len(lines)}]" if (start > 1 or end < len(lines)) else ""
        return (body or "(empty file)") + footer

    def _tool_edit_file(self, path: str, old_str: str, new_str: str) -> str:
        p = self._resolve(path)
        if not p.is_file():
            raise ToolError(f"file not found: {path}")
        text = p.read_text(encoding="utf-8")
        count = text.count(old_str)
        if not old_str:
            raise ToolError("old_str is empty")
        if count == 0:
            raise ToolError("old_str not found. Re-read the file; whitespace must match exactly.")
        if count > 1:
            raise ToolError(f"old_str matches {count} times; include more context so it is unique.")
        p.write_text(text.replace(old_str, new_str, 1), encoding="utf-8", newline="")
        return f"Edited {self._rel(p)}."

    def _tool_write_file(self, path: str, content: str) -> str:
        p = self._resolve(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        existed = p.exists()
        p.write_text(content, encoding="utf-8", newline="")
        return f"{'Overwrote' if existed else 'Created'} {self._rel(p)} ({len(content.splitlines())} lines)."

    def _tool_bash(self, command: str, timeout: int = COMMAND_TIMEOUT_S) -> str:
        timeout = max(1, min(int(timeout), COMMAND_TIMEOUT_S * 3))
        return self.sandbox.run(command, timeout=timeout).render()
