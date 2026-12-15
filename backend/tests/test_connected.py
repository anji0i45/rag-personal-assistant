import time
from urllib.parse import parse_qs, urlsplit

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from app import connections, documents, providers
from app.main import app
from app.routing import routed
from app.search import SearchRequest, search
from workspace_fixture import Workspace


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    world = Workspace()
    monkeypatch.setattr(documents, "DATABASE", tmp_path / "test.db")
    monkeypatch.setattr(providers, "client", world.client)
    monkeypatch.setenv("PETAL_TOKEN_KEY", Fernet.generate_key().decode())
    for p in providers.AUTH:
        monkeypatch.setenv(f"PETAL_{p.upper()}_ID", "app")
        monkeypatch.setenv(f"PETAL_{p.upper()}_SECRET", "private")
    monkeypatch.setenv("PETAL_SLACK_REDIRECT", "https://127.0.0.1:8080/api/connect/slack/callback")
    client = TestClient(app, base_url="http://127.0.0.1:8080", follow_redirects=False)
    return world, client


def connect(client, p):
    path = "/api/connect/" + p
    url = client.post(path + "/start", json={"resource": "ABC123"}).json()["url"]
    assert "private" not in url
    state = parse_qs(urlsplit(url).query)["state"][0]
    def finish(value):
        return client.get(path + "/callback", params={"state": value, "code": "abc"},
                          headers={"sec-fetch-site": "cross-site"})
    assert finish("wrong").status_code == 403
    assert finish(state).status_code == 303
    assert finish(state).status_code == 403


def test_three_providers_and_scope(workspace):
    world, client = workspace
    for p in providers.AUTH:
        connect(client, p)
    assert all(s["count"] == 1 for s in client.get("/api/connect").json())
    assert "private" not in client.get("/api/connect").text
    with documents.database() as db:
        assert all(b"test-only" not in r[0] for r in db.execute("SELECT secret FROM connections"))
    result = routed(SearchRequest(query="Compare the launch plan and Slack discussion"))
    assert set(result["checked"]) == set(providers.AUTH)
    assert len({hit["original_url"] for hit in result["hits"]}) == 3
    q = SearchRequest(query="launch plan", provider="slack")
    assert {r["provider"] for r in routed(q)["hits"]} == {"slack"}
    assert client.delete("/api/connect/slack").status_code == 204
    assert not search(q)
    assert len(client.get("/api/documents").json()) == 2


def test_change_and_permission_loss(workspace):
    world, client = workspace
    connect(client, "drive")
    connections.sync("drive")
    assert world.downloads == 1
    world.revision += 1
    connections.sync("drive")
    hits = search(SearchRequest(query="Atlas date"))
    assert len(hits) == 1 and "28 January" in hits[0]["passage"]
    world.blocked = True
    connections.sync("drive")
    assert not search(SearchRequest(query="Atlas"))
    assert client.get("/api/connect").json()[0]["status"] == "check access"


def test_rate_limit_and_retry(workspace):
    world, client = workspace
    world.unavailable = True
    connect(client, "drive")
    row = client.get("/api/connect").json()[0]
    assert row["retry_after"] > time.time() + 100
    assert client.post("/api/connect/drive/sync").status_code == 429
    assert client.post("/api/connect/drive/start", json={"resource": "../secret"}).status_code == 422

def test_compound_answer_citations_and_scope(workspace, monkeypatch):
    from app import answers
    _, client = workspace
    connect(client, "drive")
    connect(client, "slack")

    def model(query, passages, history):
        quote = next(t for t in passages if ("delayed" in t) == ("Why" in query))
        return answers.Draft(answer=quote, quotes=[quote])

    monkeypatch.setattr(answers, "generate", model)
    question = {"query": "Why was the launch delayed and what is the date?", "route_sources": True}
    turn = client.post("/api/chats", json=question).json()["turns"][0]
    assert {s["provider"] for s in turn["sources"]} == {"drive", "slack"}
    assert all(s["original_url"].startswith("https://") for s in turn["sources"])
    assert "payment" in turn["answer"] and "January" in turn["answer"]
    assert turn["searched"] == "drive, slack"


def test_index_removed_on_provider_delete(workspace, monkeypatch):
    _, client = workspace
    connect(client, "drive")
    monkeypatch.setattr(connections, "fetch", lambda *_: [])
    connections.sync("drive")
    assert not client.get("/api/documents").json()
    assert not search(SearchRequest(query="Atlas", provider="drive"))

def test_refresh_and_new_access_token(workspace, monkeypatch):
    _, client = workspace
    connect(client, "drive")
    expired = connections.seal({"access_token": "expired", "refresh_token": "refresh", "expires_in": 1})
    with documents.database() as db:
        db.execute("UPDATE connections SET secret=?", (expired,))
    connections.sync("drive")
    assert client.get("/api/connect").json()[0]["status"] == "ready"
    with documents.database() as db:
        assert db.execute("SELECT secret FROM connections").fetchone()[0] != expired


def test_weak_route_broadens_once(workspace, monkeypatch):
    from app import routing
    _, client = workspace
    connect(client, "drive")
    connect(client, "slack")
    monkeypatch.setattr(routing, "search", lambda req: [])
    assert routed(SearchRequest(query="Drive"))["checked"] == ["drive", "slack"]
    assert routed(SearchRequest(query="Drive", provider="drive"))["checked"] == ["drive"]
