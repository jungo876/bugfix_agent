from bugfix_agent.tools import TOOL_SCHEMAS, ToolExecutor, truncate


def make(workspace, sandbox):
    return ToolExecutor(workspace.path, sandbox)


def test_schemas_are_well_formed():
    names = [t["name"] for t in TOOL_SCHEMAS]
    assert len(names) == len(set(names))
    for t in TOOL_SCHEMAS:
        assert t["input_schema"]["type"] == "object"
        assert t["input_schema"]["additionalProperties"] is False
        assert t["description"]


def test_list_and_read(workspace, sandbox):
    tx = make(workspace, sandbox)
    listing = tx.execute("list_files", {}).text
    assert "pager/core.py" in listing and ".git" not in listing
    body = tx.execute("read_file", {"path": "pager/core.py", "start_line": 1, "end_line": 3}).text
    assert body.splitlines()[0].strip().startswith("1")
    assert "[lines 1-3 of" in body


def test_search(workspace, sandbox):
    out = make(workspace, sandbox).execute("search_code", {"pattern": r"def paginate"}).text
    assert out.startswith("pager/core.py:")


def test_path_escape_is_rejected(workspace, sandbox):
    tx = make(workspace, sandbox)
    for path in ("../outside.txt", "/etc/passwd", "pager/../../x"):
        r = tx.execute("write_file", {"path": path, "content": "x"})
        assert r.is_error, path


def test_container_paths_are_mapped(workspace, sandbox):
    r = make(workspace, sandbox).execute("read_file", {"path": "/workspace/pager/core.py"})
    assert not r.is_error


def test_edit_requires_unique_match(workspace, sandbox):
    tx = make(workspace, sandbox)
    r = tx.execute("edit_file", {"path": "pager/core.py", "old_str": "raise ValueError", "new_str": "raise X"})
    assert r.is_error and "matches" in r.text
    r = tx.execute("edit_file", {"path": "pager/core.py", "old_str": "not in file", "new_str": "y"})
    assert r.is_error and "not found" in r.text
    r = tx.execute("edit_file", {"path": "pager/core.py", "old_str": "start = page * per_page",
                                 "new_str": "start = (page - 1) * per_page"})
    assert not r.is_error
    assert "(page - 1)" in (workspace.path / "pager/core.py").read_text()


def test_bad_arguments_become_tool_errors(workspace, sandbox):
    tx = make(workspace, sandbox)
    assert tx.execute("read_file", {"nope": 1}).is_error
    assert tx.execute("no_such_tool", {}).is_error
    assert tx.execute("search_code", {"pattern": "("}).is_error


def test_bash_runs_in_repo_root(workspace, sandbox):
    out = make(workspace, sandbox).execute("bash", {"command": "ls pager"}).text
    assert "exit code 0" in out and "core.py" in out


def test_bash_timeout(workspace, sandbox):
    out = make(workspace, sandbox).execute("bash", {"command": "sleep 5", "timeout": 1}).text
    assert "TIMED OUT" in out


def test_truncate_keeps_head_and_tail():
    s = "HEAD" + "x" * 50_000 + "TAIL"
    t = truncate(s, 1000)
    assert t.startswith("HEAD") and t.endswith("TAIL") and len(t) < 1200


# --- sandbox security -----------------------------------------------------------------------

def test_sandbox_env_has_no_credentials(tmp_path, monkeypatch):
    from bugfix_agent.sandbox import LocalSandbox
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-should-not-leak")
    monkeypatch.setenv("GITHUB_TOKEN", "ghp_should_not_leak")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "aws-should-not-leak")
    monkeypatch.setenv("PYTHONPATH_SECRET_TOKEN", "sneaky")  # allowed prefix, secret-looking name
    out = LocalSandbox(tmp_path).run("env").output
    for leaked in ("sk-ant-should-not-leak", "ghp_should_not_leak", "aws-should-not-leak", "sneaky"):
        assert leaked not in out
    assert "PATH=" in out, "ordinary variables still pass through"


def test_untrusted_task_never_falls_back_to_unsandboxed(tmp_path, monkeypatch):
    import pytest
    from bugfix_agent import sandbox as sb
    monkeypatch.setattr(sb, "docker_available", lambda: False)
    with pytest.raises(sb.SandboxUnavailable):
        sb.make_sandbox("auto", tmp_path, untrusted=True)
    assert sb.make_sandbox("auto", tmp_path).name == "local", "trusted local use still works"
    assert sb.make_sandbox("local", tmp_path, untrusted=True).name == "local", "explicit opt-in is honoured"
