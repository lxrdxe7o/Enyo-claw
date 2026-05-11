import pytest

from app.agents.base import AgentInput
from app.agents.triage import TriageAgent, size_label_for
from app.llm.router import TaskKind


pytestmark = pytest.mark.asyncio


class _FakeStore:
    def __init__(self): self.kv = {}
    async def get_recent(self, sha, agent): return self.kv.get((sha, agent))
    async def record(self, sha, agent, verdict): self.kv[(sha, agent)] = verdict


class _FakeRouter:
    def __init__(self, response):
        self.response = response
        self.task = None

    async def route(self, prompt, *, task):
        self.task = task
        return self.response


def test_size_label_buckets():
    assert size_label_for(5) == "size/XS"
    assert size_label_for(20) == "size/S"
    assert size_label_for(80) == "size/M"
    assert size_label_for(300) == "size/L"
    assert size_label_for(1500) == "size/XL"


async def test_triage_includes_size_label():
    router = _FakeRouter(
        '{"labels":["needs-review"],"reviewers":["bob"]}'
    )
    agent = TriageAgent(store=_FakeStore(), router=router)

    out = await agent.run_with_loc(
        AgentInput(sha="s", repo="o/r", pr_number=4),
        loc=120,
    )

    assert "size/M" in out["labels"]
    assert "needs-review" in out["labels"]
    assert "bob" in out["reviewers"]
    assert router.task == TaskKind.TRIAGE
