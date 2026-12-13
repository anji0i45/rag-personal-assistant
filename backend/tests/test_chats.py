import asyncio

import httpx

from app import answers, documents
from app.main import app


def test_chat_memory(tmp_path, monkeypatch):
    monkeypatch.setattr(documents, "DATABASE", tmp_path / "library.db")
    contexts = []

    def generate(question, passages, history):
        contexts.append(history)
        return answers.Draft(answer="Python", quotes=["Python"])

    monkeypatch.setattr(answers, "generate", generate)

    async def exercise():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),
                                     base_url="http://127.0.0.1:8000") as client:
            url = "/api/chats"
            saved = await client.post("/api/documents", files={"file": ("skills.txt", b"Mira uses Python")})
            doc = saved.json()["id"]

            async def ask(chat=None, scope=None):
                result = await client.post(url, json={"query": "Which language?",
                                                       "chat_id": chat, "document_id": scope})
                assert result.status_code == 200
                return result.json()

            first = await ask()
            path = url + "/" + first["id"]
            assert (await client.get(path)).json() == first
            assert first["turns"][0]["sources"][0]["name"] == "skills.txt"
            for _ in range(4):
                await ask(first["id"])
            assert len(contexts[-1]) == 3 and contexts[-1][0]["answer"] == "Python"
            await ask(first["id"], doc)
            assert not contexts[-1]
            second = await ask()
            assert not contexts[-1]
            assert (await client.patch(path, json={"title": "  "})).status_code == 422
            assert (await client.patch(path, json={"title": "Career"})).json()["title"] == "Career"
            await client.delete("/api/documents/" + doc)
            assert (await client.get(path)).json()["turns"][0]["sources"][0]["name"] is None
            assert (await client.delete(path)).status_code == 204
            assert (await client.get(path)).status_code == 404
            assert [c["id"] for c in (await client.get(url)).json()] == [second["id"]]
            with documents.database() as db:
                assert db.execute("SELECT COUNT(*) FROM citations").fetchone()[0] == 1

    asyncio.run(exercise())
