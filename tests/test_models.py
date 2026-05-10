import json
from pathlib import Path

import pytest

from app.models import (
    PullRequestEvent,
    PushEvent,
    CheckRunEvent,
    parse_event,
)


FIXTURES = Path(__file__).parent / "fixtures"


def _load(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text())


def test_parse_pull_request_opened():
    event = parse_event("pull_request", _load("pull_request.opened.json"))
    assert isinstance(event, PullRequestEvent)
    assert event.action == "opened"
    assert event.number == 42
    assert event.head_sha == "deadbeef0001"
    assert event.base_sha == "cafebabe0001"
    assert event.repo_full_name == "openclaw/example"
    assert event.additions == 120
    assert event.deletions == 8


def test_parse_push():
    event = parse_event("push", _load("push.json"))
    assert isinstance(event, PushEvent)
    assert event.ref == "refs/heads/main"
    assert event.after_sha == "facefeed0001"
    assert event.repo_full_name == "openclaw/example"


def test_parse_check_run_completed():
    event = parse_event("check_run", _load("check_run.completed.json"))
    assert isinstance(event, CheckRunEvent)
    assert event.action == "completed"
    assert event.head_sha == "deadbeef0001"
    assert event.conclusion == "failure"


def test_parse_unknown_event_returns_none():
    assert parse_event("issues", {"action": "opened"}) is None


def test_parse_pull_request_ignored_action_returns_none():
    payload = _load("pull_request.opened.json")
    payload["action"] = "labeled"
    assert parse_event("pull_request", payload) is None
