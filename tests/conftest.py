import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

TASKS_DIR = ROOT / "evals" / "tasks"


@pytest.fixture
def tasks_dir() -> Path:
    return TASKS_DIR


@pytest.fixture
def workspace(tmp_path):
    """A workspace copied from the pagination benchmark task."""
    from bugfix_agent.workspace import Workspace

    ws = Workspace.create(TASKS_DIR / "01_pagination_offset" / "repo", tmp_path / "ws")
    yield ws
    ws.cleanup()


@pytest.fixture
def sandbox(workspace):
    from bugfix_agent.sandbox import LocalSandbox

    return LocalSandbox(workspace.path)
