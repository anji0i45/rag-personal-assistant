"""Verified notifications request a refresh. Never index incoming payloads."""
import hashlib
import hmac
import json
import os
import time
from threading import Lock

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request

from . import connections, workspaces

router = APIRouter()
recent = {}
lock = Lock()


def matches(actual, expected):
    return bool(expected and actual and actual.isascii() and hmac.compare_digest(actual, expected))


@router.post("/api/hooks/{provider}")
async def notify(provider: connections.Provider, request: Request, tasks: BackgroundTasks):
    if workspaces.accounts():
        raise HTTPException(404)
    headers = request.headers
    raw = await request.body()
    if provider == "drive":
        valid = matches(headers.get("x-goog-channel-id"), os.getenv("PETAL_DRIVE_CHANNEL_ID"))
        valid = valid and matches(headers.get("x-goog-channel-token"), os.getenv("PETAL_DRIVE_CHANNEL_TOKEN"))
        event = headers.get("x-goog-message-number")
    else:
        if provider == "slack":
            stamp = headers.get("x-slack-request-timestamp", "")
            if not stamp.isascii() or not stamp.isdigit() or len(stamp) > 12 or abs(time.time()-int(stamp)) > 300:
                raise HTTPException(403)
            secret = os.getenv("PETAL_SLACK_SIGNING_SECRET")
            payload = b"v0:" + stamp.encode() + b":" + raw
            prefix, header = "v0=", "x-slack-signature"
        else:
            secret = os.getenv("PETAL_NOTION_WEBHOOK_TOKEN")
            payload = raw
            prefix, header = "sha256=", "x-notion-signature"
        digest = hmac.new((secret or "").encode(), payload, hashlib.sha256).hexdigest()
        valid = secret and matches(headers.get(header), prefix + digest)
        event = digest
    if not valid or not event:
        raise HTTPException(403)
    if provider == "slack":
        data = json.loads(raw)
        if data.get("type") == "url_verification":
            return {"challenge": data.get("challenge")}
    with lock:
        now = time.monotonic()
        for key in list(recent):
            if recent[key] <= now:
                del recent[key]
        if (provider, event) in recent:
            return {"status": "duplicate"}
        if len(recent) >= 2048:
            raise HTTPException(429)
        recent[provider, event] = now + 600
    tasks.add_task(connections.sync, provider)
    return {"status": "accepted"}
