import pytest

from app.agents.base import AgentInput, BaseAgent
from app.llm.router import TaskKind


pytestmark = pytest.mark.asyncio


class _Recording(BaseAgent):
    name = "rec"
    task = TaskKind.SECURITY

    def __init__(self, *args, response: dict, **kwargs):
        super().__init__(*args, **kwargs)
        self._response = response
        self.calls = 0

    async def _build_prompt(self, payload: AgentInput) -> str:
        return "prompt for " + payload.repo

    async def _call_llm(self, prompt: str) -> dict:
        self.calls += 1
        return self._response


class _FakeStore:
    def __init__(self):
        self.kv = {}

    async def get_recent(self, sha, agent):
        return self.kv.get((sha, agent))

    async def record(self, sha, agent, verdict):
        self.kv[(sha, agent)] = verdict


async def test_first_call_invokes_llm_and_records(tmp_path):
    store = _FakeStore()
    agent = _Recording(store=store, response={"severity": "LOW", "findings": []})

    out = await agent.run(AgentInput(sha="s1", repo="o/r", pr_number=1))

    assert out == {"severity": "LOW", "findings": []}
    assert agent.calls == 1
    assert store.kv[("s1", "rec")] == out


async def test_second_call_uses_cache():
    store = _FakeStore()
    agent = _Recording(store=store, response={"severity": "LOW", "findings": []})

    await agent.run(AgentInput(sha="s1", repo="o/r", pr_number=1))
    await agent.run(AgentInput(sha="s1", repo="o/r", pr_number=1))

    assert agent.calls == 1  # cached


async def test_different_sha_recomputes():
    store = _FakeStore()
    agent = _Recording(store=store, response={"severity": "LOW", "findings": []})

    await agent.run(AgentInput(sha="s1", repo="o/r", pr_number=1))
    await agent.run(AgentInput(sha="s2", repo="o/r", pr_number=1))

    assert agent.calls == 2
