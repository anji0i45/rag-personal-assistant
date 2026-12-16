"""Exercise setup, OAuth, discovery, page content, search, and revocation without live credentials."""
from urllib.parse import urlsplit, parse_qs

import httpx
from fastapi.testclient import TestClient

from app import documents, providers
from app.main import app


def test_notion_shared_pages(tmp_path, monkeypatch):
    for key in ("PETAL_NOTION_ID", "PETAL_NOTION_SECRET", "PETAL_TOKEN_KEY", "PETAL_NOTION_REDIRECT"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setattr(documents, "DATABASE", tmp_path / "local.db")
    first, second, nested = "1"*32, "2"*32, "3"*32
    fetched = []
    removed = False

    def handle(request):
        path = request.url.path
        if path.endswith("oauth/token"):
            assert request.headers["Authorization"].startswith("Basic ")
            return httpx.Response(200, json={"access_token": "test-credential"})
        assert request.headers["Authorization"] == "Bearer test-credential"
        result = {"has_more": False, "results": []}
        if path.endswith("/search"):
            assert request.method == "POST" and b'"value":"page"' in request.content
            if b"start_cursor" in request.content:
                result["results"] = [{"object": "page", "id": second}]
            else:
                result.update(results=[{"object": "page", "id": first}], has_more=True, next_cursor="other")
        elif "/pages/" in path:
            if removed and first in path:
                return httpx.Response(404)
            title = "Networking notes" if first in path else "Team"
            result = {"last_edited_time": "2026-12-12", "properties": {
                "Name": {"type": "title", "title": [{"plain_text": title}]}}}
        elif "/blocks/" in path:
            fetched.append(path)
            data = "Jitter is variation in delay." if nested in path else "Summary"
            result["results"] = [{"type": "paragraph", "id": nested, "has_children": first in path,
                                  "paragraph": {"rich_text": [{"plain_text": data}]}}]
        else:
            raise AssertionError(path)
        return httpx.Response(200, json=result)

    monkeypatch.setattr(providers, "client", lambda: httpx.Client(transport=httpx.MockTransport(handle)))
    client = TestClient(app, base_url="http://localhost:8080", follow_redirects=False)
    start = "/api/connect/notion/start"
    assert client.post(start, json={}).status_code == 400
    res = client.post(start, json={"client_id": "example-id", "client_secret": "private-example"})
    assert "private-example" not in res.text
    url = urlsplit(res.json()["url"])
    assert url.hostname == "api.notion.com"
    params = parse_qs(url.query)
    assert params["redirect_uri"] == ["http://localhost:8080/api/connect/notion/callback"]
    assert params["client_id"] == ["example-id"]
    callback = client.get("/api/connect/notion/callback", params={"state": params["state"][0], "code": "mock"})
    assert callback.status_code == 303
    data = client.get("/api/connect").json()[-1]
    assert data["count"] == 2 and len(data["pages"]) == 2
    assert b"private-example" not in documents.DATABASE.read_bytes()
    hit = client.post("/api/search", json={"query": "jitter", "provider": "notion"}).json()[0]
    assert hit["original_url"].endswith(first) and "Jitter" in hit["passage"]
    assert len(fetched) == 3
    removed = True
    client.post("/api/connect/notion/sync")
    assert len(fetched) == 3
    assert client.get("/api/connect").json()[-1]["count"] == 1
    assert client.delete("/api/connect/notion").status_code == 204
    assert not client.get("/api/documents").json()


def test_unconnected_notion_request(tmp_path, monkeypatch):
    monkeypatch.setattr(documents, "DATABASE", tmp_path / "library.db")
    client = TestClient(app, base_url="http://localhost:8080")
    client.post("/api/documents", files={"file": ("sample.txt", b"An unrelated local file")})
    result = client.post("/api/chats", json={"query": "Check in Notion what information I have about jitter",
                                             "route_sources": True, "mode": "auto"}).json()["turns"][0]
    assert result["searched"] == "notion" and not result["sources"]
    assert "Connected apps" in result["answer"]
