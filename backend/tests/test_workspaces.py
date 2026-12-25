import hashlib
import hmac
import json
import time
from uuid import uuid4

from fastapi.testclient import TestClient

from app import connections, postgres, workspaces
from app.main import app

client = TestClient(app, base_url="http://localhost:8080")


def test_private_library(monkeypatch):
    users = ["user_" + uuid4().hex[:12] for _ in range(2)]
    monkeypatch.setenv("PETAL_WORKSPACES", json.dumps({
        name: hashlib.sha256(name.encode()).hexdigest() for name in users}))
    def setup():
        with postgres.connect(postgres.dsn()) as conn:
            workspaces.select(conn, create=True)
            postgres.initialize(conn)
    try:
        workspaces.each(setup)
        path = "/api/documents"
        assert client.get(path).status_code == 401
        assert client.get(path, auth=(users[0], "bad")).status_code == 401
        a, b = [(name, name) for name in users]
        result = client.post(path, files={"file": ("plan.txt", b"private plan")}, auth=a)
        assert result.status_code == 201
        assert len(client.get(path, auth=a).json()) == 1
        assert client.get(path, auth=b).json() == []
        assert client.get(path + "/" + result.json()["id"], auth=b).status_code == 404
        assert client.post("/api/search", json={"query": "private"}, auth=b).json() == []
    finally:
        with postgres.connect(postgres.dsn()) as conn:
            for user in users:
                conn.execute(f"DROP SCHEMA IF EXISTS petal_{user} CASCADE")


def test_notifications(monkeypatch):
    calls = []
    monkeypatch.setattr(connections, "sync", calls.append)
    raw = b'{"type":"event_callback"}'
    stamp = str(int(time.time()))
    monkeypatch.setenv("PETAL_SLACK_SIGNING_SECRET", "test")
    monkeypatch.setenv("PETAL_NOTION_WEBHOOK_TOKEN", "test")
    monkeypatch.setenv("PETAL_DRIVE_CHANNEL_TOKEN", "test")
    monkeypatch.setenv("PETAL_DRIVE_CHANNEL_ID", "abc")
    def sign(data):
        return hmac.new(b"test", data, hashlib.sha256).hexdigest()
    for provider, headers in {
        "notion": {"X-Notion-Signature": "sha256=" + sign(raw)},
        "drive": {"X-Goog-Channel-ID": "abc", "X-Goog-Channel-Token": "test",
                  "X-Goog-Message-Number": "3"},
        "slack": {"X-Slack-Request-Timestamp": stamp,
                  "X-Slack-Signature": "v0=" + sign(b"v0:" + stamp.encode() + b":" + raw)}
    }.items():
        path = "/api/hooks/" + provider
        assert client.post(path, content=raw).status_code == 403
        assert client.post(path, content=raw, headers=headers).status_code == 200
        assert client.post(path, content=raw, headers=headers).json()["status"] == "duplicate"
    assert calls == ["notion", "drive", "slack"]
