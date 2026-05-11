import pytest

from app.agents.base import AgentInput
from app.agents.security import SecurityAgent
from app.llm.router import TaskKind


pytestmark = pytest.mark.asyncio


class _FakeStore:
    def __init__(self): self.kv = {}
    async def get_recent(self, sha, agent): return self.kv.get((sha, agent))
    async def record(self, sha, agent, verdict): self.kv[(sha, agent)] = verdict


class _FakeRouter:
    def __init__(self, response):
        self.response = response
        self.calls = []
    async def route(self, prompt, *, task):
        self.calls.append((prompt, task))
        return self.response


async def test_security_prompt_includes_diff(monkeypatch):
    async def fake_diff(repo, pr): return "DIFF-CONTENT"
    monkeypatch.setattr("app.agents.security.gh.pr_diff", fake_diff)
    monkeypatch.setattr(
        "app.agents.security.semgrep_runner.run_semgrep",
        _async_lambda([]),
    )

    router = _FakeRouter('{"severity":"LOW","findings":[]}')
    agent = SecurityAgent(store=_FakeStore(), router=router)
    out = await agent.run(AgentInput(sha="s", repo="o/r", pr_number=1))

    assert out == {"severity": "LOW", "findings": []}
    assert "DIFF-CONTENT" in router.calls[0][0]
    assert router.calls[0][1] == TaskKind.SECURITY


async def test_security_includes_semgrep_findings(monkeypatch):
    from app.tools.semgrep_runner import SemgrepFinding

    async def fake_diff(repo, pr): return "diff"
    monkeypatch.setattr("app.agents.security.gh.pr_diff", fake_diff)

    findings = [
        SemgrepFinding(check_id="x", path="a.py", line=1, severity="CRITICAL", message="eval"),
    ]
    monkeypatch.setattr(
        "app.agents.security.semgrep_runner.run_semgrep",
        _async_lambda(findings),
    )

    router = _FakeRouter('{"severity":"CRITICAL","findings":[]}')
    agent = SecurityAgent(store=_FakeStore(), router=router)
    await agent.run(AgentInput(sha="s", repo="o/r", pr_number=1))
    assert "eval" in router.calls[0][0]


def _async_lambda(value):
    async def _f(*a, **kw): return value
    return _f
