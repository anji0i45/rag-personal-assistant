"""Optional local workspaces. Each account has a private schema and random access key."""
import base64
import hashlib
import hmac
import json
import os
import re
from contextvars import ContextVar

from starlette.datastructures import Headers
from starlette.responses import JSONResponse

current = ContextVar("workspace", default="")


def accounts():
    raw = os.getenv("PETAL_WORKSPACES")
    if not raw:
        return {}
    values = json.loads(raw)
    if not isinstance(values, dict) or not values or not all(
        re.fullmatch("[a-z][a-z0-9_]{0,30}", user) and re.fullmatch("[a-f0-9]{64}", digest)
        for user, digest in values.items()
    ):
        raise ValueError("Expected workspace names mapped to SHA-256 digests of random keys.")
    return values


def select(connection, create=False):
    name = current.get()
    if not name:
        if accounts():
            raise RuntimeError("Missing workspace")
        return
    if name not in accounts():
        raise RuntimeError("Unknown workspace")
    schema = "petal_" + name
    if create:
        connection.execute(f"CREATE SCHEMA IF NOT EXISTS {schema}")
    connection.execute(f"SET search_path TO {schema}, public")
    if connection.execute("SELECT current_schema()").fetchone()[0] != schema:
        raise RuntimeError("Workspace unavailable")


def each(action):
    for user in accounts() or [""]:
        token = current.set(user)
        try:
            action()
        finally:
            current.reset(token)


class WorkspaceAuth:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["path"] == "/api/health" or not accounts():
            return await self.app(scope, receive, send)
        header = Headers(scope=scope).get("authorization", "")
        try:
            scheme, encoded = header.split(" ", 1)
            user, key = base64.b64decode(encoded, validate=True).decode().split(":", 1)
            expected = accounts().get(user)
            valid = scheme.lower() == "basic" and expected and hmac.compare_digest(
                hashlib.sha256(key.encode()).hexdigest(), expected)
        except ValueError:
            valid = False
        if not valid:
            return await JSONResponse({"detail": "Sign in to Petal."}, 401,
                headers={"WWW-Authenticate": 'Basic realm="Petal"'})(scope, receive, send)
        token = current.set(user)
        try:
            await self.app(scope, receive, send)
        finally:
            current.reset(token)
