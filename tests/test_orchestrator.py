import json

import pytest

from app.agents.base import AgentInput
from app.llm.base import RateLimitError
from app.orchestrator import Orchestrator


pytestmark = pytest.mark.asyncio


class _FakeStore:
    def __init__(self): self.kv = {}
    async def get_recent(self, sha, agent): return self.kv.get((sha, agent))
    async def record(self, sha, agent, verdict): self.kv[(sha, agent)] = verdict


class _FakeRouter:
    def __init__(self, gemini_response=None, gemini_raise=False, fallback_response="{}"):
        self.gemini_response = gemini_response
        self.gemini_raise = gemini_raise
        self.fallback_response = fallback_response
        self.routed: list = []

    async def gemini_batch(self, payload):
        if self.gemini_raise:
            raise RateLimitError("429")
        return self.gemini_response

    async def route(self, prompt, *, task):
        self.routed.append(task)
        return self.fallback_response


async def test_orchestrator_uses_batched_gemini_when_available(monkeypatch):
    async def fake_diff(*a, **kw): return "diff"
    monkeypatch.setattr("app.agents.security.gh.pr_diff", fake_diff)
    monkeypatch.setattr("app.agents.breaking.gh.pr_diff", fake_diff)
    monkeypatch.setattr("app.agents.security.semgrep_runner.run_semgrep", _async([]))
    monkeypatch.setattr("app.agents.regression.gh.run_list", _async("[]"))
    monkeypatch.setattr("app.agents.regression.gh.run_view_log", _async(""))

    batched = json.dumps({
        "security": {"severity": "LOW", "findings": []},
        "breaking": {"breaking_surfaces": []},
        "regression": {"new_failures": []},
        "triage": {"labels": [], "reviewers": []},
    })
    router = _FakeRouter(gemini_response=batched)
    store = _FakeStore()
    orch = Orchestrator(store=store, router=router)

    verdicts = await orch.process_pr(
        AgentInput(sha="sha", repo="o/r", pr_number=1),
        loc=120,
    )

    assert verdicts["security"]["severity"] == "LOW"
    assert "size/M" in verdicts["triage"]["labels"]
    assert router.routed == []  # never fell back to per-agent route()


async def test_orchestrator_falls_back_to_per_agent_when_gemini_429(monkeypatch):
    async def fake_diff(*a, **kw): return "diff"
    monkeypatch.setattr("app.agents.security.gh.pr_diff", fake_diff)
    monkeypatch.setattr("app.agents.breaking.gh.pr_diff", fake_diff)
    monkeypatch.setattr("app.agents.security.semgrep_runner.run_semgrep", _async([]))
    monkeypatch.setattr("app.agents.regression.gh.run_list", _async("[]"))
    monkeypatch.setattr("app.agents.regression.gh.run_view_log", _async(""))

    router = _FakeRouter(
        gemini_raise=True,
        fallback_response='{"severity":"LOW","findings":[]}',
    )
    store = _FakeStore()
    orch = Orchestrator(store=store, router=router)

    await orch.process_pr(
        AgentInput(sha="sha", repo="o/r", pr_number=1),
        loc=10,
    )

    # all four agents fell through to per-agent routing
    assert len(router.routed) == 4


def _async(value):
    async def _f(*a, **kw): return value
    return _f
