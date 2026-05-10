import hashlib
import hmac
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.webhook import app


FIXTURES = Path(__file__).parent / "fixtures"
SECRET = "test-webhook-secret"


def _sig(body: bytes) -> str:
    return "sha256=" + hmac.new(SECRET.encode(), body, hashlib.sha256).hexdigest()


class _NoopOrch:
    async def process_pr(self, payload, *, loc):
        return {}


class _NoopActor:
    async def comment(self, repo, pr, *, body): pass
    async def add_label(self, repo, pr, label): pass
    async def request_review(self, repo, pr, reviewers): pass
    async def status_set(self, repo, sha, *, state, description, context): pass


@pytest.fixture(autouse=True)
def _patch_orch_actor(monkeypatch):
    from app import webhook as wh
    monkeypatch.setattr(wh, "_make_orchestrator", lambda: _NoopOrch())
    monkeypatch.setattr(wh, "_make_actor", lambda: _NoopActor())


@pytest.fixture
def client():
    from app.config import get_settings
    get_settings.cache_clear()
    return TestClient(app)


def test_health_endpoint(client):
    r = client.get("/healthz")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


def test_webhook_pull_request_opened_accepted(client):
    body = (FIXTURES / "pull_request.opened.json").read_bytes()
    r = client.post(
        "/webhook",
        content=body,
        headers={
            "X-GitHub-Event": "pull_request",
            "X-Hub-Signature-256": _sig(body),
            "Content-Type": "application/json",
        },
    )
    assert r.status_code == 202
    body_json = r.json()
    assert body_json["accepted"] is True
    assert body_json["event"]["head_sha"] == "deadbeef0001"


def test_webhook_rejects_bad_signature(client):
    body = (FIXTURES / "pull_request.opened.json").read_bytes()
    r = client.post(
        "/webhook",
        content=body,
        headers={
            "X-GitHub-Event": "pull_request",
            "X-Hub-Signature-256": "sha256=" + "0" * 64,
            "Content-Type": "application/json",
        },
    )
    assert r.status_code == 401


def test_webhook_rejects_missing_signature(client):
    body = (FIXTURES / "push.json").read_bytes()
    r = client.post(
        "/webhook",
        content=body,
        headers={
            "X-GitHub-Event": "push",
            "Content-Type": "application/json",
        },
    )
    assert r.status_code == 401


def test_webhook_ignored_event_returns_204(client):
    body = json.dumps({"action": "labeled"}).encode()
    r = client.post(
        "/webhook",
        content=body,
        headers={
            "X-GitHub-Event": "issues",
            "X-Hub-Signature-256": _sig(body),
            "Content-Type": "application/json",
        },
    )
    assert r.status_code == 204


def test_webhook_invokes_orchestrator_for_pr_opened(monkeypatch, client):
    body = (FIXTURES / "pull_request.opened.json").read_bytes()

    captured = {}

    class _FakeOrch:
        async def process_pr(self, payload, *, loc):
            captured["payload"] = payload
            captured["loc"] = loc
            return {"security": {"severity": "LOW", "findings": []}}

    actor_calls = []

    class _FakeActor:
        async def comment(self, repo, pr, *, body): actor_calls.append(("c", repo, pr))
        async def add_label(self, repo, pr, label): actor_calls.append(("l", repo, pr, label))
        async def request_review(self, repo, pr, reviewers): pass
        async def status_set(self, repo, sha, *, state, description, context): pass

    from app import webhook as wh
    monkeypatch.setattr(wh, "_make_orchestrator", lambda: _FakeOrch())
    monkeypatch.setattr(wh, "_make_actor", lambda: _FakeActor())

    r = client.post(
        "/webhook",
        content=body,
        headers={
            "X-GitHub-Event": "pull_request",
            "X-Hub-Signature-256": _sig(body),
            "Content-Type": "application/json",
        },
    )

    assert r.status_code == 202
    assert captured["payload"].sha == "deadbeef0001"
    assert captured["payload"].pr_number == 42
    assert captured["loc"] == 128  # additions + deletions
    assert any(c[0] == "c" for c in actor_calls)


def test_webhook_pr_labeled_action_returns_204(client):
    raw = json.loads((FIXTURES / "pull_request.opened.json").read_text())
    raw["action"] = "labeled"
    body = json.dumps(raw).encode()
    r = client.post(
        "/webhook",
        content=body,
        headers={
            "X-GitHub-Event": "pull_request",
            "X-Hub-Signature-256": _sig(body),
            "Content-Type": "application/json",
        },
    )
    assert r.status_code == 204
