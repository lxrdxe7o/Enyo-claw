from __future__ import annotations

import json

from fastapi import FastAPI, Header, HTTPException, Request, Response, status

from app.config import get_settings
from app.hmac_validator import verify_signature
from app.models import parse_event


app = FastAPI(title="OpenClaw GitHub Org Monitor — Webhook")


@app.get("/healthz")
async def healthz() -> dict[str, str]:
    return {"status": "ok"}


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

    return Response(
        content=json.dumps(
            {
                "accepted": True,
                "event_type": x_github_event,
                "event": event.model_dump(),
            }
        ),
        status_code=status.HTTP_202_ACCEPTED,
        media_type="application/json",
    )
