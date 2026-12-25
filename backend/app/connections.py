"""Selected resources per provider, single local Petal workspace."""
import hashlib
import json
import os
import secrets
import time
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from threading import Lock
from typing import Literal

import httpx
from apscheduler.schedulers.background import BackgroundScheduler
from cryptography.fernet import Fernet
from fastapi import APIRouter, BackgroundTasks, HTTPException, Request, Response
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field, SecretStr

from . import providers, documents, notion_pages, workspaces
from .documents import database, extract, MAX_BYTES
from .embeddings import INDEX_LOCK, MODEL, embed

Provider = Literal["drive", "slack", "notion"]
router = APIRouter(prefix="/api/connect")
LOCKS = {p: Lock() for p in providers.AUTH}
pending = {}
callback_lock = Lock()


class Target(BaseModel):
    client_id: str | None = None
    client_secret: SecretStr | None = None
    resource: str | None = Field(default=None, pattern=r"^[A-Za-z0-9_-]{3,180}$")


def cipher(provider=None):
    key = os.getenv("PETAL_TOKEN_KEY")
    if key or provider != "notion":
        return Fernet(os.environ["PETAL_TOKEN_KEY"].encode())
    # Local single-user fallback. Keep key material out of the DB and the repository.
    path = documents.DATA_DIR / ".notion.key"
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as file:
            file.write(Fernet.generate_key())
    return Fernet(path.read_bytes())


def configured(provider):
    try:
        if provider != "notion" or os.getenv("PETAL_TOKEN_KEY"):
            cipher()
    except (KeyError, ValueError):
        return False
    return bool(providers.config(provider, "ID") and providers.config(provider, "SECRET")
                and (provider != "slack" or providers.redirect(provider).startswith("https://")))


@router.get("")
def connections():
    with database() as db:
        result = []
        for p in LOCKS:
            row = db.execute("""SELECT resource, status, checked, retry_after FROM connections
                                WHERE provider=?""", (p,)).fetchone()
            count = db.execute("SELECT count(*) FROM source_items WHERE provider=?", (p,)).fetchone()[0]
            meta = {}
            if p == "notion":
                meta["redirect"] = providers.redirect(p)
                meta["pages"] = [dict(r) for r in db.execute("""
                    SELECT d.name, s.original_url FROM source_items s JOIN documents d
                    ON d.id=s.document_id WHERE s.provider='notion' ORDER BY d.name""")]
            result.append(dict(provider=p, configured=configured(p), count=count, **meta,
                               **(dict(row) if row else {"status": "disconnected"})))
        return result


@router.post("/{provider}/start")
def start(provider: Provider, target: Target, response: Response):
    credentials = None
    resource = target.resource
    if provider == "notion":
        resource = resource or notion_pages.SHARED
        if not configured(provider):
            key = (target.client_id or "").strip()
            secret = target.client_secret.get_secret_value().strip() if target.client_secret else ""
            if not key or not secret or len(key) > 200 or len(secret) > 512:
                raise HTTPException(400, "Enter the OAuth client ID and secret from Notion.")
            credentials = (key, secret)
    elif not resource:
        raise HTTPException(422, "Enter the resource ID.")
    elif not configured(provider):
        raise HTTPException(409, "Configure local OAuth credentials and encryption first.")
    state = secrets.token_urlsafe(32)
    with callback_lock:
        pending[workspaces.current.get(), provider] = (state, resource, time.monotonic() + 600, credentials)
    response.set_cookie("petal_" + provider, state, httponly=True, samesite="lax",
                        max_age=600, path=f"/api/connect/{provider}/callback")
    return {"url": providers.authorize(provider, state, credentials[0] if credentials else None)}


def purge(db, provider):
    db.execute("""DELETE FROM documents WHERE id IN
                  (SELECT document_id FROM source_items WHERE provider=?)""", (provider,))


@router.get("/{provider}/callback")
def callback(provider: Provider, request: Request, tasks: BackgroundTasks, state: str = "", code: str = ""):
    if not code:
        return RedirectResponse("/?connected=cancelled", status_code=303)
    with callback_lock:
        item = pending.get((workspaces.current.get(), provider))
        if (not item or time.monotonic() > item[2] or not state.isascii()
                or not secrets.compare_digest(item[0], state)
                or request.cookies.get("petal_" + provider) != state):
            raise HTTPException(403, "Invalid or expired sign-in. Connect again.")
        del pending[workspaces.current.get(), provider]
    try:
        with providers.client() as client:
            tokens = providers.exchange(client, provider, code, credentials=item[3])
        account = secrets.token_hex(16)
        blob = seal(tokens, provider, item[3])
    except Exception:
        raise HTTPException(502, "Authorization failed. Check the registered redirect and retry.") from None
    with LOCKS[provider], database() as db:
        purge(db, provider)
        db.execute("""INSERT INTO connections(provider,account,resource,secret,status)
                      VALUES(?,?,?,?,'queued') ON CONFLICT(provider) DO UPDATE SET
                      account=excluded.account, resource=excluded.resource, secret=excluded.secret,
                      status='queued', checked=NULL, retry_after=0""", (provider, account, item[1], blob))
    tasks.add_task(sync, provider)
    return RedirectResponse("/?connected=" + provider, status_code=303,
                            headers={"Referrer-Policy": "no-referrer"})


def seal(tokens, provider=None, credentials=None):
    return cipher(provider).encrypt(json.dumps({
        "credentials": credentials,
        "access": tokens["access_token"], "refresh": tokens.get("refresh_token"),
        "expires": time.time() + int(tokens.get("expires_in", 3600)) if tokens.get("expires_in") else 0
    }).encode())


def fetch(row, previous):
    p = row["provider"]
    token = json.loads(cipher(p).decrypt(row["secret"]))
    with providers.client() as client:
        if token["expires"] and token["expires"] < time.time() + 90:
            if not token["refresh"]:
                raise ValueError("Reconnect")
            fresh = providers.exchange(client, p, token["refresh"], refresh=True, credentials=token.get("credentials"))
            fresh.setdefault("refresh_token", token["refresh"])
            with database() as db:
                db.execute("UPDATE connections SET secret=? WHERE provider=?", (seal(fresh, p, token.get("credentials")), p))
            token["access"] = fresh["access_token"]
        client.headers["Authorization"] = "Bearer " + token["access"]
        return providers.READ[p](client, row["resource"], previous)


def store(row, items, previous):
    p = row["provider"]
    stamp = datetime.now(timezone.utc).isoformat()
    prepared = []
    for item in items or []:
        if previous.get(item.key) == item.revision:
            continue
        if len(item.content) > MAX_BYTES:
            raise ValueError("File too large")
        pages = extract(item.name, item.content)
        with INDEX_LOCK:
            chunks = list(embed(pages))
        if not chunks:
            raise ValueError("Empty content")
        # Independent source IDs keep deletion from touching identical personal uploads.
        key = json.dumps([p, row["account"], item.key, item.revision]).encode()
        prepared.append((hashlib.sha256(key).hexdigest(), item, pages, chunks))
    with database() as db:
        if items is not None:
            unchanged = {i.key for i in items if previous.get(i.key) == i.revision}
            for key in previous.keys() - unchanged:
                db.execute("""DELETE FROM documents WHERE id IN (SELECT document_id FROM source_items
                              WHERE provider=? AND external_id=?)""", (p, key))
        for doc, item, pages, chunks in prepared:
            db.execute("INSERT INTO documents VALUES(?,?,?,?,?,?)",
                       (doc, item.name, len(item.content), len(pages), json.dumps(pages), item.content))
            db.execute("INSERT INTO source_items VALUES(?,?,?,?,?,?,?,?)",
                       (p, row["account"], item.key, doc, item.url, item.revision, item.modified, stamp))
            db.insert_chunks(
                           ((doc, n, page, passage, vector, MODEL)
                            for n, (page, passage, vector) in enumerate(chunks)))
        db.execute("UPDATE source_items SET synced_at=? WHERE provider=?", (stamp, p))
        db.execute("UPDATE connections SET status='ready',checked=?,retry_after=0 WHERE provider=?",
                   (stamp, p))


def sync(provider):
    lock = LOCKS[provider]
    if not lock.acquire(blocking=False):
        return
    try:
        with database() as db:
            row = db.execute("SELECT * FROM connections WHERE provider=?", (provider,)).fetchone()
            if not row or row["retry_after"] > time.time():
                return
            previous = {item["external_id"]: item["revision"] for item in db.execute(
                "SELECT external_id,revision FROM source_items WHERE provider=?", (provider,))}
            db.execute("UPDATE connections SET status='syncing' WHERE provider=?", (provider,))
        try:
            store(row, fetch(row, previous), previous)
        except Exception as exc:
            # No cached search access after a failed permission check. Never log tokens or URLs.
            delay, status = 60, "sync failed"
            if isinstance(exc, httpx.HTTPStatusError):
                code = exc.response.status_code
                if code == 429:
                    value = exc.response.headers.get("Retry-After", "")
                    delay = max(60, int(value)) if value.isdecimal() and len(value) < 9 else 300
                    status = "rate limited"
                elif code in (401, 403, 404):
                    status = "check access"
            with database() as db:
                purge(db, provider)
                db.execute("UPDATE connections SET status=?, retry_after=? WHERE provider=?",
                           (status, time.time() + delay, provider))
    finally:
        lock.release()


@router.post("/{provider}/sync", status_code=202)
def trigger(provider: Provider, tasks: BackgroundTasks):
    with database() as db:
        row = db.execute("SELECT retry_after FROM connections WHERE provider=?", (provider,)).fetchone()
        if not row:
            raise HTTPException(404, "Connect this service first.")
        if row[0] > time.time():
            raise HTTPException(429, "Please wait for the retry interval.")
    tasks.add_task(sync, provider)
    return {"status": "queued"}


@router.delete("/{provider}", status_code=204)
def disconnect(provider: Provider):
    with callback_lock:
        pending.pop((workspaces.current.get(), provider), None)
    with LOCKS[provider], database() as db:
        purge(db, provider)
        db.execute("DELETE FROM connections WHERE provider=?", (provider,))


def scheduled():
    for p in LOCKS:
        sync(p)


@asynccontextmanager
async def lifespan(app):
    from . import postgres
    def initialize():
        with postgres.connect(postgres.dsn()) as connection:
            connection.execute("CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA public")
            workspaces.select(connection, create=True)
            postgres.initialize(connection)
    workspaces.each(initialize)
    scheduler = BackgroundScheduler(timezone="UTC")
    scheduler.add_job(workspaces.each, args=[scheduled], trigger="interval", minutes=15, max_instances=1, coalesce=True,
                      next_run_time=datetime.now(timezone.utc))
    from .jobs import process_one
    scheduler.add_job(workspaces.each, args=[process_one], trigger="interval", seconds=2, max_instances=1, coalesce=True)
    scheduler.start()
    try:
        yield
    finally:
        scheduler.shutdown(wait=True)
