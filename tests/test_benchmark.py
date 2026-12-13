"""Validates every benchmark task, so the eval numbers mean something:

1. the repo's visible tests pass on the buggy code (the bug isn't already caught),
2. the hidden tests FAIL on the buggy code (the task really tests the bug),
3. the reference fix makes everything pass (the task is solvable),
4. the grader agrees.
"""

import os
import shutil
import subprocess
import sys

import pytest

from bugfix_agent.evaluate import grade, load_tasks
from bugfix_agent.sandbox import LocalSandbox
from conftest import TASKS_DIR

TASKS = load_tasks(TASKS_DIR)


def pytest_run(cwd, *paths):
    # No .pyc files: a reference fix can have the same size and mtime as the buggy file,
    # and Python would then reuse the stale bytecode.
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
    return subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", *paths],
                          cwd=cwd, capture_output=True, text=True, env=env)


def copy_hidden(task, dest):
    for f in (task.dir / "hidden_tests").iterdir():
        shutil.copy2(f, dest / "tests" / f.name)


def test_benchmark_has_tasks():
    assert len(TASKS) >= 10


@pytest.mark.parametrize("task", TASKS, ids=[t.id for t in TASKS])
def test_task_is_valid(task, tmp_path):
    repo = tmp_path / "repo"
    shutil.copytree(task.repo, repo)
    assert task.issue.strip() and task.meta.get("title")

    visible = pytest_run(repo)
    assert visible.returncode == 0, f"visible tests should pass on buggy code:\n{visible.stdout}"

    copy_hidden(task, repo)
    hidden = pytest_run(repo, *[f"tests/{f.name}" for f in (task.dir / "hidden_tests").iterdir()])
    assert hidden.returncode != 0, "hidden tests should fail on the buggy code"

    shutil.copytree(task.dir / "reference", repo, dirs_exist_ok=True)
    fixed = pytest_run(repo)
    assert fixed.returncode == 0, f"reference fix should pass everything:\n{fixed.stdout}"


@pytest.mark.parametrize("task", TASKS[:2], ids=[t.id for t in TASKS[:2]])
def test_grader(task, tmp_path):
    buggy = tmp_path / "buggy"
    shutil.copytree(task.repo, buggy)
    assert grade(task, buggy, LocalSandbox(buggy))[0] is False

    fixed = tmp_path / "fixed"
    shutil.copytree(task.repo, fixed)
    shutil.copytree(task.dir / "reference", fixed, dirs_exist_ok=True)
    assert grade(task, fixed, LocalSandbox(fixed))[0] is True
