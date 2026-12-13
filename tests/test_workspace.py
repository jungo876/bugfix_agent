from bugfix_agent.workspace import Workspace, is_test_path


def test_original_repo_is_untouched(tasks_dir, tmp_path):
    src = tasks_dir / "01_pagination_offset" / "repo"
    before = (src / "pager/core.py").read_text()
    ws = Workspace.create(src, tmp_path / "ws")
    (ws.path / "pager/core.py").write_text("changed")
    assert (src / "pager/core.py").read_text() == before


def test_diff_includes_modified_and_new_files(workspace):
    assert workspace.diff() == ""
    core = workspace.path / "pager/core.py"
    core.write_text(core.read_text().replace("page * per_page", "(page - 1) * per_page"))
    (workspace.path / "tests/test_new.py").write_text("def test_x():\n    assert True\n")
    (workspace.path / "pager/__pycache__").mkdir()
    (workspace.path / "pager/__pycache__/core.cpython-312.pyc").write_bytes(b"\0")

    diff = workspace.diff()
    assert "+    start = (page - 1) * per_page" in diff
    assert "tests/test_new.py" in diff
    assert "__pycache__" not in diff
    assert sorted(workspace.changed_files()) == ["pager/core.py", "tests/test_new.py"]
    assert "test_new.py" not in workspace.diff(exclude_tests=True)


def test_is_test_path():
    assert is_test_path("tests/test_a.py")
    assert is_test_path("pkg/tests/helpers.py")
    assert is_test_path("test_thing.py")
    assert not is_test_path("pkg/core.py")
    assert not is_test_path("pkg/contest.py")
