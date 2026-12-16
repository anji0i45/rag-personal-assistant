import asyncio
import json

import httpx

from app import answers, documents
from app.main import app


def test_stream_validates_before_saving(tmp_path, monkeypatch):
    monkeypatch.setattr(documents, "DATABASE", tmp_path / "test.db")

    def mock_model(*args):
        yield {"draft": "Bad draft"}
        return answers.Draft(answer="Bad draft", quotes=["not supported"])

    monkeypatch.setattr(answers, "model_output", mock_model)

    async def exercise():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),
                                     base_url="http://127.0.0.1:8000") as client:
            await client.post("/api/documents", files={"file": ("test.md", b"# Hello")})
            res = await client.post("/api/chats/stream", json={"query": "Hello?"})
            first, last = [json.loads(line) for line in res.text.splitlines()]
            assert first == {"draft": "Bad draft"}
            chat = last["chat"]
            assert chat["turns"][0]["answer"] == answers.MISSING
            assert (await client.get("/api/chats/" + chat["id"])).json() == chat

    asyncio.run(exercise())


def test_truncated_stream_keeps_question_and_cited_excerpts(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    monkeypatch.setattr(documents, "DATABASE", tmp_path / "partial.db")
    client = TestClient(app, base_url="http://127.0.0.1:8000")
    client.post("/api/documents", files={"file": ("notes.txt", b"A real passage about latency.")})

    def ollama(request):
        events = [{"message": {"content": '{"answer":"Unverified text'}, "done": False},
                  {"message": {"content": ""}, "done": True, "done_reason": "length"}]
        return httpx.Response(200, content="".join(json.dumps(e) + "\n" for e in events))

    factory = httpx.Client
    monkeypatch.setattr(httpx, "Client", lambda **kw: factory(transport=httpx.MockTransport(ollama), **kw))
    res = client.post("/api/chats/stream", json={"query": "Tell me about latency"})
    first, last = [json.loads(line) for line in res.text.splitlines()]
    assert first["draft"] == "Unverified text"
    chat = last["chat"]
    saved = client.get("/api/chats/" + chat["id"]).json()["turns"][-1]
    assert saved["question"] == "Tell me about latency"
    assert "Unverified text" not in saved["answer"]
    assert "retrieved excerpts" in saved["answer"] and "A real passage" in saved["answer"]
    assert saved["sources"][0]["name"] == "notes.txt"
