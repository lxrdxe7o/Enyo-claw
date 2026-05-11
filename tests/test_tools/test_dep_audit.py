import json

import pytest

from app.tools import dep_audit


pytestmark = pytest.mark.asyncio


PIP_SAMPLE = json.dumps([
    {
        "name": "requests",
        "version": "2.20.0",
        "vulns": [
            {"id": "PYSEC-2018-0001", "fix_versions": ["2.20.1"],
             "description": "vuln A"},
        ],
    }
])

NPM_SAMPLE = json.dumps({
    "vulnerabilities": {
        "lodash": {
            "name": "lodash",
            "severity": "high",
            "via": [{"title": "Prototype pollution"}],
            "range": "<4.17.21",
        }
    }
})


async def test_pip_audit_parses(monkeypatch):
    async def fake_run(cmd, env=None):
        return 0, PIP_SAMPLE, ""
    monkeypatch.setattr(dep_audit, "_run", fake_run)
    findings = await dep_audit.pip_audit_for_dir("/tmp/x")
    assert findings[0].package == "requests"
    assert findings[0].severity in {"HIGH", "MEDIUM", "LOW", "CRITICAL"}


async def test_npm_audit_parses(monkeypatch):
    async def fake_run(cmd, env=None):
        return 0, NPM_SAMPLE, ""
    monkeypatch.setattr(dep_audit, "_run", fake_run)
    findings = await dep_audit.npm_audit_for_dir("/tmp/x")
    assert findings[0].package == "lodash"
    assert findings[0].severity == "HIGH"
