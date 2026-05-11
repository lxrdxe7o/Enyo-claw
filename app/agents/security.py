from __future__ import annotations

from app.agents.base import AgentInput, BaseAgent
from app.llm.router import TaskKind
from app.tools import gh, semgrep_runner


_SYSTEM_PROMPT = (
    "You are the security analysis agent for a GitHub org. On every PR diff you receive: "
    "1. Scan for hardcoded secrets (API keys, tokens, passwords). "
    "2. Identify OWASP Top-10 patterns: SQLi, XSS, path traversal, insecure deserialization. "
    "3. Flag dependency vulnerabilities from npm audit / pip-audit diff output. "
    "4. Severity: CRITICAL (block merge) | HIGH | MEDIUM | LOW. "
    "Output ONLY structured JSON: "
    '{"severity":"CRITICAL|HIGH|MEDIUM|LOW","findings":[{"line":int,"description":"...","severity":"..."}]}'
    " Never output prose. Never hallucinate line numbers."
)


class SecurityAgent(BaseAgent):
    name = "security"
    task = TaskKind.SECURITY

    async def _build_prompt(self, payload: AgentInput) -> str:
        diff = await gh.pr_diff(payload.repo, payload.pr_number)
        sg_findings = await semgrep_runner.run_semgrep(_paths_from_diff(diff))

        sg_section = "\n".join(
            f"- [{f.severity}] {f.path}:{f.line} {f.message}" for f in sg_findings
        ) or "(no semgrep findings)"

        return (
            f"{_SYSTEM_PROMPT}\n\n"
            f"=== PR DIFF ===\n{diff}\n\n"
            f"=== SEMGREP FINDINGS ===\n{sg_section}\n"
        )


def _paths_from_diff(diff_text: str) -> list[str]:
    paths: list[str] = []
    for line in diff_text.splitlines():
        if line.startswith("+++ b/"):
            paths.append(line[len("+++ b/"):].strip())
    return paths
