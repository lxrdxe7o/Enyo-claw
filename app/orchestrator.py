from __future__ import annotations

import json
from typing import Any, Optional

from app.agents.base import AgentInput, _parse_json_response
from app.agents.breaking import BreakingAgent
from app.agents.regression import RegressionAgent
from app.agents.security import SecurityAgent
from app.agents.triage import TriageAgent, size_label_for
from app.llm.base import ProviderUnavailable, RateLimitError
from app.llm.router import TaskKind


_BATCH_INSTRUCTIONS = (
    "You will receive four agent sections. Run all four and return ONE JSON object "
    'with keys "security", "breaking", "regression", "triage", each holding the JSON '
    "that the corresponding agent would output. Do not include any prose."
)


class Orchestrator:
    """Coordinates 4 agents per PR; batches into 1 Gemini call when possible."""

    def __init__(self, *, store, router) -> None:
        self._store = store
        self._router = router
        self._security = SecurityAgent(store=store, router=router)
        self._breaking = BreakingAgent(store=store, router=router)
        self._regression = RegressionAgent(store=store, router=router)
        self._triage = TriageAgent(store=store, router=router)

    async def process_pr(self, payload: AgentInput, *, loc: int) -> dict[str, Any]:
        cached = await self._all_cached(payload.sha)
        if cached is not None:
            return self._apply_size_label(cached, loc)

        prompts = {
            "security": await self._security._build_prompt(payload),
            "breaking": await self._breaking._build_prompt(payload),
            "regression": await self._regression._build_prompt(payload),
            "triage": await self._triage._build_prompt(payload),
        }

        try:
            batch_text = await self._router.gemini_batch(self._compose_batch(prompts))
            split = self._parse_batch(batch_text)
        except (RateLimitError, ProviderUnavailable):
            split = await self._fallback_per_agent(prompts)

        for agent_name, verdict in split.items():
            await self._store.record(payload.sha, agent_name, verdict)
        return self._apply_size_label(split, loc)

    async def _all_cached(self, sha: str) -> Optional[dict[str, Any]]:
        out: dict[str, Any] = {}
        for name in ("security", "breaking", "regression", "triage"):
            v = await self._store.get_recent(sha, name)
            if v is None:
                return None
            out[name] = v
        return out

    def _compose_batch(self, prompts: dict[str, str]) -> str:
        return (
            f"{_BATCH_INSTRUCTIONS}\n\n"
            + "\n\n".join(f"=== AGENT: {k} ===\n{v}" for k, v in prompts.items())
        )

    def _parse_batch(self, text: str) -> dict[str, Any]:
        t = text.strip()
        if t.startswith("```"):
            t = t.split("```", 2)[-1]
            if t.lstrip().startswith("json"):
                t = t.lstrip()[4:]
            t = t.rsplit("```", 1)[0]
        data = json.loads(t)
        return {k: data.get(k, {}) for k in ("security", "breaking", "regression", "triage")}

    async def _fallback_per_agent(self, prompts: dict[str, str]) -> dict[str, Any]:
        tasks = {
            "security": TaskKind.SECURITY,
            "breaking": TaskKind.BREAKING,
            "regression": TaskKind.REGRESSION,
            "triage": TaskKind.TRIAGE,
        }
        out: dict[str, Any] = {}
        for name, prompt in prompts.items():
            text = await self._router.route(prompt, task=tasks[name])
            out[name] = _parse_json_response(text)
        return out

    def _apply_size_label(self, verdicts: dict[str, Any], loc: int) -> dict[str, Any]:
        triage = dict(verdicts.get("triage") or {})
        labels = list(triage.get("labels") or [])
        size = size_label_for(loc)
        if size not in labels:
            labels.insert(0, size)
        triage["labels"] = labels
        triage["reviewers"] = list(triage.get("reviewers") or [])
        return {**verdicts, "triage": triage}
