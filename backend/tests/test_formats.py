from io import BytesIO

from docx import Document
from openpyxl import Workbook
from PIL import Image, ImageDraw, ImageFont
from pptx import Presentation
import pytest
from fastapi import HTTPException, UploadFile
from app import documents


def saved(obj):
    stream = BytesIO()
    obj.save(stream)
    return stream.getvalue()


def test_new_formats(tmp_path, monkeypatch):
    monkeypatch.setattr(documents, "DATABASE", tmp_path / "test.db")
    word = Document()
    word.add_paragraph("Project Petal")
    word.add_table(rows=1, cols=1).cell(0, 0).text = "Orchid"
    excel = Workbook()
    excel.active.append(["Rose", 15])
    excel.create_sheet("Inventory").append(["Orchid", 8])
    deck = Presentation()
    deck.slides.add_slide(deck.slide_layouts[6])
    deck.slides.add_slide(deck.slide_layouts[0]).shapes.title.text = "Orchid"
    for name, raw, page in [
        ("demo.md", b"# Orchid", 1),
        ("demo.csv", b'Plant,Count\n"Orchid, blue",4', 1),
        ("demo.docx", saved(word), 1),
        ("demo.xlsx", saved(excel), 2),
        ("demo.pptx", saved(deck), 2),
    ]:
        info = documents.upload(UploadFile(BytesIO(raw), filename=name))
        assert info["chunk_count"] > 0
        assert "Orchid" in documents.preview(info["id"])[page-1]["text"]


def test_local_ocr():
    image = Image.new("RGB", (840, 140), "white")
    font = ImageFont.load_default(size=64)
    ImageDraw.Draw(image).text((40, 24), "Garden Report", fill="black", font=font)
    for ext in ("PNG", "JPEG", "PDF"):
        stream = BytesIO()
        image.save(stream, format=ext)
        pages = documents.extract("sample." + ext.lower(), stream.getvalue())
        assert "garden" in pages[0].lower()


@pytest.mark.parametrize("name", ["bad.xlsx", "bad.pptx", "bad.png", "bad.jpg"])
def test_invalid_formats(name):
    with pytest.raises(HTTPException) as error:
        documents.extract(name, b"Not a document")
    assert error.value.status_code == 400
