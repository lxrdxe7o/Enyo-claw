import hashlib
import hmac
import json
import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient


pytestmark = pytest.mark.e2e


@pytest.mark.skipif(os.environ.get("RUN_E2E") != "1", reason="set RUN_E2E=1 to run")
def test_full_pull_request_flow(monkeypatch, tmp_path):
    # Force every external side-effect into a recorder.
    monkeypatch.setenv("SQLITE_PATH", str(tmp_path / "e2e.db"))
    monkeypatch.setenv("LLM_RETRY_BASE_SECONDS", "0")

    from app import webhook as wh

    captured: dict = {}

    class _Orch:
        async def process_pr(self, payload, *, loc):
            captured["payload"] = payload
            captured["loc"] = loc
            return {
                "security": {"severity": "LOW", "findings": []},
                "breaking": {"breaking_surfaces": []},
                "regression": {"new_failures": []},
                "triage": {"labels": ["size/M"], "reviewers": []},
            }

    class _Actor:
        def __init__(self): self.events = []
        async def comment(self, repo, pr, *, body): self.events.append(("c", body[:30]))
        async def add_label(self, repo, pr, label): self.events.append(("l", label))
        async def request_review(self, repo, pr, reviewers): self.events.append(("r", reviewers))
        async def status_set(self, repo, sha, *, state, description, context):
            self.events.append(("s", state, context))

    actor = _Actor()
    monkeypatch.setattr(wh, "_make_orchestrator", lambda: _Orch())
    monkeypatch.setattr(wh, "_make_actor", lambda: actor)

    body = (Path(__file__).parent / "fixtures/pull_request.opened.json").read_bytes()
    secret = os.environ["GITHUB_WEBHOOK_SECRET"]
    sig = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()

    with TestClient(wh.app) as client:
        r = client.post(
            "/webhook",
            content=body,
            headers={
                "X-GitHub-Event": "pull_request",
                "X-Hub-Signature-256": sig,
                "Content-Type": "application/json",
            },
        )
    assert r.status_code == 202
    assert captured["payload"].pr_number == 42
    assert any(e[0] == "c" for e in actor.events)
    assert ("l", "size/M") in actor.events
