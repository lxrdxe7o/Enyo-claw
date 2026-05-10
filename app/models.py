from __future__ import annotations

from typing import Any, Optional, Union

from pydantic import BaseModel, ConfigDict, Field


_PR_ALLOWED_ACTIONS = {"opened", "synchronize", "reopened"}


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra="ignore")


class PullRequestEvent(_StrictModel):
    action: str
    number: int
    head_sha: str
    base_sha: str
    repo_full_name: str
    title: str
    author: str
    draft: bool
    additions: int
    deletions: int


class PushEvent(_StrictModel):
    ref: str
    before_sha: str
    after_sha: str
    repo_full_name: str
    pusher: str


class CheckRunEvent(_StrictModel):
    action: str
    head_sha: str
    name: str
    status: str
    conclusion: Optional[str]
    repo_full_name: str


Event = Union[PullRequestEvent, PushEvent, CheckRunEvent]


def parse_event(event_type: str, payload: dict[str, Any]) -> Optional[Event]:
    if event_type == "pull_request":
        action = payload.get("action")
        if action not in _PR_ALLOWED_ACTIONS:
            return None
        pr = payload.get("pull_request", {})
        repo = payload.get("repository", {})
        return PullRequestEvent(
            action=action,
            number=pr.get("number"),
            head_sha=pr.get("head", {}).get("sha", ""),
            base_sha=pr.get("base", {}).get("sha", ""),
            repo_full_name=repo.get("full_name", ""),
            title=pr.get("title", ""),
            author=(pr.get("user") or {}).get("login", ""),
            draft=pr.get("draft", False),
            additions=pr.get("additions", 0),
            deletions=pr.get("deletions", 0),
        )

    if event_type == "push":
        repo = payload.get("repository", {})
        return PushEvent(
            ref=payload.get("ref", ""),
            before_sha=payload.get("before", ""),
            after_sha=payload.get("after", ""),
            repo_full_name=repo.get("full_name", ""),
            pusher=(payload.get("pusher") or {}).get("name", ""),
        )

    if event_type == "check_run":
        cr = payload.get("check_run", {})
        repo = payload.get("repository", {})
        return CheckRunEvent(
            action=payload.get("action", ""),
            head_sha=cr.get("head_sha", ""),
            name=cr.get("name", ""),
            status=cr.get("status", ""),
            conclusion=cr.get("conclusion"),
            repo_full_name=repo.get("full_name", ""),
        )

    return None
