import json

import pytest

from app.agents.base import AgentInput
from app.agents.regression import RegressionAgent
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


async def test_regression_uses_ollama_task(monkeypatch):
    list_calls: list = []

    async def fake_run_list(repo, branch=None, limit=20):
        list_calls.append((repo, branch, limit))
        return json.dumps([
            {"databaseId": 100, "name": "ci", "status": "completed",
             "conclusion": "failure", "headSha": "head", "event": "pull_request"},
        ])

    async def fake_run_view(repo, run_id):
        return "FAILED tests/test_x.py::test_y\n"

    monkeypatch.setattr("app.agents.regression.gh.run_list", fake_run_list)
    monkeypatch.setattr("app.agents.regression.gh.run_view_log", fake_run_view)

    router = _FakeRouter('{"new_failures":[]}')
    agent = RegressionAgent(store=_FakeStore(), router=router)
    await agent.run(AgentInput(sha="head", repo="o/r", pr_number=3))

    assert router.task == TaskKind.REGRESSION
    assert list_calls and list_calls[0][0] == "o/r"
