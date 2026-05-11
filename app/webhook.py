from __future__ import annotations

import json

from fastapi import FastAPI, Header, HTTPException, Request, Response, status
from fastapi.responses import JSONResponse

from app.agents.base import AgentInput
from app.config import get_settings
from app.hmac_validator import verify_signature
from app.models import PullRequestEvent, parse_event
from app.output_actions import GhActor, dispatch
from app.store.db import init_db
from app.store.verdicts import VerdictStore
from app.llm.router import LLMRouter
from app.orchestrator import Orchestrator


app = FastAPI(title="OpenClaw GitHub Org Monitor — Webhook")


def _make_orchestrator() -> Orchestrator:
    s = get_settings()
    store = VerdictStore(s.sqlite_path, ttl_seconds=s.dedup_ttl_seconds)
    router = LLMRouter.default()
    return Orchestrator(store=store, router=router)


def _make_actor():
    return GhActor()


@app.on_event("startup")
async def _startup() -> None:
    s = get_settings()
    await init_db(s.sqlite_path)


@app.get("/healthz")
async def healthz() -> dict[str, str]:
    return {"status": "ok"}


async def _process_pull_request(event: PullRequestEvent) -> None:
    orch = _make_orchestrator()
    actor = _make_actor()
    payload = AgentInput(sha=event.head_sha, repo=event.repo_full_name, pr_number=event.number)
    verdicts = await orch.process_pr(payload, loc=event.additions + event.deletions)
    await dispatch(
        actor,
        repo=event.repo_full_name,
        pr=event.number,
        sha=event.head_sha,
        verdicts=verdicts,
    )


@app.post("/webhook")
async def webhook(
    request: Request,
    x_github_event: str = Header(default=""),
    x_hub_signature_256: str = Header(default=""),
):
    settings = get_settings()
    body = await request.body()

    if not verify_signature(body, x_hub_signature_256, settings.github_webhook_secret):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="bad signature")

    try:
        payload = json.loads(body or b"{}")
    except json.JSONDecodeError:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="invalid JSON")

    event = parse_event(x_github_event, payload)
    if event is None:
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    if isinstance(event, PullRequestEvent):
        await _process_pull_request(event)

    return JSONResponse(
        content={
            "accepted": True,
            "event_type": x_github_event,
            "event": event.model_dump(),
        },
        status_code=status.HTTP_202_ACCEPTED,
    )
