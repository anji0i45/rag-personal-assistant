import logging
from time import perf_counter

from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import JSONResponse

from .documents import MAX_BYTES

LOG = logging.getLogger("uvicorn.error")
ORIGINS = {f"http://{host}:{port}" for host in ("localhost", "127.0.0.1")
           for port in (5173, 8000, 8080)}


class LocalRequests:
    """Bound the full request before FastAPI parses JSON or multipart data."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        start = perf_counter()
        headers = Headers(scope=scope)

        async def reply(message):
            if message["type"] == "http.response.start":
                out = MutableHeaders(scope=message)
                out["Referrer-Policy"] = "no-referrer"
                out["Cache-Control"] = "no-store"
                out["X-Content-Type-Options"] = "nosniff"
                out["X-Frame-Options"] = "DENY"
                route = getattr(scope.get("route"), "path", "unmatched")
                LOG.info("Petal %s %s %s %.0fms", scope["method"], route,
                         message["status"], (perf_counter() - start) * 1000)
            await send(message)

        async def reject(code, detail):
            await JSONResponse({"detail": detail}, status_code=code)(scope, receive, reply)

        callback = scope["method"] == "GET" and scope["path"] in {
            f"/api/connect/{provider}/callback" for provider in ("drive", "slack", "notion")}
        # OAuth redirects retain cross-site fetch metadata through the final navigation.
        # Only serve the public app shell here. API reads, writes and frames stay guarded.
        home = (scope["method"] == "GET" and scope["path"] == "/"
                and headers.get("sec-fetch-mode") == "navigate"
                and headers.get("sec-fetch-dest") == "document")
        if not (callback or home) and (any(origin not in ORIGINS for origin in headers.getlist("origin"))
                or headers.get("sec-fetch-site") in {"cross-site", "same-site"}):
            return await reject(403, "Open Petal on its local address.")
        upload = scope["method"] == "POST" and scope["path"] == "/api/documents"
        limit = MAX_BYTES + 65536 if upload else 32768
        size = headers.get("content-length", "0")
        if not size.isdecimal() or len(size) > 12 or int(size) > limit:
            return await reject(413, "Request too large.")
        body = bytearray()
        while True:
            event = await receive()
            if event["type"] == "http.disconnect":
                return
            if len(body) + len(event["body"]) > limit:
                return await reject(413, "Request too large.")
            body.extend(event["body"])
            if not event.get("more_body"):
                break

        async def replay():
            nonlocal body
            if body is None:
                return await receive()
            data, body = bytes(body), None
            return {"type": "http.request", "body": data, "more_body": False}

        await self.app(scope, replay, reply)
