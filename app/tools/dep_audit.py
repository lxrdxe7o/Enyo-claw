from __future__ import annotations

import json
from dataclasses import dataclass

from app.tools.gh import _run as _generic_run


_run = _generic_run


@dataclass(frozen=True)
class DepFinding:
    package: str
    version: str
    severity: str
    description: str


_NPM_SEV = {
    "critical": "CRITICAL",
    "high": "HIGH",
    "moderate": "MEDIUM",
    "low": "LOW",
    "info": "LOW",
}


async def pip_audit_for_dir(path: str) -> list[DepFinding]:
    cmd = ["pip-audit", "--format=json", "--strict", "--progress-spinner=off",
           "-r", f"{path}/requirements.txt"]
    code, out, err = await _run(cmd)
    if code not in (0, 1):
        return []
    try:
        rows = json.loads(out or "[]")
    except json.JSONDecodeError:
        return []
    findings: list[DepFinding] = []
    for row in rows:
        for v in row.get("vulns", []):
            findings.append(
                DepFinding(
                    package=row.get("name", ""),
                    version=row.get("version", ""),
                    severity="HIGH",  # pip-audit doesn't expose severity
                    description=v.get("description", ""),
                )
            )
    return findings


async def npm_audit_for_dir(path: str) -> list[DepFinding]:
    cmd = ["npm", "audit", "--json", "--prefix", path]
    code, out, err = await _run(cmd)
    if code not in (0, 1):
        return []
    try:
        data = json.loads(out or "{}")
    except json.JSONDecodeError:
        return []
    findings: list[DepFinding] = []
    for name, info in (data.get("vulnerabilities") or {}).items():
        findings.append(
            DepFinding(
                package=name,
                version=info.get("range", ""),
                severity=_NPM_SEV.get((info.get("severity") or "").lower(), "MEDIUM"),
                description="; ".join(
                    v.get("title", "") for v in info.get("via", []) if isinstance(v, dict)
                ),
            )
        )
    return findings
