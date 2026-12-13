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
