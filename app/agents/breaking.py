from __future__ import annotations

from app.agents.base import AgentInput, BaseAgent
from app.llm.router import TaskKind
from app.tools import gh


_SYSTEM_PROMPT = (
    "You are the breaking-changes analysis agent for a GitHub org. "
    "Given a unified diff of a PR, identify any of: "
    "1. Removed/renamed exports (functions, classes, types). "
    "2. Changed signatures (parameters added/removed/reordered). "
    "3. Removed routes / OpenAPI endpoints / GraphQL fields. "
    "4. Changed return types or removed enum members. "
    "Output ONLY JSON: "
    '{"breaking_surfaces":[{"file":"...","symbol":"...","kind":"removed|renamed|signature|route","note":"..."}]}'
    " No prose. If nothing is breaking, return an empty list."
)


class BreakingAgent(BaseAgent):
    name = "breaking"
    task = TaskKind.BREAKING

    async def _build_prompt(self, payload: AgentInput) -> str:
        diff = await gh.pr_diff(payload.repo, payload.pr_number)
        return (
            f"{_SYSTEM_PROMPT}\n\n"
            f"=== PR DIFF ===\n{diff}\n"
        )
