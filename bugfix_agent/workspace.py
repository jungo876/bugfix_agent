"""An isolated, git-tracked copy of the target repo.

The agent never edits your original checkout. We copy the repo into a scratch
directory, commit a baseline, let the agent work, and then `diff()` gives the
exact patch it produced (new files included).
"""

from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path

COPY_IGNORE = shutil.ignore_patterns(
    ".git", ".venv", "venv", "node_modules", "__pycache__", ".pytest_cache",
    ".mypy_cache", ".ruff_cache", "*.pyc", ".tox", "dist", "build", "*.egg-info",
)
LOCAL_EXCLUDES = "__pycache__/\n*.pyc\n.pytest_cache/\n.mypy_cache/\n.ruff_cache/\n"
TEST_PATH_MARKERS = ("tests/", "test/", "testing/")


def _git(cwd: Path, *args: str, check: bool = True) -> str:
    proc = subprocess.run(
        ["git", "-c", "core.autocrlf=false", "-c", "core.safecrlf=false",
         "-c", "user.name=bugfix-agent", "-c", "user.email=agent@localhost", *args],
        cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    if check and proc.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed: {proc.stderr.strip()}")
    return proc.stdout


def is_test_path(path: str) -> bool:
    p = path.replace("\\", "/")
    name = p.rsplit("/", 1)[-1]
    return (any(m in f"/{p}" for m in ("/" + t for t in TEST_PATH_MARKERS))
            or name.startswith("test_") or name.endswith("_test.py"))


class Workspace:
    def __init__(self, path: Path, owned: bool):
        self.path = Path(path).resolve()
        self._owned = owned  # True if we created the directory and may delete it

    @classmethod
    def create(cls, source: Path, dest: Path | None = None) -> "Workspace":
        """Copy `source` into a fresh directory and commit a baseline."""
        source = Path(source).resolve()
        if not source.is_dir():
            raise FileNotFoundError(f"repo not found: {source}")
        dest = Path(dest) if dest else Path(tempfile.mkdtemp(prefix="bugfix-ws-"))
        if dest.exists():
            shutil.rmtree(dest)
        shutil.copytree(source, dest, ignore=COPY_IGNORE)
        ws = cls(dest, owned=True)
        ws._init_baseline()
        return ws

    @classmethod
    def adopt(cls, path: Path) -> "Workspace":
        """Use an existing checkout in place (e.g. a fresh clone). Baseline = current HEAD."""
        ws = cls(path, owned=False)
        if not (ws.path / ".git").exists():
            ws._init_baseline()
        else:
            ws._write_excludes()
        return ws

    def _write_excludes(self) -> None:
        info = self.path / ".git" / "info"
        info.mkdir(parents=True, exist_ok=True)
        with open(info / "exclude", "a", encoding="utf-8") as f:
            f.write(LOCAL_EXCLUDES)

    def _init_baseline(self) -> None:
        _git(self.path, "init", "-q")
        self._write_excludes()
        _git(self.path, "add", "-A")
        _git(self.path, "commit", "-q", "--allow-empty", "--no-verify", "-m", "baseline")

    def diff(self, exclude_tests: bool = False) -> str:
        """Unified diff of everything the agent changed, including new files."""
        _git(self.path, "add", "-A")
        try:
            args = ["diff", "--cached", "--binary", "HEAD"]
            if exclude_tests:
                files = [f for f in self.changed_files() if not is_test_path(f)]
                if not files:
                    return ""
                args += ["--", *files]
            return _git(self.path, *args)
        finally:
            _git(self.path, "reset", "-q", check=False)

    def changed_files(self) -> list[str]:
        _git(self.path, "add", "-A")
        try:
            out = _git(self.path, "diff", "--cached", "--name-only", "HEAD")
        finally:
            _git(self.path, "reset", "-q", check=False)
        return [line for line in out.splitlines() if line.strip()]

    def cleanup(self) -> None:
        if self._owned:
            shutil.rmtree(self.path, ignore_errors=True)
