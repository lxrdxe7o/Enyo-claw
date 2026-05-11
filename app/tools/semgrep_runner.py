from __future__ import annotations

import json
from dataclasses import dataclass

from app.tools.gh import _run as _generic_run


_run = _generic_run  # exported for monkeypatching in tests


_SEVERITY_MAP = {
    "ERROR": "CRITICAL",
    "WARNING": "MEDIUM",
    "INFO": "LOW",
}


@dataclass(frozen=True)
class SemgrepFinding:
    check_id: str
    path: str
    line: int
    severity: str  # CRITICAL / HIGH / MEDIUM / LOW
    message: str


def _map_severity(raw: str) -> str:
    return _SEVERITY_MAP.get((raw or "").upper(), "LOW")


async def run_semgrep(paths: list[str]) -> list[SemgrepFinding]:
    if not paths:
        return []
    cmd = [
        "semgrep",
        "--config=p/ci",
        "--config=p/secrets",
        "--config=p/python",
        "--json",
        "--quiet",
        "--disable-version-check",
        *paths,
    ]
    code, out, err = await _run(cmd)
    if code not in (0, 1):  # 1 = findings present, treated as success by us
        raise RuntimeError(f"semgrep failed (exit {code}): {err}")
    try:
        data = json.loads(out or "{}")
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"semgrep emitted non-JSON output: {exc}") from exc
    findings: list[SemgrepFinding] = []
    for r in data.get("results", []):
        findings.append(
            SemgrepFinding(
                check_id=r.get("check_id", ""),
                path=r.get("path", ""),
                line=r.get("start", {}).get("line", 0),
                severity=_map_severity(r.get("extra", {}).get("severity", "")),
                message=r.get("extra", {}).get("message", ""),
            )
        )
    return findings
