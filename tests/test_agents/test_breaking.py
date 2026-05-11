import pytest

from app.agents.base import AgentInput
from app.agents.breaking import BreakingAgent
from app.llm.router import TaskKind


pytestmark = pytest.mark.asyncio


class _FakeStore:
    def __init__(self): self.kv = {}
    async def get_recent(self, sha, agent): return self.kv.get((sha, agent))
    async def record(self, sha, agent, verdict): self.kv[(sha, agent)] = verdict


class _FakeRouter:
    def __init__(self, response):
        self.response = response
        self.last_task = None
    async def route(self, prompt, *, task):
        self.last_task = task
        return self.response


async def test_breaking_uses_unified_zero_diff(monkeypatch):
    captured = {}

    async def fake_diff(repo, pr):
        captured["repo"] = repo
        captured["pr"] = pr
        return "diff text"

    monkeypatch.setattr("app.agents.breaking.gh.pr_diff", fake_diff)

    router = _FakeRouter('{"breaking_surfaces":[]}')
    agent = BreakingAgent(store=_FakeStore(), router=router)
    out = await agent.run(AgentInput(sha="s", repo="o/r", pr_number=2))

    assert out == {"breaking_surfaces": []}
    assert router.last_task == TaskKind.BREAKING
    assert captured == {"repo": "o/r", "pr": 2}
