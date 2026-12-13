"""End-to-end tests of the agent loop with a scripted model (no API calls)."""

from fakes import ScriptedLLM, reply, text, tool

from bugfix_agent.agent import BugFixAgent

TEST_CMD = "python -m pytest -q -p no:cacheprovider"
REGRESSION_TEST = (
    "from pager import paginate\n\n\n"
    "def test_first_page_starts_at_first_item():\n"
    "    assert paginate(list(range(1, 11)), page=1, per_page=3) == [1, 2, 3]\n"
)
FIX = dict(path="pager/core.py", old_str="start = page * per_page", new_str="start = (page - 1) * per_page")


def make_agent(llm, workspace, sandbox, **kw):
    kw.setdefault("test_cmd", TEST_CMD)
    return BugFixAgent(llm, workspace, sandbox, **kw)


def assert_transcript_valid(llm: ScriptedLLM):
    """Every tool_use the model made must be answered by a tool_result in the next request."""
    for req in llm.requests:
        for i, msg in enumerate(req):
            if msg["role"] != "assistant":
                continue
            ids = {b.id for b in msg["content"] if b.type == "tool_use"}
            if not ids or i + 1 >= len(req):
                continue
            answered = {b["tool_use_id"] for b in req[i + 1]["content"] if isinstance(b, dict)}
            assert ids <= answered


def test_happy_path_resolves(workspace, sandbox):
    llm = ScriptedLLM([
        reply(text("Exploring the repo."), tool("list_files")),
        reply(tool("read_file", path="pager/core.py")),
        reply(tool("write_file", path="tests/test_regression.py", content=REGRESSION_TEST),
              tool("bash", command="python -m pytest -q -p no:cacheprovider tests/test_regression.py")),
        reply(tool("edit_file", **FIX)),
        reply(tool("finish", summary="Offset used page*per_page with 1-indexed pages.",
                   regression_test="tests/test_regression.py")),
    ])
    result = make_agent(llm, workspace, sandbox).run("first page skips items")

    assert result.status == "resolved", result.verification_output
    assert result.steps == 5
    assert result.tool_calls["edit_file"] == 1
    assert "(page - 1) * per_page" in result.diff and "tests/test_regression.py" in result.diff
    assert result.usage.cost_usd > 0
    # the reproduction run (before the fix) failed, and the model saw that
    step4_results = llm.requests[3][-1]["content"]
    assert any("1 failed" in r["content"] for r in step4_results)
    assert_transcript_valid(llm)


def test_failed_verification_is_fed_back(workspace, sandbox):
    llm = ScriptedLLM([
        reply(tool("write_file", path="tests/test_regression.py", content=REGRESSION_TEST)),
        reply(tool("finish", summary="premature", regression_test="tests/test_regression.py")),
        reply(tool("edit_file", **FIX)),
        reply(tool("finish", summary="fixed for real", regression_test="tests/test_regression.py")),
    ])
    result = make_agent(llm, workspace, sandbox).run("bug")

    feedback = llm.requests[2][-1]["content"][0]
    assert feedback["is_error"] and "Verification FAILED" in feedback["content"]
    assert result.status == "resolved" and result.summary == "fixed for real"


def test_finish_without_changes_is_rejected(workspace, sandbox):
    llm = ScriptedLLM([
        reply(tool("finish", summary="nothing", regression_test="none")),
        reply(tool("edit_file", **FIX)),
        reply(tool("finish", summary="ok", regression_test="none")),
    ])
    result = make_agent(llm, workspace, sandbox).run("bug")
    first = llm.requests[1][-1]["content"][0]
    assert first["is_error"] and "No files have been changed" in first["content"]
    assert result.status == "resolved"


def test_verification_retries_are_capped(workspace, sandbox):
    edit = tool("write_file", path="tests/test_regression.py", content=REGRESSION_TEST)
    finishes = [reply(tool("finish", summary="s", regression_test="t")) for _ in range(5)]
    llm = ScriptedLLM([reply(edit), *finishes])
    result = make_agent(llm, workspace, sandbox, verify_retries=2).run("bug")
    assert result.status == "tests_failing"
    assert result.steps == 4  # edit + 3 failed finishes (initial + 2 retries)


def test_budget_stop(workspace, sandbox):
    llm = ScriptedLLM([reply(tool("list_files"), input_tokens=1_000_000)] * 3)
    result = make_agent(llm, workspace, sandbox, max_cost_usd=1.0).run("bug")
    assert result.status == "budget" and result.steps == 1


def test_max_steps(workspace, sandbox):
    llm = ScriptedLLM([reply(tool("list_files")) for _ in range(3)])
    result = make_agent(llm, workspace, sandbox, max_steps=3).run("bug")
    assert result.status == "max_steps" and result.steps == 3


def test_truncated_tool_call_is_not_executed(workspace, sandbox):
    llm = ScriptedLLM([
        reply(tool("write_file", path="partial.py", content="def broken("), stop_reason="max_tokens"),
        reply(tool("edit_file", **FIX)),
        reply(tool("finish", summary="ok", regression_test="none")),
    ])
    result = make_agent(llm, workspace, sandbox).run("bug")
    assert not (workspace.path / "partial.py").exists()
    assert llm.requests[1][-1]["content"][0]["is_error"]
    assert result.status == "resolved"
    assert_transcript_valid(llm)


def test_text_only_replies_are_nudged_then_stopped(workspace, sandbox):
    llm = ScriptedLLM([reply(text("I think it's fixed.")) for _ in range(3)])
    result = make_agent(llm, workspace, sandbox).run("bug")
    assert result.status == "gave_up"
    assert "call `finish`" in llm.requests[1][-1]["content"]


def test_refusal_stops_cleanly(workspace, sandbox):
    llm = ScriptedLLM([reply(stop_reason="refusal")])
    assert make_agent(llm, workspace, sandbox).run("bug").status == "refusal"


def test_api_errors_are_recorded(workspace, sandbox):
    class Boom:
        model = "claude-opus-5-5"

        def create(self, **kw):
            raise ConnectionError("network down")

    result = make_agent(Boom(), workspace, sandbox).run("bug")
    assert result.status == "error" and "network down" in result.error


def test_no_test_command_means_unverified(workspace, sandbox):
    llm = ScriptedLLM([reply(tool("edit_file", **FIX)), reply(tool("finish", summary="s", regression_test="t"))])
    result = make_agent(llm, workspace, sandbox, test_cmd=None).run("bug")
    assert result.status == "unverified"


def test_trajectory_is_written(workspace, sandbox, tmp_path):
    from bugfix_agent.trace import Tracer

    llm = ScriptedLLM([reply(tool("edit_file", **FIX)), reply(tool("finish", summary="s", regression_test="t"))])
    make_agent(llm, workspace, sandbox, tracer=Tracer(tmp_path / "run")).run("bug")
    lines = (tmp_path / "run" / "trajectory.jsonl").read_text().splitlines()
    assert len(lines) == 2
    assert (tmp_path / "run" / "fix.patch").read_text().startswith("diff --git")
    assert '"status": "resolved"' in (tmp_path / "run" / "result.json").read_text()
