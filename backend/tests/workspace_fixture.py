"""Fictional HTTP responses. The app still parses, indexes, routes and generates normally."""
import httpx


class Workspace:
    revision = 1
    blocked = False
    unavailable = False
    downloads = 0

    def request(self, req):
        path = req.url.path
        if path.endswith(("oauth.v2.access", "/token")):
            return httpx.Response(200, json={"access_token": "test-only-private-value"})
        assert req.headers["Authorization"] == "Bearer test-only-private-value"
        if self.blocked:
            return httpx.Response(403)
        if self.unavailable:
            return httpx.Response(429, headers={"Retry-After": "120"})
        if path.startswith("/drive/v3/files/"):
            if req.url.params.get("alt") == "media":
                self.downloads += 1
                date = "25 January 2027" if self.revision == 1 else "28 January 2027"
                return httpx.Response(200, content=f"The approved Atlas launch date is {date}.".encode())
            return httpx.Response(200, json={
                "name": "Atlas release plan.txt", "version": str(self.revision), "mimeType": "text/plain",
                "modifiedTime": "2026-12-14T08:00:00Z", "capabilities": {"canDownload": True}})
        if path.endswith("conversations.history"):
            return httpx.Response(200, json={"ok": True, "messages": [
                {"ts": "1797206400.000001", "text": "The Atlas launch was delayed because payment tests failed."}]})
        if "/pages/" in path:
            return httpx.Response(200, json={"properties": {}, "last_edited_time": "2026-12-14T08:00:00Z"})
        assert path.endswith("/children")
        return httpx.Response(200, json={"has_more": False, "results": [
            {"type": "paragraph", "paragraph": {"rich_text": [
                {"plain_text": "Atlas release policy requires approval from the QA lead."}]}}]})

    def client(self):
        return httpx.Client(transport=httpx.MockTransport(self.request))
