from __future__ import annotations

from typing import Any

from app.agents.base import AgentInput, BaseAgent
from app.llm.router import TaskKind


_SYSTEM_PROMPT = (
    "You are the triage agent. Given a PR title, author, and basic stats, output ONLY JSON: "
    '{"labels":[...], "reviewers":[...]}. '
    "Use labels like: bug, feature, docs, refactor, needs-review, area:<name>. "
    "Pick reviewers from CODEOWNERS conventions only if obvious from changed paths."
)


_BUCKETS = (
    (10, "size/XS"),
    (50, "size/S"),
    (200, "size/M"),
    (1000, "size/L"),
)


def size_label_for(loc: int) -> str:
    for upper, label in _BUCKETS:
        if loc < upper:
            return label
    return "size/XL"


class TriageAgent(BaseAgent):
    name = "triage"
    task = TaskKind.TRIAGE

    async def _build_prompt(self, payload: AgentInput) -> str:
        return (
            f"{_SYSTEM_PROMPT}\n\n"
            f"PR #{payload.pr_number} on {payload.repo} (sha {payload.sha})\n"
        )

    async def run_with_loc(self, payload: AgentInput, *, loc: int) -> dict[str, Any]:
        verdict = await self.run(payload)
        labels = list(verdict.get("labels", []))
        size = size_label_for(loc)
        if size not in labels:
            labels.insert(0, size)
        return {"labels": labels, "reviewers": list(verdict.get("reviewers", []))}
