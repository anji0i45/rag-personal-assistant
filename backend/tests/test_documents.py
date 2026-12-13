import asyncio
from io import BytesIO

import httpx
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, NameObject, DictionaryObject

from app import documents
from app.main import app


def sample_pdf():
    writer = PdfWriter()
    writer.add_blank_page(width=300, height=300)
    page = writer.add_blank_page(width=300, height=300)
    font = DictionaryObject({
        NameObject("/Type"): NameObject("/Font"),
        NameObject("/Subtype"): NameObject("/Type1"),
        NameObject("/BaseFont"): NameObject("/Helvetica"),
    })
    page["/Resources"][NameObject("/Font")] = DictionaryObject({NameObject("/F1"): font})
    stream = DecodedStreamObject()
    stream.set_data(b"BT /F1 12 Tf 20 200 Td (Research notes) Tj ET")
    page[NameObject("/Contents")] = writer._add_object(stream)
    target = BytesIO()
    writer.write(target)
    return target.getvalue()


def test_library(tmp_path, monkeypatch):
    monkeypatch.setattr(documents, "DATABASE", tmp_path / "test.db")
    url = "/api/documents"

    async def exercise():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),
                                     base_url="http://127.0.0.1:8000") as client:
            async def send(name, data):
                return await client.post(url, files={"file": (name, data)})

            for name, raw, code in [
                ("bad.exe", b"x", 415), ("bad.pdf", b"bad", 400),
                ("empty.txt", b"  ", 422), ("binary.txt", b"\xff", 400),
                ("big.txt", b"x" * (documents.MAX_BYTES + 1), 413),
            ]:
                assert (await send(name, raw)).status_code == code

            for name, data, pages in [
                ("sample.txt", b"Python", ["Python"]),
                ("resume.pdf", sample_pdf(), ["", "Research notes"]),
            ]:
                saved = await send(name, data)
                assert saved.status_code == 201
                assert (await send("copy-" + name, data)).status_code == 409
                assert (await client.get(url)).json() == [saved.json()]
                path = url + "/" + saved.json()["id"]
                assert (await client.get(path)).json() == [
                    {"page": i, "text": text} for i, text in enumerate(pages, 1)
                ]
                assert (await client.delete(path)).status_code == 204
                assert (await client.get(path)).status_code == 404
                assert (await client.get(url)).json() == []

    asyncio.run(exercise())
