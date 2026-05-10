from __future__ import annotations

import json
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, Optional, Protocol

from app.llm.router import LLMRouter, TaskKind


@dataclass(frozen=True)
class AgentInput:
    sha: str
    repo: str
    pr_number: int


class _StoreLike(Protocol):
    async def get_recent(self, sha: str, agent: str): ...
    async def record(self, sha: str, agent: str, verdict: dict[str, Any]) -> None: ...


class BaseAgent(ABC):
    name: str
    task: TaskKind

    def __init__(self, *, store: _StoreLike, router: Optional[LLMRouter] = None) -> None:
        self._store = store
        self._router = router

    @abstractmethod
    async def _build_prompt(self, payload: AgentInput) -> str:
        ...

    async def _call_llm(self, prompt: str) -> dict[str, Any]:
        assert self._router is not None, "router required when not overridden"
        text = await self._router.route(prompt, task=self.task)
        return _parse_json_response(text)

    async def run(self, payload: AgentInput) -> dict[str, Any]:
        cached = await self._store.get_recent(payload.sha, self.name)
        if cached is not None:
            return cached
        prompt = await self._build_prompt(payload)
        verdict = await self._call_llm(prompt)
        await self._store.record(payload.sha, self.name, verdict)
        return verdict


def _parse_json_response(text: str) -> dict[str, Any]:
    """Tolerant JSON parser: strip ```json fences if present, fall back to {raw: text}."""
    text = (text or "").strip()
    if text.startswith("```"):
        text = text.split("```", 2)[-1]
        if text.lstrip().startswith("json"):
            text = text.lstrip()[4:]
        text = text.rsplit("```", 1)[0]
    text = text.strip()
    try:
        out = json.loads(text)
        if isinstance(out, dict):
            return out
        return {"raw": out}
    except json.JSONDecodeError:
        return {"raw": text}
