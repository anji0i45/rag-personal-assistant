import asyncio

import httpx

from app import documents
from app.main import app
from test_documents import sample_pdf


def test_search(tmp_path, monkeypatch):
    monkeypatch.setattr(documents, "DATABASE", tmp_path / "search.db")

    async def exercise():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),
                                     base_url="http://127.0.0.1:8000") as client:
            async def find(query="research notes", **options):
                return await client.post("/api/search", json={"query": query, **options})

            assert (await find()).json() == []
            assert (await find("  ")).status_code == 422
            assert (await find("cat " * 201)).status_code == 422
            assert (await find(top_k=11)).status_code == 422
            for name, data in [("notes.pdf", sample_pdf()),
                               ("fruit.txt", b"Apples and oranges grow on trees.")]:
                result = await client.post("/api/documents", files={"file": (name, data)})
                assert result.status_code == 201
            hits = (await find()).json()
            assert len(hits) == 2
            assert hits[0]["name"] == "notes.pdf" and hits[0]["page"] == 2
            assert hits[0]["score"] > hits[1]["score"]
            assert "embedding" not in hits[0]
            assert (await find(top_k=1)).json() == hits[:1]
            assert (await find(document_id=hits[1]["document_id"])).json() == hits[1:]
            assert (await find("Which fruits grow on branches?")).json()[0]["name"] == "fruit.txt"
            await client.delete("/api/documents/" + hits[0]["document_id"])
            assert (await find()).json() == hits[1:]

    asyncio.run(exercise())
