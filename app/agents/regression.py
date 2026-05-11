from __future__ import annotations

import json

from app.agents.base import AgentInput, BaseAgent
from app.llm.router import TaskKind
from app.tools import gh


_SYSTEM_PROMPT = (
    "You are the regression-analysis agent. Given GitHub Actions logs for the head SHA "
    "of a PR, list any tests that newly failed. Output ONLY JSON: "
    '{"new_failures":[{"test":"...","trace":"..."}]}. '
    "Never output prose. If there are no failing tests, return an empty list."
)


class RegressionAgent(BaseAgent):
    name = "regression"
    task = TaskKind.REGRESSION

    async def _build_prompt(self, payload: AgentInput) -> str:
        runs_json = await gh.run_list(payload.repo, limit=10)
        try:
            runs = json.loads(runs_json)
        except json.JSONDecodeError:
            runs = []

        head_failures = [r for r in runs if r.get("headSha") == payload.sha
                         and r.get("conclusion") in {"failure", "cancelled"}]

        log_excerpts: list[str] = []
        for r in head_failures[:3]:
            try:
                log = await gh.run_view_log(payload.repo, r["databaseId"])
                log_excerpts.append(_keep_failures(log))
            except Exception:
                continue

        section = "\n\n".join(log_excerpts) or "(no failed runs)"
        return (
            f"{_SYSTEM_PROMPT}\n\n"
            f"=== HEAD SHA ===\n{payload.sha}\n\n"
            f"=== CI LOG EXCERPTS ===\n{section}\n"
        )


def _keep_failures(log: str, *, max_lines: int = 200) -> str:
    lines = [ln for ln in log.splitlines() if "FAIL" in ln or "Error" in ln or "error" in ln]
    return "\n".join(lines[-max_lines:])
