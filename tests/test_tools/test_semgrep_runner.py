import json

import pytest

from app.tools import semgrep_runner as sg


pytestmark = pytest.mark.asyncio


SAMPLE = {
    "results": [
        {
            "check_id": "python.lang.security.audit.dangerous-eval",
            "path": "src/x.py",
            "start": {"line": 10},
            "end": {"line": 10},
            "extra": {
                "severity": "ERROR",
                "message": "eval() is dangerous",
            },
        },
        {
            "check_id": "generic.secrets.aws-api-key",
            "path": "src/x.py",
            "start": {"line": 22},
            "end": {"line": 22},
            "extra": {
                "severity": "WARNING",
                "message": "AWS API key detected",
            },
        },
    ]
}


async def test_run_semgrep_invokes_with_default_configs(monkeypatch):
    captured = {}

    async def fake_run(cmd, env=None):
        captured["cmd"] = cmd
        return 0, json.dumps(SAMPLE), ""

    monkeypatch.setattr(sg, "_run", fake_run)
    findings = await sg.run_semgrep(["src/x.py"])

    assert any("--config=p/ci" in part or part == "p/ci" for part in captured["cmd"])
    assert any("--config=p/secrets" in part or part == "p/secrets" for part in captured["cmd"])
    assert any("--config=p/python" in part or part == "p/python" for part in captured["cmd"])
    assert "--json" in captured["cmd"]
    assert findings[0].severity == "CRITICAL"  # ERROR -> CRITICAL
    assert findings[1].severity == "MEDIUM"  # WARNING -> MEDIUM


async def test_run_semgrep_returns_empty_for_no_paths():
    findings = await sg.run_semgrep([])
    assert findings == []


async def test_run_semgrep_handles_empty_results(monkeypatch):
    async def fake_run(cmd, env=None):
        return 0, json.dumps({"results": []}), ""
    monkeypatch.setattr(sg, "_run", fake_run)
    findings = await sg.run_semgrep(["src/x.py"])
    assert findings == []
