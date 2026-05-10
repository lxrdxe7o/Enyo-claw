import pytest

from app.tools import gh as gh_mod


pytestmark = pytest.mark.asyncio


async def test_pr_diff_invokes_gh(monkeypatch):
    captured = {}

    async def fake_run(cmd, env=None):
        captured["cmd"] = cmd
        captured["env"] = env
        return 0, "diff text", ""

    monkeypatch.setattr(gh_mod, "_run", fake_run)
    out = await gh_mod.pr_diff("openclaw/example", 42)
    assert out == "diff text"
    assert captured["cmd"][:5] == ["gh", "pr", "diff", "42", "--repo"]
    assert captured["cmd"][5] == "openclaw/example"
    assert captured["env"]["GH_TOKEN"] == "test-gh-token"


async def test_pr_comment_passes_body_via_stdin(monkeypatch):
    captured = {}

    async def fake_run(cmd, env=None, stdin=None):
        captured["cmd"] = cmd
        captured["stdin"] = stdin
        return 0, "Comment created", ""

    monkeypatch.setattr(gh_mod, "_run", fake_run)
    await gh_mod.pr_comment("openclaw/example", 42, body="hello")
    assert "--body-file" in captured["cmd"]
    assert captured["stdin"] == "hello"


async def test_pr_add_label_calls_pr_edit(monkeypatch):
    captured = {}

    async def fake_run(cmd, env=None):
        captured["cmd"] = cmd
        return 0, "", ""

    monkeypatch.setattr(gh_mod, "_run", fake_run)
    await gh_mod.pr_add_label("openclaw/example", 42, "size/L")
    assert captured["cmd"] == [
        "gh", "pr", "edit", "42",
        "--repo", "openclaw/example",
        "--add-label", "size/L",
    ]


async def test_pr_request_review_calls_pr_review(monkeypatch):
    captured = {}

    async def fake_run(cmd, env=None):
        captured["cmd"] = cmd
        return 0, "", ""

    monkeypatch.setattr(gh_mod, "_run", fake_run)
    await gh_mod.pr_request_review("openclaw/example", 42, ["bob"])
    assert captured["cmd"] == [
        "gh", "pr", "edit", "42",
        "--repo", "openclaw/example",
        "--add-reviewer", "bob",
    ]


async def test_run_view_log_returns_stdout(monkeypatch):
    async def fake_run(cmd, env=None):
        return 0, "log content", ""

    monkeypatch.setattr(gh_mod, "_run", fake_run)
    out = await gh_mod.run_view_log("openclaw/example", 999)
    assert out == "log content"


async def test_non_zero_exit_raises(monkeypatch):
    async def fake_run(cmd, env=None):
        return 1, "", "boom"

    monkeypatch.setattr(gh_mod, "_run", fake_run)
    with pytest.raises(gh_mod.GhCommandError):
        await gh_mod.pr_diff("openclaw/example", 42)
